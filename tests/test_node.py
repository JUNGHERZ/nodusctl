"""Unit tests for pure functions of the node CLI (node/nodectl): input checks, app file rules, parsers, hashes."""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from _helpers import NODE_ROOT, NODECTL, nodectl

nc = nodectl()


class Names(unittest.TestCase):
    def test_app_names(self):
        for ok in ("a", "web", "my-app-2", "0x", "a" * 40):
            nc.check_app_name(ok)
        for bad in ("", "-web", "Web", "web_app", "web.app", "a" * 41, "../x", "web\n", "wéb", "web app"):
            with self.subTest(name=bad), self.assertRaises(nc.Fail) as cm:
                nc.check_app_name(bad)
            self.assertEqual((cm.exception.code, cm.exception.exit_code), ("USAGE", nc.EXIT_USAGE))

    def test_env_keys(self):
        for ok in ("A", "_X", "DATABASE_URL", "k1"):
            nc.check_key(ok)
        for bad in ("", "1A", "A-B", "A B", "KEY\n", "A" * 129, "ÄRGER"):
            with self.subTest(key=bad), self.assertRaises(nc.Fail) as cm:
                nc.check_key(bad)
            self.assertEqual(cm.exception.code, "INVALID_KEY")

    def test_domains(self):
        for ok in ("example.com", "a.b.example.co.uk", "*.example.com", "xn--bcher-kva.example"):
            self.assertTrue(nc.HOST_RE.match(ok), ok)
        for bad in ("example", "-a.example.com", "a..example.com", "example.com\n", "exa mple.com", "Example.com",
                    "a" * 64 + ".com", "http://example.com"):
            self.assertIsNone(nc.HOST_RE.match(bad), bad)

    def test_container_paths(self):
        for ok in ("/data", "/var/lib/postgresql/data", "/a b/c@d+e"):
            self.assertTrue(nc.SAFE_PATH_RE.match(ok), ok)
        for bad in ("data", "/data;rm -rf /", "/data\n", "/$(id)", "/a`b`"):
            self.assertIsNone(nc.SAFE_PATH_RE.match(bad), bad)


class AppFile(unittest.TestCase):
    """validate_app: hard errors raise CONFLICT, soft ones come back as warnings."""

    def check(self, cfg: dict, app: str = "web") -> list[dict]:
        return nc.validate_app(app, {"name": app, **cfg})

    def assertConflict(self, cfg: dict, app: str = "web"):
        with self.assertRaises(nc.Fail) as cm:
            self.check(cfg, app)
        self.assertEqual(cm.exception.code, "CONFLICT")

    def test_valid_image_app(self):
        self.assertEqual(self.check({"type": "image", "image": "nginx:alpine",
                                     "http": {"domains": ["web.example.com"], "port": 80}}), [])

    def test_type_and_name(self):
        self.assertConflict({"type": "vm"})
        with self.assertRaises(nc.Fail):
            nc.validate_app("web", {"name": "other", "type": "image", "image": "x"})

    def test_required_fields(self):
        self.assertConflict({"type": "image"})
        self.assertConflict({"type": "dockerfile"})
        self.assertConflict({"type": "database"})
        self.assertConflict({"type": "proxy", "http": {"domains": ["a.example.com"]}})
        self.assertConflict({"type": "redirect"})
        self.assertConflict({"type": "image", "image": "x", "http": {"domains": ["web.example.com"]}})

    def test_repo_app_file_must_stay_in_the_repo(self):
        base = {"type": "dockerfile", "source": {"repo": "https://github.com/o/r"}}
        for bad in ("../nodus.toml", "/etc/nodus.toml", "nodus.txt", "a/../../b.toml"):
            with self.subTest(app_file=bad):
                self.assertConflict({**base, "source": {**base["source"], "app_file": bad}})
        self.check({**base, "source": {**base["source"], "app_file": "deploy/nodus.toml"}})

    def test_deploy_trigger(self):
        self.assertConflict({"type": "image", "image": "x", "deploy": {"trigger": "always"}})
        self.assertConflict({"type": "image", "image": "x", "deploy": {"trigger": "webhook"}})  # needs [source].repo
        self.assertConflict({"type": "image", "image": "x", "deploy": {"poll_minutes": 5000}})

    def test_redirects(self):
        ok = {"type": "redirect", "redirect": [{"from": ["old.example.com"], "to": "https://example.com"}]}
        self.assertEqual(self.check(ok), [])
        self.assertConflict({"type": "redirect", "redirect": [{"from": ["bad domain"], "to": "https://example.com"}]})
        self.assertConflict({"type": "redirect", "redirect": [{"from": ["example.com"], "to": "https://example.com/x"}]})
        self.assertConflict({"type": "redirect", "redirect": [{"from": ["a.example.com"], "to": "ftp://example.com"}]})

    def test_volumes(self):
        img = {"type": "image", "image": "x"}
        self.assertConflict({**img, "volume": [{"name": "data"}]})
        self.assertConflict({**img, "volume": [{"name": "d", "mount": "/a"}, {"name": "d", "mount": "/b"}]})
        self.assertConflict({**img, "volume": [{"name": "d", "mount": "/a", "type": "bind"}]})
        self.assertConflict({**img, "volume": [{"name": "d", "mount": "/a", "size": "1G"}]})

    def test_backup_section(self):
        img = {"type": "image", "image": "x", "volume": [{"name": "data", "mount": "/data"}]}
        self.check({**img, "backup": {"exclude": ["/data/cache"]}})
        self.assertConflict({**img, "backup": {"exclude": ["/elsewhere"]}})
        self.assertConflict({**img, "backup": {"exclude": ["/data/../etc"]}})
        self.assertConflict({**img, "backup": {"dump": "oracle"}})
        self.assertConflict({**img, "backup": {"data_dir": "relative/path"}})
        self.assertConflict({**img, "backup": {"uri_env": "not a key"}})

    def test_warnings(self):
        codes = [w["code"] for w in self.check({"type": "image", "image": "x", "privileged": True,
                                                 "network_mode": "host", "port": [{"published": 53, "target": 53}]})]
        self.assertEqual(sorted(codes), ["PORTS_IGNORED", "PORT_PUBLIC", "PRIVILEGED"])


class Approval(unittest.TestCase):
    """What a repo's app file asks for and needs approval: only real public ports count as public."""

    def test_public_ports(self):
        g = {"port": [{"published": 8080, "target": 80}, {"published": 5432, "target": 5432, "host_ip": "127.0.0.1"},
                      {"published": 53, "target": 53, "protocol": "udp", "host_ip": "::"}],
             "bind_volumes": [{"source": "/srv/public", "mount": "/data"}], "privileged": True}
        req = nc.gated_requests(g)
        self.assertEqual([public for _, public in req], [True, False, True, False, False])
        self.assertEqual(nc.describe_gated(g), [text for text, _ in req])
        self.assertTrue(all(isinstance(text, str) and text for text, _ in req))

    def test_hash_is_stable(self):
        g = {"port": [{"published": 80, "target": 80}]}
        self.assertEqual(nc.gated_hash(g), nc.gated_hash(dict(g)))
        self.assertIsNone(nc.gated_hash({}))


class Env(unittest.TestCase):
    def test_parse(self):
        text = "# comment\nexport A=1\nB = 'two words'\nC=\"x=y\"\n\nno equals sign\nD=\n"
        self.assertEqual(nc.parse_env_text(text), {"A": "1", "B": "two words", "C": "x=y", "D": ""})

    def test_hash_ignores_the_header_language(self):
        """An .env written by nodectl < 1.0 (German header) and the same values with the 1.0 header hash equally,
        so the update does not restart every app."""
        app = "envtest"
        path = nc.env_path(app)
        body = "A=1\nB=2\n"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(nc.ENV_HEADER_V0 + body, encoding="utf-8")
            old = nc.env_hash(app)
            self.assertEqual(old, hashlib.sha256((nc.ENV_HEADER_V0 + body).encode()).hexdigest()[:16])
            path.write_text(nc.ENV_HEADER + body, encoding="utf-8")
            self.assertEqual(nc.env_hash(app), old)
            path.write_text(nc.ENV_HEADER + "A=1\n", encoding="utf-8")
            self.assertNotEqual(nc.env_hash(app), old)
        finally:
            shutil.rmtree(NODE_ROOT / "env", ignore_errors=True)
            path.unlink(missing_ok=True)

    def test_move_state_of_old_nodes_is_recognised(self):
        self.assertIn(nc.MOVE_PENDING, nc.MOVE_PENDING_ALL)
        self.assertEqual(len(nc.MOVE_PENDING_ALL), 2)


class GeneratedEnvOnFirstApply(unittest.TestCase):
    """[env] generate on the first apply: the new values reach the container, not only the second time."""

    app = "genenv"

    def setUp(self):
        nc.app_file(self.app).parent.mkdir(parents=True, exist_ok=True)
        nc.app_file(self.app).write_text('name = "genenv"\ntype = "image"\nimage = "example/store:1"\n'
                                         '[env]\ngenerate = { TOKEN = "hex:32" }\n', encoding="utf-8")
        nc.env_path(self.app).unlink(missing_ok=True)

    def tearDown(self):
        nc.app_file(self.app).unlink(missing_ok=True)
        nc.env_path(self.app).unlink(missing_ok=True)
        (NODE_ROOT / "state" / f"{self.app}.json").unlink(missing_ok=True)
        shutil.rmtree(nc.run_dir(self.app), ignore_errors=True)

    def test_the_compose_model_takes_the_generated_env(self):
        class Up(Exception):
            pass

        def docker(args, **kw):
            if "up" in args:
                raise Up()  # stop where the container would start
            return subprocess.CompletedProcess(args, 0, "", "")

        with mock.patch.object(nc, "docker", docker), mock.patch.object(nc, "ensure_edge_network", lambda: None), \
                self.assertRaises(Up):
            nc._apply(self.app, nc.load_app(self.app))
        self.assertIn("TOKEN", nc.read_env(self.app))
        model = json.loads((nc.run_dir(self.app) / "compose.json").read_text(encoding="utf-8"))
        self.assertEqual([s.get("env_file") for s in model["services"].values()], [[str(nc.env_path(self.app))]])


class Parsers(unittest.TestCase):
    def test_size(self):
        self.assertEqual(nc.parse_size("512"), 512)
        self.assertEqual(nc.parse_size("1.5 GB"), 1_500_000_000)
        self.assertEqual(nc.parse_size("2kb"), 2000)
        self.assertIsNone(nc.parse_size("lots"))
        self.assertIsNone(nc.parse_size(""))

    def test_image_ref(self):
        self.assertEqual(nc.parse_image_ref("nginx"), ("registry-1.docker.io", "library/nginx", "latest"))
        self.assertEqual(nc.parse_image_ref("nginx:1.27-alpine"), ("registry-1.docker.io", "library/nginx", "1.27-alpine"))
        self.assertEqual(nc.parse_image_ref("ghcr.io/o/app:v2"), ("ghcr.io", "o/app", "v2"))
        self.assertEqual(nc.parse_image_ref("localhost:5000/app"), ("localhost:5000", "app", "latest"))
        self.assertEqual(nc.parse_image_ref("docker.io/o/app@sha256:abc"), ("registry-1.docker.io", "o/app", "latest"))

    def test_toml_writer_round_trip(self):
        cfg = {"name": "web", "type": "image", "image": "nginx:alpine", "privileged": False,
               "http": {"domains": ["a.example.com", "b.example.com"], "port": 80},
               "env_defaults": {"MODE": "prod", "with space": 'quote " and \\ backslash'},
               "volume": [{"name": "data", "mount": "/data"}, {"name": "cache", "mount": "/cache", "backup": False}]}
        self.assertEqual(nc.tomllib.loads(nc.dump_app(cfg)), cfg)
        self.assertEqual(nc.toml_key("plain_key-1"), "plain_key-1")
        self.assertEqual(nc.toml_key("needs quoting\n"), '"needs quoting\\n"')

    def test_argv(self):
        self.assertEqual(nc.parse(["app", "add", "web", "--type", "image", "--force"]),
                         ("app add", ["web"], {"type": "image", "force": True}))
        self.assertEqual(nc.parse(["env", "set", "web", "--ttl=30"]), ("env set", ["web"], {"ttl": "30"}))
        name, args, opts = nc.parse(["app", "exec", "web", "--confirm", "web", "--", "sh", "-c", "ls --all"])
        self.assertEqual((name, args, opts["--"]), ("app exec", ["web"], ["sh", "-c", "ls --all"]))
        self.assertEqual(nc.parse([])[0], "describe")


class Links(unittest.TestCase):
    def test_answer_says_where_the_link_belongs(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            nc.emit_link("env.link", {"url": "https://x.example.com/l/a", "expires_at": "t", "single_use": True}, "About it.", app="shop")
        a = json.loads(out.getvalue())
        self.assertEqual((a["data"]["reply_must_contain"], a["data"]["app"]), ("https://x.example.com/l/a", "shop"))
        self.assertEqual(a["warnings"][0]["code"], "LINK_IS_SECRET")
        self.assertIn("The user does not see this output", a["warnings"][0]["message"])

    def test_every_command_that_hands_out_a_link(self):
        root = Path(tempfile.mkdtemp(prefix="nodus-links-"))
        self.addCleanup(shutil.rmtree, root, True)
        for d in ("apps", "env", "state", "backup"):
            (root / d).mkdir()
        (root / "apps" / "shop.toml").write_text(
            'name = "shop"\ntype = "dockerfile"\n[source]\nrepo = "https://github.com/acme/shop.git"\n'
            '[http]\ndomains = ["shop.example.com"]\nport = 80\n[deploy]\ntrigger = "webhook"\n')
        patches = {"ROOT": root, "auto_link_domain": lambda *a, **k: ("node.example.com", []), "hook_sync": lambda *a, **k: None,
                   "start_link_container": lambda *a, **k: None, "backup_secrets": lambda: {"RESTIC_PASSWORD": "x" * 20},
                   "ensure_helper_image": lambda: "helper"}
        calls = {"env.link": lambda: nc.cmd_env_link(["shop", "API_KEY"], {}),
                 "env.link --view": lambda: nc.cmd_env_link(["shop"], {"view": True, "confirm": "shop"}),
                 "hook.link": lambda: nc.cmd_hook_link(["shop"], {}),
                 "link.note": lambda: nc.cmd_link_note([], {"title": "t"}),
                 "backup.password-link": lambda: nc.cmd_backup_password_link([], {}),
                 "backup.target.link": lambda: nc.cmd_backup_target_link([], {"type": "s3", "repository": "s3:https://s3.example.com/b"}),
                 "dns.provider.add": lambda: nc.cmd_dns_provider_add(["lua"], {"type": "luadns"})}
        with contextlib.ExitStack() as stack:
            for name, value in patches.items():
                stack.enter_context(mock.patch.object(nc, name, value))
            for name, call in calls.items():
                with self.subTest(command=name):
                    out, stdin = io.StringIO(), io.StringIO("text")
                    stdin.isatty = lambda: False
                    with contextlib.redirect_stdout(out), mock.patch("sys.stdin", stdin):
                        self.assertEqual(call(), 0)
                    a = json.loads(out.getvalue())
                    self.assertTrue(a["data"]["url"].startswith("https://node.example.com/l/"))
                    self.assertEqual(list(a["data"])[0], "reply_must_contain")
                    self.assertEqual(a["data"]["reply_must_contain"], a["data"]["url"])
                    self.assertTrue(a["data"]["expires_at"] and a["data"]["single_use"])
                    self.assertIn("LINK_IS_SECRET", [w["code"] for w in a["warnings"]])

    def test_no_link_without_it(self):
        src = NODECTL.read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r'"LINK_IS_SECRET"', src)), 1, "each link goes out through emit_link()")


class DnsZones(unittest.TestCase):
    """dns_locate picks the longest matching zone; the same zone at two providers goes to the delegated one."""

    class Client:
        def __init__(self, zones):
            self._zones = zones

        def zones(self):
            return self._zones

    def setUp(self):
        self.saved = nc.dns_clients, nc.dns_conf, nc.ns_of
        self.lua, self.ovh = self.Client(["example.com", "sub.example.com"]), self.Client(["example.com", "other.org"])
        nc.dns_clients = lambda: {"lua": self.lua, "ovh": self.ovh}
        nc.dns_conf = lambda: {"providers": {"lua": {"type": "luadns"}, "ovh": {"type": "ovh"}}}

    def tearDown(self):
        nc.dns_clients, nc.dns_conf, nc.ns_of = self.saved

    def test_longest_zone_wins(self):
        nc.ns_of = lambda zone: ["ns1.luadns.net"]
        found = nc.dns_locate(["app.sub.example.com", "x.other.org", "nothing.net"])
        self.assertEqual(found["app.sub.example.com"][:2], ("sub.example.com", "lua"))
        self.assertEqual(found["x.other.org"][:2], ("other.org", "ovh"))
        self.assertIsNone(found["nothing.net"])

    def test_delegation_decides_between_providers(self):
        nc.ns_of = lambda zone: ["dns200.anycast.me", "ns200.anycast.me"]
        self.assertEqual(nc.dns_locate(["www.example.com"])["www.example.com"][:2], ("example.com", "ovh"))
        nc.ns_of = lambda zone: ["ns1.example.net"]
        self.assertEqual(nc.dns_locate(["www.example.com"])["www.example.com"][0], "ambiguous")


class Snapshots(unittest.TestCase):
    """resolve_snapshot: newest first, --until is inclusive, a foreign snapshot must belong to the app (and host)."""

    SNAPS = [  # as `restic snapshots --json` prints them: local time with nanoseconds and offset, or Z
        {"id": "aaaa1111" + "0" * 56, "short_id": "aaaa1111", "time": "2026-12-01T03:00:01.123456789+01:00"},
        {"id": "bbbb2222" + "0" * 56, "short_id": "bbbb2222", "time": "2026-12-03T03:00:00Z"},
        {"id": "cccc3333" + "0" * 56, "short_id": "cccc3333", "time": "2026-12-02T02:30:00.5-02:00"},
    ]
    B = {"type": "s3"}

    def setUp(self):
        self.saved, self.calls, self.result = nc.restic, [], (0, json.dumps(self.SNAPS), "")

        def fake(b, args, mounts=(), timeout=7200, name=None):
            self.calls.append(args)
            rc, out, err = self.result
            return subprocess.CompletedProcess(["restic", *args], rc, out, err)
        nc.restic = fake

    def tearDown(self):
        nc.restic = self.saved

    def test_latest_is_the_newest(self):
        self.assertEqual(nc.resolve_snapshot("web", self.B, "latest", None), "bbbb2222")
        self.assertIn("app:web", self.calls[0])
        self.assertNotIn("--host", self.calls[0])

    def test_until_is_inclusive_and_respects_offsets(self):
        # cccc3333 is 2026-12-02 04:30 UTC, aaaa1111 is 2026-12-01 02:00:01 UTC
        self.assertEqual(nc.resolve_snapshot("web", self.B, "latest", None, until="2026-12-02T12:00:00Z"), "cccc3333")
        self.assertEqual(nc.resolve_snapshot("web", self.B, "latest", None, until="2026-12-01T02:00:01+00:00"), "aaaa1111")
        with self.assertRaises(nc.Fail) as cm:
            nc.resolve_snapshot("web", self.B, "latest", None, until="2026-12-01T02:00:00Z")
        self.assertEqual(cm.exception.code, "NOT_FOUND")

    def test_host_goes_to_restic(self):
        nc.resolve_snapshot("web", self.B, "latest", "node-2")
        self.assertEqual(self.calls[0][-2:], ["--host", "node-2"])

    def test_explicit_id(self):
        self.assertEqual(nc.resolve_snapshot("web", self.B, "abc123", None), "abc123")  # taken as given
        self.assertEqual(self.calls, [])
        self.assertEqual(nc.resolve_snapshot("web", self.B, "cccc", "node-1"), "cccc3333")  # prefix of the full id
        self.assertEqual(nc.resolve_snapshot("web", self.B, "aaaa1111", "node-1"), "aaaa1111")
        with self.assertRaises(nc.Fail) as cm:
            nc.resolve_snapshot("web", self.B, "dddd", "node-1")
        self.assertEqual(cm.exception.code, "NOT_FOUND")

    def test_rsync_and_errors(self):
        self.assertEqual(nc.resolve_snapshot("web", {"type": "rsync"}, "latest", None), "rsync")
        self.result = (0, "[]", "")
        with self.assertRaises(nc.Fail) as cm:
            nc.resolve_snapshot("web", self.B, "latest", None)
        self.assertEqual(cm.exception.code, "NOT_FOUND")
        self.result = (1, "", "Fatal: repository does not exist")
        with self.assertRaises(nc.Fail) as cm:
            nc.resolve_snapshot("web", self.B, "latest", None)
        self.assertEqual(cm.exception.code, "BACKUP_UNREACHABLE")

    def test_unreadable_time_sorts_last(self):
        snaps = [*self.SNAPS, {"id": "eeee", "short_id": "eeee", "time": "yesterday"}]
        self.result = (0, json.dumps(snaps), "")
        self.assertEqual(nc.app_snapshots("web", self.B, None)[-1]["short_id"], "eeee")


if __name__ == "__main__":
    unittest.main()
