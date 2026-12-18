"""From a checkout root run python -B /path/to/rounds.py async or raw."""
import asyncio
import copy
import json
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

root = Path.cwd()
sys.path.insert(0, str(root / "shared/lib"))
import worker_matrix_history as history
from worker_matrix_raw import RawWorkerSync

assert Path(history.__file__).resolve().is_relative_to(root)
rev = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
mode = sys.argv[1]
assert mode in ("async", "raw")


class Matrix:
    runtime = "test"
    recovery = SimpleNamespace(process="proc")

    def __init__(self, delays):
        self.delays = delays
        self.pages = []
        self.timeouts = []
        rooms = {r: {"gaps": [r], "backfill": {r: {"from_token": r, "until": ""}}}
                 for r in ("one", "two")}
        start = dict(instance_id="run", runtime=self.runtime, process_id="proc")
        self.snapshot = dict(instance_id="run", runtime=self.runtime, etag=0, state=dict(rooms=rooms, active_start=start))

    def load(self):
        return copy.deepcopy(self.snapshot)

    def backfill(self, snapshot, page):
        assert snapshot == self.snapshot
        r = page["room_id"]
        assert page["from_token"] == r and not page["inputs"]
        self.pages.append(r)
        self.snapshot["state"]["rooms"][r] = {"gaps": [], "backfill": {}}
        self.snapshot["etag"] += 1
        return self.load()

    def consumer(self, *args, **kwargs):
        return {"token": ""}

    def sync(self, *args):
        return self.load()

    def request(self, method, path, **kwargs):
        if path.endswith("/whoami"):
            return {"user_id": "@worker:hs", "device_id": "current"}
        if "/sync?" in path:
            return {"next_batch": "new"}
        assert "/messages?" in path
        token = parse_qs(urlsplit(path).query)["from"][0]
        timeout = kwargs["timeout"]
        self.timeouts.append(round(timeout, 4))
        delay = self.delays[int(token == "two")]
        time.sleep(min(delay, timeout))
        if delay >= timeout:
            raise TimeoutError
        return {"start": token, "chunk": []}

    async def fetch(self, room, token, limit):
        await asyncio.sleep(self.delays[int(room == "two")])
        return [], None

    async def prepare(self, *args):
        return []

    def run(self):
        if mode == "async":
            return asyncio.run(history.backfill_round(self, self.fetch, self.prepare))
        raw = RawWorkerSync(self, self, "@worker:hs", None, lambda payload: {"one", "two"})
        return raw.poll()[1]


for trial in range(1, 4):
    for delays in [(6, 1), (6, 6), (6, 9)]:
        matrix = Matrix(delays)
        before = matrix.load()
        start = time.monotonic()
        failures = matrix.run()
        elapsed = time.monotonic() - start
        pending = list(failures)
        assert pending in ([], ["two"]) and matrix.pages + pending == ["one", "two"]
        assert all(isinstance(error, (TimeoutError, asyncio.TimeoutError)) for error in failures.values())
        if pending:
            assert before["state"]["rooms"]["two"] == matrix.snapshot["state"]["rooms"]["two"]
        pages, timeouts = list(matrix.pages), list(matrix.timeouts)
        matrix.delays = (0, 0)
        assert not matrix.run() and matrix.pages == ["one", "two"]
        print(json.dumps(dict(rev=rev, mode=mode, trial=trial, delays=delays, elapsed=round(elapsed, 4),
                              request_timeouts=timeouts, committed=pages, pending=pending,
                              after_resume=matrix.pages)), flush=True)
