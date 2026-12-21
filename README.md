# Retry one running node in a five-step plan

[AgentTeams #1927](https://github.com/agentscope-ai/AgentTeams/issues/1927) asks for a way to stop or rerun a stuck testing node. This implements the rerun option. The report does not establish what stalled the worker. These experiments leave it running deliberately.

The three accepted inputs are valuable work. Cancelling the main task also ends unfinished steps, and retrying delivery cannot replace an execution that already started. An administrator can now retire just `testing`. The next step waits for its replacement. A previously launched process can still run and create external effects. Verify that repeating the operation is safe before using this action.

| Source | Upstream main | Tested change |
|---|---|---|
| Controller | [a700aba](https://github.com/agentscope-ai/AgentTeams/commit/a700abae33553b5044b1a19a276f7c3b8c1a9cbf) | [b51d444](https://github.com/teavamc/AgentTeams/commit/b51d4448f5c2b8b6ea84ab3501bd2f02cba21d2d) |
| Dashboard | [7fd7e7f](https://github.com/agentteams-group/agentteams-dashboard/commit/7fd7e7f40a78b4201b63650455a9d9802673d93e) | [82e3f4c](https://github.com/teavamc/agentteams-dashboard/commit/82e3f4cdb1df167c40d8bbf0a074be1fd5296660) |

## What changed

1. Start `analysis → {development, test_design} → testing → review`. Complete the first three steps and begin `testing` with execution generation 1. Leave its worker without a submission.
2. Read the main and child metadata. As an admin, POST twice to `/api/v1/tasks/{testing-id}/retry-execution?team=alpha` with `{"mainTaskId":"main","generation":1,"reason":"test run stalled"}`.
3. Compare the receipts, node IDs, status of the old child, and upstream submission IDs. Check that the plan still has five current entries.

| Loopback Controller HTTP, 20 fresh plans per build | Before | After |
|---|---:|---:|
| First request and identical replay | 20 pairs of 404 | 20 pairs of 200 with identical receipts |
| Exactly one archived attempt and a new testing ID | 0/20 | 20/20 |
| Original testing ID remains in_progress | 20/20 | 0/20 |
| Same three upstream submission IDs | 60/60 | 60/60 |
| Plan retains five current nodes | 20/20 | 20/20 |

[Trial rows](http.csv) · [Probe](retry_probe_test.go) · [Before](before.json) · [Running child](node.json) · [Receipt](receipt.json) · [After](after.json) · [New child](replacement.json)

A 404 here establishes that the old build lacks this operation. The repeated trials measure deterministic state transitions, not the frequency of production stalls. The probe uses a local TCP server with the Controller router and middleware. It uses test identities, in-memory object storage, Kubernetes and Matrix test doubles, and synthetic execution claims. No external tool, live model or production cluster was run.

## Correctness and recovery

[Controller test cases](go-tests.csv) · [Totals](go-summary.csv) · [Suite cases](suite-cases.csv) · [UI cases](dashboard-tests.csv) · [Browser observations](browser.csv)

* With only the regression test copied onto the base, 20 of 21 leaf cases fail. The wrong-team control also expects 404 and passes on both builds. All 21 cases pass in each of 20 runs on the change (420/420).
* The topology test exercises a plan with a room overview. No Leader review is queued for the admin action. A late submission returns 409. The replacement starts through Begin, publishes an artifact and submits. The review node receives exactly the new submission. The probe above stops before the replacement starts.
* Inject a winning submission, main cancellation or second retry just before the conditional child write. Each losing retry returns 409. A separate test interrupts the main write after the child revision commits. The API returns 202 pending, recovery projects one attempt, the unchanged request returns 200 and a different reason returns 409.
* An independent active sibling stays byte-identical and a replacement requiring human approval stays submitted until reviewed. Tests also cover role and plan mismatches, stale generation, activated consumers, unresolved operations, pending results and terminal states.
* Server + CLI suites, counting leaf cases only, pass 2,709 on base and 2,730 on head with the same 15 skipped. Five race-enabled runs cover retry, amendments and main cancellation (155 leaf passes).
* Identical UI tests on the base pass 11 negative controls and fail four interactions at the missing action. Head passes 15/15, plus both route tests. Focused suite 43/43. Full Vitest run 5,388/5,388 with four workers and a 15 s per-test timeout. Typecheck passed. Lint has zero errors and three pre-existing warnings. The separate tone check still reports the same 24 existing findings.

## Dashboard comparison

Log in as an administrator, open the main task, select 拓扑图 and click `testing`. Before, the overview shows a running task without a retry action. After, select 重新执行. Confirm stays disabled until a reason is entered. After confirmation, select `testing` again and compare the assigned ID. Accepted work remains at 3/5 and `review` still waits. A ready receipt indicates plan reconciliation, without guaranteeing worker progress.

| Before | After |
|---|---|
| ![Selected testing with no retry](before-1440.png) | ![Selected testing with retry](after-1440.png) |
| ![Confirm with a reason](confirm-1440.png) | ![Replacement assigned](replaced-1440.png) |

[390 px before](before-390.png) · [After](after-390.png) · [Confirmation](confirm-390.png) · [Replacement](replaced-390.png)

Chromium rendered the actual TaskDetailPage and CSS with an admin store. The before bundle substitutes the base page. Playwright intercepts API requests and returns sanitized Controller captures. Each viewport issued zero retry POSTs before confirmation and one after. The route tests mock the proxy. This is a contract replay, with no live Dashboard-to-cluster session.

## Reproduce locally

Linux amd64, Go 1.26.10, Node 24.22.3, npm 11.19.1, Python Playwright 1.62.0, Chromium 156.0.8078.79 at `/usr/bin/chromium` and Chinese fonts. Start in an empty directory. To use the exact evidence snapshot, download the archive for the commit in this report's URL and extract it as `evidence/`, or use the evidence branch below.

```sh
git clone --single-branch -b evidence/retry-execution-1927 https://github.com/teavamc/AgentTeams.git evidence
git clone --single-branch -b feat/retry-running-execution https://github.com/teavamc/AgentTeams.git main
git -C main checkout --detach b51d4448f5c2b8b6ea84ab3501bd2f02cba21d2d
git -C main worktree add --detach ../base a700abae33553b5044b1a19a276f7c3b8c1a9cbf
export GOMAXPROCS=4
(cd base/agentteams-controller && go test -count=1 ./internal/server ./cmd/agt)
testfile=agentteams-controller/internal/server/task_retry_execution_test.go
cp "main/$testfile" "base/$testfile"
# Expected failure on base
(cd base/agentteams-controller && go test -count=1 -run '^TestRetryExecution' ./internal/server)
bash evidence/run.sh base main
grep 'row ' base-results/log main-results/log
(cd main/agentteams-controller && go test -run '^TestRetryExecution' -count=20 ./internal/server)
(cd main/agentteams-controller && go test -count=1 ./internal/server ./cmd/agt)
(cd main/agentteams-controller && go test -race -count=5 -run '^Test(RetryExecution|MainCancellation|AmendmentBegin|LeaderAmendsRunningNode)' ./internal/server)
```

The [runner](run.sh) adds a temporary Go overlay. The copied test file supplies helpers on both revisions. Add `-json` to count pass, fail and skip events by test name, excluding package events and parents with subtests.

```sh
git clone --single-branch -b feat/retry-running-task-node https://github.com/teavamc/agentteams-dashboard.git dashboard
git -C dashboard checkout --detach 82e3f4cdb1df167c40d8bbf0a074be1fd5296660
git -C dashboard worktree add --detach ../dashbase 7fd7e7f40a78b4201b63650455a9d9802673d93e
for dir in dashboard dashbase; do (cd "$dir" && npm ci --ignore-scripts --no-audit --no-fund); done
testfile=src/components/dashboard/sections/task-execution-retry.test.tsx
cp "dashboard/$testfile" "dashbase/$testfile"
# Expected four missing-action failures
(cd dashbase && npm test -- task-execution-retry.test.tsx --testTimeout=15000)
cd dashboard
npm test -- task-execution-retry.test.tsx retry-execution/route.test.ts tasks-section.test.tsx
npm run typecheck
npm run lint
npm test -- --maxWorkers=4 --testTimeout=15000
node ../evidence/render.cjs
cd ..
# Optional after running the Go probe, to regenerate the sanitized JSON
python3 evidence/scrub.py
python3 evidence/screens.py
```

Compare `npm run lint:tone` on both checkouts separately. The captured results are local checks only. Suite rows use the file and one-based assertion position for Dashboard to omit rendered test inputs. HTTP fixtures retain the fields used to display the plan, with unrelated metadata removed by the included scrub script.
