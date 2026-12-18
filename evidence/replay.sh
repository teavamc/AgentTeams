#!/usr/bin/env bash
# Run in a full fork clone from the evidence branch.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
base=8dbfe3b122478e4366db1fadc77ebbdf59e5cfac
case "${1:-}" in
    wire)
        head=48242fba986411a107352f6abfc5cf471b583ecb
        testfile=tests/test_worker_matrix_sync.py ;;
    receipts)
        head=4b4b0268a6ace8e8c6d3e977a7366d5438a90f21
        testfile=tests/test_worker_matrix_state.py ;;
    prepare)
        head=8f51747d622aa02325385c7c5a67a8bd705a2d16
        testfile=tests/test_worker_matrix_raw.py ;;
    *) echo "Usage: bash evidence/replay.sh wire|receipts|prepare" >&2; exit 2 ;;
esac

export PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
unset TEAMHARNESS_RUNTIME_CONFIG TEAMHARNESS_COORDINATION_URL AGENTTEAMS_CONTROLLER_URL AGENTTEAMS_WORKER_HOME
probe="$PWD/evidence/$1/probe.py"
out=$(mktemp -d)
echo "Fresh sources, pytest logs and raw measurements in $out"
python --version
python -m pytest --version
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
        suite=(tests/test_worker_matrix_*.py tests/test_task_recovery.py tests/test_task_recovery_rpc.py
               tests/test_harness_session_receipts.py tests/test_group_control.py tests/test_qwenpaw_control_notices.py)
        code=0
        python -m pytest -q --tb=short --junitxml="$out/$rev.xml" "${suite[@]}" | tee "$out/$rev.log" || code=$?
        if [[ $rev == red ]]; then
            [[ $code == 1 ]] || { echo "Expected regression failures on base with head tests" >&2; exit 1; }
        else
            exit "$code"
        fi
    )
done
