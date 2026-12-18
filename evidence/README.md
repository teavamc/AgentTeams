# Leader acceptance and project cancellation

I ran the same six schedules ten times each against `bc66b6bd` and `1f425ae0` on Linux amd64 with Python 3.12.14 and Go 1.26.10. The [baseline](before.jsonl) and [patched](after.jsonl) records contain the ordered HTTP outcomes, result fields and the stored status and history after the Leader returns. Every repetition of a given schedule produced the same record on that revision. The counts measure outcomes at a forced interleaving, not the probability of a race in production.

## Replay

Use a fresh clone of the fork with both branches available. The scripts use Bash, curl, tar, Git, Python, Go and a local MinIO binary. I built MinIO from upstream release `RELEASE.2025-09-07T16-13-09Z` at `07c3a429bfed`. To use the same build, run these commands from the repository root.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install pytest==9.2.0 minio==7.2.20 typing_extensions PyYAML
src=$(go mod download -json github.com/minio/minio@v0.0.0-20250907161309-07c3a429bfed | python -c 'import json,sys; print(json.load(sys.stdin)["Dir"])')
(cd "$src" && go build -buildvcs=false -o "$VIRTUAL_ENV/bin/minio" .)
bash evidence/replay.sh
```

The replay exports each pinned revision into its own temporary directory, starts a fresh loopback MinIO instance, mounts the test driver with Go's test overlay and compares all 120 records with the checked-in output. A mismatch exits nonzero. The MinIO data and temporary checkouts are discarded on exit.

## What the probe exercises

The Python driver creates a synthetic submitted result with the existing continuation fixture. It calls `projectflow.accept_task_result` as Leader for that submission. The production Python metadata clients send HTTP PUTs. A loopback Go test server runs the Controller's `CancelTask`, `PutProjectMeta` and `PutTaskMeta` handlers and production MinIO client. The test injects caller identities, uses a fake Kubernetes team lookup and uses the Python MinIO SDK in place of the mc filesync CLI. It does not exercise Kubernetes reconciliation, authentication middleware, Matrix delivery or a deployed cluster.

| Schedule | Operation |
| --- | --- |
| normal | Accept without cancellation. |
| before | Cancel before the Leader pulls the project. |
| snapshot | Cancel after the Leader stages acceptance but before the first versioned project read. |
| conflict | Cancel between the versioned read and the first project PUT. |
| split | Use the same timing as conflict and inject one storage error in the task write. Read both objects before retrying the identical cancel request. The retry response is recorded separately. A 200 also requires both objects to be cancelled. |
| last | Change the title on attempts one and two, then cancel before the final PUT. |

The split case shows why the project decision matters even if the task still says submitted. The baseline retry returned 409 because acceptance had already marked the project node completed. The patched retry returned 200 and both records converged. In the last case the baseline preserved the decision but returned a retryable failure with `accepted=true`. The patch returns the terminal cancellation error.

## Regression tests

I applied only the new test file diff to the baseline and ran the [same 16 files](suites.txt) separately on each revision. The [JUnit comparison](pytest-comparison.json) lists the five cases that changed. The seven new cases include a loop task, a recoverable unrelated conflict and retry exhaustion. The HTTP probe uses a DAG.

```bash
# In each checkout with the project's Python test dependencies installed
export PYTHONPATH="$PWD/shared/lib"
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
while read -r suite; do
    python -m pytest -q -p no:cacheprovider "$suite"
done < /path/to/evidence/suites.txt
(cd agentteams-controller && go test -count=1 ./internal/server -run '^(TestCancelTask|TestPutProjectMeta|TestPutTaskMeta|TestMainCancellation)')
```
