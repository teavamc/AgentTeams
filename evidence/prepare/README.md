# History lookups continue after the round expires

I compared 8dbfe3b with [8f51747](https://github.com/teavamc/AgentTeams/commit/8f51747d622aa02325385c7c5a67a8bd705a2d16). From the [replay setup](../README.md), run `bash evidence/replay.sh prepare`.

[probe.py](probe.py) runs three independent raw polls per mode concurrently, each with one gap, a 50-event page and a live item pending. Matrix responses, controller snapshots and commit acknowledgements are local fixtures. The real input preparation and Recovery request path issue batches of ten keys to a urllib double. It records each GET start relative to poll entry, the supplied timeout and the elapsed wall time. The slow fixture sleeps up to the supplied timeout. The late fixture always sleeps the full delay.

| Delay per batch | Median original poll in seconds | Median patched poll in seconds | GETs per poll before and after | Page commit calls per poll before and after |
|---|---:|---:|---:|---:|
| 20 ms | 0.1216 | 0.1226 | 5 to 5 | 1 to 1 |
| 2.6 s | 13.0224 | 10.0030 | 5 to 4 | 0 to 0 |
| 2.6 s ignoring timeout | 13.0207 | 10.4240 | 5 to 4 | 0 to 0 |

The first slow baseline poll starts a fifth GET at 10.4165 s. All five requests carry a 15 s timeout. On the patch the fourth has 2.1765 s left and no fifth request starts. The live item remains visible. Both slow cases report a timeout and leave the page uncommitted. A subsequent recovery round can try again.

The tests use a simulated monotonic clock to check the shrinking timeouts, a retry with its 250 ms delay, insufficient retry time, single-event fallback, late returns and restoration of the usual 15 s timeout outside history. The patch limits synchronous controller reads during raw preparation. A socket timeout cannot preempt a blocking callback or guarantee a wall-time ceiling for an entire poll. Other adapters, writes and snapshot reloads have separate timing behavior.

[Original data](base.jsonl) · [Patched data](head.jsonl) · [Suite changes](base-vs-head.json) · [Regression IDs](red-vs-head.json)
