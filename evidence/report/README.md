# Keep the final report consistent with the accepted main task

[Patch c5fbf35](https://github.com/teavamc/AgentTeams/commit/c5fbf3501a2640a4a631a1b47d7d5af4c278f40c) · [Setup](../README.md) · [Driver](probe.py) · [Baseline](base.jsonl) · [Patched](head.jsonl) · [Regression IDs](red-vs-head.json)

Run `bash evidence/replay.sh report`. The probe uses two isolated leader workspaces and invokes complete_task through MCP. A simulated conditional store checks each metadata version. The real filesync dry run selects the upload command. The driver models the effect of each write on a shared file and captures requester send calls.

1. Start from an in-progress main task with a completed child and its real result file. Pause A after it reads the current version.
2. Complete B fully, including its notice and receipt. Resume A with the obsolete version. Test ten report lengths from 1 to 4096 characters for A. B uses different content one character longer. The schedule is deterministic.
3. Inspect the final metadata summary, last stored result.md and notification. Repeat with the same report on both sides, cancellation winning before submission, an unavailable upload and a healthy single writer.

| Observation | 8dbfe3b | c5fbf35 |
|---|---:|---:|
| Races where B wins but the file contains A | 10/10 | 0/10 |
| Report uploads per conflicting race | 4 | 1 |
| Healthy single-writer uploads | 3 | 1 |
| Uploads when cancellation wins the initial version check | 1 | 0 |
| Notice calls with identical concurrent reports in this schedule | 2 | 1 |
| Notices during four consecutive failed uploads | 0 | 0 |

Previously the directory mirror could overwrite result.md before the conditional metadata write rejected A. The patch first commits the summary in the existing submitted transition. It uploads the matching file and verifies storage before completing. Receipt and plan updates no longer upload cached reports.

With the first upload interrupted, the patch leaves the main task submitted and withholds notification. A different report is rejected. An identical retry completes and sends one notice. This is a recoverable sequence of separate writes. It does not make object storage and metadata atomic, undo uploads already in flight, or test the separate Controller completion endpoint. The experiment uses simulated services and measures calls, with no live Matrix or object store.
