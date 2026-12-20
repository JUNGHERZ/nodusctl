"""Unit tests for pure functions of the node CLI (node/nodectl): input checks, app file rules, parsers, hashes."""
from __future__ import annotations

import hashlib
import shutil
import unittest

from _helpers import NODE_ROOT, nodectl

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


if __name__ == "__main__":
    unittest.main()
