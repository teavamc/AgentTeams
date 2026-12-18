#!/usr/bin/env bash
set -eu
dest="$1"
mkdir -p "$dest"
export PYTHONPATH="$PWD/shared/lib:$PWD/plugins/teamharness/mcp/common" NO_PROXY=127.0.0.1,localhost PYTHONDONTWRITEBYTECODE=1
git ls-files 'plugins/tests/teamharness/**test_*.py' | while read -r f; do
  n=$(basename "$f" .py)
  code=0
  python -m pytest -q --tb=short --junitxml="$dest/$n.xml" "$f" > "$dest/$n.txt" 2>&1 || code=$?
  echo "$n $code $(tail -1 "$dest/$n.txt")"
done
