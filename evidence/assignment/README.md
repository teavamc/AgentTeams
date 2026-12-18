# Keep a prepared child reachable after the final assignment write fails

[Patch d652edc](https://github.com/teavamc/AgentTeams/commit/d652edc76de5fb1e05be639467e01cf4d2909cf0) · [Setup](../README.md) · [Driver](probe.py) · [Baseline](base.jsonl) · [Patched](head.jsonl) · [Regression IDs](red-vs-head.json)

Run `bash evidence/replay.sh assignment`. The probe uses the MCP plan fixture with analysis-a followed by dev-a. It calls the public taskflow tool and keeps a separate simulated shared store. Each retry starts from a fresh workspace.

1. Start the plan. Allow preparation and notification. Reject the write that would persist the child's assigned state. On the original code the parent already tells automatic dispatch to skip this child.
2. Restore storage and issue five identical start_task retries. Repeat the whole case using five advance_task retries. Inspect the child and plan after each call, then ask the worker to acknowledge analysis-a.
3. Keep the failure active for six calls, then run healthy, parent-only failure and lost-response controls. A lost response means the child write reached storage but returned failure.

| Observation across the two retry routes | 8dbfe3b | d652edc |
|---|---:|---:|
| Successful retries with child still prepared after one failure | 10/10 | 0/10 |
| Worker ACKs after that transient failure | 0/2 | 2/2 |
| Successful retries with child still prepared during a persistent outage | 10/10 | 0/10 |
| Worker ACKs in the healthy, parent-only and lost-response controls | 6/6 | 6/6 |
| Distinct notification transaction IDs per scenario | 1 | 1 |

On the patch the transient case makes two delivery calls per route, and persistent failure makes six. Each reuses the same persisted transaction ID. The controls send once per route. Server-side deduplication is a transport contract. The stub measures calls and transaction identities only.

The child-first order applies to planned main-task nodes with the same assignee. Reassignment and standalone project ordering are preserved. The change prevents new split writes. Previously stranded assigned nodes still require an explicit delegation repair. The two writes remain separate.
