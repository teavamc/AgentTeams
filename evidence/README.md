# Reproduce three AgentTeams fixes

Each run starts from [8dbfe3b](https://github.com/agentscope-ai/AgentTeams/commit/8dbfe3b122478e4366db1fadc77ebbdf59e5cfac) and compares one patch in isolation. The drivers and measurements live on this separate branch. I used Linux x86_64, Python 3.12.14, pytest 9.2.0 and matrix-nio 0.26.0 for the QwenPaw binding. The experiments use local fixtures. No Controller, Matrix account or live storage service is required.

## Replay

Use a full clone so Git can resolve the pinned commits in [replay.sh](replay.sh). Start with a clean shell without AgentTeams settings.

```bash
git clone -b evidence/agentteams-completion https://github.com/teavamc/AgentTeams.git repro
cd repro
python -m venv .venv
source .venv/bin/activate
python -m pip install pytest==9.2.0 matrix-nio==0.26.0
bash evidence/replay.sh child
bash evidence/replay.sh projection
bash evidence/replay.sh deadline
```

The script prints the temporary directory containing each source tree, raw JSONL, pytest logs and JUnit XML. It runs the same probe on base and head. The middle test run copies just the changed test file to the baseline and expects pytest exit code 1. Check the failing case names against each directory's `red-vs-head.json`. The other two runs must pass.

| Experiment | Base | Base with new tests | Patched |
|---|---:|---:|---:|
| [Child acceptance](child/) | 357 passed | 358 passed, 6 failed | 364 passed |
| [Project completion](projection/) | 357 passed | 357 passed, 4 failed | 361 passed |
| [History timeout](deadline/) | 173 passed | 176 passed, 1 failed | 177 passed |

The first two rows use the same TeamHarness MCP suite. The third covers `tests/test_worker_matrix_*.py` and `tests/test_qwenpaw_control_notices.py`. No tests skipped in these runs. The results cover the named suites only. Each folder includes baseline and patched observations as JSONL and two comparisons of JUnit case IDs.
