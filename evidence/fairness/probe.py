"""Run from an AgentTeams checkout. Print one JSON record per round."""
import asyncio
import json
import sys
import time
from pathlib import Path

root = Path.cwd().resolve()
sys.path[:0] = [str(root / "tests"), str(root / "shared/lib")]
import worker_matrix_history as history
from test_worker_matrix_history import fixture, room

assert Path(history.__file__).resolve().is_relative_to(root)


async def trial(size, delay):
    rooms = {str(i): room(f"g{i}") for i in range(size)}
    matrix, _ = fixture(rooms)
    trace = []

    async def fetch(name, token, limit):
        calls.append([name, token])
        await asyncio.sleep(delay)
        return [f"${token}"], token + "x"

    async def prepare(name, events, until):
        return [{"event_id": event} for event in events]

    for index in range(1, size + 1):
        calls = []
        start = time.monotonic()
        failures = await history.backfill_round(matrix, fetch, prepare)
        elapsed = time.monotonic() - start
        assert all(isinstance(e, TimeoutError) for e in failures.values())
        counts = [state["backfill"][f"g{i}"].get("scanned", 0)
                  for i, state in enumerate(rooms.values())]
        assert sum(counts) == matrix.backfill.call_count
        for i, state in enumerate(rooms.values()):
            assert state["backfill"][f"g{i}"]["from_token"] == f"g{i}" + "x" * counts[i]
        trace.append(dict(rooms=size, seconds_per_page=delay, round=index, calls=calls,
                          timeouts=list(failures), committed=counts, seconds=round(elapsed, 3)))
    return trace


async def main():
    for trace in await asyncio.gather(*(trial(n, delay) for n, delay in
                                      [(2, 6), (3, 6), (4, 6), (6, 6), (4, 1)])):
        for row in trace:
            print(json.dumps(row))


if __name__ == "__main__":
    asyncio.run(main())
