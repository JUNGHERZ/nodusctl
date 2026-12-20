"""The MCP server: tools, resources and prompts as clients see them, and the token check of the HTTP transport.

Needs the Python package `mcp` (pip install -r mcp/requirements.txt); skipped without it.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import tempfile
import unittest
from pathlib import Path

from _helpers import MCP_SERVER, contract, load

try:  # the repo's own mcp/ folder would satisfy a plain `import mcp`
    HAVE_MCP = importlib.util.find_spec("mcp.server") is not None
except ImportError:
    HAVE_MCP = False

TOKEN = "test-token-0123456789abcdefghijklmnop"
TMP = Path(tempfile.mkdtemp(prefix="nodus-mcp-test-"))


def field(obj, camel: str):
    """SDK 1.x names fields like the protocol (destructiveHint), SDK 2.x in snake_case (destructive_hint)."""
    snake = "".join("_" + c.lower() if c.isupper() else c for c in camel)
    return getattr(obj, camel) if hasattr(obj, camel) else getattr(obj, snake)


def server():
    if not (TMP / "config.json").exists():
        (TMP / "token").write_text(TOKEN + "\n")
        (TMP / "config.json").write_text(json.dumps({
            "nodes": {"web-1": {"host": "192.0.2.10", "user": "nodectl"}},
            "http": {"bind": "127.0.0.1", "port": 8765, "token_file": str(TMP / "token")}}))
        os.environ["NODECTL_MCP_CONFIG"] = str(TMP / "config.json")
    return load("nodectl_mcp", MCP_SERVER)


@unittest.skipUnless(HAVE_MCP, "Python package mcp is not installed")
class Listing(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.m = server()

    async def test_tools_unchanged(self):
        tools = await self.m.mcp.list_tools()
        self.assertEqual(sorted(t.name for t in tools), contract()["mcp_tools"])
        for t in tools:
            with self.subTest(tool=t.name):
                self.assertTrue(t.description and t.description.strip())
                self.assertIsNone(re.search(r"[äöüÄÖÜß]", t.description + (t.title or "")))
                self.assertIsNotNone(t.annotations)

    async def test_destructive_tools_are_marked(self):
        tools = {t.name: t for t in await self.m.mcp.list_tools()}
        for name in ("app_remove", "app_adopt", "app_move", "app_exec"):
            self.assertTrue(field(tools[name].annotations, "destructiveHint"), name)
        for name in ("nodes_list", "node_status", "apps_list", "app_get", "app_logs", "job_get"):
            self.assertTrue(field(tools[name].annotations, "readOnlyHint"), name)

    async def test_resources_with_old_addresses(self):
        uris = {str(r.uri) for r in await self.m.mcp.list_resources()}
        self.assertLessEqual({"nodus://guide", "nodus://nodes", "nodectl://guide", "nodectl://nodes"}, uris)
        templates = {field(t, "uriTemplate") for t in await self.m.mcp.list_resource_templates()}
        self.assertLessEqual({"nodus://guide/{topic}", "nodectl://guide/{topic}"}, templates)

    async def test_guide_same_under_both_addresses(self):
        async def text(uri):
            return "".join(getattr(c, "content", None) or getattr(c, "text", "") for c in await self.m.mcp.read_resource(uri))
        new, old = await text("nodus://guide/apps"), await text("nodectl://guide/apps")
        self.assertTrue(new.strip())
        self.assertEqual(new, old)

    async def test_prompts(self):
        names = {p.name for p in await self.m.mcp.list_prompts()}
        self.assertEqual(names, {"health_check", "deploy_github_app", "plan_easypanel_migration"})

    def test_instructions(self):
        self.assertTrue(self.m.INSTRUCTIONS.startswith("Nodus"))
        self.assertIsNone(re.search(r"[äöüÄÖÜß]", self.m.INSTRUCTIONS))
        self.assertTrue(self.m.SERVER_NAME.startswith("nodus"))


@unittest.skipUnless(HAVE_MCP, "Python package mcp is not installed")
class HttpToken(unittest.TestCase):
    """/<token>/mcp and Bearer auth reach the MCP app; anything else gets 404; /healthz is open."""

    @classmethod
    def setUpClass(cls):
        from starlette.testclient import TestClient
        m = server()
        cls.client_cm = TestClient(m.http_app(m.load_config()))
        cls.client = cls.client_cm.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client_cm.__exit__(None, None, None)

    HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
    INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}}

    def test_healthz(self):
        r = self.client.get("/healthz")
        self.assertEqual((r.status_code, r.text), (200, "ok"))

    def test_wrong_token(self):
        for path in ("/mcp", "/wrong-token/mcp", f"/{TOKEN[:-1]}/mcp", "/status", "/"):
            with self.subTest(path=path):
                self.assertEqual(self.client.post(path, json=self.INIT, headers=self.HEADERS).status_code, 404)
        r = self.client.post("/mcp", json=self.INIT, headers={**self.HEADERS, "Authorization": "Bearer nope"})
        self.assertEqual(r.status_code, 404)

    def test_token_in_path(self):
        r = self.client.post(f"/{TOKEN}/mcp", json=self.INIT, headers=self.HEADERS)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["result"]["serverInfo"]["name"], "nodus")

    def test_bearer_header(self):
        r = self.client.post("/mcp", json=self.INIT, headers={**self.HEADERS, "Authorization": f"Bearer {TOKEN}"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("Nodus", r.json()["result"].get("instructions", ""))


@unittest.skipUnless(HAVE_MCP, "Python package mcp is not installed")
class StatusAddress(unittest.TestCase):
    """The status address for monitoring services: its own token in the path or as a Bearer header."""
    MONITOR = "monitor-token-0123456789abcdefghijkl"

    @classmethod
    def setUpClass(cls):
        from starlette.testclient import TestClient
        m = server()
        (TMP / "monitor-token").write_text(cls.MONITOR + "\n")
        cls.saved = m.monitor_snapshot, m.monitor_prometheus
        m.monitor_snapshot = lambda cfg: {"ok": False, "nodes": {}}  # no SSH in tests: one problem, so 503
        m.monitor_prometheus = lambda snap: "nodus_up 1\n"
        cls.m = m
        # without `with`: no lifespan, so the MCP session manager (one run per server with SDK 1.x) stays untouched;
        # the status address is answered before it
        cls.client = TestClient(m.http_app(m.load_config()))

    @classmethod
    def tearDownClass(cls):
        cls.m.monitor_snapshot, cls.m.monitor_prometheus = cls.saved
        (TMP / "monitor-token").unlink()

    def test_json_and_prometheus(self):
        bearer = {"Authorization": f"Bearer {self.MONITOR}"}
        for path, headers in ((f"/status/{self.MONITOR}", {}), ("/status", bearer)):
            with self.subTest(path=path):
                r = self.client.get(path, headers=headers)
                self.assertEqual((r.status_code, r.json()["ok"]), (503, False))
        for path, headers in ((f"/status/{self.MONITOR}/metrics", {}), ("/status/metrics", bearer)):
            with self.subTest(path=path):
                r = self.client.get(path, headers=headers)
                self.assertEqual((r.status_code, r.text), (200, "nodus_up 1\n"))

    def test_wrong_token(self):
        for path, headers in (("/status/metrics", {}), ("/status", {"Authorization": f"Bearer {TOKEN}"}),
                              ("/status/metrics", {"Authorization": "Bearer metrics"}), ("/status/nope/metrics", {})):
            with self.subTest(path=path, headers=headers):
                self.assertEqual(self.client.get(path, headers=headers).status_code, 404)


@unittest.skipUnless(HAVE_MCP, "Python package mcp is not installed")
class Move(unittest.TestCase):
    def test_handoff_minutes(self):
        """After a move the old node forwards the domains: 0 = off; 24 h when a domain must be switched by hand."""
        HANDOFF = server()._handoff_minutes

        def shown(*entries):
            return {"ok": True, "data": {"domains": list(entries)}}
        a = {"domain": "a.example.com", "managed": True, "records": [{"type": "A", "ttl": 3600}]}
        b = {"domain": "b.example.com", "managed": True, "records": [{"type": "AAAA", "ttl": 0}]}
        doms = ["a.example.com", "b.example.com"]
        self.assertEqual(HANDOFF(0, shown(a, b), doms), 0)
        self.assertEqual(HANDOFF(30, None, doms), 1440)
        self.assertEqual(HANDOFF(30, shown(a, b), doms), 65)
        self.assertEqual(HANDOFF(30, shown(a, {"domain": "b.example.com", "managed": False}), doms), 1440)


if __name__ == "__main__":
    unittest.main()
