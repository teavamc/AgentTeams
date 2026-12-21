set -eu
root=$PWD
for name in "$@"; do
 (
 cd "$name/agentteams-controller"
 export OUTPUT="$root/$name-results"
 mkdir -p "$OUTPUT"
 printf '{"Replace":{"%s/internal/server/retry_probe_test.go":"%s/evidence/retry_probe_test.go"}}\n' "$PWD" "$root" >"$OUTPUT/overlay.json"
 go test -overlay="$OUTPUT/overlay.json" -run '^TestRetryProbe$' -count=1 -v ./internal/server >"$OUTPUT/log" 2>&1 || { tail -12 "$OUTPUT/log"; exit 1; }
 )
done
