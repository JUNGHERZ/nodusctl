#!/usr/bin/env bash
# Smoke test of the node CLI on the Ubuntu releases Nodus supports, with Python and TOML as Ubuntu ships them
# (22.04: Python 3.10 + python3-tomli, 24.04: Python 3.12 with tomllib). Runs the test suite inside each image.
#
#   tests/smoke/node.sh [image …]        default: ubuntu:22.04 ubuntu:24.04
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."

images=("$@")
[[ ${#images[@]} -gt 0 ]] || images=(ubuntu:22.04 ubuntu:24.04)

for img in "${images[@]}"; do
  echo "== $img"
  docker run --rm -v "$PWD:/src:ro" -e DEBIAN_FRONTEND=noninteractive "$img" bash -euc '
    apt-get update -qq >/dev/null
    apt-get install -y -qq --no-install-recommends python3 python3-tomli >/dev/null
    python3 --version
    cd /src
    rc=0; out="$(python3 -B -m unittest discover -s tests 2>&1)" || rc=$?
    if [ "$rc" -ne 0 ]; then printf "%s\n" "$out" | tail -n 60; exit "$rc"; fi
    printf "%s\n" "$out" | tail -n 3
  '
done
