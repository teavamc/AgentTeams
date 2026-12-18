"""Isolated taskflow fixture and observable calls at the transport boundary."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path.cwd() / "plugins/tests/teamharness/mcp"))
import test_main_task_plan as plan
import server
from mcp.lifecycle import plans

assert Path(plans.__file__).resolve().is_relative_to(Path.cwd())


class Run:
    def __init__(self, directory, patch, size, project=False):
        args, _ = plan.plan.__wrapped__(Path(directory), patch)
        self.root = Path(args["workspaceDir"]) / "shared"
        self.main = self.root / "tasks/main-a/meta.json"
        main = dict(task_id="main-a", task_kind="main", status="in_progress",
                    reply_route=args["payload"]["replyRoute"], tasks=[])
        if project:
            main["project_id"] = "p"
        for i in range(size):
            key = "child-" + str(i)
            main["tasks"].append(dict(task_id=key, status="completed"))
            path = self.root / "tasks" / key / "meta.json"
            server._write_json(path, dict(task_id=key, main_task_id="main-a", status="completed",
                                          submission_id="accepted"))
            path.with_name("result.md").write_text("Accepted output")
        server._write_json(self.main, main)
        self.request = dict(args, action="complete_task", payload={"taskId": "main-a", "report": "Ready"})
        self.sent, self.sync = [], []
        patch.setattr(server, "_message", lambda a: self.sent.append(a) or {"ok": True, "messageId": "$final"})
        patch.setattr(server, "_sync_task", lambda a, key: self.sync.append(key) or True)

    def complete(self):
        return plan.invoke(self.request)

    def observations(self):
        return dict(main=json.loads(self.main.read_text())["status"], sends=len(self.sent),
                    main_syncs=self.sync.count("main-a"), report=self.main.with_name("result.md").exists())
