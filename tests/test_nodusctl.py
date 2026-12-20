"""The local client nodusctl: argument handling, JSON relaying and the DNS step markers it shares with the node."""
from __future__ import annotations

import ast
import contextlib
import io
import json
import os
import shutil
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


def options_read_by(tree: ast.Module, func: str) -> set[str]:
    """Options a command function of nodusctl reads: opts.get("x"), opts["x"], "x" in opts, and the --x it compares
    with its arguments ("--force" in argv, a == "--env", or a loop over a tuple of them)."""
    f = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == func)
    loops: dict[str, list[str]] = {}  # loop variable -> the constants it runs over
    for n in ast.walk(f):
        if isinstance(n, (ast.comprehension, ast.For)) and isinstance(n.target, ast.Name) \
                and isinstance(n.iter, (ast.Tuple, ast.List)):
            loops.setdefault(n.target.id, []).extend(e.value for e in n.iter.elts if isinstance(e, ast.Constant))

    def strings(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            return [n.value]
        if isinstance(n, (ast.Tuple, ast.List, ast.Set)):
            return [e.value for e in n.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
        return loops.get(n.id, []) if isinstance(n, ast.Name) else []

    found = set()
    for n in ast.walk(f):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and getattr(n.func.value, "id", None) == "opts" \
                and n.func.attr == "get" and n.args:
            found.update(strings(n.args[0]))
        elif isinstance(n, ast.Subscript) and getattr(n.value, "id", None) == "opts":
            found.update(strings(n.slice))
        elif isinstance(n, ast.Compare) and len(n.ops) == 1:
            if isinstance(n.ops[0], (ast.In, ast.NotIn)) and getattr(n.comparators[0], "id", None) == "opts":
                found.update(strings(n.left))
            else:
                found.update(c[2:] for side in (n.left, n.comparators[0]) for c in strings(side) if c[:2] == "--" and c[2:])
    return found


class OwnOptions(unittest.TestCase):
    """The commands nodusctl runs itself check their options before anything runs, like nodectl does on the node."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="nodus-own-"))
        tools = self.tmp / "bin"
        tools.mkdir()
        for tool in ("ssh", "scp"):  # record every call instead of reaching a node
            (tools / tool).write_text(f'#!/bin/sh\necho "$0 $*" >> "{self.tmp}/calls"\nexit 99\n')
            (tools / tool).chmod(0o755)
        (self.tmp / "nodes.json").write_text(json.dumps({"nodes": {
            "a": {"host": "192.0.2.10", "user": "nodectl", "port": 22},
            "b": {"host": "192.0.2.11", "user": "nodectl", "port": 22}}}))
        self.env = {**os.environ, "NCTL_CONFIG": str(self.tmp / "nodes.json"),
                    "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}"}

    def tearDown(self):
        shutil.rmtree(self.tmp, True)

    def run_nu(self, *argv):
        p = subprocess.run([sys.executable, str(NODUSCTL), *argv], capture_output=True, text=True, env=self.env,
                           stdin=subprocess.DEVNULL, timeout=60)
        return p.returncode, json.loads(p.stdout.strip().splitlines()[-1])

    def test_unknown_option_before_ssh(self):
        for argv in (["app", "move", "web", "--from", "a", "--to", "b", "--plan"],
                     ["node", "init", "a", "--email", "ops@example.com", "--no-firewal"],
                     ["garage-connect", "a", "--garage", "b", "--keep-daly", "3"],
                     ["a", "backup", "restore", "web", "--from-node", "b", "--confirm", "web", "--snapshots", "x"],
                     ["dns-ensure", "a", "web.example.com", "--dryrun"],
                     ["mcp", "setup", "--config", "nodes.json"]):
            with self.subTest(argv=argv):
                code, res = self.run_nu(*argv)
                self.assertEqual((code, res["error"]["code"]), (2, "USAGE"), res)
        self.assertFalse((self.tmp / "calls").exists())

    def test_switch_with_a_value(self):
        code, res = self.run_nu("app", "move", "web", "--from", "a", "--to", "b", "--force=no")
        self.assertEqual((code, res["error"]["code"]), (2, "USAGE"))
        self.assertIn("takes no value", res["error"]["message"])

    def test_name_equals_value(self):
        code, res = self.run_nu("node", "add", "c", "--host=192.0.2.12", "--user=deploy")
        self.assertEqual(code, 0, res)
        self.assertEqual((res["data"]["host"], res["data"]["user"]), ("192.0.2.12", "deploy"))

    def test_other_commands_are_checked_by_the_node(self):
        self.run_nu("a", "deploy", "web", "--bogus")
        self.assertIn("deploy web --bogus", (self.tmp / "calls").read_text())

    def test_options_read_are_accepted(self):
        tree = ast.parse(NODUSCTL.read_text(encoding="utf-8"))
        own = {"node_cmd": " ".join(v for k, v in nu.OWN_OPTIONS.items() if k.startswith("node ")),
               "mcp_setup": nu.OWN_OPTIONS["mcp setup"], "skill_cmd": nu.OWN_OPTIONS["skill install"],
               "github_key": nu.OWN_OPTIONS["github-key"], "github_connect": nu.OWN_OPTIONS["github connect"],
               "env_copy": nu.OWN_OPTIONS["env copy"], "dns_node": nu.OWN_OPTIONS["dns-node"],
               "dns_ensure": nu.OWN_OPTIONS["dns-ensure"], "app_move": nu.OWN_OPTIONS["app move"],
               "garage_connect": nu.OWN_OPTIONS["garage-connect"], "backup_restore_from": nu.RESTORE_FROM_OPTIONS}
        for func, known in own.items():
            with self.subTest(function=func):
                self.assertLessEqual(options_read_by(tree, func), {k.rstrip("=") for k in known.split()})


if __name__ == "__main__":
    unittest.main()
