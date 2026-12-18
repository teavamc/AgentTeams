# Notification recovery after task deletion

[Baseline](https://github.com/agentscope-ai/AgentTeams/commit/aa415de0b14010bd8bc21d69463ddf18d1fd4723) and [patch](https://github.com/teavamc/AgentTeams/commit/2bd14ee13b039843663ce496e983d70c039d153d) ran on the same Linux amd64 machine with Go 1.26.10 and GOMAXPROCS=4.

## Workload and results

The [fixture](recovery_probe_test.go) creates a fresh handler with no team CRs and an in-memory object store. Populate the cache with completed tasks, scan twice, delete all those tasks and add 256 completed tasks under different keys. Scan once to see the replacements, then twice with no changes. The table shows metadata GETs per unchanged scan. All five trials at both replacement sizes produced the same counts on both unchanged scans.

|Old task count|Baseline|Patch|
|---:|---:|---:|
|0|0|0|
|3,840|0|0|
|3,841|1|0|
|4,095|255|0|
|4,096|256|0|
|4,097|256|0|

Each first scan of the replacements read all 256 on both revisions. At 32 KiB per object, 256 avoided reads correspond to 8 MiB of metadata bodies per unchanged scan. Both revisions read one object on the warm pass over 4,097 live tasks and never held more than 4,096 cache entries in the published map.

### Costs

At 4,096 old tasks, the first unchanged scan of the 32 KiB replacements took a median 57.787 ms (52.771–173.318) before and 10.825 ms (10.784–106.688) after. The next scan took 56.628 ms (50.713–58.607) and 11.060 ms (10.728–34.230). With small replacements the first unchanged median went from 438 µs (417–1,041) to 146 µs (135–237).

The patch builds a separate bounded map per scan. In the small-record run an unchanged live set of 4,096 cost a median 3,072,704 bytes allocated before and 3,400,752 after, about 320 KiB extra. Its median time was 8.079 ms (7.801–18.094) and 8.031 ms (7.932–8.920). Allocation deltas use process-wide Go TotalAlloc. Overlapping scans can hold multiple maps. In-memory listing computes ETags and timing includes local scheduling and GC. Object read counts are the primary comparison. These timings cannot predict network or production latency.

Raw scan rows include trial numbers, elapsed microseconds and allocation deltas. The two sizes refer to new records. Old records always use the small payload.

- Small records, [baseline](base-small.jsonl) and [patch](head-small.jsonl)
- 32 KiB records, [baseline](base-32k.jsonl) and [patch](head-32k.jsonl)

## Reproduce

Use Bash from this evidence commit in the contributor fork. The focused test overlay on the baseline is expected to fail.

```bash
D="$PWD/evidence/controller"
R=$(mktemp -d)
export GOMAXPROCS=4
base=aa415de0b14010bd8bc21d69463ddf18d1fd4723
head=2bd14ee13b039843663ce496e983d70c039d153d
git fetch origin fix/refresh-settled-tasks
git worktree add --detach "$R/base" "$base"
git worktree add --detach "$R/red" "$base"
git worktree add --detach "$R/head" "$head"
file=agentteams-controller/internal/server/task_notifications_cache_test.go
cp "$R/head/$file" "$R/red/$file"
for rev in red head; do
  (cd "$R/$rev/agentteams-controller" &&
    go test ./internal/server -count=1 -run '^TestRecovery(Reuses|Keeps)' -v)
done
for rev in base head; do
  (cd "$R/$rev/agentteams-controller" &&
    go test ./internal/server -count=1 -json > "$R/$rev.json" &&
    go test -race ./internal/server -run '^TestRecovery|^TestTaskSubmitNotification' -count=3 -json > "$R/$rev-race.json")
  cp "$D/recovery_probe_test.go" "$R/$rev/agentteams-controller/internal/server/"
done
for size in 0 1; do
  for rev in base head; do
    (cd "$R/$rev/agentteams-controller" &&
      LARGE=$size REV=$(git rev-parse HEAD) go test ./internal/server -run '^TestRecoverySlotProbe$' -count=5 -v) > "$R/$rev-$size.log"
    grep '^{' "$R/$rev-$size.log"
  done
done
```

## Regression checks

Both new top-level tests failed on the baseline. The first retained 500 live tasks across pages, replaced the rest and observed 256 extra GETs. The second covered a failed last page, cancellation and overlapping scans. Only the overlap control passed on the baseline. All cases passed after the change. The new tests also check a replacement becoming pending and later settling.

[Per-test results](tests.csv) cover 1,605 vs 1,607 passing top-level server tests and 15 identical skips, with zero failures. Race checks passed three runs of six vs eight top-level tests. Subtests are listed separately and excluded from those totals. Parameter values outside the focused tests were replaced with case numbers after comparing identifiers. The skipped checks require external Matrix, MinIO or S3 fixtures, a smoke endpoint, live tracing and model services or Docker. No live deployment was exercised.
