# Can an old report close a task after its child returns to revision?

[Reproduction setup](../README.md) · [Patch ead2247](https://github.com/teavamc/AgentTeams/commit/ead2247277ef4a551071d8b9188b42c8bee22198) · [Base observations](base.jsonl) · [Patched observations](head.jsonl) · [Failing assertions by case](red-vs-head.json)

Run `bash evidence/replay.sh child`. The [driver](probe.py) uses the [shared fixture](../common.py) to invoke taskflow through `server.call_tool`. Files and lifecycle logic are real. Hooks stand in for task pulls, synchronization and requester delivery.

1. Create an active main task with one or six completed children. Leave a local result.md for each child.
2. Call complete_task with a nonblank final report. On the first read the target child belongs to this main task and has an accepted submission.
3. Change just that child as the artifact check pulls it again. Repeat once at each possible position in a new workspace. Record the parent file, sync calls, report presence and sends.

| Change at the second pull | Base completions | Patched completions |
|---|---:|---:|
| Status becomes revision | 7/7 | 0/7 |
| Status becomes cancelled | 7/7 | 0/7 |
| Parent changes | 7/7 | 0/7 |
| Submission ID changes | 7/7 | 0/7 |
| Implicit report path becomes explicit, same existing file | 7/7 | 0/7 |
| Metadata disappears, old file remains | 7/7 | 0/7 |
| Progress changes only | 7/7 | 7/7 |
| Unchanged | 7/7 | 7/7 |
| Revision visible on the first pull instead | 0/7 | 0/7 |

In the first six rows the baseline wrote 42 main reports, requested 84 main syncs and sent 42 completion notices. The patch left all 42 parents in progress with zero reports, syncs or sends. The report-path case deliberately requires the descriptor to remain stable for one attempt even if the effective file is identical. A fresh attempt can validate the new descriptor.

The acceptance check and artifact check used different reads. The patch compares the acceptance and artifact fields on the second read before trusting a file. It preserves standalone project behavior. This deterministic schedule tests changes visible at that read. It cannot exclude later writes or estimate production race frequency.
