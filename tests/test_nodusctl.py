"""The local client nodusctl: argument handling, JSON relaying and the DNS step markers it shares with the node."""
from __future__ import annotations

import ast
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
