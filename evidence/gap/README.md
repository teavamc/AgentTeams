# Restore the history window behind quarantined Matrix events

[Patch a803161](https://github.com/teavamc/AgentTeams/commit/a8031614e7e64647d6c7c5e052048619d39e0202) · [Setup](../README.md) · [Driver](probe.py) · [Baseline](base.jsonl) · [Patched](head.jsonl) · [Regression IDs](red-vs-head.json)

Run `bash evidence/replay.sh gap`. A room has a retained event `$before`. The homeserver holds a newer valid message `$missed` just outside the visible window. A live cursor can move forward while coverage of that interval disappears.

1. Supply a limited sync with a pagination token, then repeat with a fresh consumer reconnecting to the prior anchor. Vary the visible rows among malformed, encrypted, both, progress-only and malformed plus valid.
2. Return an older page containing `$missed` and `$before` only if the worker asks for it. Return empty incremental syncs on later polls. Each case runs five polls in its own state.
3. Compare the gaps submitted with the first cursor, history page requests and IDs offered to the backfill write. Repeat with ordinary incremental sync and with the required pagination token missing.

| Observation | 8dbfe3b | a803161 |
|---|---:|---:|
| Limited, quarantine only, missed message offered | 0/3 | 3/3 |
| Reconnect, quarantine only, missed message offered | 0/3 | 3/3 |
| Progress-only and mixed controls across those windows | 4/4 | 4/4 |
| Incremental cases that fetched history | 0/5 | 0/5 |
| Quarantine-only missing-token polls blocked before cursor commit | 0/15 | 15/15 |

All six affected windows fetched exactly one page each on the patch. The previous anchor stayed in place and the malformed and encrypted rows never entered accepted input. The patch lets the shared sync logic decide when an empty timeline requires a bridge. With no token the worker withholds the cursor because coverage cannot be established.

The driver runs RawWorkerSync and WorkerMatrix against a scripted homeserver and an in-memory Controller model. It checks what the worker sends for persistence. It does not measure actual inference, end-user delivery, or decryption.
