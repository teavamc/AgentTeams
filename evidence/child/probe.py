"""Change one child as the artifact check reloads it. Keep its old file."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from pytest import MonkeyPatch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import Run, server


def trial(size, position, change):
    with TemporaryDirectory() as directory, MonkeyPatch.context() as patch:
        run = Run(directory, patch, size)
        target = "child-" + str(position)
        child = run.root / "tasks" / target / "meta.json"
        updates = {
            "revision": {"status": "revision"}, "cancelled": {"status": "cancelled"},
            "reparent": {"main_task_id": "other"}, "resubmit": {"submission_id": "new"},
            "path": {"result_path": f"shared/tasks/{target}/result.md"},
            "progress": {"progress": "updated"}, "unchanged": {}, "early": {"status": "revision"},
        }
        reads = 0

        def pull(arguments, task_id):
            nonlocal reads
            if task_id == target:
                reads += 1
                if reads == (1 if change == "early" else 2):
                    if change == "missing":
                        child.unlink()
                    elif change != "unchanged":
                        server._write_json(child, {**json.loads(child.read_text()), **updates[change]})
            return True

        patch.setattr(server, "_pull_task", pull)
        result = run.complete()
        assert reads == (1 if change == "early" else 2)
        return dict(size=size, index=position, change=change, reads=reads, ok=result["ok"], **run.observations())


for size in [1, 6]:
    for position in range(size):
        for change in ("revision", "cancelled", "reparent", "resubmit", "path", "missing",
                       "progress", "unchanged", "early"):
            print(json.dumps(trial(size, position, change)))
