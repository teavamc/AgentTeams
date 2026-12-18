"""Measure pending work visibility separately from read-receipt completion."""
import json
from pathlib import Path
import tempfile
import threading
import time
from unittest.mock import Mock

from pytest import MonkeyPatch
from agentteams_receipts import Receipts
from group_matrix import GroupRun
import worker_matrix_state
from worker_matrix_state import WorkerMatrix

assert Path(worker_matrix_state.__file__).resolve().is_relative_to(Path.cwd())
runtime = "deepseek-harness"
start = dict(instance_id="i", runtime=runtime, process_id="p")
snapshot = dict(instance_id="i", runtime=runtime, etag="e", input_batch=True,
                state=dict(active_start=start, pending=[], consumers={}, rooms={}))


def measure(count):
    with tempfile.TemporaryDirectory() as d, MonkeyPatch.context() as mp:
        cfg = Path(d) / "runtime.yaml"
        cfg.write_text(json.dumps(dict(member=dict(matrixUserId="@w:test"))))
        mp.setenv("TEAMHARNESS_RUNTIME_CONFIG", str(cfg))
        mp.setenv("AGENTTEAMS_WORKER_HOME", d)
        out = Receipts(d)
        for i in range(count):
            out.enqueue("!r:test", f"${i}", "read")
        out.enqueue("!r:test", "$other", "received")
        calls = []

        def request(method, path, *args):
            assert method == "PUT"
            calls.append(path)
            if not recovered:
                time.sleep(0.1)
                raise TimeoutError

        mp.setattr(GroupRun, "_matrix_request", staticmethod(request))
        recovery = Mock(process="p")
        recovery.request.return_value = {"state": {**snapshot["state"], "pending": ["live"]}}
        matrix = WorkerMatrix(runtime, recovery=recovery)
        for attempt, recovered in enumerate([False, False, True, True], 1):
            calls.clear()
            t = time.perf_counter()
            pending = matrix.ingest(snapshot, None, [])["state"]["pending"]
            elapsed = time.perf_counter() - t
            assert pending == ["live"]
            for worker in threading.enumerate():
                if worker.name == "matrix-inbox-reads":
                    worker.join(timeout=15)
                    assert not worker.is_alive()
            drained = time.perf_counter() - t
            with out.connect() as db:
                rows = dict(db.execute("SELECT status, count(*) FROM receipts WHERE delivered=0 GROUP BY status"))
            if attempt == 1:
                original = set(calls)
            assert len(calls) == (count if attempt < 4 else 0)
            assert set(calls) == (original if attempt < 4 else set())
            assert rows["received"] == 1 and rows.get("read", 0) == (0 if recovered else count)
            print(json.dumps(dict(backlog=count, attempt=attempt, recovered=recovered, pending=pending,
                                  return_ms=round(elapsed * 1000, 2), drain_ms=round(drained * 1000, 2),
                                  puts=len(calls), undelivered=rows)), flush=True)


for backlog in (0, 10, 50):
    measure(backlog)
