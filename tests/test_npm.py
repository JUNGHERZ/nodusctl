"""The npm package @jungherz-de/nodusctl: what scripts/pack-npm.py puts in it, and the Node.js starter."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _helpers import REPO

PACK = REPO / "scripts" / "pack-npm.py"
EXPECTED = {
    "LICENSE", "NOTICE", "README.md", "VERSION", "package.json", "bin/nodusctl.js", "nodusctl",
    "node/nodectl", "node/init.sh", "node/migrate-easypanel",
    "mcp/nodectl_mcp.py", "mcp/install-mcp.sh", "mcp/install-local.sh", "mcp/Dockerfile", "github/deploy.yml",
    "github/nodus-deploy.yml",
} | {f"skills/nodus/{p.name}" for p in (REPO / "skills" / "nodus").glob("*.md")}
EXECUTABLE = {"bin/nodusctl.js", "nodusctl", "node/nodectl", "node/init.sh", "node/migrate-easypanel",
              "mcp/nodectl_mcp.py", "mcp/install-mcp.sh", "mcp/install-local.sh"}


def pack(out: Path) -> dict:
    r = subprocess.run([sys.executable, str(PACK), "--out", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)["data"]


class Package(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.pkg = Path(cls.tmp.name) / "pkg"
        cls.result = pack(cls.pkg)
        cls.meta = json.loads((cls.pkg / "package.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_files(self):
        self.assertEqual(set(self.result["files"]), EXPECTED)
        for f in EXPECTED:
            with self.subTest(file=f):
                mode = (self.pkg / f).stat().st_mode & 0o777
                self.assertEqual(mode, 0o755 if f in EXECUTABLE else 0o644)

    def test_client_finds_its_files(self):
        """Every file the client takes from next to itself (HERE / ...) is in the package."""
        src = (REPO / "nodusctl").read_text(encoding="utf-8")
        paths = {"/".join(re.findall(r'"([^"]+)"', m)) for m in re.findall(r'HERE((?:\s*/\s*"[^"]+")+)', src)}
        self.assertIn("github/nodus-deploy.yml", paths)
        for p in sorted(paths):
            with self.subTest(path=p):
                self.assertTrue((self.pkg / p).exists(), f"{p} is not in the package")

    def test_metadata(self):
        version = (REPO / "VERSION").read_text(encoding="utf-8").strip()
        self.assertEqual((self.meta["name"], self.meta["version"]), ("@jungherz-de/nodusctl", version))
        self.assertNotIn("private", self.meta)
        self.assertEqual(self.meta["license"], "Apache-2.0")
        self.assertEqual(self.meta["bin"], {"nodusctl": "bin/nodusctl.js", "nodus": "bin/nodusctl.js"})
        self.assertEqual(self.meta["publishConfig"], {"access": "public"})
        self.assertEqual(self.meta["repository"]["url"], "git+https://github.com/JUNGHERZ/nodusctl.git")
        # the template in the repository stays unpublishable on its own
        template = json.loads((REPO / "packages" / "npm" / "package.json").read_text(encoding="utf-8"))
        self.assertEqual((template["version"], template.get("private")), ("0.0.0", True))

    def test_same_files_as_in_the_repository(self):
        for f in EXPECTED - {"package.json", "README.md", "bin/nodusctl.js"}:
            with self.subTest(file=f):
                self.assertEqual((self.pkg / f).read_bytes(), (REPO / f).read_bytes())


@unittest.skipUnless(shutil.which("node"), "Node.js not installed")
class Starter(unittest.TestCase):
    """bin/nodusctl.js of the packed package runs the Python client with the same arguments and exit code."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.pkg = Path(cls.tmp.name) / "pkg"
        pack(cls.pkg)
        conf = Path(cls.tmp.name) / "nodes.json"
        conf.write_text('{"nodes": {}}')
        cls.env = {**os.environ, "NCTL_CONFIG": str(conf), "NODUS_PYTHON": sys.executable}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_starter(self, *args, **env):
        r = subprocess.run(["node", str(self.pkg / "bin" / "nodusctl.js"), *args],
                           capture_output=True, text=True, env={**self.env, **env}, timeout=60)
        return r.returncode, json.loads(r.stdout)

    def test_runs_the_client(self):
        version = (REPO / "VERSION").read_text(encoding="utf-8").strip()
        self.assertEqual(self.run_starter("version"), (0, {"ok": True, "command": "version", "data": {"version": version}}))

    def test_exit_codes_pass_through(self):
        rc, obj = self.run_starter("no-such-node", "status")
        self.assertEqual((rc, obj["error"]["code"]), (1, "NOT_FOUND"))
        rc, obj = self.run_starter("node", "add", "mcp", "--host", "192.0.2.1")
        self.assertEqual((rc, obj["error"]["code"]), (2, "USAGE"))

    def test_without_python(self):
        rc, obj = self.run_starter("version", NODUS_PYTHON=str(Path(self.tmp.name) / "no-python"))
        self.assertEqual((rc, obj["ok"], obj["error"]["code"]), (1, False, "PYTHON_MISSING"))


if __name__ == "__main__":
    unittest.main()
