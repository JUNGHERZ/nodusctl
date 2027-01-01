#!/usr/bin/env bash
# Smoke test of the MCP server image, built the way `install-mcp.sh --docker` builds it (mcp/Dockerfile with
# nodectl_mcp.py and the skill in skill/): start it with a throwaway config, then check /healthz, the token check and the
# tool list over Streamable HTTP. Needs docker, curl and python3.
#
#   tests/smoke/mcp.sh
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."

tag=nodus-mcp-smoke:test
name="nodus-mcp-smoke-$$"
port="${SMOKE_PORT:-18765}"
work="$(mktemp -d)"
cleanup() { docker rm -f "$name" >/dev/null 2>&1 || true; rm -rf "$work"; }
trap cleanup EXIT

mkdir -p "$work/ctx" "$work/cfg"
cp mcp/nodectl_mcp.py mcp/Dockerfile "$work/ctx/"
cp -R skills/nodus "$work/ctx/skill"
echo "== build"
docker build -q -t "$tag" "$work/ctx" >/dev/null

token="smoke-$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n')"
printf '%s\n' "$token" > "$work/cfg/token"
printf '{"nodes": {}, "http": {"bind": "0.0.0.0", "port": 8765, "token_file": "/cfg/token"}}\n' > "$work/cfg/config.json"
chmod -R a+rX "$work/cfg"

echo "== start"
docker run -d --name "$name" -p "127.0.0.1:$port:8765" -v "$work/cfg:/cfg:ro" "$tag" \
  --config /cfg/config.json serve --http >/dev/null
for _ in $(seq 1 30); do
  curl -fsS "http://127.0.0.1:$port/healthz" >/dev/null 2>&1 && break
  sleep 1
done

echo "== check"
if ! python3 - "$port" "$token" tests/fixtures/contract-0.12.json <<'PY'
import json, sys, urllib.error, urllib.request

port, token, fixture = sys.argv[1:]
base = f"http://127.0.0.1:{port}"
headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def post(path, method, extra=None, rid=1):
    body = json.dumps({"jsonrpc": "2.0", "id": rid, "method": method, "params": {
        "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "smoke", "version": "1"}}
        if method == "initialize" else {}}).encode()
    req = urllib.request.Request(base + path, body, {**headers, **(extra or {})}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, None


with urllib.request.urlopen(base + "/healthz", timeout=10) as r:
    assert r.read() == b"ok", "healthz"
status, init = post(f"/{token}/mcp", "initialize")
assert status == 200, f"initialize via token path: HTTP {status}"
assert init["result"]["serverInfo"]["name"] == "nodus", init["result"]["serverInfo"]
status, tools = post("/mcp", "tools/list", {"Authorization": f"Bearer {token}"}, 2)
assert status == 200, f"tools/list with Bearer header: HTTP {status}"
names = sorted(t["name"] for t in tools["result"]["tools"])
missing = set(json.load(open(fixture))["mcp_tools"]) - set(names)  # new tools may come, none may go
assert not missing, missing
for path, extra in (("/mcp", None), ("/wrong/mcp", None), ("/mcp", {"Authorization": "Bearer wrong"})):
    assert post(path, "initialize", extra)[0] == 404, f"{path} without a valid token must be 404"
print(f"ok: serverInfo {init['result']['serverInfo']}, {len(names)} tools, token check works")
PY
then
  docker logs "$name" 2>&1 | tail -n 30
  exit 1
fi
