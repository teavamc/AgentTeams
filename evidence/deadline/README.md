# How much work follows a Matrix history timeout?

[Reproduction setup](../README.md) · [Patch 657a8e8](https://github.com/teavamc/AgentTeams/commit/657a8e88baece2a17a4a051a399e8ca8079fafd6) · [Base trials](base.jsonl) · [Patched trials](head.jsonl) · [Regression IDs](red-vs-head.json)

Run `bash evidence/replay.sh deadline`. The [driver](probe.py) times RawWorkerSync.poll and ManagedNioSync.poll with a monotonic clock. Each revision runs 18 independent polls concurrently, three per binding and scenario. The transport and state backend use real sleeps with scripted durations. The raw client honors the remaining request timeout. QwenPaw awaits a cancellable page fetch. Its dispatch hook records the supplied snapshot.

1. Give each of two rooms one gap. The first page takes 6 s. The second needs another 6 s but only about 4 s remain in the 10 s history round.
2. Make each state load after the second request starts take 3 s. Return a pending live item absent from the original snapshot. Record each refresh start, page commit count and elapsed poll time.
3. Repeat with immediate state reads. Then let page two succeed in 1 s and keep the 3 s state read. Compare medians in seconds.

| Binding | Scenario | Base | Patched | Refreshes per poll, base / patch | Page commits on both |
|---|---|---:|---:|---:|---:|
| Raw | Timeout | 16.0056 | 13.0102 | 2 / 1 | 1 |
| QwenPaw | Timeout | 16.0221 | 13.0221 | 2 / 1 | 1 |
| Raw | Immediate reads | 10.0037 | 10.0051 | 2 / 1 | 1 |
| QwenPaw | Immediate reads | 10.0219 | 10.0197 | 2 / 1 | 1 |
| Raw | Both pages succeed | 10.0267 | 10.0280 | 1 / 1 | 2 |
| QwenPaw | Both pages succeed | 10.0190 | 10.0192 | 1 / 1 | 2 |

The error handler already loads state to check the worker identity. When the round has expired, the caller can use that snapshot immediately. Every poll saw the fresh pending item. The mandatory read still takes time, so 10 s bounds history work rather than total poll duration. Timings vary with scheduling and storage delay. No live homeserver, Controller or end-to-end delivery latency was measured.

The pytest regression uses a simulated clock to check the read count exactly. It also verifies successful pagination and aborts on a replaced worker or an unavailable state read.
