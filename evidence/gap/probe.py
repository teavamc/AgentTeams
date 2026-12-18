"""Run five polls per case against a scripted homeserver and in-memory state."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path.cwd() / "shared/lib"))
import worker_matrix_raw as raw
from worker_matrix_state import WorkerMatrix
from task_recovery import RecoveryConflict

assert Path(raw.__file__).resolve().is_relative_to(Path.cwd())
room, own, runtime = "!r:test", "@worker:test", "deepseek-harness"


def message(event_id):
    return dict(event_id=event_id, sender="@a:test", type="m.room.message", origin_server_ts=100,
                content=dict(msgtype="m.text", body="hi"))


def trial(mode, window):
    start = dict(instance_id="i", runtime=runtime, process_id="p")
    consumer = dict(runtime=runtime, account=own, device="d", format="matrix-raw/sync-v3", token="old")
    consumers = {} if window == "reconnect" else {"raw": consumer}
    state = dict(active_start=start, pending=[], consumers=consumers, rooms={room: {"through": "$before"}})
    snapshot = dict(instance_id="i", runtime=runtime, etag="e", input_batch=True, intake_quarantine=1, state=state)
    requests, pages, rejected = [], [], []

    def rpc(method, path, body=None, *args, **kwargs):
        if method == "GET" and "?" in path:
            return dict.fromkeys(parse_qs(urlsplit(path).query)["key"])
        if method == "GET":
            return deepcopy(snapshot)
        requests.append(deepcopy(body))
        if body["action"] == "ingest":
            state["consumers"]["raw"] = body["consumer"]
            for key, info in body["rooms"].items():
                gaps = {g: {"from_token": g, "until": "$before"} for g in info["gaps"]}
                state["rooms"][key] = {**info, "backfill": gaps}
        else:
            state["rooms"][room] = {"through": state["rooms"][room]["through"]}
        return deepcopy(snapshot)

    matrix = WorkerMatrix(runtime, recovery=SimpleNamespace(process="p", request=rpc))
    malformed = {**message("$bad"), "content": []}
    encrypted = {**message("$enc"), "type": "m.room.encrypted", "content": {"ciphertext": "fixture"}}
    events = {"filtered": [{**message("$progress"), "content": {"org.agentteams.progress_only": True}}],
              "malformed": [malformed], "encrypted": [encrypted], "both": [malformed, encrypted],
              "mixed": [malformed, message("$live")]}[mode]

    def request(method, path, *args, **kw):
        if path.endswith("/whoami"):
            return dict(user_id=own, device_id="d")
        qs = parse_qs(urlsplit(path).query)
        if "/sync?" in path:
            if qs.get("since", ["old"])[0] == "old":
                timeline = dict(limited=window in ("limited", "missing-token"), events=events)
                if window != "missing-token":
                    timeline["prev_batch"] = "gap"
                return dict(next_batch="new", rooms=dict(join={room: dict(timeline=timeline)}))
            return dict(next_batch="newer", rooms={"join": {}})
        pages.append(qs["from"][0])
        return {"start": "gap", "chunk": [message("$missed"), message("$before")]}

    runner = raw.RawWorkerSync(matrix, Mock(request=request), own, lambda *a: ("message", None), lambda p: {room})
    runner.ready = True
    runner.require_room = lambda r: None
    for _ in range(5):
        try:
            _, errors = runner.poll()
            assert not errors
        except RecoveryConflict as exc:
            assert window == "missing-token" and "backfill token" in str(exc)
            rejected.append(1)
    first = requests[0] if requests else {}
    info = first.get("rooms", {}).get(room, {})
    live = [i["event_id"] for b in requests for i in b.get("inputs", [])]
    offered = [i["event_id"] for b in requests for i in b.get("backfill", {}).get("inputs", [])]
    assert not {"$bad", "$enc"}.intersection(live + offered)
    return dict(mode=mode, window=window, markers=len(first.get("quarantine", [])), blocked=len(rejected),
                initial_cursor=first.get("consumer", {}).get("token", "held"), anchor=info.get("through"),
                gaps=info.get("gaps", []), fetches=pages, live=live, offered=offered)


for window in ("limited", "reconnect", "incremental", "missing-token"):
    for mode in ("filtered", "malformed", "encrypted", "both", "mixed"):
        print(json.dumps(trial(mode, window)))
