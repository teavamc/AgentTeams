"""Time real poll methods with scripted transport, storage and dispatch."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from urllib.parse import parse_qs, urlsplit

import worker_matrix_history
from worker_matrix_raw import RawWorkerSync
from qwenpaw_matrix_sync import ManagedNioSync, SyncResponse

assert Path(worker_matrix_history.__file__).resolve().is_relative_to(Path.cwd())


def run(case):
    binding, scenario, trial = case
    slow_read = 0 if scenario == "instant" else 3
    durations = {"one": 6, "two": 1 if scenario == "success" else 6}
    rooms = {r: {"gaps": [r], "backfill": {r: {"from_token": r, "until": ""}}} for r in durations}
    start = {"instance_id": "i", "runtime": "codex", "process_id": "p"}
    state = {"active_start": start, "rooms": rooms}
    snapshot = {"instance_id": "i", "runtime": "codex", "state": state}
    matrix = Mock(runtime="codex", recovery=SimpleNamespace(process="p"), history_round_offset=0)
    matrix.sync.return_value = matrix.backfill.return_value = snapshot
    matrix.consumer.return_value = {"token": ""}
    pages, reads = [], []

    def load():
        if len(pages) < 2:
            return snapshot
        reads.append(time.perf_counter() - t0)
        time.sleep(slow_read)
        return {**snapshot, "state": {**state, "pending": ["live"]}}

    matrix.load.side_effect = load

    def request(method, path, **kwargs):
        if path.endswith("/whoami"):
            return {"user_id": "@w:hs", "device_id": "d"}
        if "/sync?" in path:
            return {"next_batch": "new"}
        token = parse_qs(urlsplit(path).query)["from"][0]
        pages.append(token)
        time.sleep(min(durations[token], kwargs["timeout"]))
        if durations[token] >= kwargs["timeout"]:
            raise TimeoutError
        return {"start": token, "chunk": []}

    async def fetch(room, token, limit):
        pages.append(token)
        await asyncio.sleep(durations[token])
        return [], token + "x"

    if binding == "raw":
        runner = RawWorkerSync(matrix, Mock(request=request), "@w:hs", Mock(), lambda _: set(rooms))
        t0 = time.perf_counter()
        fresh, failed = runner.poll()
        assert set(failed) == (set() if scenario == "success" else {"two"})
    else:
        response = Mock(spec=SyncResponse, next_batch="", rooms=SimpleNamespace(invite={}, join={}))
        client = Mock(user_id="@w:hs", device_id="d", sync=AsyncMock(return_value=response))
        channel = Mock(_client=client, sync_timeout_ms=1000, _e2ee_maintenance=AsyncMock())
        runner = ManagedNioSync(channel, Mock(matrix=matrix))
        runner.ready = True
        runner.fetch_page = fetch
        runner.inputs = AsyncMock(return_value=[])
        runner.dispatch = AsyncMock()
        t0 = time.perf_counter()
        assert asyncio.run(runner.poll())
        fresh = runner.dispatch.await_args.args[0]
    elapsed = time.perf_counter() - t0
    assert pages == ["one", "two"] and fresh["state"]["pending"] == ["live"]
    assert matrix.backfill.call_count == (2 if scenario == "success" else 1)
    return dict(binding=binding, scenario=scenario, trial=trial, poll_s=round(elapsed, 4),
                refresh_start_s=[round(t, 4) for t in reads], commits=matrix.backfill.call_count,
                pending=fresh["state"]["pending"])


cases = [(b, s, n) for b in ("raw", "nio") for s in ("timeout", "instant", "success") for n in range(1, 4)]
with ThreadPoolExecutor(max_workers=len(cases)) as pool:
    for row in pool.map(run, cases):
        print(json.dumps(row))
