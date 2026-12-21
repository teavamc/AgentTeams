# Worker diagnostics after a task interruption

[AgentTeams #1904](https://github.com/agentscope-ai/AgentTeams/issues/1904#issuecomment-7869112286) describes an interrupted `npm ci` at 2 GiB and recovery after a limit increase. The question for an operator is whether a Worker that looks healthy now has a recorded exit. The task page can answer that only while the runtime retains the record. A replacement Pod does not inherit the old Pod's history.

| Scope | Base | Tested |
|---|---|---|
| Controller | [a700aba](https://github.com/agentscope-ai/AgentTeams/commit/a700abae33553b5044b1a19a276f7c3b8c1a9cbf) | [01c2548](https://github.com/teavamc/AgentTeams/commit/01c254843be4dc2423ee0f9aeb4815c7d13aa7ed) |
| Dashboard | [7fd7e7f](https://github.com/agentteams-group/agentteams-dashboard/commit/7fd7e7f40a78b4201b63650455a9d9802673d93e) | [475c79f](https://github.com/teavamc/agentteams-dashboard/commit/475c79fb6915354950e13a6b817419bc0b9a84f1) |

## Controller experiment

Linux amd64, Go 1.26.10, Kubernetes 1.35.0 envtest API server and etcd. The [probe](worker_probe_test.go) creates the repository's Worker and Manager CRDs, one Worker and a Pod owned by its UID. It writes synthetic container statuses through the Kubernetes status subresource. The actual Controller HTTP mux uses an injected admin identity, its normal authorization middleware and a controller-runtime client. Each request must return 200 with `Cache-Control: no-store`. The response must identify `dev`, separate current and prior state, preserve the exact recorded exit code and timestamp when available, and report the configured byte limit only at the current level.

Twenty identical GETs per snapshot test repeatability. They represent four deterministic fixture states per revision. These counts do not measure OOM frequency or performance. No kubelet, production K3s deployment, real OOM, or task recovery was exercised.

| Injected state | Expected observation | Base | Head |
|---|---|---:|---:|
| 2 GiB, terminated | OOMKilled, 137, 2023-11-14 22:13:20 UTC | 0/20 | 20/20 |
| Same Pod, running | Previous OOMKilled, current running | 0/20 | 20/20 |
| Same exit code, reason Error | Error, no OOM attribution | 0/20 | 20/20 |
| New Pod UID, 8 GiB, running | 8 GiB current, no prior exit | 0/20 | 20/20 |

The base ignored `worker=dev` and returned the first component on the page each time. Compare the [base response](baseline-restarted.json), [restarted Worker](main-restarted.json), [137 control](main-control.json), [replacement](main-replacement.json) and [all 160 HTTP observations](http.csv). API response time is separate from the nullable usage sample time. Pod status supplies no usage sample. Neither runtime supplies a reliable historical limit here. An exit cannot establish which task caused it.

### Reproduce the API comparison

Clone this evidence revision as `evidence` in a clean directory. Run the following from its parent directory with Go, gh and git available. The test uses isolated local services and never targets a configured cluster.

```sh
git clone --branch feat/worker-exit-diagnostics https://github.com/teavamc/AgentTeams.git main
git -C main checkout --detach 01c254843be4dc2423ee0f9aeb4815c7d13aa7ed
git -C main worktree add --detach ../baseline a700abae33553b5044b1a19a276f7c3b8c1a9cbf
gh release download envtest-v1.35.0 -R kubernetes-sigs/controller-tools -p 'envtest-v1.35.0-linux-amd64.tar.gz*'
sed 's|  /|  |' envtest-v1.35.0-linux-amd64.tar.gz.sha512 | sha512sum -c - &&
  tar xf envtest-v1.35.0-linux-amd64.tar.gz
export KUBEBUILDER_ASSETS="$PWD/controller-tools/envtest"
root="$PWD"
for name in baseline main; do
  (
    cd "$name/agentteams-controller" || exit 1
    printf '{"Replace":{"%s/internal/server/worker_probe_test.go":"%s/evidence/worker_probe_test.go"}}\n' "$PWD" "$root" > "$root/$name.overlay.json"
    go test -overlay="$root/$name.overlay.json" -count=1 -run '^TestWorkerProbe$' -v ./internal/server
  )
done
```

The base is expected to fail the new contract. No product changes are needed on the base. To replay the narrower tests copy only `internal/server/monitoring_worker_test.go` and `internal/backend/docker_exit_test.go` from head into the corresponding clean base checkout under `agentteams-controller`. Run from that module in each checkout.

```sh
go test -count=1 -run '^TestMonitoring(Worker|Docker)Exit$' ./internal/server ./internal/backend
go test -count=20 -run '^TestMonitoring(Worker|Docker)Exit$' ./internal/server ./internal/backend
go test -race -count=5 -run Monitoring ./internal/server ./internal/backend
go test -count=1 ./internal/server ./internal/backend ./cmd/agt
```

- [Focused cases](go-tests.csv) use a fake Kubernetes client and HTTP Docker fixtures. The base passed 2/21 in one run. Head passed 420/420 over 20 runs. The unchanged controls cover the generic monitoring list and the running Docker sample. Tests count Pod reads, reject stale ownership and ambiguous aliases, and ignore sidecar exits. Docker inspect has no guaranteed prior exit for a running container.
- Head monitoring race run passed 45 top-level invocations across five repetitions. The three-package suite passed 1,920 top-level tests on the clean base and 1,922 on head. The same 17 tests were skipped on each revision. See [skip names](skipped.txt). Counts exclude nested tests.

## Dashboard experiment

The [render harness](render.cjs) bundles the actual task detail page, its dependencies and application CSS. The before bundle substitutes the original page from 7fd7e7f. Both use the same synthetic blocked task, admin level 3, locale, viewport and theme. The [browser test](screens.py) replays the saved Controller snapshots at the Dashboard HTTP boundary. The proxy is exercised separately by Vitest. This isolates rendering from deployment, login and upstream availability.

| Before opening the feature on the base | After clicking Worker 运行诊断 on head |
|---|---|
| ![Base task detail shows the blocked task with no exit record](before-390.png) | ![The running Worker has a previous OOMKilled record and the current limit is separately labelled](after-390.png) |

| Refresh with an Error exit | Refresh after Pod replacement |
|---|---|
| ![Exit 137 with reason Error is not shown as OOMKilled](control-390.png) | ![The replacement Pod shows 8 GiB with no previous exit](replacement-390.png) |

Desktop screenshots at 960 px cover [before](before-960.png), [after](after-960.png), [Error](control-960.png) and [replacement](replacement-960.png). At both widths, opening the page made zero monitoring requests. Opening diagnostics made one, each manual refresh added one, and the page remained within the viewport. See [browser observations](browser.csv).

### Reproduce the UI checks

Linux, Node 24.22.3, Vitest 5.0.2, Python Playwright 1.62.0 and Chromium 156.0.8078.79 at `/usr/bin/chromium`. Use the same parent directory as above. The screenshot command writes to the local evidence checkout.

```sh
git clone --branch feat/task-worker-diagnostics https://github.com/teavamc/agentteams-dashboard.git dashboard
cd dashboard
git checkout --detach 475c79fb6915354950e13a6b817419bc0b9a84f1
npm ci --ignore-scripts --no-audit --no-fund
npm test -- task-worker-diagnostics monitoring/route.test.ts
npm run typecheck
npm run lint
npm run lint:tone
npm test -- --maxWorkers=3
npm test -- --maxWorkers=4 --testTimeout=15000
node ../evidence/render.cjs
cd ..
python evidence/screens.py
```

The [two focused files](dashboard-tests.csv) on the base, with no production changes, passed 4/13. Copy only `src/components/dashboard/sections/task-worker-diagnostics.test.tsx` and `src/app/api/agentteams/monitoring/route.test.ts` from head to a clean base checkout and repeat the focused Vitest command to see the failures. Head passed 13/13, including denied users, no assignment, old or ambiguous responses, reassignment while pending, retry after failure, and sample timestamps. Type checking and typography passed. ESLint reported zero errors and three existing warnings. The separate tone scan failed with the same 24 matches on both revisions. No new hits occurred.

[Full Vitest results](vitest.csv) cover 542 files. The first run with three workers passed 5,380/5,381. An unrelated sglang-models route test timed out after five seconds. Running that file separately reproduced the timeout on the original and patched revisions. With a 15-second test timeout both revisions passed that file (9/9). A complete head rerun with four workers and the 15-second timeout passed 5,381/5,381. No repository timeout or test settings changed.
