# Automatic projects that create a room with no executable work

[Run instructions](../README.md) · [Driver](probe.py) · [Base trace](base.jsonl) · [Patched trace](head.jsonl) · [Test changes](base-vs-head.json) · [Regression IDs](red-vs-head.json)

Run `bash evidence/replay.sh cycles` to compare `8dbfe3b` with `b93a4a5`. The suite covers `plugins/tests/teamharness/mcp`.

The driver invokes automatic `start_project` for every ordering of each small graph. It checks the returned status, persisted plan, room calls, delegation targets and sync calls. For valid siblings it then calls `plan_dag` with an invalid dependency added to the previously ready leaf. These are distinct input orders, not independent production incidents.

| Graph | Orders | Starts accepted on base / patch | Rooms on base / patch | Delegations on base / patch |
|---|---:|---|---|---|
| Build waits on its parent | 2 | 2 / 0 | 2 / 0 | 0 / 0 |
| Build waits on review, review waits on build's parent | 6 | 6 / 0 | 6 / 0 | 0 / 0 |
| Build waits on its grandparent | 6 | 6 / 0 | 6 / 0 | 0 / 0 |
| Valid siblings, review waits on build | 6 | 6 / 6 | 6 / 6 | 6 / 6 |
| Ordinary two-node dependency cycle | 2 | 0 / 0 | 0 / 0 | 0 / 0 |

For all 14 mixed cycles the baseline persisted a plan and requested a room without delegating any task. The patch rejected all 14 before either side effect. The valid controls always delegated build alone. All six invalid replans overwrote the original plan on base. On the patch each preserved the exact bytes and issued zero sync calls.

This exercises the real project tool and temporary local files. The room, dispatch and shared storage boundaries are simulated. No Worker ran and no live Matrix room was created.
