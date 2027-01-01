"""`nodectl cleanup`: deletes unused build cache and nothing else, waits for running work, and says what it did."""
from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import os
import re
import shutil
import socketserver
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from unittest import mock

from _helpers import NODE_ROOT, NODECTL, REPO, nodectl

nc = nodectl()
GIB = 2**30


def ago(**kw) -> str:
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(**kw)).isoformat()


def record(id_, *, used=None, size=100, parents=(), **more) -> dict:
    return {"ID": id_, "Parents": list(parents), "Type": "regular", "InUse": False, "Shared": False, "Size": size,
            "CreatedAt": ago(days=30), "LastUsedAt": used or ago(days=30), **more}


class Docker:
    """Stands in for nc.docker(): notes each call and answers the few that cleanup makes."""

    def __init__(self, prune_rc=0, stderr=""):
        self.calls, self.prune_rc, self.stderr = [], prune_rc, stderr
        self.version, self.store = "29.10.2", '[["driver-type","io.containerd.snapshotter.v1"]]'

    def __call__(self, args, timeout=120, check=True, stdin=None):
        self.calls.append(args)
        rc = self.prune_rc if args[:2] == ["builder", "prune"] else 0
        out = "" if args[0] != "info" else f"{self.version} {self.store}\n" if "Version" in args[-1] else "/var/lib/docker\n"
        return subprocess.CompletedProcess(args, rc, out, self.stderr if rc else "")

    @property
    def prunes(self):
        return [c for c in self.calls if "prune" in c or "rm" in c or "rmi" in c]


class Case(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="nodus-cleanup-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.docker = Docker()
        self.free = iter([10 * GIB, 13 * GIB])
        self.percent = 50.0
        self.cache = [[record("a", size=5 * GIB)], [record("a", size=5 * GIB)], []]
        for name, value in {"ROOT": self.root, "docker": self.docker, "build_cache": self.records,
                            "docker_disks": self.disks, "disk_usage": lambda paths: self.disks()}.items():
            patch = mock.patch.object(nc, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop("NODECTL_JOB_ID", None)

    def records(self):
        return self.cache.pop(0) if self.cache else []

    def disks(self):
        return [{"mount": "/var/lib/docker", "free_bytes": next(self.free, 13 * GIB), "percent": self.percent}]

    def answer(self, *flags) -> dict:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            nc.cmd_cleanup([], {f: True for f in flags})
        return json.loads(out.getvalue())

    def run_cleanup(self, *flags) -> dict:
        return self.answer(*flags)["data"]

    def setting(self, key, value):
        with contextlib.redirect_stdout(io.StringIO()):
            nc.cmd_config_set([key, str(value)], {})

    def audit(self) -> list[dict]:
        p = self.root / "audit.log"
        return [e for e in map(json.loads, p.read_text().splitlines() if p.exists() else []) if e["action"] == "cleanup"]


class Setting(Case):
    def test_default_and_range(self):
        self.assertEqual(nc.build_cache_days(), 7)
        for ok in ("0", "14", "365"):
            self.setting("build_cache_days", ok)
            self.assertEqual(nc.build_cache_days(), int(ok))
        for bad in ("366", "-1", "7d", ""):
            with self.subTest(value=bad), self.assertRaises(nc.Fail) as e:
                self.setting("build_cache_days", bad)
            self.assertEqual((e.exception.code, e.exception.exit_code), ("USAGE", 2))

    def test_shown_even_when_not_set(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            nc.cmd_config_show([], {})
        self.assertEqual(json.loads(out.getvalue())["data"]["build_cache_days"], 7)


class Run(Case):
    def test_only_builder_prune(self):
        res = self.run_cleanup()
        self.assertEqual(self.docker.prunes, [["builder", "prune", "--force", "--filter", "until=168h"]])
        self.assertEqual((res["cache_before_bytes"], res["cache_after_bytes"], res["freed_bytes"]), (5 * GIB, 0, 3 * GIB))
        self.assertEqual((res["trigger"], res["unused_for"]), ("manual", "168h"))

    def test_days_from_the_setting(self):
        self.setting("build_cache_days", 2)
        self.run_cleanup("scheduled")
        self.assertEqual(self.docker.prunes[0][-1], "until=48h")

    def test_zero_deletes_nothing(self):
        self.setting("build_cache_days", 0)
        for flags in ((), ("scheduled",), ("disk-full",), ("dry-run",)):
            with self.subTest(flags=flags):
                self.run_cleanup(*flags)
        self.percent = 99.0
        with mock.patch.object(nc, "spawn_job") as job:
            self.assertIsNone(nc.disk_full_cleanup())
        job.assert_not_called()
        self.assertEqual(self.docker.prunes, [])

    def test_dry_run_deletes_nothing(self):
        self.cache = [[record("old", size=7), record("new", size=3, used=ago(hours=1)), record("image", size=50, Shared=True)]]
        res = self.run_cleanup("dry-run")
        self.assertEqual((res["cache_bytes"], res["freeable_bytes_estimate"]), (10, 7))
        self.assertEqual((self.docker.prunes, self.audit(), nc.cleanup_state()), ([], [], {}))

    def test_state_is_not_the_state_of_an_app(self):
        self.run_cleanup()
        names = [p.name.lstrip(".").rsplit(".", 1)[0] for p in (self.root / "state").iterdir()]
        self.assertEqual(sorted(names), ["_cleanup", "_cleanup"])  # lock and state
        self.assertFalse(nc.APP_RE.match("_cleanup"))

    def test_audit_and_state(self):
        with mock.patch.dict(os.environ, {"NODECTL_ACTOR": "timer"}):
            self.run_cleanup("scheduled")
        e, = self.audit()
        self.assertEqual((e["actor"], e["trigger"], e["freed_bytes"], e["error"]), ("timer", "timer", 3 * GIB, None))
        self.assertEqual(nc.cleanup_state()["last_ok_at"], nc.cleanup_state()["last"]["at"])

    def test_failure_is_recorded(self):
        self.docker.prune_rc, self.docker.stderr = 1, "database is locked"
        with self.assertRaises(nc.Fail) as e:
            self.run_cleanup()
        self.assertEqual((e.exception.code, e.exception.data["trigger"]), ("DOCKER_FAILED", "manual"))
        self.assertEqual(self.audit()[0]["error"], "database is locked")
        self.assertNotIn("last_ok_at", nc.cleanup_state())

    def test_works_when_the_cache_cannot_be_read(self):
        with mock.patch.object(nc, "build_cache", lambda: None):
            res = self.run_cleanup()
        self.assertEqual((res["cache_before_bytes"], res["freed_bytes"], len(self.docker.prunes)), (None, 3 * GIB, 1))

    def test_no_other_prune_in_the_program(self):
        """Limits of this command: never images, volumes, containers or `docker system prune`."""
        calls = re.findall(r'docker\(\[("[a-z]+", "prune"[^\]]*)', NODECTL.read_text(encoding="utf-8"))
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0].startswith('"builder", "prune"'))


class SharedMark(Case):
    """Docker before 29.10 marks cache as shared with images that is not, and keeps it: there, --all is needed."""

    def test_which_docker(self):
        containerd, overlay = self.docker.store, '[["Backing Filesystem","extfs"],["Supports d_type","true"]]'
        for version, store, wrong in (("29.1.0", containerd, True), ("29.8.2", containerd, True), ("29.9.1", containerd, True),
                                      ("29.10.0", containerd, False), ("30.0.1", containerd, False), ("28.5.2", overlay, False),
                                      ("29.8.2", overlay, False), ("28.5.2", containerd, True), ("", "", False)):
            with self.subTest(version=version, store=store):
                self.docker.version, self.docker.store = version, store
                self.assertEqual(nc.docker_mixes_up_shared_cache(), version if wrong else None)

    def test_prune_with_all_and_a_warning(self):
        self.docker.version = "29.8.2"
        self.cache = [[], [record("a", size=5, Shared=True)], [record("b", size=2, Shared=True)]]
        res = self.answer()
        self.assertEqual(self.docker.prunes, [["builder", "prune", "--force", "--all", "--filter", "until=168h"]])
        self.assertEqual((res["data"]["cache_before_bytes"], res["data"]["cache_after_bytes"]), (5, 2))
        self.assertEqual([w["code"] for w in res["warnings"]], ["BUILD_CACHE_SHARED"])

    def test_estimate_counts_marked_records(self):
        self.docker.version = "29.8.2"
        self.cache = [[record("old", size=7, Shared=True), record("new", size=3, Shared=True, used=ago(hours=1))]]
        res = self.answer("dry-run")
        self.assertEqual((res["data"]["cache_bytes"], res["data"]["freeable_bytes_estimate"]), (10, 7))
        self.assertEqual((self.docker.prunes, len(res["warnings"])), ([], 1))

    def test_nothing_of_it_otherwise(self):
        self.assertEqual(self.answer()["warnings"], [])


class RunningWork(Case):
    def setUp(self):
        super().setUp()
        (self.root / "apps").mkdir()
        (self.root / "apps" / "shop.toml").write_text('name = "shop"\ntype = "image"\nimage = "nginx"\n')

    def test_by_hand_refused(self):
        with nc.AppLock("shop"), self.assertRaises(nc.Fail) as e:
            self.run_cleanup()
        self.assertEqual(e.exception.code, "CONFLICT")
        self.assertIn("shop", e.exception.message)
        self.assertEqual((self.docker.prunes, self.audit()), ([], []))

    def test_timer_waits_then_cleans(self):
        lock = nc.AppLock("shop").__enter__()
        with mock.patch("time.sleep", side_effect=lambda s: lock.__exit__()) as sleep:
            self.run_cleanup("scheduled")
        self.assertEqual((sleep.call_count, len(self.docker.prunes)), (1, 1))

    def test_timer_gives_up_and_says_so(self):
        with nc.AppLock("shop"), mock.patch.object(nc, "CLEANUP_WAIT", 0):
            res = self.run_cleanup("scheduled")
        self.assertEqual((res["skipped"], res["running"], self.docker.prunes), ("still running", ["shop"], []))
        self.assertIn("shop", self.audit()[0]["skipped"])

    def test_a_build_past_nodectl_counts(self):
        self.cache = [[record("x", InUse=True)]]
        with self.assertRaises(nc.Fail) as e:
            self.run_cleanup()
        self.assertIn("docker build", e.exception.message)

    def test_one_at_a_time(self):
        self.percent = 99.0
        with nc.CleanupLock(), mock.patch.object(nc, "spawn_job") as job:
            with self.assertRaises(nc.Fail) as e:
                self.run_cleanup()
            self.assertEqual(self.run_cleanup("scheduled")["skipped"], "A cleanup is already running.")
            self.assertIsNone(nc.disk_full_cleanup())            # tries again two minutes later
        job.assert_not_called()
        self.assertEqual((e.exception.code, e.exception.message), ("CONFLICT", "A cleanup is already running."))
        self.assertEqual((self.docker.prunes, nc.cleanup_state()), ([], {}))


class Estimate(unittest.TestCase):
    def test_what_stays(self):
        new = ago(hours=1)
        for name, records, freeable in (
                ("unused goes", [record("a"), record("b")], 200),
                ("used since", [record("a"), record("b", used=new)], 100),
                ("a parent of something used since", [record("a"), record("b", parents=["a"]), record("c", parents=["b"], used=new)], 0),
                ("a child of something used since", [record("a", used=new), record("b", parents=["a"])], 100),
                ("in use, shared, internal", [record("a", InUse=True), record("b", Shared=True), record("c", Type="internal")], 0),
                ("never used counts from its creation", [record("a", LastUsedAt=None), record("b", LastUsedAt=None, CreatedAt=new)], 100)):
            with self.subTest(name):
                self.assertEqual(nc.freeable_bytes(records, 24), freeable)


class DiskFull(Case):
    def test_once_a_day_above_the_threshold(self):
        with mock.patch.object(nc, "spawn_job", return_value="job-1") as job:
            self.assertIsNone(nc.disk_full_cleanup())                     # 50 %
            self.percent = 85.0
            self.assertEqual(nc.disk_full_cleanup()["job"], "job-1")
            self.assertIsNone(nc.disk_full_cleanup())                     # the same day
            nc.save_cleanup_state(disk_full_at=ago(hours=25))
            self.assertIsNotNone(nc.disk_full_cleanup())
            self.setting("alerts.disk_percent", 95)
            nc.save_cleanup_state(disk_full_at=None)
            self.assertIsNone(nc.disk_full_cleanup())
        job.assert_called_with("cleanup", ["cleanup", "--disk-full"], actor_="watchdog")
        self.assertEqual(job.call_count, 2)

    def test_a_day_instead_of_the_setting(self):
        res = self.run_cleanup("disk-full")
        self.assertEqual((res["trigger"], self.docker.prunes[0][-1]), ("disk_full", "until=24h"))

    def test_skipped_run_does_not_use_up_the_day(self):
        nc.save_cleanup_state(disk_full_at=nc.now())
        self.cache = [[record("x", InUse=True)]] * 3
        with mock.patch.object(nc, "CLEANUP_WAIT", 0), mock.patch.dict(os.environ, {"NODECTL_JOB_ID": "x"}):
            self.assertEqual(self.run_cleanup("disk-full")["skipped"], "still running")
        self.assertIsNone(nc.cleanup_state()["disk_full_at"])


class Doctor(Case):
    def finding(self, df=None, installed=0) -> dict:
        out = []
        with mock.patch.object(nc, "_installed_at", lambda: ago(days=installed)):
            nc.cleanup_finding(out, df or {})
        self.assertNotIn("image prune", repr(out))
        return {f["check"]: f for f in out}

    def test_last_run(self):
        nc.save_cleanup_state(last={"at": ago(hours=5), "trigger": "timer", "freed_bytes": 2 * GIB, "error": None}, last_ok_at=ago(hours=5))
        f = self.finding()["docker.cleanup"]
        self.assertEqual(f["status"], "ok")
        self.assertIn("2.0 GiB", f["message"])

    def test_failed_old_or_missing(self):
        self.assertEqual(self.finding(installed=1)["docker.cleanup"]["status"], "ok")      # the first night is still to come
        self.assertEqual(self.finding(installed=4)["docker.cleanup"]["status"], "warn")
        nc.save_cleanup_state(last={"at": ago(days=4), "error": None}, last_ok_at=ago(days=4))
        self.assertEqual(self.finding()["docker.cleanup"]["status"], "warn")
        nc.save_cleanup_state(last={"at": ago(hours=1), "error": "boom"}, last_ok_at=ago(days=1))
        f = self.finding()["docker.cleanup"]
        self.assertEqual((f["status"], f["fix"]), ("warn", "nodectl cleanup"))
        self.assertIn("boom", f["message"])

    def test_off(self):
        self.setting("build_cache_days", 0)
        f = self.finding({"build_cache": {"reclaimable_bytes": 20 * GIB}}, installed=30)
        self.assertEqual((f["docker.cleanup"]["status"], f["docker.disk"]["status"]), ("ok", "warn"))

    def test_space_docker_could_give_back(self):
        cache = {"build_cache": {"reclaimable_bytes": 20 * GIB}}
        self.assertIn("nodectl cleanup", self.finding(cache, installed=4)["docker.disk"]["fix"])
        nc.save_cleanup_state(last={"at": ago(hours=1), "error": None}, last_ok_at=ago(hours=1))
        self.assertNotIn("docker.disk", self.finding(cache))                 # fresh cache: nothing to do
        self.assertIn("keep_images", self.finding({"images": {"reclaimable_bytes": 9 * GIB}})["docker.disk"]["fix"])


class DockerApi(unittest.TestCase):
    """build_cache() over a Unix socket, in the answer format before and since Docker 29."""

    def ask(self, answer: dict):
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.path)
                body = json.dumps({"ApiVersion": "1.47"} if self.path == "/version" else answer).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def address_string(self):
                return "test"

            def log_message(self, *args):
                pass

        d = tempfile.mkdtemp(prefix="nodus-", dir="/tmp")  # a socket path may have about 100 characters
        self.addCleanup(shutil.rmtree, d, True)
        srv = socketserver.ThreadingUnixStreamServer(f"{d}/docker.sock", Handler)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        with mock.patch.dict(os.environ, {"DOCKER_HOST": f"unix://{d}/docker.sock"}):
            return nc.build_cache(), seen

    def test_both_formats(self):
        for answer in ({"BuildCache": [{"ID": "a"}]}, {"BuildCacheUsage": {"Items": [{"ID": "a"}]}}):
            with self.subTest(answer=answer):
                records, seen = self.ask(answer)
                self.assertEqual(records, [{"ID": "a"}])
                self.assertEqual(seen, ["/version", "/v1.47/system/df?type=build-cache&verbose=1"])
        self.assertEqual(self.ask({"BuildCache": None})[0], [])

    def test_not_reachable(self):
        for host in ("unix:///nonexistent/docker.sock", "tcp://192.0.2.10:2375"):
            with self.subTest(host=host), mock.patch.dict(os.environ, {"DOCKER_HOST": host}):
                self.assertIsNone(nc.build_cache())


@unittest.skipUnless(shutil.which("bash"), "needs bash")
class Timer(unittest.TestCase):
    def test_two_hours_before_the_backup(self):
        body = re.search(r"install_cleanup_units\(\) \{.*?\n\}\n", (REPO / "node" / "init.sh").read_text(encoding="utf-8"), re.S).group(0)
        d = Path(tempfile.mkdtemp(prefix="nodus-units-", dir=NODE_ROOT))
        script = "set -euo pipefail\nstep() { :; }\nsystemctl() { :; }\ntrap 'exit 9' ERR\n" \
            + body.replace("/etc/systemd/system", str(d)) + "install_cleanup_units\n"
        for backup, want in ((None, "01:15"), ("*-*-* 03:15:00", "01:15"), ("*-*-* 01:30:00", "23:30"), ("*-*-* 08:09:00", "06:09"),
                             ("Mon 03:00", "01:15")):
            with self.subTest(backup=backup):
                unit = d / "nodectl-backup.timer"
                unit.write_text(f"[Timer]\nOnCalendar={backup}\n") if backup else unit.unlink(missing_ok=True)
                subprocess.run(["bash", "-c", script], check=True, timeout=30)
                self.assertIn(f"OnCalendar=*-*-* {want}:00\n", (d / "nodectl-cleanup.timer").read_text())

    def test_new_and_updated_nodes_get_it(self):
        src = (REPO / "node" / "init.sh").read_text(encoding="utf-8")
        update = src[src.index("if [[ $UPDATE -eq 1 ]]; then"):src.index('[[ -n "$EMAIL" ]] || fail')]
        self.assertIn("\n  install_cleanup_units\n", update)
        self.assertEqual(len(re.findall(r"^install_cleanup_units$", src, re.M)), 1)


if __name__ == "__main__":
    unittest.main()
