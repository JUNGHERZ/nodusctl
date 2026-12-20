#!/usr/bin/env python3
"""Assemble the npm package @jungherz-de/nodusctl in a folder: the Python client, the files it puts on a node, the MCP
server, the skill and the Node.js starter, with the version from VERSION. Then `npm pack <folder>` packs it.

  python3 scripts/pack-npm.py [--out dist/npm]
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TEMPLATE = REPO / "packages" / "npm"

# repo path → path in the package, executable or not
FILES = {
    "packages/npm/bin/nodusctl.js": ("bin/nodusctl.js", True),
    "packages/npm/README.md": ("README.md", False),
    "LICENSE": ("LICENSE", False),
    "NOTICE": ("NOTICE", False),
    "nodusctl": ("nodusctl", True),
    "node/nodectl": ("node/nodectl", True),
    "node/init.sh": ("node/init.sh", True),
    "node/migrate-easypanel": ("node/migrate-easypanel", True),
    "mcp/nodectl_mcp.py": ("mcp/nodectl_mcp.py", True),
    # templates for the app's own repository: `github-key` and `github connect --action` name them for copying
    "github/deploy.yml": ("github/deploy.yml", False),
    "github/nodus-deploy.yml": ("github/nodus-deploy.yml", False),
}
# Only what the installed client uses. The MCP server for a node (mcp/install-mcp.sh, mcp/Dockerfile) and
# mcp/install-local.sh are run from a checkout of the repository; VERSION is read here, for package.json.


def pack(out: Path) -> dict:
    version = (REPO / "VERSION").read_text(encoding="utf-8").strip()
    files = dict(FILES)
    files.update({f"skills/nodus/{p.name}": (f"skills/nodus/{p.name}", False) for p in sorted((REPO / "skills" / "nodus").glob("*.md"))})
    missing = [src for src in files if not (REPO / src).is_file()]
    if missing:
        raise SystemExit(f"pack-npm: missing in the repository: {', '.join(missing)}")
    if out.exists():
        shutil.rmtree(out)
    for src, (dst, executable) in files.items():
        target = out / dst
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / src, target)
        target.chmod(0o755 if executable else 0o644)
    meta = json.loads((TEMPLATE / "package.json").read_text(encoding="utf-8"))
    meta.pop("private", None)
    meta["version"] = version
    (out / "package.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    # what package.json promises must be there
    for entry in meta["files"]:
        if not (out / entry.rstrip("/")).exists():
            raise SystemExit(f"pack-npm: package.json lists {entry}, which is not in the package")
    for name, target in meta["bin"].items():
        if not (out / target).is_file():
            raise SystemExit(f"pack-npm: the command {name} points to {target}, which is not in the package")
    return {"dir": str(out), "name": meta["name"], "version": version,
            "files": sorted(str(p.relative_to(out)) for p in out.rglob("*") if p.is_file())}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(REPO / "dist" / "npm"), help="folder of the package (emptied first)")
    a = ap.parse_args(argv)
    print(json.dumps({"ok": True, "command": "pack-npm", "data": pack(Path(a.out).resolve())}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
