"""Shared helpers: load the extensionless programs as modules and call the node CLI.

The tests use only the standard library (`python3 -m unittest discover -s tests`). Tests that need the
Python package `mcp` skip themselves when it is missing.
"""
from __future__ import annotations

import atexit
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True  # no __pycache__ next to node/nodectl and nodusctl

REPO = Path(__file__).resolve().parent.parent
NODECTL = REPO / "node" / "nodectl"
NODUSCTL = REPO / "nodusctl"
MIGRATE = REPO / "node" / "migrate-easypanel"
MCP_SERVER = REPO / "mcp" / "nodectl_mcp.py"
FIXTURES = Path(__file__).resolve().parent / "fixtures"

# One throwaway node root for the whole run; nodectl reads NODECTL_ROOT when it is imported.
NODE_ROOT = Path(tempfile.mkdtemp(prefix="nodus-test-"))
os.environ["NODECTL_ROOT"] = str(NODE_ROOT)
# the client never reads the real node list or the real MCP environment during tests
os.environ["NCTL_CONFIG"] = str(NODE_ROOT / "client" / "nodes.json")
os.environ["NODECTL_MCP_VENV"] = str(NODE_ROOT / "client" / "mcp-venv")
atexit.register(shutil.rmtree, NODE_ROOT, True)

_modules: dict[str, object] = {}


def load(name: str, path: Path):
    """Import a program file (with or without .py) as a module, once per test run."""
    if name not in _modules:
        loader = importlib.machinery.SourceFileLoader(name, str(path))
        spec = importlib.util.spec_from_loader(name, loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
        _modules[name] = module
    return _modules[name]


def nodectl():
    return load("nodectl", NODECTL)


def contract() -> dict:
    return json.loads((FIXTURES / "contract-0.12.json").read_text(encoding="utf-8"))


def run_node(*args: str, stdin: str | None = None, root: Path | None = None) -> tuple[int, dict, list[str]]:
    """Run node/nodectl as a program. Returns (exit code, the JSON object, all stdout lines)."""
    env = {**os.environ, "NODECTL_ROOT": str(root or NODE_ROOT), "NODECTL_AS_ROOT": "1"}
    p = subprocess.run([sys.executable, str(NODECTL), *args], input=stdin, capture_output=True, text=True,
                       env=env, timeout=120)
    lines = [line for line in p.stdout.splitlines() if line.strip()]
    obj = json.loads(lines[-1]) if lines else {}
    return p.returncode, obj, lines
