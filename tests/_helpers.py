"""Shared helpers: load the extensionless programs as modules and call the node CLI.

The tests use only the standard library (`python3 -m unittest discover -s tests`). Tests that need the
Python package `mcp` skip themselves when it is missing.
"""
from __future__ import annotations

import ast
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


def options_read(tree: ast.Module, func: str, param: str = "opts", _seen: tuple = ()) -> set[str]:
    """Names a function reads from its options dict – opts.get("x"), opts["x"], "x" in opts – also in the helpers it
    hands the dict on to. Static, so it may miss a read (a key from a loop variable), but what it finds is read."""
    funcs = {n.name: n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    if func not in funcs or (func, param) in _seen:
        return set()
    keys: set[str] = set()
    for n in ast.walk(funcs[func]):
        key = None
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) \
                and n.func.value.id == param and n.func.attr in ("get", "pop", "setdefault") and n.args:
            key = n.args[0]
        elif isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) and n.value.id == param:
            key = n.slice
        elif isinstance(n, ast.Compare) and isinstance(n.ops[0], (ast.In, ast.NotIn)) \
                and isinstance(n.comparators[0], ast.Name) and n.comparators[0].id == param:
            key = n.left
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in funcs:
            callee = funcs[n.func.id]
            names = [a.arg for a in callee.args.args + callee.args.kwonlyargs]
            passed = dict(zip(names, n.args)) | {k.arg: k.value for k in n.keywords if k.arg}
            for name, value in passed.items():
                if isinstance(value, ast.Name) and value.id == param:
                    keys |= options_read(tree, n.func.id, name, _seen + ((func, param),))
        if isinstance(key, ast.Constant) and isinstance(key.value, str):
            keys.add(key.value)
    return keys


def node_calls(tree: ast.Module, commands) -> list[tuple[str, set[str], int]]:
    """Calls of nodectl written as one list expression – ["backup", "run", app, "--async"], also joined with + and
    conditional parts: (command, the --options in it, line). Lists built up step by step are not followed."""
    def chain(n):  # the operands of a + chain, left to right
        return chain(n.left) + chain(n.right) if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add) else [n]

    def options(n):
        return {c.value[2:] for c in ast.walk(n) if isinstance(c, ast.Constant) and isinstance(c.value, str)
                and c.value.startswith("--") and c.value[2:3].isalpha()}

    found, inner = [], set()
    for n in ast.walk(tree):
        if id(n) in inner or not isinstance(n, (ast.BinOp, ast.List)):
            continue
        parts = chain(n)
        if not isinstance(parts[0], ast.List):
            continue
        words = []
        for e in parts[0].elts:
            if not (isinstance(e, ast.Constant) and isinstance(e.value, str)):
                break
            words.append(e.value)
        command = next((" ".join(words[:k]) for k in (3, 2, 1) if " ".join(words[:k]) in commands), None)
        if command:
            found.append((command, set().union(*(options(p) for p in parts)), n.lineno))
            inner |= {id(x) for x in ast.walk(n)}
    return found

