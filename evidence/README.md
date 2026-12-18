# Reproduce the three AgentTeams regressions

Each experiment compares [8dbfe3b](https://github.com/agentscope-ai/AgentTeams/commit/8dbfe3b122478e4366db1fadc77ebbdf59e5cfac) with one independent change. The evidence branch is separate from all three patches. Sources, test IDs and observations are available for [Matrix scheduling](fairness/), [report retries](reports/) and [project dependencies](cycles/).

## Run locally

Use a fresh, full clone of the fork so all four commits are available. I used Linux x86_64, Python 3.12.14 and pytest 9.2.0. No Controller, Matrix account or object store is required. Run in a shell without AgentTeams configuration.

```bash
git clone -b evidence/agentteams-retries https://github.com/teavamc/AgentTeams.git repro
cd repro
python -m venv .venv
source .venv/bin/activate
python -m pip install pytest==9.2.0
bash evidence/replay.sh fairness
bash evidence/replay.sh reports
bash evidence/replay.sh cycles
```

The [runner](replay.sh) extracts the pinned commits into new temporary directories. It runs the same driver against both implementations and leaves JSONL observations, pytest logs and JUnit XML in the printed directory. The Matrix experiment uses real sleeps and takes roughly two minutes. The clock values will vary.

| Source and tests | Matrix | Report | DAG |
|---|---:|---:|---:|
| Original implementation and tests | 169 passed | 357 passed | 357 passed |
| Original implementation with only the corresponding test file from the patch | 170 passed, 3 failed | 357 passed, 3 failed | 357 passed, 3 failed |
| Patched implementation and tests | 173 passed | 360 passed | 360 passed |

The middle run intentionally fails. Compare the failing IDs with the corresponding `red-vs-head.json`. The runner accepts pytest exit code 1 for that run and requires success for the baseline and patch. The two TeamHarness columns share a baseline suite. No tests were skipped. These checks cover the named Python suites only.
