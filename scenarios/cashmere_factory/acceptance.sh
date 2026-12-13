#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
case "${1:-test}" in
  test) python3 -B run.py ;;
  setup)
    ./install.sh
    python3 -B run.py --seed
    baseline=$(shasum -a 256 results.json)
    python3 -B run.py --seed
    test "$baseline" = "$(shasum -a 256 results.json)"
    echo "两次灌数与测试报告一致"
    ;;
  *) echo "用法：$0 [test|setup]" >&2; exit 2 ;;
esac
