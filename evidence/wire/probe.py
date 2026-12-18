"""Exercise raw poll serialization and model the checked-in controller byte limit."""
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
from unittest.mock import Mock
from urllib.error import HTTPError
from urllib.parse import urlsplit, parse_qs

from pytest import MonkeyPatch
from task_recovery import Recovery, RecoveryUnavailable
from worker_matrix_raw import RawWorkerSync
from worker_matrix_state import WorkerMatrix, matrix_event_key
import worker_matrix_state

assert Path(worker_matrix_state.__file__).resolve().is_relative_to(Path.cwd())
server = Path("agentteams-controller/internal/server")
assert "http.MaxBytesReader(w, r.Body, taskMetaCommitMaxBytes)" in (server / "worker_matrix_state.go").read_text()
assert "const taskMetaCommitMaxBytes = 1 << 20" in (server / "task_meta_commit.go").read_text()
limit = 1 << 20
own = "@worker:test"
runtime = "deepseek-harness"
start = dict(instance_id="i", runtime=runtime, process_id="p")
consumer = dict(runtime=runtime, account=own, device="d", format="matrix-raw/sync-v3", token="old")


def message(key, body):
    return dict(event_id=key, sender="@alice:test", type="m.room.message", origin_server_ts=100,
                content=dict(msgtype="m.text", body=body))


def measure(n, ch, length=3000, count=10, fail_final=0):
    with tempfile.TemporaryDirectory() as d, MonkeyPatch.context() as mp:
        token = Path(d) / "fixture"
        token.write_text("local-fixture")
        mp.setenv("AGENTTEAMS_PROCESS_ID", "p")
        mp.setenv("AGENTTEAMS_AUTH_TOKEN_FILE", str(token))
        mp.setenv("AGENTTEAMS_CONTROLLER_URL", "http://controller.invalid")
        state = dict(instance_id="i", runtime=runtime, etag="0" * 32, input_batch=True, intake_quarantine=1,
                     state=dict(active_start=start, pending=[], consumers={"raw": deepcopy(consumer)}, rooms={}))
        posts, cursors, accepted, failures = [], [], {}, []
        cursor = state["state"]["consumers"]["raw"]

        def transport(req, **kwargs):
            path = urlsplit(req.full_url)
            if req.method == "GET" and path.query:
                data = {key: accepted.get(key) for key in parse_qs(path.query)["key"]}
            elif req.method == "GET":
                data = state
            else:
                assert req.get_header("If-match") == state["etag"]
                b = json.loads(req.data)
                final = bool(b["consumer"])
                assert b["action"] == "ingest"
                code = 200
                if len(req.data) > limit:
                    code = 400
                elif final and sum(p["status"] == 503 for p in posts) < fail_final:
                    code = 503
                posts.append(dict(bytes=len(req.data), final=final, status=code, events=len(b["inputs"])))
                if code != 200:
                    raise HTTPError(req.full_url, code, "fixture rejection", {}, io.BytesIO())
                for row in b["inputs"]:
                    key = matrix_event_key(row["room_id"], row["event_id"])
                    assert accepted.setdefault(key, row) == row
                state["etag"] = str(len(posts)).zfill(32)
                state["state"]["rooms"].update(b["rooms"])
                if final:
                    assert len(accepted) == n * count
                    cursor["token"] = b["consumer"]["token"]
                data = state
            return io.BytesIO(json.dumps(data).encode())

        mp.setattr("urllib.request.urlopen", transport)
        matrix = WorkerMatrix(runtime, recovery=Recovery())
        joined = {f"!room{i}:test": dict(timeline=dict(events=[
            message(f"${i}-{j}", ch * length) for j in range(count)])) for i in range(n)}

        def request(method, path, *args, **kw):
            if path.endswith("/whoami"):
                return dict(user_id=own, device_id="d")
            cursors.append(parse_qs(urlsplit(path).query)["since"][0])
            return dict(next_batch="new", rooms=dict(join=joined))

        runner = RawWorkerSync(matrix, Mock(request=request), own, lambda *a: ("message", None), lambda p: set(joined))
        runner.ready = True
        runner.require_room = lambda r: None
        for attempt in range(5):
            try:
                runner.poll()
                break
            except RecoveryUnavailable as exc:
                failures.append(type(exc).__name__)
                assert cursor["token"] == "old"
        return dict(rooms=n, events=n * count, character=ch, length=length, reject_final=fail_final,
                    posts=posts, since=cursors, errors=failures, cursor=cursor["token"], unique=len(accepted))


for args in [(5, "中"), (6, "中"), (6, "a"), (12, "中"), (12, "中", 3000, 10, 1),
             (12, "中", 3000, 10, 5), (1, "中", 18000, 20)]:
    print(json.dumps(measure(*args), ensure_ascii=False))
