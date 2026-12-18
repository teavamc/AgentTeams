# When can a caller trust project completion?

[Reproduction setup](../README.md) · [Patch beb8e31](https://github.com/teavamc/AgentTeams/compare/8dbfe3b...beb8e31) · [Base observations](base.jsonl) · [Patched observations](head.jsonl) · [Regression IDs](red-vs-head.json)

Run `bash evidence/replay.sh projection`. The [driver](probe.py) invokes the real MCP taskflow with [temporary files](../common.py). A separate in-memory project acts as the remote record. The project sync hook copies the local file only on success. A successful local write alone cannot change the measured remote state.

1. Start with one accepted child and a main task listed as in progress in project p. Complete it with report `Ready`. Let both main sync calls and the requester send succeed.
2. Make the project write return false or raise OSError. Record what the caller sees and what the project still shows.
3. Repeat the identical request. Allow the next write, remove the local project file before retrying, or keep failing for ten total calls. Each JSONL row shows cumulative call counts within its case.

| Project behavior | Caller on base | Caller on patch | Final remote state, base / patch |
|---|---|---|---|
| Healthy twice | ok, ok | ok, ok | completed / completed |
| False once | ok, ok | retry, ok | completed / completed |
| OSError once | exception, ok | retry, ok | completed / completed |
| False once, local cache removed | ok, ok | retry, ok | in_progress / completed |
| False ten times | 10 successes | 10 retryable failures | in_progress / in_progress |

During persistent failure, both versions attempted ten project updates and sent one notice. Main sync calls fell from 20 to 2. The patched response exposes the completed main task and failed project update independently. The caller must retry. The patch reuses an existing completion receipt only for the same verified report. The regression test also rejects an altered report and compares the main file byte for byte across retries.

These are explicit client calls with simulated storage failures. The experiment measures method calls, not physical disk writes or network retries. No background repair or automatic retry is introduced.
