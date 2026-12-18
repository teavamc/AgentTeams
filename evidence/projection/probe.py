"""Retry the same report while the project's remote entry lags."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from pytest import MonkeyPatch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import Run, server


def trial(case, calls):
    with TemporaryDirectory() as directory, MonkeyPatch.context() as patch:
        run = Run(directory, patch, 1, project=True)
        project = run.root / "projects/p/meta.json"
        remote = {"project_id": "p", "status": "active",
                  "tasks": [{"task_id": "main-a", "status": "in_progress"}]}
        server._write_json(project, remote)
        attempts = []

        def pull(arguments, project_id):
            server._write_json(project, remote)
            return True

        def sync(arguments, project_id, **kwargs):
            attempts.append(kwargs["task_update"])
            if case == "persistent" or (case != "healthy" and len(attempts) == 1):
                if case == "io":
                    raise OSError("storage unavailable")
                return False
            remote.update(json.loads(project.read_text()))
            return True

        patch.setattr(server, "_sync_project", sync)
        patch.setattr(server, "_pull_project", pull)
        for i in range(calls):
            if i == 1 and case == "cold":
                project.unlink()
            try:
                result = run.complete()
                outcome = "ok" if result["ok"] else "retry" if result.get("retryable") else "error"
            except OSError:
                outcome = "OSError"
            print(json.dumps(dict(case=case, call=i+1, result=outcome, project_syncs=len(attempts),
                                  remote=remote["tasks"][0]["status"], **run.observations())))


for case in ("healthy", "false", "io", "cold", "persistent"):
    trial(case, 10 if case == "persistent" else 2)
