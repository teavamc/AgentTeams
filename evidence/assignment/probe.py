"""Compare the stored child, parent and worker ACK after a retry in a fresh workspace."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from pytest import MonkeyPatch

sys.path.insert(0, str(Path.cwd() / "plugins/tests/teamharness/mcp"))
from test_main_task_plan import plan, invoke, server
from mcp.lifecycle import taskflow

assert Path(taskflow.__file__).resolve().is_relative_to(Path.cwd())


def run(fault, operation):
    with TemporaryDirectory() as d, MonkeyPatch.context() as mp:
        args, rooms = plan.__wrapped__(Path(d), mp)
        store, transactions, failures = {}, [], []
        observations = []

        def path(arguments, key):
            return Path(arguments["workspaceDir"]) / "shared/tasks" / key / "meta.json"

        def save(arguments, key, **kwargs):
            row = json.loads(path(arguments, key).read_text())
            target = "parent" if key == "main-a" else "child"
            if row["status"] == "assigned" and (
                (fault == target and not failures)
                or (fault == "persistent" and target == "child")
                or (fault == "lost-response" and target == "child" and not failures)
            ):
                failures.append(key)
                if fault == "lost-response":
                    store[key] = row
                return False
            store[key] = row
            return True

        def pull(arguments, key):
            if key in store:
                server._write_json(path(arguments, key), store[key])
            return True

        def notify(arguments, **kwargs):
            transactions.append(kwargs["txn"])
            return dict(sent=True, eventId="$assignment")

        mp.setattr(server, "_sync_task", save)
        mp.setattr(server, "_pull_task", pull)
        mp.setattr(server, "_send_delegate_notification", notify)
        for i in range(6):
            call = {**args, "workspaceDir": str(Path(d) / str(i))}
            if i and operation == "advance_task":
                call.update(action=operation, payload={"mainTaskId": "main-a"})
            response = invoke(call)
            child = store["analysis-a"]["status"]
            node = store["main-a"]["tasks"][0]["status"]
            observations.append(dict(ok=response["ok"], child=child, node=node, sends=len(transactions)))
        ack = invoke({**args, "role": "worker", "action": "ack_task", "payload": {"taskId": "analysis-a"}})
        return dict(fault=fault, retry=operation, calls=observations, ack=ack["ok"], error=ack.get("error"),
                    failed_writes=len(failures), txn_ids=len(set(transactions)), rooms=len(rooms),
                    false_successes=sum(r["ok"] and r["child"] == "prepared" for r in observations))


for action in ("start_task", "advance_task"):
    for fault in ("none", "child", "parent", "persistent", "lost-response"):
        print(json.dumps(run(fault, action)))
