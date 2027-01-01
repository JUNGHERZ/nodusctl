"""The MCP server: tools, resources and prompts as clients see them, and the token check of the HTTP transport.

Needs the Python package `mcp` (pip install -r mcp/requirements.txt); skipped without it.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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

    NEW = {"node_cleanup"}  # added since nodectl 0.12; none of its tools may be dropped or renamed

    async def test_tools_kept(self):
        tools = await self.m.mcp.list_tools()
        self.assertEqual(sorted({t.name for t in tools} - self.NEW), contract()["mcp_tools"])
        self.assertLessEqual(self.NEW, {t.name for t in tools})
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


@unittest.skipUnless(HAVE_MCP, "Python package mcp is not installed")
class RemoveInTwoSteps(unittest.IsolatedAsyncioTestCase):
    """Removing a .env key or an app file over MCP: a preview with a token first, the removal only with the token."""

    ANSWERS = {
        ("env", "ls"): {"ok": True, "data": {"app": "shop", "keys": [
            {"key": "API_KEY", "length": 40, "fingerprint": "ab12cd34", "changed": "2026-12-01T10:00:00Z"},
            {"key": "SESSION_SECRET", "length": 43, "fingerprint": "ef56ab78", "changed": None},
            {"key": "LOG_LEVEL", "length": 4, "fingerprint": "0011aabb", "changed": None, "value": "info"}]}},
        ("env", "check"): {"ok": True, "data": {"app": "shop", "complete": True, "missing": [], "extra": ["LOG_LEVEL"]}},
        ("app", "show"): {"ok": True, "data": {"name": "shop", "config": {"env": {"generate": ["SESSION_SECRET"]}}}},
        ("file", "ls"): {"ok": True, "data": {"app": "shop", "files": [
            {"name": "nginx.conf", "mount": "/etc/nginx/conf.d/default.conf", "mode": "644", "exists": True,
             "bytes": 512, "sha256": "0a1b2c3d4e5f"}]}},
    }

    async def asyncSetUp(self):
        self.m = server()
        self.calls = []

        async def fake_nodectl(node, args, stdin=None, timeout=180):
            self.m.node_cfg(node)  # an unknown node raises as in the real transport
            self.calls.append(list(args))
            answer = self.ANSWERS.get(tuple(args[:2]))
            return json.loads(json.dumps(answer)) if answer else {"ok": True, "command": ".".join(args[:2]), "data": {}}
        patcher = mock.patch.object(self.m, "nodectl", fake_nodectl)
        patcher.start()
        self.addCleanup(patcher.stop)

    def removals(self):
        return [c for c in self.calls if c[1:2] == ["rm"]]

    async def code_of(self, call):
        with self.assertRaises(self.m.ToolError) as e:
            await call
        return e.exception.code

    async def test_env_rm_preview_then_token(self):
        prev = await self.m.app_env(node="web-1", app="shop", op="rm", key="API_KEY")
        self.assertTrue(prev["needs_confirmation"])
        self.assertEqual(prev["action"], "env_rm")
        self.assertEqual(prev["preview"]["fingerprint"], "ab12cd34")
        self.assertIs(prev["preview"]["needed_by_app"], True)
        self.assertIs(prev["preview"]["generated_on_apply"], False)
        self.assertIn("ENV_INCOMPLETE", prev["preview"]["warning"])
        self.assertIn("work on your own", prev["next"])
        self.assertEqual(self.removals(), [])
        done = await self.m.app_env(node="web-1", app="shop", op="rm", key="API_KEY", confirm_token=prev["confirm_token"])
        self.assertTrue(done["ok"])
        self.assertEqual(self.removals(), [["env", "rm", "shop", "API_KEY", "--confirm", "shop"]])
        again = self.m.app_env(node="web-1", app="shop", op="rm", key="API_KEY", confirm_token=prev["confirm_token"])
        self.assertEqual(await self.code_of(again), "CONFIRM_INVALID")  # a token works once

    async def test_env_rm_token_is_bound_to_the_key(self):
        prev = await self.m.app_env(node="web-1", app="shop", op="rm", key="API_KEY")
        other = self.m.app_env(node="web-1", app="shop", op="rm", key="LOG_LEVEL", confirm_token=prev["confirm_token"])
        self.assertEqual(await self.code_of(other), "CONFIRM_MISMATCH")
        self.assertEqual(self.removals(), [])

    async def test_env_rm_preview_of_generated_and_plain_keys(self):
        gen = await self.m.app_env(node="web-1", app="shop", op="rm", key="SESSION_SECRET")
        self.assertIs(gen["preview"]["generated_on_apply"], True)
        self.assertIn("new random value", gen["preview"]["warning"])
        self.assertNotIn("value", gen["preview"])
        plain = await self.m.app_env(node="web-1", app="shop", op="rm", key="LOG_LEVEL")
        self.assertIs(plain["preview"]["needed_by_app"], False)
        self.assertEqual(plain["preview"]["value"], "info")
        self.assertNotIn("warning", plain["preview"])

    async def test_env_rm_of_a_key_that_is_not_set(self):
        res = await self.m.app_env(node="web-1", app="shop", op="rm", key="NOT_THERE")
        self.assertTrue(res["ok"])
        self.assertEqual(res["data"]["removed"], [])
        self.assertNotIn("confirm_token", res)
        self.assertEqual(self.removals(), [])

    async def test_env_rm_on_an_unknown_node(self):
        res = await self.m.app_env(node="nope", app="shop", op="rm", key="API_KEY")
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"]["code"], "NOT_FOUND")
        self.assertEqual(self.calls, [])

    async def test_file_rm_preview_then_token(self):
        prev = await self.m.app_files(node="web-1", app="shop", op="rm", name="nginx.conf")
        self.assertEqual(prev["action"], "file_rm")
        self.assertEqual(prev["preview"]["mount"], "/etc/nginx/conf.d/default.conf")
        self.assertEqual(prev["preview"]["bytes"], 512)
        self.assertIn("work on your own", prev["next"])
        self.assertEqual(self.removals(), [])
        await self.m.app_files(node="web-1", app="shop", op="rm", name="nginx.conf", confirm_token=prev["confirm_token"])
        self.assertEqual(self.removals(), [["file", "rm", "shop", "nginx.conf", "--confirm", "shop"]])

    async def test_file_rm_of_an_unknown_file(self):
        missing = self.m.app_files(node="web-1", app="shop", op="rm", name="missing.conf")
        self.assertEqual(await self.code_of(missing), "NOT_FOUND")
        self.assertEqual(self.removals(), [])

    def test_only_these_removals_may_be_confirmed_by_the_agent(self):
        self.assertNotIn("on your own", self.m.CONFIRM.ASK)
        self.assertIn("on your own", self.m.CONFIRM.ASK_OR_SELF)
        self.assertIn('op="rm"', self.m.INSTRUCTIONS)


@unittest.skipUnless(HAVE_MCP, "Python package mcp is not installed")
class Cleanup(unittest.IsolatedAsyncioTestCase):
    async def test_preview_run_and_setting(self):
        m, calls = server(), []

        async def nodectl(node, args, stdin=None, timeout=180):
            calls.append(("call", args))
            return {"ok": True, "data": {}}

        async def run_job(node, args, wait_seconds):
            calls.append(("job", args))
            return {"ok": True, "data": {"state": "done"}}

        with mock.patch.object(m, "nodectl", nodectl), mock.patch.object(m, "run_job", run_job):
            await m.node_cleanup("a", dry_run=True)
            await m.node_cleanup("a")
            await m.node_settings("a", key="build_cache_days", value="0")
        self.assertEqual(calls, [("call", ["cleanup", "--dry-run"]), ("job", ["cleanup"]),
                                 ("call", ["config", "set", "build_cache_days", "0"])])


@unittest.skipUnless(HAVE_MCP, "Python package mcp is not installed")
class Links(unittest.IsolatedAsyncioTestCase):
    """The person sees the agent's reply, not the result: each link says that it has to be written there."""

    async def test_every_tool_that_hands_out_a_link(self):
        m, url = server(), "https://web-1.example.com/l/abc"

        async def nodectl(node, args, stdin=None, timeout=180):
            return {"ok": True, "data": {"app": "shop", "url": url, "expires_at": "2027-01-01T12:00:00+00:00"}}

        with mock.patch.object(m, "nodectl", nodectl):
            answers = [await m.app_env("web-1", "shop", "link", key="API_KEY"), await m.app_webhook("web-1", "shop", "link"),
                       await m.backup_target("web-1", "password_link"),
                       await m.backup_target("web-1", "link", type="s3", repository="s3:https://s3.example.com/b"),
                       await m.dns_settings("add_provider", provider="lua", type="luadns", node="web-1")]
        for a in answers:
            self.assertEqual(list(a["data"])[:2], ["reply_must_contain", "for_human_only"])
            self.assertEqual((a["data"]["reply_must_contain"], a["data"]["url"]), (url, url))
            self.assertIn("DOES NOT SEE THIS RESULT", a["data"]["for_human_only"])


@unittest.skipUnless(HAVE_MCP, "Python package mcp is not installed")
class RequestTimeout(unittest.IsolatedAsyncioTestCase):
    async def test_preview_then_token(self):
        m, calls, shown = server(), [], {"request_timeout": 60}

        async def nodectl(node, args, stdin=None, timeout=180):
            calls.append(args)
            return {"ok": True, "data": dict(shown)}

        with mock.patch.object(m, "nodectl", nodectl):
            pre = await m.node_settings("a", key="request_timeout", value="600")
            self.assertEqual(pre["preview"]["request_timeout"], {"now": 60, "new": 600})
            self.assertEqual(calls, [["config", "show"]])
            with self.assertRaises(m.ToolError) as e:
                await m.node_settings("a", key="request_timeout", value="900", confirm_token=pre["confirm_token"])
            self.assertEqual(e.exception.code, "CONFIRM_MISMATCH")
            pre = await m.node_settings("a", key="request_timeout", value="600")
            await m.node_settings("a", key="request_timeout", value="600", confirm_token=pre["confirm_token"])
            self.assertEqual(calls[-1], ["config", "set", "request_timeout", "600", "--confirm", "traefik"])
            shown.clear()  # a node that is not updated yet
            with self.assertRaises(m.ToolError) as e:
                await m.node_settings("a", key="request_timeout", value="600")
        self.assertIn("node update a", e.exception.hint)


@unittest.skipUnless(HAVE_MCP, "Python package mcp is not installed")
class CommandLine(unittest.TestCase):
    def test_wrong_call_is_usage_as_json(self):
        m = server()
        for argv in (["url", "--rotat"], ["bogus"], ["serve", "--http", "--port", "1"]):
            with self.subTest(argv=argv):
                out = io.StringIO()
                with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as stop:
                    m.main(argv)
                self.assertEqual(stop.exception.code, 2)
                self.assertEqual(json.loads(out.getvalue())["error"]["code"], "USAGE")


if __name__ == "__main__":
    unittest.main()
