#!/usr/bin/env bash
# Run from a clone of the contributor fork with Python 3.12 and pytest. For deadline also install matrix-nio.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
base=8dbfe3b122478e4366db1fadc77ebbdf59e5cfac
case "${1:-}" in
    deadline)
        head=657a8e88baece2a17a4a051a399e8ca8079fafd6
        testfile=tests/test_worker_matrix_raw.py
        ;;
    child)
        head=ead2247277ef4a551071d8b9188b42c8bee22198
        testfile=plugins/tests/teamharness/mcp/test_main_task_plan.py
        ;;
    projection)
        head=beb8e3187505bfda82f263314e9eb029d28536c5
        testfile=plugins/tests/teamharness/mcp/test_main_task_plan.py
        ;;
    *) echo "Usage: bash evidence/replay.sh deadline|child|projection" >&2; exit 2 ;;
esac

probe="$PWD/evidence/$1/probe.py"
out=$(mktemp -d)
echo "Fresh sources, pytest logs and raw measurements in $out"
python --version
python -m pytest --version
export PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
for rev in base head; do
    mkdir "$out/$rev"
    git archive "${!rev}" | tar -x -C "$out/$rev"
    (cd "$out/$rev" && PYTHONPATH="shared/lib${PYTHONPATH:+:$PYTHONPATH}" python "$probe") | tee "$out/$rev.jsonl"
done
mkdir "$out/red"
git archive "$base" | tar -x -C "$out/red"
cp "$out/head/$testfile" "$out/red/$testfile"

for rev in base red head; do
    echo "Running $rev"
    (
        cd "$out/$rev"
        export PYTHONPATH="$PWD/shared/lib${PYTHONPATH:+:$PYTHONPATH}"
        suite=(plugins/tests/teamharness/mcp)
        if [[ $1 == deadline ]]; then suite=(tests/test_worker_matrix_*.py tests/test_qwenpaw_control_notices.py); fi
        code=0
        python -m pytest -q --tb=short --junitxml="$out/$rev.xml" "${suite[@]}" | tee "$out/$rev.log" || code=$?
        if [[ $rev == red ]]; then
            [[ $code == 1 ]] || { echo "Expected regression failures on base with head tests" >&2; exit 1; }
        else
            exit "$code"
        fi
    )
done
