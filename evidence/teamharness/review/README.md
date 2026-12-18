# TeamHarness concurrency checks

These are controlled interleavings. Each [probe](probe.py) run calls the MCP tools, with a separate reader for the project and a fresh workspace for each retry. The HTTP server on loopback simulates the Controller and Matrix. Storage is in memory with conditional writes. The room membership, people, credentials, messages and task data are synthetic. Ten trials of each schedule on each revision check repeatability under that ordering. They do not measure production frequency or latency. The [earlier runs](../README.md) remain available.

| Tree | Revision | Selected Python tests |
|---|---|---:|
| Upstream main | aa415de0b14010bd8bc21d69463ddf18d1fd4723 | 577 passed |
| Previous A | e8cab4e04d10e2396803858981774551b1293878 | 593 passed in the earlier run |
| Previous B | c05ca104c09d2a948bb708bf3cefa85da2cb4c51 | 590 passed in the earlier run |
| A, submission | 3986271f044d6c272bed287ec068ff431467d9fe | 607 passed |
| B, delegation | b4aca629fda9f31a8bef8d8fd7d42e509e1922cb | 603 passed |
| Local A plus B | tree 8f7d3d933c62eab3c3c00ff78711e433e779ac49 | 633 passed |

[Per-case results](regressions.csv) show the same focused test file overlaid on main and the previous branch, then run on the final branch. [Module results](suites.csv) cover 34 files in separate processes. The local merge contains the union of the two test sets. No Python skips or losses in these files. Sensitive-scan fixture parameters are replaced with row numbers. [Guard checks](mutations.csv) list failures when disabling one check at a time in disposable checkouts. The project scope check originally had redundant coverage for same-owner retries. A different-owner attempt exposed the gap and now fails when that check is removed.

Ruby 3.3.8 taskflow and transition-table passed on main, A, B and the local merge. The extra projectflow script stopped at “quick project did not sync task dir” on all four. Its fixture leaves AGENTTEAMS_CONTROLLER_URL unset and reports controller_upgrade_required. Later assertions in that script did not run. No live stack, full integration suite or CI run is claimed.

## Submission

[Main](cancel-AgentTeams.jsonl) · [Previous A](cancel-priorA.jsonl) · [Final A](cancel-cancel.jsonl)

One Worker submits a SUCCESS report for t1 in p1. The peer remains completed. The table counts calls that reported success and sent TASK_COMPLETED and SIG-COMPLETE. Each row has ten trials per column.

| Schedule | Main | Previous A | Final A |
|---|---:|---:|---:|
| Normal submission | 10 | 10 | 10 |
| One unrelated task conflict | 10 | 10 | 10 |
| Cancel before entry | 0 | 0 | 0 |
| Cancel both records just before the versioned task read | 10 | 0 | 0 |
| Cancel both records during the task PUT, forcing a 409 | 10 | 0 | 0 |
| Only the project is cancelled just before the task read | 10 | 10 | 0 |
| Only the project is cancelled just after the task PUT | 10 | 10 | 0 |

Final A returned illegal_transition and emitted SIG-MISMATCH on cancellation. When both records changed, it retained the task cancellation history and reason without adding a pending continuation. In the last two rows the project kept the cancellation and the task stayed in_progress or submitted respectively. The Worker did not issue a compensating write. Each of the four mid-call schedules had one earlier file message per trial on all revisions. The two records have separate commit points. A cancellation after the last check is outside this guarantee.

The focused tests also cover identical retries, the last project and task conflicts, a 403, read errors, retry exhaustion and the local copies. Failures out of 30 were 26 on main, 14 on previous A and zero on final A. Three continuation fixtures and two Ruby harnesses needed to expose the project they previously simulated writing. The first implementation at ce5922cf7dbbcb1e27a173f052610540e8c070b9 failed the two Ruby scripts before the fixture change. Their assertions are unchanged.

## Delegation

[Main](delegate-AgentTeams.jsonl) · [Previous B](delegate-priorB.jsonl) · [Final B](delegate-delegate.jsonl)

A Leader reassigns t1 from Alice to Bob and retries once. Each trial sends exactly one assignment and preserves the completed peer. Ten trials per schedule per revision produced the same result within each cell.

| Schedule | Main | Previous B | Final B |
|---|---|---|---|
| Healthy | Bob, extra task PUT | Bob, extra task PUT | Bob, no extra task PUT |
| One 503 on project PUT | Success twice, still Alice | Repaired to Bob | Repaired to Bob |
| Persistent 503 | Success twice, still Alice | Both calls retryable | Both calls retryable |
| 503 then peer title edit | No repair PUT | Preserved title, repaired to Bob | Same |
| 503 then project cancellation | No repair PUT | Kept cancellation | Same |
| 503 then title edit and task ACK | No repair PUT | Wrote assigned after ACK | Stopped before third PUT |
| 503 then title edit and task reassigned to Carol | No repair PUT | Wrote Bob over the old plan | Stopped before third PUT |

The final four schedules inject changes on project PUT 2 to force a 409. Main never reached this injection. On final B the last two schedules preserved the updated task in full, kept the peer edit and left the original project node alone. Stopping an obsolete repair does not project the newer actor's state. The task read and project write are separate operations. A task change after that read can still race the write.

Failures out of 26 focused cases were 26 on main, 13 on previous B and zero on final B. Main often failed at the first 503 before reaching later checks. These cases include delivery and transaction changes, removed records, malformed or local receipts, legacy receipt reuse, cross-project reassignment, a benign audit edit, cancellation records and late receipts. Legacy receipts lack a comparison base and cannot safely repair a plan.

## Reproduction

Run from this evidence checkout on Debian 13 x86_64 with Bash, CPython 3.12.14 and Ruby 3.3.8. Fetch the fork branches and their history first. Use a writable parent directory. The probe records cumulative write counts within each trial. A false probe result means the expected final invariant was not observed, including cases where main never reached the injection. Inspect the individual steps.

```bash
set -eu
python3 -m venv ../review-env
source ../review-env/bin/activate
python -m pip install pytest==9.2.0 PyYAML==6.0.5
d="$PWD/evidence/teamharness/review"
base=aa415de0b14010bd8bc21d69463ddf18d1fd4723
oldA=e8cab4e04d10e2396803858981774551b1293878
oldB=c05ca104c09d2a948bb708bf3cefa85da2cb4c51
a=3986271f044d6c272bed287ec068ff431467d9fe
b=b4aca629fda9f31a8bef8d8fd7d42e509e1922cb
for pair in base:$base priorA:$oldA priorB:$oldB A:$a B:$b both:$a; do
  git worktree add --detach "../review-${pair%:*}" "${pair#*:}"
done
git -C ../review-both merge --no-commit --no-ff "$b"
git -C ../review-both write-tree
for run in base:cancel priorA:cancel A:cancel base:delegate priorB:delegate B:delegate; do
  (cd "../review-${run%:*}" && python -B "$d/probe.py" "${run#*:}" 10) > "../${run/:/-}.jsonl"
done
for tree in base A B both; do
  (cd "../review-$tree" && bash "$d/../modules.sh")
done
f=plugins/tests/teamharness/test_pause_gate.py
for pair in A:$base A:$oldA A:$a B:$base B:$oldB B:$b; do
  name=${pair%:*}
  tree="../overlay-$name-${pair#*:}"
  git worktree add --detach "$tree" "${pair#*:}"
  cp "../review-$name/$f" "$tree/$f"
  (cd "$tree" && python -B -m pytest -q "$f" --tb=short \
    -k 'submit_cancellation_windows or assignment_project_retry or late_assignment_receipt') || echo "Inspect $tree"
done
```

Only the final A and B focused runs should be green. Each Python module and each focused comparison ran once per revision. The HTTP trials use separate temporary directories and serialize the injected events within each trial. Only sanitized outcomes are included.
