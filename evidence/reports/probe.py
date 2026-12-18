"""Run from an AgentTeams checkout with pytest available."""
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import Mock

from pytest import MonkeyPatch

root = Path.cwd().resolve()
sys.path.insert(0, str(root / "plugins/tests/teamharness/mcp"))
import test_completion_gate as gate
import server
from mcp.room import notify

assert Path(server.flow.__file__).resolve().is_relative_to(root)


def run(scenario, workspace, mp):
    gate.gate_side_effects.__wrapped__(mp)
    mp.setattr(notify, "deliver_event", lambda *a, **kw: None)
    gate._write_project(workspace, [gate._task_node("build", "completed")])
    gate._write_result(workspace, "build")
    meta = workspace / "shared/projects" / gate.PROJECT_ID / "meta.json"
    report = meta.with_name("result.md")
    project = json.loads(meta.read_text())
    project["reply_route"] = {"channel": "matrix", "target_session": "!human:test"}
    server._write_json(meta, project)
    sends = Mock(return_value={"ok": True, "messageId": "$final"})
    syncs = Mock(return_value=True)
    mp.setattr(server, "_message", sends)
    mp.setattr(server, "_sync_project", syncs)

    def complete(text):
        return gate._tool_payload("projectflow", {
            "role": "leader", "action": "complete_project", "workspaceDir": str(workspace),
            "payload": {"projectId": gate.PROJECT_ID, "report": text},
        })

    first = complete("Report A")
    assert first["requesterNotification"]["eventId"] == "$final"
    assert sends.call_count == 1 and report.read_text() == "Report A\n"
    if scenario.startswith("missing"):
        report.unlink()
    if scenario == "legacy":
        state = json.loads(meta.read_text())
        state.pop("completion_report_sha256", None)
        server._write_json(meta, state)
    before = meta.read_bytes()
    syncs.reset_mock()
    text = " Report A\n" if scenario.endswith("same") else "Report B"
    retries = 10 if scenario == "repeated" else 1
    replies = [complete(text) for _ in range(retries)]
    return dict(scenario=scenario, retry_text=text, attempts=retries,
                accepted=sum(bool(r["ok"]) for r in replies),
                reused=sum(bool(r.get("requesterNotification", {}).get("reused")) for r in replies),
                total_sends=sends.call_count, retry_syncs=syncs.call_count,
                first_message=sends.call_args_list[0].args[0]["message"].strip().splitlines()[-1],
                file=report.read_text().strip() if report.exists() else None,
                metadata_unchanged=meta.read_bytes() == before, error=replies[-1].get("error"))


for name in ("same", "changed", "missing-same", "missing-changed", "legacy", "repeated"):
    with tempfile.TemporaryDirectory() as tmp, MonkeyPatch.context() as mp:
        print(json.dumps(run(name, Path(tmp), mp)))
