# TeamHarness submission and assignment checks

All fixtures are synthetic. The HTTP probes use real MCP tool calls, an in-memory versioned store based on the project's FakeTaskStorage, a loopback HTTP server for conditional writes and Matrix sends, and stubbed room membership. Each trial creates an isolated directory. A separate reader calls resolve_project after each action. Retry calls use fresh directories. Each run is serial and uses a fixed order of injected events. Ratios describe those schedules only.

| Revision | Commit or tree | Python module tests |
|---|---|---:|
| base | aa415de0b14010bd8bc21d69463ddf18d1fd4723 | 577 passed |
| headA, cancellation | e8cab4e04d10e2396803858981774551b1293878 | 593 passed |
| headB, assignment | c05ca104c09d2a948bb708bf3cefa85da2cb4c51 | 590 passed |
| both, local merge of the two heads | tree 2a573a722861bcb01d3075d81c2e9d8fd075a71c | 606 passed |

The two individual comparisons are independent. The combined tree is a local compatibility check. The first code commits 571286c68d3a6285ac813a755b589c21b906e7fa and a1ef17a4736da8621ca96e9b05a7e2de798d39e1 passed 591 and 590 Python module tests respectively. The final commits add last-attempt verification coverage and an exact task write count. All rows below use the final tests.

## Repeat the comparisons

Use Linux x86_64 (Debian 13), CPython 3.12.14, pytest 9.2.0, PyYAML 6.0.5 and Ruby 3.3.8. Run commands from the checkout of this evidence commit with a writable parent. The project root on each tested revision supplies the MCP implementation.

```bash
set -eu
python3 -m venv ../th-venv
source ../th-venv/bin/activate
python -m pip install pytest==9.2.0 PyYAML==6.0.5
base=aa415de0b14010bd8bc21d69463ddf18d1fd4723
a=e8cab4e04d10e2396803858981774551b1293878
b=c05ca104c09d2a948bb708bf3cefa85da2cb4c51
dir="$PWD/evidence/teamharness"
git worktree add --detach ../th-base "$base"
git worktree add --detach ../th-A "$a"
git worktree add --detach ../th-B "$b"
git worktree add --detach ../th-both "$a"
git -C ../th-both merge --no-commit --no-ff "$b"
for pair in base:cancel A:cancel base:delegate B:delegate; do
  (cd "../th-${pair%:*}" && python -B "$dir/probe.py" "${pair#*:}" 10) > "../${pair/:/-}.jsonl"
done
for d in ../th-{base,A,B,both}; do
  (cd "$d" && bash "$dir/modules.sh")
done
```

To overlay just the regression tests on base, use separate worktrees. The two base invocations are expected to fail. Each head also runs these tests in the module suite.

```bash
f=plugins/tests/teamharness/test_pause_gate.py
git worktree add --detach ../th-redA "$base"
git worktree add --detach ../th-redB "$base"
git show "$a:$f" > "../th-redA/$f"
git show "$b:$f" > "../th-redB/$f"
for d in ../th-{redA,A,redB,B}; do
  (cd "$d" && python -B -m pytest -q "$f" -k 'submit_cancellation_windows or assignment_project_retry or late_assignment_receipt' --tb=short) || echo "Inspect $d"
done
```

[Focused test IDs](regressions.csv) and [module test IDs](suites.csv) contain outcomes only. Raw reports, machine paths and personal details are excluded. In the sensitive-scan fixture, row IDs replace parameter text. Each Python file ran in its own process. No Python tests were skipped in the selected files. The Ruby taskflow and transition-table scripts passed on all four trees. The extra projectflow script failed on all four at the same quick-project sync assertion. Its fixture leaves AGENTTEAMS_CONTROLLER_URL unset, and the task commit reports controller_upgrade_required. The rest of that script did not run. No live Controller, Matrix, object store, Kubernetes or full integration suite was used.

## Cancellation

[Base trials](cancel-AgentTeams.jsonl) and [headA trials](cancel-cancel.jsonl) each have five schedules, ten repetitions per schedule. One Worker submits SUCCESS for t1 in p1, with a short report. The peer node must stay completed. In cancel_before_read the Controller cancellation lands after project sync but before the task version read. In cancel_cas it wins the conditional task write, forcing a 409. In both schedules the baseline reported submitted and sent TASK_COMPLETED and SIG-COMPLETE in 10/10 runs each. The fixed head rejected all 20 submissions, kept the cancellation history and reason, and left no pending continuation. All 20 emitted SIG-MISMATCH instead. An earlier file message was already sent in each of these schedules on both revisions. The fix does not recall it. A cancellation after final verification is outside this check.

Normal submission and one unrelated conflict each produced one completion in 10/10 runs on each revision. Cancellation before tool entry rejected all 10 on both. The focused cases also cover project-first cancellation, cancellation during verification, an existing submission, and retry exhaustion. With two initial conflicts followed by cancellation during final verification, base returned a retryable error and headA reported the terminal transition.

## Assignment

[Base trials](delegate-AgentTeams.jsonl) and [headB trials](delegate-delegate.jsonl) each have five schedules, ten repetitions per schedule. A Leader reassigns t1 from Alice to Bob, then repeats the same request. The peer stays completed. Every trial must send exactly one assignment. A first project PUT returning 503 must report partial failure. After recovery the plan and task must both name Bob. On base all 10 retries left Alice in the plan. On headB all 10 repaired it with one further project PUT. During a persistent outage both calls must report failure and preserve the delivered receipt. With healthy storage both calls succeeded on both revisions.

The two conflict schedules inject a concurrent project change on PUT 2. Base never reached that PUT, so it did not exercise the conflict. On headB a peer title edit survived a 409 and the third PUT repaired the node. A cancellation on PUT 2 preserved the cancelled node and stopped the repair. Each outcome occurred in all ten runs. The latter models the project write only. The focused tests separately interleave task cancellation, a new owner and an ACK with a late receipt. Older assignments without the new comparison fields are outside automatic repair.

Each JSON line identifies the revision, schedule, trial, check result, observed tool results, project PUT counts, message first lines, file-message counts and selected metadata. Counts are cumulative within a trial. The pass conditions are in check() in [probe.py](probe.py). The data records ordering and outcomes, with no latency estimate.
