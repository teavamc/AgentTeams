#!/usr/bin/env bash
# Run in a full fork clone from the evidence branch.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
base=8dbfe3b122478e4366db1fadc77ebbdf59e5cfac
testfile=plugins/tests/teamharness/mcp/test_main_task_plan.py
case "${1:-}" in
    gap)
        head=a8031614e7e64647d6c7c5e052048619d39e0202
        testfile=tests/test_worker_matrix_raw.py
        ;;
    assignment) head=d652edc76de5fb1e05be639467e01cf4d2909cf0 ;;
    report) head=c5fbf3501a2640a4a631a1b47d7d5af4c278f40c ;;
    *) echo "Usage: bash evidence/replay.sh gap|assignment|report" >&2; exit 2 ;;
esac

export PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
unset TEAMHARNESS_RUNTIME_CONFIG TEAMHARNESS_COORDINATION_URL AGENTTEAMS_CONTROLLER_URL AGENTTEAMS_WORKER_HOME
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
if [[ $1 == report ]]; then
    # Keep the pre-existing private helper test on the baseline signature.
    # The four new cases go through public taskflow and run unchanged.
    sed 's/_sync_main_plan(args, "main-a", completion=local)/_sync_main_plan(args, "main-a", completing=True)/' \
        "$out/head/$testfile" > "$out/red/$testfile"
else
    cp "$out/head/$testfile" "$out/red/$testfile"
fi

for rev in base red head; do
    echo "Running $rev"
    (
        cd "$out/$rev"
        export PYTHONPATH="$PWD/shared/lib${PYTHONPATH:+:$PYTHONPATH}"
        suite=(plugins/tests/teamharness/mcp)
        if [[ $1 == gap ]]; then suite=(tests/test_worker_matrix_*.py tests/test_qwenpaw_control_notices.py); fi
        code=0
        python -m pytest -q --tb=short --junitxml="$out/$rev.xml" "${suite[@]}" | tee "$out/$rev.log" || code=$?
        if [[ $rev == red ]]; then
            [[ $code == 1 ]] || { echo "Expected regression failures on base with head tests" >&2; exit 1; }
        else
            exit "$code"
        fi
    )
done
