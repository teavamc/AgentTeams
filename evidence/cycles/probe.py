"""Run from an AgentTeams checkout with pytest available."""
import json
import sys
import tempfile
from itertools import permutations
from pathlib import Path
from unittest.mock import Mock

from pytest import MonkeyPatch

root = Path.cwd().resolve()
sys.path.insert(0, str(root / "plugins/tests/teamharness/mcp"))
import test_start_project as stage
import server

assert Path(server.flow.__file__).resolve().is_relative_to(root)


def node(name, parent=None, dependency=None):
    value = {"taskId": name}
    if name in ("build", "review"):
        value.update(assignedTo=f"@{name}:test", spec=name)
    if parent:
        value["parentTaskId"] = parent
    if dependency:
        value["dependsOn"] = [dependency]
    return value


def run(name, tasks, workspace, mp):
    args, calls = stage.stage.__wrapped__(workspace, mp)
    sync = Mock(return_value=True)
    mp.setattr(server, "_sync_project", sync)
    args["payload"].update(dispatchMode="automatic", tasks=list(tasks))
    result = stage.invoke(args)
    path = workspace / "shared/projects/stage/meta.json"
    record = dict(case=name, order=[t["taskId"] for t in tasks], ok=result["ok"],
                  error=result.get("error"), plan_written=path.is_file(), syncs=sync.call_count,
                  rooms=sum(k == "room" for k, _ in calls),
                  delegates=[v["payload"]["taskId"] for k, v in calls if k == "delegate"])
    if name == "siblings":
        before = path.read_bytes()
        assert all(not t["depends_on"] for t in json.loads(before)["tasks"] if t["task_id"] == "group")
        build = next(t for t in tasks if t["taskId"] == "build")
        build["dependsOn"] = ["group"]
        sync.reset_mock()
        changed = stage.invoke({**args, "action": "plan_dag"})
        record.update(replan_ok=changed["ok"], unchanged=path.read_bytes() == before,
                      replan_syncs=sync.call_count)
        build.pop("dependsOn")
    return record


cases = {
    "direct": [node("group"), node("build", "group", "group")],
    "indirect": [node("group"), node("build", "group", "review"), node("review", None, "group")],
    "ancestor": [node("group"), node("part", "group"), node("build", "part", "group")],
    "siblings": [node("group"), node("build", "group"), node("review", "group", "build")],
    "plain-cycle": [node("build", None, "review"), node("review", None, "build")],
}
for label, values in cases.items():
    for order in permutations(values):
        with tempfile.TemporaryDirectory() as tmp, MonkeyPatch.context() as mp:
            print(json.dumps(run(label, order, Path(tmp), mp)))
