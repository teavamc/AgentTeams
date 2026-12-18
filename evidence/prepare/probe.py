"""Run independent raw polls against slow local controller read doubles."""
from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
import tempfile
import threading
import time
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

from pytest import MonkeyPatch
from task_recovery import Recovery
import worker_matrix_raw as raw
from worker_matrix_state import WorkerMatrix

assert Path(raw.__file__).resolve().is_relative_to(Path.cwd())
own = "@w:test"
room = "!r:test"
runtime = "deepseek-harness"
trial = threading.local()


def transport(req, timeout):
    path = urlsplit(req.full_url)
    assert req.method == "GET" and path.path.endswith("/matrix/events")
    keys = parse_qs(path.query)["key"]
    assert len(keys) == 10
    trial.reads.append(dict(start=round(time.perf_counter() - trial.t, 4), timeout=round(timeout, 4)))
    if trial.mode == "slow" and timeout < trial.delay:
        time.sleep(timeout)
        raise TimeoutError
    time.sleep(trial.delay)
    return io.BytesIO(json.dumps(dict.fromkeys(keys)).encode())


def measure(case):
    mode, run = case
    trial.mode = mode
    trial.delay = 0.02 if mode == "fast" else 2.6
    trial.reads = []
    gaps = {room: {"gaps": ["g"], "backfill": {"g": {"from_token": "g", "until": ""}}}}
    start = dict(instance_id="i", runtime=runtime, process_id="p")
    state = dict(instance_id="i", runtime=runtime, etag="e", input_batch=True,
                 state=dict(active_start=start, pending=["live"], consumers={}, rooms=gaps))
    matrix = WorkerMatrix(runtime, recovery=Recovery())
    matrix.batch_enabled = True
    matrix.load = Mock(return_value=state)
    matrix.sync = Mock(return_value=state)
    matrix.backfill = Mock(return_value=state)

    def request(method, path, **kwargs):
        if path.endswith("/whoami"):
            return dict(user_id=own, device_id="d")
        if "/sync?" in path:
            return dict(next_batch="n")
        return dict(start="g", chunk=[
            dict(type="m.room.message", sender="@a:test", event_id=f"${i}", content=dict(msgtype="m.text", body="hello"))
            for i in range(50)])

    runner = raw.RawWorkerSync(matrix, Mock(request=request), own, lambda *a: ("message", None), lambda p: {room})
    runner.require_room = lambda r: None
    trial.t = time.perf_counter()
    latest, errors = runner.poll()
    elapsed = time.perf_counter() - trial.t
    assert latest["state"]["pending"] == ["live"]
    assert matrix.backfill.call_count == int(mode == "fast")
    if mode == "fast":
        assert len(matrix.backfill.call_args.args[1]["inputs"]) == 50
    else:
        assert isinstance(errors[room], TimeoutError)
    return dict(mode=mode, run=run, batch_delay=trial.delay, seconds=round(elapsed, 4),
                reads=trial.reads, commits=matrix.backfill.call_count,
                errors=[type(v).__name__ for v in errors.values()], pending=latest["state"]["pending"])


with tempfile.TemporaryDirectory() as d, MonkeyPatch.context() as mp:
    token = Path(d) / "fixture"
    token.write_text("local-fixture")
    mp.setenv("AGENTTEAMS_PROCESS_ID", "p")
    mp.setenv("AGENTTEAMS_AUTH_TOKEN_FILE", str(token))
    mp.setenv("AGENTTEAMS_CONTROLLER_URL", "http://controller.invalid")
    mp.setattr("urllib.request.urlopen", transport)
    cases = [(name, n) for name in ("fast", "slow", "ignores_timeout") for n in range(1, 4)]
    with ThreadPoolExecutor(max_workers=len(cases)) as pool:
        for row in pool.map(measure, cases):
            print(json.dumps(row), flush=True)
