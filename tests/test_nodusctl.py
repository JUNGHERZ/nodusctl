"""The local client nodusctl: argument handling, JSON relaying and the DNS step markers it shares with the node."""
from __future__ import annotations

import ast
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from _helpers import NODECTL, NODUSCTL, REPO, load

nu = load("nodusctl", NODUSCTL)


class Basics(unittest.TestCase):
    def test_nctl_is_an_alias(self):
        alias = REPO / "nctl"
        self.assertTrue(alias.is_symlink())
        self.assertEqual(os.path.realpath(alias), os.path.realpath(NODUSCTL))

    def test_flags(self):
        pos, opts = nu.flags(["web", "--from", "a", "--to", "b", "--force"])
        self.assertEqual(pos, ["web", "--force"])
        self.assertEqual(opts, {"from": "a", "to": "b"})

    def test_last_json(self):
        self.assertEqual(nu._last_json(b'progress line\n{"ok": true}\n'), {"ok": True})
        self.assertEqual(nu._last_json(b'{"ok": false}\n{broken\n'), {"ok": False})
        self.assertIsNone(nu._last_json(b"no json at all"))

    def test_handoff_minutes(self):
        """After a move the old node forwards the domains: 0 = off; 24 h when a domain must be switched by hand."""
        def shown(*entries):
            return {"ok": True, "data": {"domains": list(entries)}}
        a = {"domain": "a.example.com", "managed": True, "records": [{"type": "A", "ttl": 3600}, {"type": "TXT", "ttl": 99999}]}
        b = {"domain": "b.example.com", "managed": True, "records": [{"type": "AAAA", "ttl": 0}]}
        cname = {"domain": "www.example.com", "managed": True, "records": [{"type": "CNAME", "ttl": 300}]}
        doms = ["a.example.com", "b.example.com"]
        self.assertEqual(nu.handoff_minutes(0, shown(a, b), doms), 0)                    # off, also with a DNS node
        self.assertEqual(nu.handoff_minutes(30, None, doms), 1440)                       # no DNS node: switched by hand
        self.assertEqual(nu.handoff_minutes(30, shown(a, b), doms), 65)                  # old TTL 3600 s (0 = 3600) + 5 min
        self.assertEqual(nu.handoff_minutes(90, shown(a, b), doms), 90)
        self.assertEqual(nu.handoff_minutes(30, shown(cname), ["www.example.com"]), 30)  # nothing to wait for
        unmanaged = {"domain": "b.example.com", "managed": False, "note": "no zone at the configured providers"}
        broken = {"domain": "b.example.com", "managed": True, "error": "API error"}
        for other in (unmanaged, broken):
            self.assertEqual(nu.handoff_minutes(30, shown(a, other), doms), 1440)
        self.assertEqual(nu.handoff_minutes(30, {"ok": False, "error": {"code": "SSH_FAILED"}}, doms), 1440)

    def test_move_domains(self):
        show = {"data": {"config": {"http": {"domains": ["App.example.com"]},
                                    "redirect": [{"from": ["old.example.com", "www.old.example.com"], "to": "https://x"},
                                                 {"from": "legacy.example.com", "to": "https://x"}]}}}
        self.assertEqual(nu._move_domains(show), ["app.example.com", "legacy.example.com", "old.example.com",
                                                  "www.old.example.com"])
        self.assertEqual(nu._move_domains({"data": {"config": {"http": {"domain": "a.example.com"}}}}), ["a.example.com"])

    def test_link_domain_candidate(self):
        self.assertEqual(nu.domain_flag({"host": "192.0.2.1"}), [])
        self.assertEqual(nu.domain_flag({"host": "[2001:db8::1]"}), [])
        self.assertEqual(nu.domain_flag({"host": "node1"}), [])
        self.assertEqual(nu.domain_flag({"host": "node1.example.com"}), ["--domain", "node1.example.com"])


class DnsSteps(unittest.TestCase):
    """`app move` treats a domain as switched by DNS when `dns switch` reports a marked step for it."""

    def test_markers(self):
        dns = {"results": [
            {"domain": "a.example.com", "steps": ["A 192.0.2.1 → 192.0.2.2"]},
            {"domain": "b.example.com", "steps": ["AAAA 2001:db8::1 deleted (target has no IPv6)"]},
            {"domain": "c.example.com", "steps": ["AAAA 2001:db8::1 gelöscht (Ziel hat kein IPv6)"]},  # nodectl < 1.0
            {"domain": "d.example.com", "steps": ["CNAME to x.example.net – not touched"]},
            {"domain": "e.example.com", "steps": ["A 198.51.100.7 does not point to the old node – not touched"]},
            {"domain": "f.example.com", "steps": ["no A/AAAA records"]},
        ]}
        self.assertEqual(nu.dns_managed_domains(dns), {"a.example.com", "b.example.com", "c.example.com", "d.example.com"})
        self.assertEqual(nu.dns_managed_domains(None), set())

    def test_node_still_writes_the_markers(self):
        """The step texts of `nodectl dns switch` must keep the markers nodusctl looks for."""
        tree = ast.parse(NODECTL.read_text(encoding="utf-8"))
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "cmd_dns_switch")
        texts = ["".join(v.value if isinstance(v, ast.Constant) else "{}" for v in n.values)
                 for n in ast.walk(fn) if isinstance(n, ast.JoinedStr)]
        self.assertTrue(any("→" in t for t in texts), "switched record")
        self.assertTrue(any("deleted" in t for t in texts), "deleted AAAA record")
        self.assertTrue(any(t.startswith("CNAME") for t in texts), "CNAME left alone")


class Mcp(unittest.TestCase):
    """`nodusctl mcp` runs the server in an environment of its own; a ready one is used as it is, without pip."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = nu.MCP_VENV
        nu.MCP_VENV = Path(self.tmp.name) / "venv"
        (nu.MCP_VENV / "bin").mkdir(parents=True)
        (nu.MCP_VENV / "bin" / "python").symlink_to(sys.executable)
        (nu.MCP_VENV / ".nodus-mcp").write_text(nu.MCP_REQUIREMENT + "\n")

    def tearDown(self):
        nu.MCP_VENV = self.saved
        self.tmp.cleanup()

    def test_ready_environment(self):
        py, problem = nu.mcp_python()
        if sys.version_info >= (3, 10):
            self.assertEqual((py, problem), (str(nu.MCP_VENV / "bin" / "python"), None))
        else:  # an environment on the Python 3.9 of macOS cannot hold the MCP SDK
            self.assertIsNone(py)
            self.assertIn("3.10", problem)

    def test_base_python(self):
        saved = os.environ.get("NODUS_MCP_PYTHON")
        try:
            os.environ["NODUS_MCP_PYTHON"] = str(Path(self.tmp.name) / "no-python")
            self.assertIsNone(nu.mcp_base_python())
            os.environ["NODUS_MCP_PYTHON"] = sys.executable
            self.assertEqual(nu.mcp_base_python(), sys.executable if sys.version_info >= (3, 10) else None)
        finally:
            os.environ.pop("NODUS_MCP_PYTHON", None)
            if saved is not None:
                os.environ["NODUS_MCP_PYTHON"] = saved

    def test_reserved_node_names(self):
        for name in sorted(nu.RESERVED_NODE_NAMES) + ["--host"]:
            with self.subTest(name=name), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(nu.main(["node", "add", name, "--host", "192.0.2.1"]), 2)
            self.assertEqual(json.loads(out.getvalue())["error"]["code"], "USAGE")
        self.assertFalse(nu.CONF.exists())  # nothing was saved


class Skill(unittest.TestCase):
    """`nodusctl skill install` copies the skill to where Claude Code and Codex read personal skills."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.saved = os.environ.get("HOME")
        os.environ["HOME"] = str(self.home)

    def tearDown(self):
        os.environ["HOME"] = self.saved or ""
        self.tmp.cleanup()

    def run_nu(self, *argv):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = nu.main(list(argv))
        return code, json.loads(out.getvalue())

    def test_both_agents_by_default(self):
        code, res = self.run_nu("skill", "install")
        self.assertEqual(code, 0, res)
        skill = {p.name for p in (REPO / "skills" / "nodus").glob("*.md")}
        for folder in (".claude/skills/nodus", ".agents/skills/nodus"):
            self.assertEqual({p.name for p in (self.home / folder).glob("*.md")}, skill)
        self.assertEqual(sorted(res["data"]["files"]), sorted(skill))

    def test_one_agent_or_a_folder(self):
        self.assertEqual(self.run_nu("skill", "install", "--codex")[0], 0)
        self.assertTrue((self.home / ".agents/skills/nodus/SKILL.md").exists())
        self.assertFalse((self.home / ".claude").exists())
        code, res = self.run_nu("skill", "install", "--dir", str(self.home / "repo/.claude/skills/nodus"))
        self.assertEqual(code, 0, res)
        self.assertEqual(res["data"]["installed_to"], [str(self.home / "repo/.claude/skills/nodus")])

    def test_old_topics_go_from_our_copy_only(self):
        ours, theirs = self.home / "ours", self.home / "theirs"
        for d in (ours, theirs):
            d.mkdir()
            (d / "gone.md").write_text("old topic\n")
        (ours / "SKILL.md").write_text("---\nname: nodus\ndescription: x\n---\n")
        (theirs / "SKILL.md").write_text("---\nname: other\ndescription: x\n---\n")
        for d in (ours, theirs):
            self.assertEqual(self.run_nu("skill", "install", "--dir", str(d))[0], 0)
        self.assertFalse((ours / "gone.md").exists())
        self.assertTrue((theirs / "gone.md").exists())

    def test_usage(self):
        for argv in (["skill"], ["skill", "remove"], ["skill", "install", "--cursor"],
                     ["skill", "install", "--dir", str(REPO / "skills" / "nodus")]):
            with self.subTest(argv=argv):
                code, res = self.run_nu(*argv)
                self.assertEqual((code, res["error"]["code"]), (2, "USAGE"))


class GithubAction(unittest.TestCase):
    """`github connect --action`: token and URL go to the repository, polling goes off, a webhook to the same URL too."""
    secret = "a1" * 32
    url = "https://shop.example.com/.well-known/nodectl-hook/shop"
    node_url = "https://web-1.example.com/hook/shop"

    def setUp(self):
        self.calls = []
        for p in (mock.patch.object(nu, "load", lambda: {"nodes": {"web-1": {"host": "192.0.2.10"}}}),
                  mock.patch.object(nu, "forward", self.forward), mock.patch.object(nu, "gh", self.gh),
                  mock.patch.object(nu.shutil, "which", lambda name: f"/usr/local/bin/{name}")):
            p.start()
            self.addCleanup(p.stop)

    def forward(self, node, args, stdin):
        self.calls.append(("node", args))
        data = {"app": {"config": {"source": {"repo": "https://github.com/acme/shop.git"}}},
                "repokey": {"public_key": "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIBlah nodectl"},
                "hook": {"url": self.url, "node_url": self.node_url, "secret": self.secret}}[args[0]]
        return 0, {"ok": True, "command": ".".join(args[:2]), "data": data}

    def gh(self, args, stdin=None):
        self.calls.append(("gh", args, stdin))
        hooks = [{"id": 7, "active": True, "config": {"url": self.node_url}},
                 {"id": 8, "active": True, "config": {"url": "https://ci.example.com/other"}}]
        body = json.dumps(hooks) if args[:1] == ["api"] and args[1].endswith("/hooks") else "[]"
        return subprocess.CompletedProcess(["gh", *args], 0, body, "")

    def connect(self, *extra):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = nu.github_connect(["web-1", "shop", "--action", *extra])
        return code, json.loads(out.getvalue())

    def test_action(self):
        code, res = self.connect()
        self.assertEqual(code, 0, res)
        data = res["data"]
        self.assertEqual((data["repo"], data["deploy_url"]), ("acme/shop", self.url))
        self.assertTrue(Path(data["workflow_template"]).is_file())
        self.assertEqual(Path(data["workflow_template"]).name, "nodus-deploy.yml")
        self.assertNotIn(self.secret, json.dumps(res))
        self.assertIn(("node", ["hook", "enable", "shop", "--poll", "0"]), self.calls)
        self.assertIn(("gh", ["secret", "set", "NODUS_DEPLOY_TOKEN", "-R", "acme/shop"], self.secret), self.calls)
        self.assertIn(("gh", ["variable", "set", "NODUS_DEPLOY_URL", "-R", "acme/shop", "--body", self.url], None), self.calls)
        patched = [c for c in self.calls if c[0] == "gh" and c[1][:2] == ["api", "-X"]]
        self.assertEqual(patched, [("gh", ["api", "-X", "PATCH", "repos/acme/shop/hooks/7", "--input", "-"], '{"active": false}')])
        self.assertTrue(any("turned off" in s for s in data["steps"]))

    def test_polling_on_request(self):
        self.assertEqual(self.connect("--poll", "5")[0], 0)
        self.assertIn(("node", ["hook", "enable", "shop", "--poll", "5"]), self.calls)

    def test_not_with_poll_only(self):
        code, res = self.connect("--poll-only")
        self.assertEqual((code, res["error"]["code"]), (2, "USAGE"))
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
