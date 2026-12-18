#!/usr/bin/env bash
set -euo pipefail
export PROBE_ROOT=$PWD
evidence=$(cd "$(dirname "$0")" && pwd)
export PROBE_FILE=$evidence/probe.py
export PYTHONPATH="$PWD/shared/lib:${PYTHONPATH:-}"
export PYTHONDONTWRITEBYTECODE=1
unset AGENTTEAMS_AUTH_TOKEN AGENTTEAMS_AUTH_TOKEN_FILE
tmp=$(mktemp -d)
export MINIO_ROOT_USER=localprobe
MINIO_ROOT_PASSWORD=$(python -c 'import secrets; print(secrets.token_hex(24))')
export MINIO_ROOT_PASSWORD
PROBE_S3=$(python -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print("127.0.0.1:"+str(s.getsockname()[1]))')
export PROBE_S3
MINIO_BROWSER=off minio server --address "$PROBE_S3" "$tmp/data" >"$tmp/server.log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" || true; python -c "import shutil,sys; shutil.rmtree(sys.argv[1])" "$tmp"' EXIT
curl --silent --fail --retry 8 --retry-connrefused --retry-delay 1 "http://$PROBE_S3/minio/health/ready"
cd agentteams-controller
python - "$evidence/controller_test.go" > "$tmp/overlay.json" <<'PY'
from pathlib import Path
import json,sys
print(json.dumps({"Replace":{str(Path("internal/server/leader_probe_test.go").resolve()):sys.argv[1]}}))
PY
go test -overlay="$tmp/overlay.json" -run '^TestLeaderCancellationHTTP$' -count=1 -timeout=5m -v ./internal/server
