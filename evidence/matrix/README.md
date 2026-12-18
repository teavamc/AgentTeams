# Matrix history round budget

[Baseline](https://github.com/agentscope-ai/AgentTeams/commit/aa415de0b14010bd8bc21d69463ddf18d1fd4723) and [patch](https://github.com/teavamc/AgentTeams/commit/737196bd02d4613955fcd070bdb1e27d9251fcad) ran on Linux x86_64 with Python 3.12.14. The round allows ten seconds and each native page allows at most eight.

## Two rooms, one page each

The [driver](rounds.py) times the shared asynchronous history path and RawWorkerSync.poll with the same scripted delays. Both use the production scheduler, real clocks and simulated Matrix responses and storage. The raw client sleeps up to the timeout the adapter supplies. Each row gives the median and full range in seconds for three independent first rounds. Every trial starts with fresh gaps. A separate immediate follow-up clears pending work with zero simulated delay.

|Path|First + second delay|Baseline|Patch|
|---|---|---|---|
|async|6 + 1|7.0277 (7.0124–7.0282)|7.0234 (7.0218–7.0295)|
|async|6 + 6|12.0266 (12.0126–12.0411)|10.0125 (10.0067–10.0233)|
|async|6 + 9|14.0437 (14.0257–14.0616)|10.0170 (10.0057–10.0348)|
|raw|6 + 1|7.0283 (7.0092–7.0488)|7.0200 (7.0187–7.0418)|
|raw|6 + 6|12.0221 (12.0090–12.0399)|10.0124 (10.0016–10.0219)|
|raw|6 + 9|14.0392 (14.0223–14.0459)|10.0156 (10.0021–10.0219)|

With 6 + 6 the baseline accepted the late page. With 6 + 9 it waited for the full eight-second page timeout. Both slow cases now defer only the second page. The first page commits, the second cursor stays intact, and all 12 deferred pages complete in the follow-up without duplicating the first. Both 6 + 1 controls still commit both pages in the first round on both revisions.

The deadline limits new work. An in-flight commit can finish after it. State reads, executor shutdown, non-cooperative clients, synchronous decoding and event-loop scheduling can add time. These measurements do not establish a hard wall-clock limit or live message delivery latency. No real homeserver, encryption stack or deployed Controller was used for timing.

- Shared async path, [baseline](base-async.jsonl) and [patch](head-async.jsonl)
- Blocking raw adapter, [baseline](base-raw.jsonl) and [patch](head-raw.jsonl)

## Reproduce

Use Bash from this evidence commit in the contributor fork. The timing probe needs only Python and the checkout. The focused baseline with the new tests is expected to fail.

```bash
D="$PWD/evidence/matrix"
R=$(mktemp -d)
base=aa415de0b14010bd8bc21d69463ddf18d1fd4723
head=737196bd02d4613955fcd070bdb1e27d9251fcad
git fetch origin fix/matrix-round-budget
git worktree add --detach "$R/base" "$base"
git worktree add --detach "$R/red" "$base"
git worktree add --detach "$R/head" "$head"
for rev in base head; do
  for mode in async raw; do
    (cd "$R/$rev" && python -B "$D/rounds.py" "$mode") > "$R/$rev-$mode.jsonl" &
  done
done
wait
cp "$R/head"/tests/test_worker_matrix_{history,raw}.py "$R/red/tests/"
for rev in red head; do
  (cd "$R/$rev" && python -B -m pytest -q tests/test_worker_matrix_{history,raw}.py -k 'test_round_ or test_raw_history_request')
done
```

Use pytest 9.2.0 for the focused checks. For the broader tests use an isolated Python environment. Both checkouts pin qwenpaw at 2ec4807e6f9682931ce39508cfb5f86757ac199f, with the qwenpaw 2.2.2.post1 dependency. A preliminary run lacked the adapter dependencies. The reported comparison uses the complete environment on both revisions.

```bash
for rev in base head; do
  git -C "$R/$rev" submodule update --init --depth 1 qwenpaw
done
python -m pip install "$R/base/qwenpaw" pytest==9.2.0 pytest-asyncio==1.5.0 matrix-nio==0.26.0
for rev in base head; do
  (cd "$R/$rev" &&
    export PYTHONPATH="$PWD/shared/lib" AGENTTEAMS_CORE_SOURCE="$PWD" NO_PROXY=127.0.0.1,localhost &&
    python -B -m pytest -q tests/test_worker_matrix*.py tests/test_worker_sessions.py tests/test_worker_handoff.py tests/test_group_control.py &&
    python -B -m pytest -q plugins/tests/agentteams-matrix/test_qwenpaw_task_recovery.py &&
    python -B -m pytest -q plugins/tests/agentteams-matrix/test_qwenpaw_reload_delivery.py)
done
```

## Regression boundary

[Case results](tests.csv) show five failures and one pass on the baseline with the new cases, then six passes. The raw request got eight seconds with only four left. The shared helper also allowed late fetch or classification results to start a write. The conflict reload control preserved the newer live cursor and prevented retry after expiry on both revisions. The tests cover rotation to an unvisited room and giving a repeatedly truncated last gap a full turn.

The Worker suite passed 188 vs 194 cases. The QwenPaw task recovery and reload suites passed 72 and 10 respectively on both revisions. Zero failures or skips in the final comparison. The six focused cases are included in the 194. Unrelated parameters were replaced by case numbers after comparing full test identifiers.
