#!/usr/bin/env bash
# Run from a clone of the contributor fork with Python 3.12 and pytest.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
base=8dbfe3b122478e4366db1fadc77ebbdf59e5cfac
case "${1:-}" in
    fairness)
        head=0ccd5cd6835d6a3f65b811c7649e4bd568a25599
        testfile=tests/test_worker_matrix_history.py
        ;;
    reports)
        head=1f1703777266fa152813dfc71dd104630d03b973
        testfile=plugins/tests/teamharness/mcp/test_completion_gate.py
        ;;
    cycles)
        head=b93a4a53259b04d3403d316df5b27ed9e2697214
        testfile=plugins/tests/teamharness/mcp/test_start_project.py
        ;;
    *) echo "Usage: bash evidence/replay.sh fairness|reports|cycles" >&2; exit 2 ;;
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
        if [[ $1 == fairness ]]; then suite=(tests/test_worker_matrix_*.py); fi
        code=0
        python -m pytest -q --tb=short --junitxml="$out/$rev.xml" "${suite[@]}" | tee "$out/$rev.log" || code=$?
        if [[ $rev == red ]]; then
            [[ $code == 1 ]] || { echo "Expected regression failures on base with head tests" >&2; exit 1; }
        else
            exit "$code"
        fi
    )
done
