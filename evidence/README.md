# Replaying three Matrix polling failures

All three branches start at [8dbfe3b](https://github.com/agentscope-ai/AgentTeams/commit/8dbfe3b122478e4366db1fadc77ebbdf59e5cfac). I ran these comparisons on Linux x86_64 with Python 3.12.14, pytest 9.2.0, PyYAML 6.0.3 and matrix-nio 0.26.0. Each driver uses synthetic local data and controlled service responses. No Matrix account or running controller is needed.

Use a full clone and a Python 3.12 virtual environment. Choose one experiment or run all three.

```bash
git clone -b evidence/agentteams-matrix-polls https://github.com/teavamc/AgentTeams.git repro
cd repro
python -m venv .venv
source .venv/bin/activate
python -m pip install pytest==9.2.0 matrix-nio==0.26.0 PyYAML==6.0.3
bash evidence/replay.sh wire
bash evidence/replay.sh receipts
bash evidence/replay.sh prepare
```

[replay.sh](replay.sh) extracts the exact commits into new temporary directories. It prints the output location and runs the same probe against each revision. It then runs pytest on the original branch, on the original implementation with the head test file copied in, and on the patched branch. The middle run expects pytest exit 1. Compare the failing names with the recorded differences below each experiment. All XML files and logs stay local.

| Experiment | Original | Original with new tests | Patched |
|---|---:|---:|---:|
| [Ingest body limit](wire/) | 260 passed | 262 passed, 3 failed | 265 passed |
| [Receipt backlog](receipts/) | 260 passed | 260 passed, 1 failed | 261 passed |
| [History preparation](prepare/) | 260 passed | 260 passed, 6 failed | 266 passed |

All runs also passed 49 subtests. No skips or shared failures. The suites overlap and include Worker Matrix, task recovery and RPC, session receipts, group control and QwenPaw control notices. A separate local integration run combined these three patches with the nine preceding branches on the same base and included the TeamHarness MCP tests. It passed 666 tests and 49 subtests. The experiments cover Python worker behavior. Production performance, deployed services and upstream CI are outside their scope.
