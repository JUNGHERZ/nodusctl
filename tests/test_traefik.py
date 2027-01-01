"""The node setting request_timeout: how long a client may take to send a request through Traefik."""
from __future__ import annotations

import contextlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from _helpers import NODECTL, REPO, nodectl

nc = nodectl()
OPTION = "--entrypoints.websecure.transport.respondingTimeouts.readTimeout="
# what init.sh wrote before the setting existed
COMPOSE = """services:
  traefik:
    image: traefik:v3.6
    command:
      - --entrypoints.web.address=:80
      - --entrypoints.websecure.address=:443
      - --providers.file.directory=/dynamic
    ports: ["80:80", "443:443"]
"""


class ComposeFile(unittest.TestCase):
    def test_added_and_replaced(self):
        once = nc.compose_with_read_timeout(COMPOSE, 600)
        self.assertEqual(once, COMPOSE.replace(":443\n", f":443\n      - {OPTION}600s\n", 1))
        self.assertEqual(nc.compose_with_read_timeout(once, 900), once.replace("600s", "900s"))
        self.assertEqual((nc.read_timeout_in(COMPOSE), nc.read_timeout_in(once)), (60, 600))

    def test_line_added_by_hand_is_replaced(self):
        for line in (f"{OPTION}5m", f'"{OPTION}300"', OPTION.lower() + "300s"):
            with self.subTest(line=line):
                text = COMPOSE.replace("      - --providers", f"      - {line}\n      - --providers")
                self.assertEqual(nc.compose_with_read_timeout(text, 600), nc.compose_with_read_timeout(COMPOSE, 600))

    def test_a_file_of_someone_else_is_left_alone(self):
        with self.assertRaises(nc.Fail) as e:
            nc.compose_with_read_timeout("services:\n  proxy:\n    image: caddy\n", 600)
        self.assertEqual(e.exception.code, "CONFLICT")


class Docker:
    """Traefik as Docker sees it: `compose up -d` takes the arguments from compose.yml."""

    def __init__(self, compose: Path):
        self.compose, self.state, self.restarts, self.ups, self.refuses = compose, "running", 0, 0, None
        self.args = re.findall(r"- (--\S+)", COMPOSE)

    def __call__(self, args, timeout=120, check=True, stdin=None):
        rc, out = 0, ""
        if args[:2] == ["inspect", "traefik"]:
            rc, out = (0, f"{self.state} {self.restarts} {json.dumps(self.args)}\n") if self.state else (1, "")
        elif args[0] == "compose":
            self.ups += 1
            self.args = re.findall(r"- (--\S+)", self.compose.read_text())
            self.restarts = 2 if self.refuses and any(self.refuses in a for a in self.args) else 0
        elif args[0] == "logs":
            out = "command traefik error: failed to decode configuration"
        return subprocess.CompletedProcess(args, rc, out, "")


class Setting(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="nodus-traefik-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.compose = self.root / "traefik" / "compose.yml"
        self.compose.parent.mkdir()
        self.compose.write_text(COMPOSE)
        self.docker = Docker(self.compose)
        for patch in (mock.patch.object(nc, "ROOT", self.root), mock.patch.object(nc, "docker", self.docker),
                      mock.patch.object(nc.shutil, "which", return_value="/usr/bin/docker"), mock.patch("time.sleep")):
            patch.start()
            self.addCleanup(patch.stop)

    def set(self, value, confirm="traefik") -> dict:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            nc.cmd_config_set(["request_timeout", str(value)], {"confirm": confirm} if confirm else {})
        return json.loads(out.getvalue())["data"]

    def test_says_what_happens_first(self):
        with self.assertRaises(nc.Fail) as e:
            self.set(600, confirm=None)
        self.assertEqual((e.exception.code, e.exception.exit_code, e.exception.hint), ("CONFIRM_REQUIRED", 3, "--confirm traefik"))
        self.assertIn("unreachable for a few seconds", e.exception.message)
        self.assertEqual((self.compose.read_text(), self.docker.ups, nc.node_config()), (COMPOSE, 0, {}))

    def test_written_and_applied(self):
        self.assertEqual(self.set(600), {"request_timeout": 600, "traefik_recreated": True})
        self.assertIn(f"{OPTION}600s", self.docker.args)
        self.assertEqual((self.docker.ups, nc.request_timeout()), (1, 600))
        # the same value again: nothing to do, so no confirmation either
        self.assertEqual(self.set(600, confirm=None), {"request_timeout": 600, "traefik_recreated": False})
        self.assertEqual(self.docker.ups, 1)

    def test_back_to_the_old_file_when_traefik_does_not_start(self):
        self.docker.refuses = "readTimeout"
        with self.assertRaises(nc.Fail) as e:
            self.set(600)
        self.assertEqual(e.exception.code, "APPLY_FAILED")
        self.assertIn("failed to decode configuration", e.exception.message)
        self.assertEqual((self.compose.read_text(), self.docker.ups, self.docker.restarts), (COMPOSE, 2, 0))
        self.assertEqual(nc.request_timeout(), 60)

    def test_a_change_by_hand_does_not_go_live_with_it(self):
        edited = COMPOSE.replace(":80\n", ":80\n      - --log.level=DEBUG\n")
        self.compose.write_text(edited)
        with self.assertRaises(nc.Fail) as e:
            self.set(600)
        self.assertEqual(e.exception.code, "CONFLICT")
        self.assertIn("--log.level=DEBUG", e.exception.message)
        self.assertEqual((self.compose.read_text(), self.docker.ups), (edited, 0))

    def test_without_a_running_traefik(self):
        for state in ("exited", None):  # stopped, or not started yet (node init --prepare)
            with self.subTest(state=state):
                self.docker.state = state
                res = self.set(300 if state else 400, confirm=None)
                self.assertFalse(res["traefik_recreated"])
                self.assertIn("not running", res["note"])
        self.assertEqual((self.docker.ups, nc.read_timeout_in(self.compose.read_text()), nc.request_timeout()), (0, 400, 400))

    def test_before_init_has_written_the_file(self):
        self.compose.unlink()
        self.set(600, confirm=None)
        self.assertEqual((self.compose.exists(), nc.request_timeout()), (False, 600))

    def test_range(self):
        for bad in ("9", "3601", "0", "10m", ""):
            with self.subTest(value=bad), self.assertRaises(nc.Fail) as e:
                self.set(bad)
            self.assertEqual(e.exception.code, "USAGE")


@unittest.skipUnless(shutil.which("bash"), "needs bash")
class Init(unittest.TestCase):
    """init.sh: 10 minutes on a new node, and an existing one keeps what it has."""

    def compose(self, root: Path) -> str:
        src = (REPO / "node" / "init.sh").read_text(encoding="utf-8")
        part = src[src.index("# How long a client may take"):]
        part = part[:part.index("\nEOF\n") + 5]
        script = ('set -euo pipefail\ntrap "exit 9" ERR\nEMAIL=me@example.com\n'
                  f'ROOT="{root}"\nrunuser() {{ shift 4; NODECTL_ROOT="$ROOT" NODECTL_AS_ROOT=1 "{sys.executable}" "{NODECTL}" "$@"; }}\n' + part)
        subprocess.run(["bash", "-c", script], check=True, timeout=60)
        return (root / "traefik" / "compose.yml").read_text()

    def test_new_and_existing_nodes(self):
        root = Path(tempfile.mkdtemp(prefix="nodus-init-"))
        self.addCleanup(shutil.rmtree, root, True)
        (root / "traefik").mkdir()
        toml = root / "node.toml"
        toml.write_text("")
        first = self.compose(root)
        self.assertIn(f"      - --entrypoints.websecure.address=:443\n      - {OPTION}600s\n      - --certificatesresolvers", first)
        self.assertIn("request_timeout = 600", toml.read_text())
        toml.write_text("request_timeout = 900\n")
        self.assertEqual(self.compose(root), first.replace("600s", "900s"))
        toml.write_text('link_domain = "node.example.com"\n')  # a node from before the setting, init run again
        self.assertEqual(self.compose(root), first.replace(f"      - {OPTION}600s\n", ""))


if __name__ == "__main__":
    unittest.main()
