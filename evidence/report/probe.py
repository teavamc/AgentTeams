"""Interleave two real MCP calls after the first writer reads a version."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from pytest import MonkeyPatch

sys.path.insert(0, str(Path.cwd() / "plugins/tests/teamharness/mcp"))
from test_main_task_plan import plan, invoke, server
from mcp.artifact import sync, filesync
from mcp.lifecycle import plans

assert Path(plans.__file__).resolve().is_relative_to(Path.cwd())


def run(scenario, size=3):
    with TemporaryDirectory() as d, MonkeyPatch.context() as mp:
        args, _ = plan.__wrapped__(Path(d), mp)
        mp.setenv("AGENTTEAMS_CONTROLLER_URL", "http://controller.invalid")
        root = Path(d)
        main = dict(task_kind="main", task_id="main-a", status="in_progress", reply_route=args["payload"]["replyRoute"],
                    tasks=[dict(task_id="build", status="completed")])
        child = dict(task_id="build", main_task_id="main-a", status="completed")
        labels = {"A": "A" * size, "B": "B" * (size + 1)}
        notices, versions, uploads, conflicts, results = [], [], [], [], []
        storage = {}

        def label(text):
            return next(k for k, v in labels.items() if v == text.strip())

        def attempt(workspace, report):
            response = invoke({**args, "workspaceDir": str(root / workspace), "action": "complete_task",
                               "payload": {"taskId": "main-a", "report": labels[report]}})
            results.append([workspace, response["ok"]])

        def path(arguments, key):
            return Path(arguments["workspaceDir"]) / "shared/tasks" / key

        def pull(arguments, key):
            server._write_json(path(arguments, key) / "meta.json", main if key == "main-a" else child)
            if key == "build":
                (path(arguments, key) / "result.md").write_text("child result")
            return True

        def read(arguments, key):
            observed = deepcopy(main), str(len(versions)), None
            if not versions and Path(arguments["workspaceDir"]).name == "first":
                if scenario in ("race", "same"):
                    attempt("peer", "B" if scenario == "race" else "A")
                if scenario == "cancel":
                    main["status"] = "cancelled"
                    versions.append("cancelled")
            return observed

        def commit(key, body, etag, team):
            if etag != str(len(versions)):
                conflicts.append(1)
                return dict(ok=False, conflict=True)
            main.update(deepcopy(body))
            versions.append(body["status"])
            return dict(ok=True)

        def files(arguments):
            dry = filesync._filesync({**arguments, "storage": dict(sharedPrefix="mock/shared/"), "dryRun": True})
            assert dry["ok"]
            if arguments["action"] == "stat":
                return dict(ok="file" in storage)
            assert arguments["action"] == "push"
            if dry["command"][1] == "mirror":
                assert "meta.json" in dry["exclude"] and "result.md" not in dry["exclude"]
            else:
                assert dry["command"][1] == "cp" and arguments["path"] == "shared/tasks/main-a/result.md"
            text = (path(arguments, "main-a") / "result.md").read_text()
            uploads.append(label(text))
            if scenario == "persistent" or (scenario == "interrupted" and len(uploads) == 1):
                return dict(ok=False)
            storage["file"] = label(text)
            return dict(ok=True)

        def notify(arguments):
            notices.append(label(arguments["message"].strip().splitlines()[-1]))
            return dict(ok=True, messageId="$receipt")

        mp.setattr(server, "_pull_task", pull)
        mp.setattr(server, "_message", notify)
        mp.setattr(sync, "_remote_meta_consistent_read", read)
        mp.setattr(sync, "_commit_task_meta", commit)
        mp.setattr(sync, "_filesync", files)
        attempt("first", "A")
        if scenario == "interrupted":
            attempt("changed", "B")
            attempt("original", "A")
        if scenario == "persistent":
            for i in range(3):
                attempt(str(i), "A")
        return dict(scenario=scenario, size=size, results=results, conflicts=len(conflicts), phases=versions,
                    summary=label(main["summary"]) if main.get("summary") else None, notices=notices,
                    file=storage.get("file"), upload_attempts=uploads)


for size in (1, 5, 10, 32, 100, 256, 512, 1024, 2048, 4096):
    print(json.dumps(run("race", size)))
for scenario in ("healthy", "same", "interrupted", "persistent", "cancel"):
    print(json.dumps(run(scenario)))
