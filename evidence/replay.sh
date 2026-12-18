#!/usr/bin/env bash
# Run from the root of the fork's evidence branch, with minio and go on PATH.
set -euo pipefail
export REPEATS=10
here=$PWD/evidence
base=bc66b6bd51d12fccb839a95b40fd00f4023bdef5
head=1f425ae0240aedfeb425479dec2cf3092da015d9
command -v minio >/dev/null
tmp=$(mktemp -d)
trap 'python -c "import shutil,sys; shutil.rmtree(sys.argv[1])" "$tmp"' EXIT
for side in before after; do
    rev=$base
    if [[ $side == after ]]; then rev=$head; fi
    mkdir "$tmp/$side"
    git archive "$rev" | tar -x -C "$tmp/$side"
    echo "$side $rev"
    (cd "$tmp/$side" && bash "$here/run.sh") | tee "$tmp/$side.log"
    grep '^{' "$tmp/$side.log" > "$tmp/$side.jsonl"
    diff -u "$here/$side.jsonl" "$tmp/$side.jsonl"
done
