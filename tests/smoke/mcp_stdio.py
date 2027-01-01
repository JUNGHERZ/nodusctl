#!/usr/bin/env python3
"""Talk MCP over stdio to a command (default: nodusctl mcp) and check that it answers as Nodus with all its tools.

  python3 tests/smoke/mcp_stdio.py [command ...]
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
from pathlib import Path

FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "contract-0.12.json"


def main(cmd: list[str]) -> int:
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    timer = threading.Timer(300, proc.kill)  # the first start may install the MCP SDK
    timer.start()
    try:
        def send(msg: dict) -> None:
            proc.stdin.write(json.dumps(msg) + "\n")
            proc.stdin.flush()

        def answer(rid: int) -> dict:
            for line in proc.stdout:
                msg = json.loads(line)  # anything but JSON on stdout breaks the protocol
                if msg.get("id") == rid:
                    return msg
            raise SystemExit(f"no answer to request {rid}")

        send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "smoke", "version": "1"}}})
        info = answer(1)["result"]["serverInfo"]
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        names = sorted(t["name"] for t in answer(2)["result"]["tools"])
        assert info["name"] == "nodus", info
        missing = set(json.loads(FIXTURE.read_text())["mcp_tools"]) - set(names)  # new tools may come, none may go
        assert not missing, missing
        print(f"ok: {info}, {len(names)} tools over stdio")
        return 0
    finally:
        timer.cancel()
        proc.stdin.close()
        proc.wait(timeout=30)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or ["nodusctl", "mcp"]))
