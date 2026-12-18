# Replaying the AgentTeams handoff failures

All three fixes start at [8dbfe3b](https://github.com/agentscope-ai/AgentTeams/commit/8dbfe3b122478e4366db1fadc77ebbdf59e5cfac). This evidence branch keeps the drivers and raw observations outside the three patches. I ran them on Linux x86_64 with Python 3.12.14, pytest 9.2.0 and matrix-nio 0.26.0. The drivers use local temporary workspaces and controlled service responses. They need no account or live services.

Use a full clone of the fork and a clean shell with Python 3.12. Choose the relevant replay command or run all three.

```bash
git clone -b evidence/agentteams-handoffs https://github.com/teavamc/AgentTeams.git repro
cd repro
python -m venv .venv
source .venv/bin/activate
python -m pip install pytest==9.2.0 matrix-nio==0.26.0
bash evidence/replay.sh gap
bash evidence/replay.sh assignment
bash evidence/replay.sh report
```

[replay.sh](replay.sh) archives the exact revisions into separate temporary directories. It prints their location, runs each probe against both trees and saves the observations as JSONL. It then runs the original suite, the original implementation with the new regression tests, and the patched suite. The middle run expects pytest exit 1. Check its failures against each folder's `red-vs-head.json`. For the report case the existing helper test keeps its original keyword on base because the patch changes that private signature. The new public-API regression cases are identical across runs.

| Experiment | Original | Original with new tests | Patched |
|---|---:|---:|---:|
| [Quarantined timelines](gap/) | 173 passed | 174 passed, 3 failed | 177 passed |
| [Assignment retry](assignment/) | 357 passed | 359 passed, 2 failed | 361 passed |
| [Concurrent reports](report/) | 357 passed | 357 passed, 4 failed | 361 passed |

The first row covers the Worker Matrix Python tests and QwenPaw control notices. The other two rows cover the same TeamHarness MCP suite. No tests were skipped. The comparisons are independent and the totals overlap. A separate integration check applied the three patches together with PRs #1941 through #1946 to the same base. All 567 tests across the two suites passed in that combined tree. These are local results. Upstream CI and deployed services were outside the experiment.
