# Concurrent progress in the project timeline

Two callers report progress for the same in-flight assignment. The contract in [the transition design](https://github.com/agentscope-ai/AgentTeams/blob/aa415de0b14010bd8bc21d69463ddf18d1fd4723/docs/design/teamharness/task-transition-engine.md#L73-L90) calls for a history entry per report, with no task transition or notification. A client following the sequence cursor needs a distinct sequence for each note.

The [baseline](https://github.com/agentscope-ai/AgentTeams/commit/aa415de0b14010bd8bc21d69463ddf18d1fd4723) and [patch](https://github.com/teavamc/AgentTeams/commit/cc039afc3222401555e723b86d4deabf92ac142b) ran in separate checkouts on the same Linux x86_64 host. The Go handlers stayed at the baseline revision.

## Observations

Each cell counts trials missing B in the final project events. Both calls returned ok and synced in all 120 trials. Each row includes ten runs with empty history and ten starting with 50 entries. All requests completed.

|Order|Baseline|Patch|Conditional PUT outcomes on both|
|---|---:|---:|---|
|B finishes before A starts|0/20|0/20|success, success|
|B commits after A pulls and before A reads the ETag|20/20|0/20|success, success|
|B commits just before A sends its first PUT|20/20|0/20|success, conflict, success|

With 50 initial entries the baseline returned 51 to both writers in the two overlapping schedules. The timeline ended in A at 51. The patch kept B at 51 and A at 52. Empty histories showed the same difference at 1 and 2. The cap stayed at 50. Status and assignee stayed unchanged. The serial control gave A the current history before it computed its sequence and kept both reports on both revisions.

[Baseline trials](base.jsonl) and [patched trials](head.jsonl) include the revision, trial, schedule, starting length, returned sequences in completion order, write outcomes, event count, last two available events and final history counter. The schedule is forced to test the two windows. These counts cannot estimate incidence under production traffic.

## Reproduce

Use Bash, Git, Python 3.12.14, pytest 9.2.0, PyYAML 6.0.5, opentelemetry-api and opentelemetry-sdk 1.46.2, Ruby 3.3.8 and Go 1.26.10. Put the Python environment first on PATH. From a checkout of this evidence commit in the contributor fork, fetch the fix branch and create disposable worktrees.

```bash
D="$PWD/evidence/progress"
R=$(mktemp -d)
base=aa415de0b14010bd8bc21d69463ddf18d1fd4723
head=cc039afc3222401555e723b86d4deabf92ac142b
git fetch origin fix/rebase-task-progress
git worktree add --detach "$R/base" "$base"
git worktree add --detach "$R/red" "$base"
git worktree add --detach "$R/head" "$head"
git worktree add --detach "$R/go" "$base"
export PYTHONDONTWRITEBYTECODE=1 NO_PROXY=127.0.0.1,localhost GOMAXPROCS=4
export PROGRESS_PROBE="$D/controller.py"
cp "$D/progress_events_test.go" "$R/go/agentteams-controller/internal/server/"
for rev in base head; do
  (cd "$R/go/agentteams-controller" &&
    PROGRESS_TREE="$R/$rev" go test ./internal/server -run '^TestProgressEventsProbe$' -count=1 -v) >"$R/$rev.log" || exit 1
  grep '^{' "$R/$rev.log" >"$R/$rev.jsonl"
  wc -l "$R/$rev.jsonl"
done
```

[The Python driver](controller.py) enters the taskflow tool from two isolated workspaces. The filesync stand-in uses HTTP GET for task reads, supplies a fixed project and acknowledges ordinary file pushes locally. [The Go fixture](progress_events_test.go) injects test identities and uses an in-memory object store with the Controller task GET, conditional PUT and project events handlers on loopback. This checks actual HTTP conflicts and the event view. Authentication middleware, live object storage, Matrix, Kubernetes and deployed end-to-end behavior were outside the experiment.

## Regression boundary

Copy only the focused tests to the baseline. The red command is expected to fail. Compare the same cases on the patch, then run the module checks on clean trees.

```bash
file=plugins/tests/teamharness/test_task_meta_commit.py
cp "$R/head/$file" "$R/red/$file"
for rev in red head; do
  (cd "$R/$rev" && python -B -m pytest -q --tb=short "$file" -k test_progress_)
done
for rev in base head; do
  (cd "$R/$rev" && git submodule update --init --depth 1 qwenpaw &&
    bash "$D/modules.sh" "$R/$rev-results" &&
    ruby plugins/tests/teamharness/mcp/tools/test-taskflow.rb &&
    ruby plugins/tests/teamharness/mcp/tools/test-transition-table.rb)
done
```

- [Identical focused cases](regressions.csv) gave 26 failures and two passes on the baseline, then 28 passes on the patch. The first case expected history_seq 2 and saw 1. Both controls for equal notes in separate calls passed throughout.
- [Module results](modules.csv) cover 54 tracked TeamHarness Python test files, one pytest process per file. Baseline had 919 passes and patch had 947, including the 28 focused cases. Both had zero failures and the same ten skips. Five require the loop pause deployment, three require the pinned Hermes SDK and two require Bash 3.2. Both Ruby scripts exited zero on both revisions. The qwenpaw submodule was at 2ec4807e6f9682931ce39508cfb5f86757ac199f. CSVs replace unrelated parameter values with row numbers after comparing full case identifiers.
- [Guard checks](mutations.csv) record six independent changes in disposable copies of the patch. For each row replace the indicated snippet once under plugins/teamharness/mcp, run the focused command and discard the change. Every change caused at least two failures.
- [Separate merge check](combined.csv) used the patch plus #1936 at 3986271f044d6c272bed287ec068ff431467d9fe and #1937 at b4aca629fda9f31a8bef8d8fd7d42e509e1922cb in that order. Both applied cleanly, yielding tree bf0e2375bb902196c4a9d59b6dd9aa9f06b5ee78. Running the same per-file command for test_pause_gate, test_protocol_guard, test_task_meta_commit, test_transition_validation and test_worker_task_ownership gave 273 passes. The Ruby transition table passed too. This combination was only tested locally.

The tests check that the latest assignment, cancellation details, decision, checkpoint and unrelated fields survive. They cover ACK advancement, deletion, refusal, one or two conflicts, three exhausted attempts, a lost response, a later append and cancellation before verification. An unconfirmed write returns failure even if storage accepted it. Check the history before issuing a fresh request. Separate calls can legitimately repeat the same text. This change does not deduplicate client retries.
