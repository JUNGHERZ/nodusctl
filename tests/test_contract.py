"""The JSON contract of the node CLI: one JSON object per call, stable commands, flags, error codes and exit codes.

Agents and the MCP server depend on it, so 1.0 may add to it but must not drop or rename anything that
nodectl 0.12 offered (fixtures/contract-0.12.json).
"""
from __future__ import annotations

import ast
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from _helpers import MCP_SERVER, MIGRATE, NODECTL, NODUSCTL, REPO, contract, run_node

ENVELOPE_OK = {"ok", "command", "node", "data", "warnings"}
ENVELOPE_ERR = {"ok", "command", "node", "error"}


def error_codes(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and getattr(n.func, "id", None) in ("Fail", "ToolError") and n.args \
                and isinstance(n.args[0], ast.Constant):
            out.add(n.args[0].value)
        if isinstance(n, ast.Dict):
            for k, v in zip(n.keys, n.values):
                if isinstance(k, ast.Constant) and k.value == "code" and isinstance(v, ast.Constant):
                    out.add(v.value)
    return {x for x in out if isinstance(x, str) and re.match(r"^[A-Z][A-Z0-9_]+$", x)}


class Describe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rc, cls.obj, cls.lines = run_node("describe")
        cls.commands = {c["command"]: c for c in cls.obj["data"]["commands"]}

    def test_one_json_object(self):
        self.assertEqual(self.rc, 0)
        self.assertEqual(len(self.lines), 1)
        self.assertEqual(set(self.obj), ENVELOPE_OK)
        self.assertTrue(self.obj["ok"])
        self.assertEqual(self.obj["command"], "describe")

    def test_exit_codes_documented(self):
        self.assertEqual(self.obj["data"]["exit_codes"], {"0": "ok", "1": "error", "2": "usage", "3": "confirm required"})

    def test_command_entries_complete(self):
        for name, c in self.commands.items():
            with self.subTest(command=name):
                self.assertEqual(set(c), {"command", "description", "args", "flags", "destructive", "stdin", "available"})
                self.assertTrue(c["description"].strip())
                self.assertIsInstance(c["destructive"], bool)
                self.assertIsInstance(c["stdin"], bool)

    def test_no_command_dropped_or_changed(self):
        for name, old in contract()["commands"].items():
            with self.subTest(command=name):
                self.assertIn(name, self.commands, "command dropped or renamed")
                new = self.commands[name]
                flags = {f for spec in new["flags"] for f in re.findall(r"--[a-z][a-z0-9-]*", spec)}
                self.assertLessEqual(set(old["flags"]), flags, "flag dropped or renamed")
                self.assertEqual(len(new["args"]), old["args"])
                self.assertEqual(new["destructive"], old["destructive"])
                self.assertEqual(new["stdin"], old["stdin"])

    def test_texts_are_english(self):
        text = repr(self.obj)
        self.assertIsNone(re.search(r"[äöüÄÖÜß]", text))


class ErrorCodes(unittest.TestCase):
    def test_node_codes_kept(self):
        missing = set(contract()["node_error_codes"]) - error_codes(NODECTL)
        self.assertFalse(missing, f"error codes dropped or renamed: {sorted(missing)}")

    def test_mcp_codes_kept(self):
        missing = set(contract()["mcp_error_codes"]) - error_codes(MCP_SERVER)
        self.assertFalse(missing, f"error codes dropped or renamed: {sorted(missing)}")


class Version(unittest.TestCase):
    def test_one_version_everywhere(self):
        """VERSION is the single source; each program carries a copy because it is deployed as a single file."""
        want = (REPO / "VERSION").read_text(encoding="utf-8").strip()
        self.assertRegex(want, r"^\d+\.\d+\.\d+$")
        for path, pattern in ((NODECTL, r'^VERSION = "([^"]+)"'), (NODUSCTL, r'^VERSION = "([^"]+)"'),
                              (MIGRATE, r'^VERSION = "([^"]+)"'), (MCP_SERVER, r'^VERSION = "([^"]+)"'),
                              (REPO / "mcp" / "install-mcp.sh", r'^VERSION="([^"]+)"'),
                              (REPO / "deploy" / "index.js", r'^const VERSION = "([^"]+)";'),
                              (REPO / "github" / "nodus-deploy.yml", r'uses: JUNGHERZ/nodusctl/deploy@v(\S+)$'),
                              (REPO / "skills" / "nodus" / "SKILL.md", r'^  version: "([^"]+)"'),
                              (REPO / "skills" / "nodus" / ".claude-plugin" / "plugin.json", r'^  "version": "([^"]+)"')):
            with self.subTest(file=path.name):
                m = re.search(pattern, path.read_text(encoding="utf-8"), re.M)
                self.assertIsNotNone(m)
                self.assertEqual(m.group(1), want)


    def test_action_version_in_the_docs(self):
        """Pages that show the Nodus Action name the release they belong to (the changelog keeps its history)."""
        want = (REPO / "VERSION").read_text(encoding="utf-8").strip()
        files = [*REPO.glob("docs/*/*.md"), *REPO.glob("skills/nodus/*.md"), *REPO.glob("site/pages/*/*.html"),
                 *REPO.glob("github/*.yml"), REPO / "README.md", REPO / "README.de.md"]
        found = {(f.relative_to(REPO).as_posix(), v) for f in files
                 for v in re.findall(r"nodusctl/deploy@v(\d+\.\d+\.\d+)", f.read_text(encoding="utf-8"))}
        self.assertIn(("docs/en/deploy-from-github.md", want), found)
        self.assertEqual({v for _, v in found}, {want}, sorted(found))


class Calls(unittest.TestCase):
    """Commands that work without Docker or root: each prints exactly one JSON object with the right exit code."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="nodus-cli-"))

    def node(self, *args, stdin=None):
        return run_node(*args, stdin=stdin, root=self.root)

    def assertError(self, result, code, exit_code):
        rc, obj, lines = result
        self.assertEqual(len(lines), 1, lines)
        self.assertEqual(set(obj), ENVELOPE_ERR)
        self.assertFalse(obj["ok"])
        self.assertEqual(obj["error"]["code"], code)
        self.assertTrue(obj["error"]["message"])
        self.assertEqual(rc, exit_code)

    def test_version(self):
        rc, obj, lines = self.node("version")
        self.assertEqual((rc, len(lines)), (0, 1))
        self.assertRegex(obj["data"]["version"], r"^\d+\.\d+\.\d+$")

    def test_unknown_command(self):
        self.assertError(self.node("no-such-command"), "USAGE", 2)

    def test_app_lifecycle_without_docker(self):
        rc, obj, _ = self.node("app", "add", "demo", "--type", "image", "--image", "nginx:alpine",
                               "--domain", "demo.example.com", "--port", "80")
        self.assertEqual(rc, 0, obj)
        self.assertEqual(obj["data"]["config"]["type"], "image")
        rc, obj, _ = self.node("app", "ls")
        self.assertEqual([a["name"] for a in obj["data"]["apps"]], ["demo"])
        rc, obj, _ = self.node("app", "show", "demo")
        self.assertEqual(obj["data"]["config"]["http"], {"domain": "demo.example.com", "port": 80})
        self.assertError(self.node("app", "remove", "demo"), "CONFIRM_REQUIRED", 3)
        result = self.node("app", "remove", "demo", "--confirm", "demo")
        if not shutil.which("docker"):  # removing an app also removes its containers
            return self.assertError(result, "DOCKER_UNAVAILABLE", 1)
        self.assertEqual(result[0], 0, result[1])
        rc, obj, _ = self.node("app", "ls")
        self.assertEqual(obj["data"]["apps"], [])

    def test_invalid_app_name(self):
        self.assertError(self.node("app", "show", "Bad_Name"), "USAGE", 2)

    def test_app_file_via_stdin(self):
        toml = 'type = "image"\nimage = "nginx:alpine"\n\n[http]\ndomains = ["web.example.com"]\nport = 80\n'
        rc, obj, _ = self.node("app", "add", "web", "--stdin", stdin=toml)
        self.assertEqual(rc, 0, obj)
        self.assertError(self.node("app", "add", "web2", "--stdin", stdin='type = "image"\n'), "CONFLICT", 1)
        self.assertError(self.node("app", "add", "web3", "--stdin", stdin="type = \n"), "CONFLICT", 1)

    def test_rules_round_trip(self):
        rc, obj, _ = self.node("rules", "set", stdin="- deploy only on weekdays\n")
        self.assertEqual(rc, 0, obj)
        rc, obj, _ = self.node("rules", "show")
        self.assertIn("weekdays", obj["data"]["rules"])
        self.assertError(self.node("rules", "clear"), "CONFIRM_REQUIRED", 3)


if __name__ == "__main__":
    unittest.main()
