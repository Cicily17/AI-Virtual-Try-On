#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
py=demo/garment-cad-mcp/.venv/bin/python
"$py" -B -m services.server &
front=$!
"$py" -B -m services.desk &
back=$!
trap 'kill "$front" "$back" 2>/dev/null || true' EXIT
trap 'exit' INT TERM
while kill -0 "$front" && kill -0 "$back"; do sleep 3; done
exit 1
