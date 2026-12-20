"""Deploys through the receiver: request IDs and their state, `hook run`, the health check and the rollback after a
deploy, and the Nodus Action (deploy/index.js) against the receiver. No Docker: the tests replace the calls to it."""
from __future__ import annotations

import contextlib
import hashlib
import hmac
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from _helpers import NODE_ROOT, REPO, nodectl

nc = nodectl()
SECRET = "a1" * 32
NODE = shutil.which("node")
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # straight to 127.0.0.1


def call(method: str, url: str, token: str | None = None, body: dict | None = None,
         headers: dict | None = None, raw: bytes | None = None) -> tuple[int, dict]:
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else
                                        (b"" if method == "POST" else None))
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with OPENER.open(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        with e:
            return e.code, json.loads(e.read() or b"{}")


def write_app(app: str, text: str) -> None:
    nc.app_file(app).parent.mkdir(parents=True, exist_ok=True)
    nc.app_file(app).write_text(text, encoding="utf-8")


def drop_app(app: str) -> None:
    nc.app_file(app).unlink(missing_ok=True)
    (NODE_ROOT / "state" / f"{app}.json").unlink(missing_ok=True)
    nc.env_path(app).unlink(missing_ok=True)


class ReceiverCase(unittest.TestCase):
    """Runs the real receiver (hook_server) on a free local port for one app."""
    app = "hookapp"

    @classmethod
    def setUpClass(cls):
        conf = nc.hooks_dir() / "conf"
        conf.mkdir(parents=True, exist_ok=True)
        for d in ("inbox", "tmp"):
            (nc.hooks_dir() / "spool" / d).mkdir(parents=True, exist_ok=True)
        (conf / f"{cls.app}.json").write_text(json.dumps(
            {"app": cls.app, "secret": SECRET, "branch": "main", "domains": ["shop.example.com"]}))
        cls.srv = nc.hook_server(0, "127.0.0.1")
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.root = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        cls.base = f"{cls.root}/hook/{cls.app}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        shutil.rmtree(nc.hooks_dir(), ignore_errors=True)

    def setUp(self):
        shutil.rmtree(nc.hooks_dir() / "spool" / "status", ignore_errors=True)
        (nc.hooks_dir() / "spool" / "inbox" / f"{self.app}.json").unlink(missing_ok=True)


class Receiver(ReceiverCase):
    def test_post_answers_with_a_request_and_its_state(self):
        code, res = call("POST", self.base, SECRET, {"ref": "3f2a9c1e"})
        self.assertEqual(code, 202)
        rid = res["request"]
        self.assertRegex(rid, r"^[0-9a-f]{16}$")
        job = json.loads((nc.hooks_dir() / "spool" / "inbox" / f"{self.app}.json").read_text())
        self.assertEqual((job["request"], job["ref"]), (rid, "3f2a9c1e"))
        code, st = call("GET", f"{self.base}/requests/{rid}", SECRET)
        self.assertEqual(code, 200)
        self.assertEqual((st["ok"], st["state"], st["ref"], st["app"], st["request"]), (True, "queued", "3f2a9c1e", self.app, rid))
        self.assertNotIn("ts", st)

    def test_state_needs_the_token(self):
        code, res = call("POST", self.base, SECRET)
        url = f"{self.base}/requests/{res['request']}"
        self.assertEqual(call("GET", url)[0], 401)
        self.assertEqual(call("GET", url, "b2" * 32)[0], 401)
        self.assertEqual(call("GET", f"{self.base}/requests/{'0' * 16}", SECRET)[0], 404)
        self.assertEqual(call("GET", f"{self.root}/hook/otherapp/requests/{'0' * 16}", SECRET)[0], 404)
        self.assertEqual(call("GET", self.base, SECRET)[0], 405)

    def test_wrong_token_is_rejected(self):
        self.assertEqual(call("POST", self.base, "b2" * 32)[0], 401)
        self.assertFalse((nc.hooks_dir() / "spool" / "inbox" / f"{self.app}.json").exists())

    def test_app_path_only_on_the_apps_domains(self):
        url = f"{self.root}/.well-known/nodectl-hook/{self.app}"
        self.assertEqual(call("POST", url, SECRET, headers={"Host": "other.example.com"})[0], 404)
        code, res = call("POST", url, SECRET, headers={"Host": "shop.example.com"})
        self.assertEqual(code, 202)
        self.assertEqual(call("GET", f"{url}/requests/{res['request']}", SECRET, headers={"Host": "other.example.com"})[0], 404)
        self.assertEqual(call("GET", f"{url}/requests/{res['request']}", SECRET, headers={"Host": "shop.example.com"})[0], 200)

    def test_github_signature_still_works(self):
        body = json.dumps({"ref": "refs/heads/main", "after": "3f2a9c1e7b4d5a6f8e9d0c1b2a3f4e5d6c7b8a90"}).encode()
        sig = "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
        code, res = call("POST", self.base, raw=body, headers={"X-Hub-Signature-256": sig, "X-GitHub-Event": "push"})
        self.assertEqual(code, 202)
        self.assertEqual(res["ref"], "3f2a9c1e7b4d5a6f8e9d0c1b2a3f4e5d6c7b8a90")


class HookRun(unittest.TestCase):
    """`hook run` starts the deploy jobs and keeps the state of each request in step."""
    app = "hookrun"
    jid = "20261220-120000-abcdef"
    webhook = 'name = "hookrun"\ntype = "dockerfile"\n[source]\nrepo = "https://github.com/acme/shop.git"\n' \
              '[deploy]\ntrigger = "webhook"\n'

    def setUp(self):
        write_app(self.app, self.webhook)
        for d in ("inbox", "tmp"):
            (nc.hooks_dir() / "spool" / d).mkdir(parents=True, exist_ok=True)
        self.spawned, self.busy = [], False

        def fake_spawn(name, argv, actor_=None, extra_env=None):
            self.spawned.append((argv, extra_env))
            return self.jid
        for p in (mock.patch.object(nc, "spawn_job", fake_spawn),
                  mock.patch.object(nc, "app_busy", lambda app: self.busy)):
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        drop_app(self.app)
        shutil.rmtree(nc.hooks_dir(), ignore_errors=True)

    def queue(self, rid: str, ts: float, ref: str = "3f2a9c1e") -> None:
        nc.hook_status(self.app, rid, state="queued", ref=ref, ts=ts)
        job = {"app": self.app, "ref": ref, "source": "token", "at": nc.now(), "ts": ts, "request": rid}
        (nc.hooks_dir() / "spool" / "inbox" / f"{self.app}.json").write_text(json.dumps(job))

    def state(self, rid: str) -> dict:
        return nc.hook_status_read(self.app, rid) or {}

    def test_the_job_gets_the_request(self):
        self.queue("1" * 16, 1.0)
        out = nc.hook_run()
        self.assertEqual(out, [{"app": self.app, "ref": "3f2a9c1e", "job": self.jid}])
        self.assertEqual(self.spawned, [(["deploy", self.app, "--ref", "3f2a9c1e"], {"NODECTL_HOOK_REQUEST": "1" * 16})])
        self.assertEqual((self.state("1" * 16)["state"], self.state("1" * 16)["job"]), ("running", self.jid))

    def test_the_newest_push_wins(self):
        nc.hook_status(self.app, "1" * 16, state="queued", ts=1.0)  # its job file was replaced in the inbox
        self.queue("2" * 16, 2.0)
        nc.hook_run()
        self.assertEqual((self.state("1" * 16)["state"], self.state("1" * 16)["superseded_by"]), ("superseded", "2" * 16))
        self.assertEqual(self.state("2" * 16)["state"], "running")
        self.assertEqual(len(self.spawned), 1)

    def test_a_waiting_deploy_starts_when_the_running_one_ends(self):
        self.busy = True
        self.queue("3" * 16, 3.0)
        nc.hook_run()
        pend = nc.hooks_dir() / "pending" / f"{self.app}.json"
        self.assertEqual(self.state("3" * 16)["state"], "waiting")
        self.assertTrue(pend.exists())
        nc.hook_next(self.app)  # what the running deploy does at its end
        self.assertFalse(pend.exists())
        self.assertTrue((nc.hooks_dir() / "spool" / "inbox" / f"{self.app}.json").exists())
        self.busy = False
        nc.hook_run()
        self.assertEqual(self.state("3" * 16)["state"], "running")

    def test_handing_on_never_replaces_a_newer_push(self):
        pend = nc.hooks_dir() / "pending" / f"{self.app}.json"
        pend.parent.mkdir(parents=True, exist_ok=True)
        pend.write_text(json.dumps({"app": self.app, "request": "4" * 16}))
        self.queue("5" * 16, 5.0)
        nc.hook_next(self.app)
        inbox = json.loads((nc.hooks_dir() / "spool" / "inbox" / f"{self.app}.json").read_text())
        self.assertEqual(inbox["request"], "5" * 16)
        self.assertTrue(pend.exists())

    def test_skipped_without_webhook(self):
        write_app(self.app, self.webhook.replace('"webhook"', '"manual"'))
        self.queue("6" * 16, 6.0)
        nc.hook_run()
        self.assertEqual((self.state("6" * 16)["state"], self.state("6" * 16)["reason"]), ("skipped", "Webhook not active"))
        self.assertEqual(self.spawned, [])

    def job(self, jid: str, result: dict | None) -> None:
        d = nc.jobs_dir()
        (d / f"{jid}.json").write_text(json.dumps({"id": jid, "command": "deploy", "args": [], "pid": 999999999,
                                                   "started": nc.now()}))
        if result is not None:
            (d / f"{jid}.out").write_text(json.dumps(result) + "\n")
        self.addCleanup(lambda: [(d / f"{jid}{ext}").unlink(missing_ok=True) for ext in (".json", ".out")])

    def test_sweep_takes_the_result_from_the_job(self):
        self.job("20261220-120001-0a0b0c", None)  # ended without a result
        self.job("20261220-120002-0a0b0d", {"ok": True, "data": {"ref": "3f2a9c1e", "image": "nodectl/hookrun:3f2a9c1e",
                                                                 "urls": ["https://shop.example.com"]}})
        nc.hook_status(self.app, "7" * 16, state="running", job="20261220-120001-0a0b0c")
        nc.hook_status(self.app, "8" * 16, state="running", job="20261220-120002-0a0b0d")
        nc.hook_status_sweep()
        self.assertEqual((self.state("7" * 16)["state"], self.state("7" * 16)["error"]["code"]), ("failed", "JOB_LOST"))
        self.assertEqual(self.state("8" * 16)["state"], "done")
        self.assertEqual(self.state("8" * 16)["result"]["urls"], ["https://shop.example.com"])

    def test_old_states_are_removed(self):
        nc.hook_status(self.app, "9" * 16, state="done")
        f = nc.hook_status_file(self.app, "9" * 16)
        old = time.time() - (nc.HOOK_STATUS_DAYS + 1) * 86400
        os.utime(f, (old, old))
        nc.hook_status_sweep()
        self.assertFalse(f.exists())


class DeployState(unittest.TestCase):
    """The deploy job writes the end state of its request; error texts lose the values of the app's .env."""
    app = "deploystate"
    rid = "c" * 16

    def setUp(self):
        write_app(self.app, 'name = "deploystate"\ntype = "image"\nimage = "nginx:alpine"\n')
        self.addCleanup(drop_app, self.app)
        self.addCleanup(shutil.rmtree, nc.hooks_dir(), True)
        p = mock.patch.dict(os.environ, {"NODECTL_HOOK_REQUEST": self.rid})
        p.start()
        self.addCleanup(p.stop)

    def deploy(self, apply, health=None):
        with mock.patch.object(nc, "_apply", apply), \
                mock.patch.object(nc, "deploy_health", health or (lambda *a: [])), \
                contextlib.redirect_stdout(io.StringIO()):
            return nc.cmd_deploy([self.app], {})

    def test_done(self):
        res = {"app": self.app, "ref": None, "image": "nginx:alpine", "domains": ["shop.example.com"],
               "urls": ["https://shop.example.com"], "pruned_images": [], "warnings": []}
        warn = [{"code": "HEALTH_PENDING", "message": "still starting", "hint": "wait"}]
        self.assertEqual(self.deploy(lambda *a, **k: dict(res, warnings=[]), lambda *a: list(warn)), 0)
        st = nc.hook_status_read(self.app, self.rid)
        self.assertEqual(st["state"], "done")
        self.assertEqual(st["result"], {"ref": None, "image": "nginx:alpine", "urls": ["https://shop.example.com"]})
        self.assertEqual(st["warnings"], warn)

    def test_failed_without_env_values(self):
        nc.env_path(self.app).parent.mkdir(parents=True, exist_ok=True)
        nc.env_path(self.app).write_text(nc.ENV_HEADER + "API_TOKEN=very-secret-value-123\n", encoding="utf-8")

        def apply(*a, **k):
            raise nc.Fail("BUILD_FAILED", "step 4/6: curl -H very-secret-value-123 failed", "Fix the Dockerfile")
        with self.assertRaises(nc.Fail):
            self.deploy(apply)
        err = nc.hook_status_read(self.app, self.rid)["error"]
        self.assertEqual(err["code"], "BUILD_FAILED")
        self.assertNotIn("very-secret-value-123", err["message"])
        self.assertIn("[env:API_TOKEN]", err["message"])

    def test_rollback_is_part_of_the_state(self):
        def health(*a):
            e = nc.Fail("ROLLED_BACK", "The new version did not come up")
            e.data = {"rolled_back_to": {"ref": "aaa", "image": "img:1"}, "failed_version": {"ref": "bbb", "image": "img:2"}}
            raise e
        with self.assertRaises(nc.Fail):
            self.deploy(lambda *a, **k: {"ref": "bbb", "image": "img:2", "urls": [], "warnings": []}, health)
        st = nc.hook_status_read(self.app, self.rid)
        self.assertEqual((st["state"], st["error"]["code"], st["rolled_back_to"]["image"]), ("failed", "ROLLED_BACK", "img:1"))


class Clock:
    def __init__(self):
        self.t = 1000.0

    def monotonic(self) -> float:
        return self.t

    def sleep(self, s: float) -> None:
        self.t += s


def inspect(running="true", restarting="false", rc=0, status="running", started="2099-01-01T00:00:00.123456789Z",
            health="") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess([], 0, f"{running} {restarting} {rc} {status} {started} {health}\n", "")


class Health(unittest.TestCase):
    """wait_healthy decides from `docker inspect` whether a new container came up."""

    def check(self, answers: list, timeout: int = 120, started: float | None = None):
        clock, seen = Clock(), []

        def docker(args, timeout=120, check=True, stdin=None):
            seen.append(args)
            return answers[min(len(seen), len(answers)) - 1]
        with mock.patch.object(nc, "docker", docker), mock.patch("time.monotonic", clock.monotonic), \
                mock.patch("time.sleep", clock.sleep):
            return nc.wait_healthy("web", "nc-web", timeout, time.time() if started is None else started)

    def assertNotRunning(self, answers: list, **kw):
        with self.assertRaises(nc.Fail) as cm:
            self.check(answers, **kw)
        self.assertEqual(cm.exception.code, "NOT_RUNNING")
        return cm.exception

    def test_runs_steadily(self):
        res = self.check([inspect()])
        self.assertEqual((res["recreated"], res["health"]), (True, None))
        self.assertGreaterEqual(res["seconds"], nc.HEALTH_SETTLE)

    def test_healthy_at_once(self):
        self.assertEqual(self.check([inspect(health="healthy")])["seconds"], 0)

    def test_not_recreated_passes_at_once(self):
        self.assertEqual(self.check([inspect(started="2000-01-01T00:00:00Z")])["recreated"], False)

    def test_exit_and_unhealthy_fail_at_once(self):
        self.assertNotRunning([inspect(running="false", status="exited")])
        self.assertIn("unhealthy", self.assertNotRunning([inspect(health="unhealthy")]).message)

    def test_crash_loop(self):
        self.assertNotRunning([inspect(rc=0), inspect(running="false", restarting="true", rc=1, status="restarting"),
                               inspect(rc=2)])

    def test_a_restart_starts_the_wait_again(self):
        res = self.check([inspect(), inspect(running="false", restarting="true", rc=1, status="restarting"), inspect(rc=1)])
        self.assertGreaterEqual(res["seconds"], nc.HEALTH_SETTLE + 4)

    def test_health_check_still_starting(self):
        res = self.check([inspect(health="starting")], timeout=30)
        self.assertEqual(res["health"], "starting")
        self.assertGreaterEqual(res["seconds"], 30)

    def test_never_running(self):
        self.assertIn("not running stably", self.assertNotRunning(
            [inspect(running="false", restarting="true", status="restarting")], timeout=20).message)

    def test_missing_container(self):
        self.assertNotRunning([subprocess.CompletedProcess([], 1, "", "No such object")])


class Rollback(unittest.TestCase):
    """deploy_health: if the new version does not come up, the version before starts again."""
    app = "rbapp"
    before = {"ref": None, "image": "ghcr.io/acme/shop:1"}
    res = {"ref": None, "image": "ghcr.io/acme/shop:2", "urls": []}

    def setUp(self):
        write_app(self.app, 'name = "rbapp"\ntype = "image"\nimage = "ghcr.io/acme/shop:2"\n')
        self.addCleanup(drop_app, self.app)
        self.calls = []

    def run_health(self, waits: list, before: dict | None = None):
        def wait(app, container, timeout, started):
            self.calls.append(("wait", container, timeout))
            outcome = waits[len([c for c in self.calls if c[0] == "wait"]) - 1]
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

        def apply(app, cfg, **kw):
            self.calls.append(("apply", kw, nc.load_state(app).get("pinned_image")))
            return {}
        with mock.patch.object(nc, "wait_healthy", wait), mock.patch.object(nc, "_apply", apply):
            return nc.deploy_health(self.app, before or self.before, self.res, time.time())

    def test_rolls_back(self):
        with self.assertRaises(nc.Fail) as cm:
            self.run_health([nc.Fail("NOT_RUNNING", "nc-rbapp does not start (status exited, 0 restarts)"),
                             {"recreated": True, "health": None, "seconds": 10}])
        self.assertEqual(cm.exception.code, "ROLLED_BACK")
        self.assertEqual(cm.exception.data["rolled_back_to"], self.before)
        self.assertIn("runs again", cm.exception.message)
        self.assertEqual(self.calls[1], ("apply", {"build": False, "skip_hooks": True}, "ghcr.io/acme/shop:1"))
        self.assertIn("ghcr.io/acme/shop:1", nc.load_state(self.app)["last_error"])

    def test_rollback_that_fails_too(self):
        broken = nc.Fail("NOT_RUNNING", "nc-rbapp does not start")
        with self.assertRaises(nc.Fail) as cm:
            self.run_health([broken, nc.Fail("NOT_RUNNING", "the old one does not start either")])
        self.assertEqual(cm.exception.code, "NOT_RUNNING")
        self.assertIn("failed too", cm.exception.message)

    def test_no_rollback_when_turned_off(self):
        write_app(self.app, 'name = "rbapp"\ntype = "image"\nimage = "ghcr.io/acme/shop:2"\n[deploy]\nrollback = false\n')
        with self.assertRaises(nc.Fail) as cm:
            self.run_health([nc.Fail("NOT_RUNNING", "nc-rbapp does not start")])
        self.assertEqual(cm.exception.code, "NOT_RUNNING")
        self.assertIn("rollback", cm.exception.hint)
        self.assertEqual([c[0] for c in self.calls], ["wait"])

    def test_no_rollback_without_an_earlier_image(self):
        with self.assertRaises(nc.Fail) as cm:
            self.run_health([nc.Fail("NOT_RUNNING", "nc-rbapp does not start")], before={"ref": None, "image": self.res["image"]})
        self.assertEqual(cm.exception.code, "NOT_RUNNING")
        self.assertEqual([c[0] for c in self.calls], ["wait"])

    def test_no_rollback_when_the_image_is_gone(self):
        write_app(self.app, 'name = "rbapp"\ntype = "dockerfile"\n[source]\nrepo = "https://github.com/acme/shop.git"\n')
        with mock.patch.object(nc, "image_exists", lambda image: False), self.assertRaises(nc.Fail) as cm:
            self.run_health([nc.Fail("NOT_RUNNING", "nc-rbapp does not start")])
        self.assertEqual(cm.exception.code, "NOT_RUNNING")
        self.assertEqual([c[0] for c in self.calls], ["wait"])

    def test_the_answer_names_both_versions(self):
        e = nc.Fail("ROLLED_BACK", "The new version did not come up")
        e.data = {"rolled_back_to": self.before, "failed_version": self.res}
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(nc.emit_error("deploy", e), 1)
        res = json.loads(out.getvalue())
        self.assertEqual((res["ok"], res["error"]["code"]), (False, "ROLLED_BACK"))
        self.assertEqual(res["data"]["rolled_back_to"], self.before)

    def test_health_pending_is_a_warning(self):
        warnings = self.run_health([{"recreated": True, "health": "starting", "seconds": 120}])
        self.assertEqual([w["code"] for w in warnings], ["HEALTH_PENDING"])

    def test_only_dockerfile_and_image_apps(self):
        write_app(self.app, 'name = "rbapp"\ntype = "compose"\n')
        self.assertEqual(self.run_health([]), [])
        write_app(self.app, 'name = "rbapp"\ntype = "image"\nimage = "x:1"\n[deploy]\nhealth_timeout = 0\n')
        self.assertEqual(self.run_health([]), [])
        self.assertEqual(self.calls, [])

    def test_container_name_and_timeout_from_the_app_file(self):
        write_app(self.app, 'name = "rbapp"\ntype = "image"\nimage = "x:1"\ncontainer_name = "shop"\n'
                            '[deploy]\nhealth_timeout = 300\n')
        self.run_health([{"recreated": True, "health": None, "seconds": 10}])
        self.assertEqual(self.calls[0], ("wait", "shop", 300))

    def test_app_file_checks(self):
        base = {"name": "web", "type": "image", "image": "nginx:alpine"}
        nc.validate_app("web", {**base, "deploy": {"health_timeout": 60, "rollback": False}})
        for bad in ({"health_timeout": -1}, {"health_timeout": 3601}, {"health_timeout": True}, {"health_timeout": "60"},
                    {"rollback": "no"}):
            with self.subTest(deploy=bad), self.assertRaises(nc.Fail) as cm:
                nc.validate_app("web", {**base, "deploy": bad})
            self.assertEqual(cm.exception.code, "CONFLICT")


@unittest.skipUnless(NODE, "Node.js is not installed")
class Action(ReceiverCase):
    """The Nodus Action (deploy/index.js) against the real receiver; the test plays the node's side."""
    app = "actionapp"
    sha = "3f2a9c1e7b4d5a6f8e9d0c1b2a3f4e5d6c7b8a90"

    def play(self, *states: dict) -> threading.Thread:
        """Wait for the request the action sends, then write the given states one after the other."""
        def run():
            d = nc.hooks_dir() / "spool" / "status" / self.app
            end = time.time() + 15
            while time.time() < end and not list(d.glob("*.json")):
                time.sleep(0.05)
            files = list(d.glob("*.json"))
            if not files:
                return
            for st in states:
                time.sleep(0.3)
                nc.hook_status(self.app, files[0].stem, **st)
        t = threading.Thread(target=run, daemon=True)
        t.start()
        return t

    def action(self, url: str | None = None, **inputs) -> tuple[int, str, dict, str]:
        with tempfile.TemporaryDirectory() as tmp:
            out, summary = Path(tmp) / "output", Path(tmp) / "summary"
            env = {**os.environ, "INPUT_URL": url or self.base, "INPUT_TOKEN": SECRET, "INPUT_REF": self.sha,
                   "INPUT_INTERVAL": "0.1", "INPUT_TIMEOUT": "20", "GITHUB_OUTPUT": str(out),
                   "GITHUB_STEP_SUMMARY": str(summary)}
            env.update({f"INPUT_{k.upper()}": v for k, v in inputs.items()})
            p = subprocess.run([NODE, str(REPO / "deploy" / "index.js")], env=env, capture_output=True, text=True, timeout=60)
            text = out.read_text() if out.exists() else ""
            outputs = {name: value for name, _, value in re.findall(r"^(\w+)<<(\S+)\n(.*?)\n\2$", text, re.M | re.S)}
            return p.returncode, p.stdout + p.stderr, outputs, summary.read_text() if summary.exists() else ""

    def test_done(self):
        t = self.play({"state": "running", "job": "20261220-120000-abcdef"},
                      {"state": "done", "result": {"ref": self.sha, "image": "nodectl/actionapp:3f2a9c1e7b4d",
                                                   "urls": ["https://shop.example.com"]},
                       "warnings": [{"code": "HEALTH_PENDING", "message": "still starting"}]})
        code, log, outputs, summary = self.action()
        t.join()
        self.assertEqual(code, 0, log)
        self.assertEqual((outputs["state"], outputs["url"], outputs["ref"]), ("done", "https://shop.example.com", self.sha))
        self.assertEqual(json.loads(outputs["urls"]), ["https://shop.example.com"])
        self.assertIn("Deploying (job 20261220-120000-abcdef)", log)
        self.assertIn("::warning::HEALTH_PENDING", log)
        self.assertIn("is live", summary)
        job = json.loads((nc.hooks_dir() / "spool" / "inbox" / f"{self.app}.json").read_text())
        self.assertEqual(job["ref"], self.sha)

    def test_rolled_back(self):
        t = self.play({"state": "running", "job": "20261220-120000-abcdef"},
                      {"state": "failed", "error": {"code": "ROLLED_BACK", "message": "The new version did not come up",
                                                    "hint": "nodectl logs actionapp"},
                       "rolled_back_to": {"ref": "0" * 40, "image": "nodectl/actionapp:000000000000"}})
        code, log, outputs, summary = self.action()
        t.join()
        self.assertEqual(code, 1)
        self.assertIn("::error::ROLLED_BACK: The new version did not come up", log)
        self.assertEqual(outputs["state"], "failed")
        self.assertIn("runs again", summary)

    def test_superseded_is_not_a_failure(self):
        t = self.play({"state": "superseded", "superseded_by": "f" * 16})
        code, log, outputs, _ = self.action()
        t.join()
        self.assertEqual(code, 0, log)
        self.assertEqual(outputs["state"], "superseded")
        self.assertIn("::notice::", log)

    def test_without_waiting(self):
        code, log, outputs, _ = self.action(wait="false")
        self.assertEqual(code, 0, log)
        self.assertEqual(outputs["state"], "queued")
        self.assertRegex(outputs["request"], r"^[0-9a-f]{16}$")

    def test_wrong_token(self):
        code, log, _, _ = self.action(token="b2" * 32)
        self.assertEqual(code, 1)
        self.assertIn("rejected the token", log)

    def test_checks_its_inputs(self):
        for inputs, text in (({"ref": "x; rm -rf /"}, "not a commit"), ({"url": "http://example.com/hook/x"}, "https://"),
                             ({"token": ""}, "token is missing")):
            with self.subTest(inputs=inputs):
                url = inputs.pop("url", None)
                code, log, _, _ = self.action(url, **inputs)
                self.assertEqual(code, 1)
                self.assertIn(text, log)

    def test_timeout(self):
        code, log, _, _ = self.action(timeout="1")
        self.assertEqual(code, 1)
        self.assertIn("still queued after 1 s", log)


if __name__ == "__main__":
    unittest.main()
