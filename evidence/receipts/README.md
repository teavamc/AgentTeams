# A read receipt backlog delays live dispatch

I compared 8dbfe3b with [4b4b026](https://github.com/teavamc/AgentTeams/commit/4b4b0268a6ace8e8c6d3e977a7366d5438a90f21). From the [replay setup](../README.md), run `bash evidence/replay.sh receipts`.

[probe.py](probe.py) seeds a fresh SQLite outbox with 0, 10 or 50 undelivered reads and one unrelated received receipt. A stub controller accepts the ingest immediately and returns one pending item. Each Matrix PUT sleeps 100 ms and fails for two passes. The next two passes use an immediate successful response. I timed the return of WorkerMatrix.ingest separately from the end of each drain and waited for that drain before changing the transport.

| Read rows | Original return in ms, attempts 1 and 2 | Patched return in ms, attempts 1 and 2 | Patched drain in ms, attempts 1 and 2 |
|---|---:|---:|---:|
| 0 | 8.75, 0.49 | 9.77, 0.49 | 9.78, 0.49 |
| 10 | 1002.69, 1003.02 | 52.73, 50.94 | 1005.49, 1003.42 |
| 50 | 5010.48, 5014.30 | 50.86, 51.09 | 5010.81, 5010.75 |

All failed rows survived both passes. Once healthy, the 50-row case retried the same 50 transaction paths, left zero reads pending and made zero PUTs on the next pass. The unrelated received row stayed pending throughout. The regression test holds the first PUT open while a second worker object enqueues another read and verifies that one drain handles both.

Enqueue stays synchronous. The 50 ms join limits how long the initiating caller waits for the new drain. Database work and scheduling can add time. Network completion still costs about five seconds here. Coordination is per process and path. If a short-lived process exits, unconfirmed rows need a later drain. Timings are individual local observations with artificial PUT delays.

[Original data](base.jsonl) · [Patched data](head.jsonl) · [Suite changes](base-vs-head.json) · [Regression IDs](red-vs-head.json)
