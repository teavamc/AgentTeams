"""Exercise TeamHarness with a local HTTP server and versioned, in-memory storage."""

import json, os, sys, tempfile, threading, subprocess
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

root = Path.cwd()
sys.path[:0] = [
    str(root / "plugins/teamharness/mcp"),
    str(root / "plugins/tests/teamharness"),
]
import server
from test_task_meta_commit import FakeTaskStorage

A, B, L = "@alice:example.test", "@bob:example.test", "@lead:example.test"
T, P = "shared/tasks/t1/meta.json", "shared/projects/p1/meta.json"
ROOM = "!room:example.test"
peer = dict(task_id="peer", status="completed", assigned_to="peer-sentinel")


class Storage(FakeTaskStorage):
    def __call__(self, a):
        if (
            st.case in ("cancel_before_read", "split_before_put")
            and a["action"] == "etag"
            and a["path"] == T
            and st.pwrites
            and st.body(T)["status"] == "in_progress"
        ):
            cancel(project_only=st.case == "split_before_put")
        if a["action"] != "pull":
            return super().__call__(a)
        path = a["path"]
        found = False
        for k, v in self.remote.items():
            if k == path or k.startswith(path + "/"):
                dest = Path(a["workspaceDir"]) / k
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(v)
                found = True
        return {"ok": found}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, **obj):
        self.send_response(status)
        self.end_headers()
        self.wfile.write(json.dumps(obj).encode())

    def do_POST(self):
        if "/upload" in self.path:
            self.rfile.read(int(self.headers["Content-Length"]))
            return self.reply(200, content_uri="mxc://example.test/file")
        raise AssertionError(self.path)

    def do_PUT(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path.startswith("/_matrix/"):
            if data.get("msgtype") == "m.file":
                st.files += 1
            else:
                st.messages.append(data["body"].splitlines()[0])
            return self.reply(200, event_id="$event")
        path = {"/api/v1/projects/p1/meta": P, "/api/v1/tasks/t1/meta": T}[self.path]
        if path == T:
            st.twrites += 1
        if path == P:
            st.pwrites += 1
            if st.case == "project_down" or (
                st.case in ("project_503", "project_conflict", "project_cancel", "project_ack", "project_new")
                and st.pwrites == 1
            ):
                return self.reply(503)
            if st.case in ("project_conflict", "project_cancel", "project_ack", "project_new") and st.pwrites == 2:
                p = st.body(P)
                p["title"] = "Updated by peer"
                if st.case == "project_cancel":
                    p["tasks"][0].update(
                        status="cancelled", cancellation={"reason": "stop"}
                    )
                if st.case in ("project_ack", "project_new"):
                    t = st.body(T)
                    if st.case == "project_ack":
                        t.update(status="in_progress", history=[dict(action="ack_task")])
                    else:
                        t.update(assigned_to="@carol:example.test", eventId="$other", notifyTxn="other")
                    st.put(T, t)
                    st.winner = t
                st.put(P, p)
        # Conflict injected after the simulated controller read, before conditional write.
        if path == T and st.case in ("cancel_cas", "peer_cas") and not st.conflicts:
            if st.case == "cancel_cas":
                cancel()
            else:
                st.put(T, st.body(T))
        if st.etag_of(path) != self.headers.get("If-Match"):
            st.conflicts += 1
            return self.reply(409)
        etag = st.put(path, data)
        if path == T and st.case == "split_after_put":
            cancel(project_only=True)
        return self.reply(200, etag=etag)


def cancel(project_only=False):
    # Model ProjectHandler.CancelTask: project first, then in-progress task without a continuation.
    clock = "2026-12-17T12:00:00Z"
    p = st.body(P)
    p["tasks"][0].update(
        status="cancelled", cancellation=dict(reason="stop", cancelled_at=clock)
    )
    st.put(P, p)
    if project_only:
        return
    t = st.body(T)
    assert t["status"] == "in_progress"
    t.update(
        status="cancelled",
        cancel_reason="stop",
        cancelled_at=clock,
        history=[
            dict(
                ts=clock,
                action="cancel_task",
                actor="human",
                note="stop",
                **{"from": "in_progress", "to": "cancelled"},
            )
        ],
    )
    st.put(T, t)


def run(case, wd):
    global st
    st = Storage()
    st.case = case
    st.messages, st.files = [], 0
    st.winner = None
    st.conflicts = st.pwrites = st.twrites = 0
    delegating = case.startswith("project_")
    status = "assigned" if delegating else "in_progress"
    task = dict(
        task_id="t1",
        project_id="p1",
        status=status,
        assigned_to=A,
        room_id=ROOM,
        eventId="$original",
    )
    project = dict(
        project_id="p1",
        title="Pilot",
        status="active",
        tasks=[
            dict(
                task_id="t1",
                title="Write report",
                assigned_to=A,
                depends_on=[],
                status=status,
            ),
            peer,
        ],
    )
    st.put(P, project)
    st.put(T, task)
    if case == "cancel_before":
        cancel()
    token = wd / "fake"
    token.write_text("synthetic")
    env = dict(
        AGENTTEAMS_MATRIX_DOMAIN="example.test",
        AGENTTEAMS_MATRIX_URL=base,
        AGENTTEAMS_WORKER_MATRIX_TOKEN="synthetic",
        AGENTTEAMS_CONTROLLER_URL=base,
        AGENTTEAMS_AUTH_TOKEN_FILE=str(token),
        AGENTTEAMS_WORKER_NAME="lead" if delegating else "alice",
        AGENTTEAMS_AGENT_ROLE="leader" if delegating else "worker",
        NO_PROXY="127.0.0.1",
    )
    op = dict(
        role=env["AGENTTEAMS_AGENT_ROLE"],
        action="delegate_task" if delegating else "submit_task",
        payload=dict(
            taskId="t1",
            projectId="p1",
            **(
                dict(roomId=ROOM, assignedTo=B, spec="Write report")
                if delegating
                else dict(
                    summary="All done",
                    status="SUCCESS",
                    resultMarkdown="done",
                    conclusions=["one", "two", "three"],
                )
            ),
        ),
    )
    outcomes = []
    with (
        patch.dict(os.environ, env, clear=True),
        patch.object(server, "_filesync", st),
        patch.object(server.notify, "_team_leader_matrix_id", lambda: L),
        patch.object(
            server.notify, "_matrix_room_member_user_ids", lambda *a: {A, B, L}
        ),
    ):
        for i in range(2 if delegating else 1):
            # Retry in a fresh local workspace, reading shared records.
            w = wd / str(i)
            r = json.loads(
                server.call_tool("taskflow", dict(op, workspaceDir=str(w)))["content"][
                    0
                ]["text"]
            )
            t = st.body(T)
            p = st.body(P)["tasks"]
            fresh = json.loads(
                server.call_tool(
                    "projectflow",
                    dict(
                        role="leader",
                        action="resolve_project",
                        workspaceDir=str(wd / ("reader" + str(i))),
                        payload=dict(projectId="p1"),
                    ),
                )["content"][0]["text"]
            )
            assert fresh["ok"] and fresh["project"]["tasks"] == p
            assert p[1] == peer
            local = json.loads((w / T).read_bytes())
            outcomes.append(
                dict(
                    ok=r["ok"],
                    synced=r.get("synced"),
                    reported=r.get("task", {}).get("status"),
                    local=local["status"],
                    remote=t["status"],
                    project=p[0]["status"],
                    assignee=t["assigned_to"],
                    planned_for=p[0]["assigned_to"],
                    project_puts=st.pwrites,
                    task_puts=st.twrites,
                    winner_unchanged=(t == st.winner) if st.winner else None,
                    notification=r.get("notification", {}).get("sent"),
                    reused=r.get("notification", {}).get("reused"),
                    error=r.get("error") or r.get("notification", {}).get("error"),
                    retryable=r.get("retryable"),
                    project_title=fresh["project"]["title"],
                    cancellation=p[0].get("cancellation"),
                    peer_unchanged=p[1] == peer,
                )
            )
    return dict(
        steps=outcomes,
        conflicts=st.conflicts,
        messages=st.messages,
        signals=sorted(
            st.body(k)["event_type"]
            for k in st.remote
            if k.startswith("shared/events/") and "event_type" in st.body(k)
        ),
        history=[h["action"] for h in t.get("history", [])],
        continuation=t.get("continuation", {}).get("status"),
        reason=t.get("cancel_reason"),
        file_messages=st.files,
    )


def check(case, r):
    first, last = r["steps"][0], r["steps"][-1]
    if case.startswith("split"):
        before = case == "split_before_put"
        return (
            not last["ok"] and last["error"] == "illegal_transition"
            and last["project"] == "cancelled" and last["cancellation"]["reason"] == "stop"
            and last["remote"] == last["local"] == ("in_progress" if before else "submitted")
            and last["task_puts"] == (0 if before else 1)
            and not r["messages"] and r["signals"] == ["SIG-MISMATCH"]
        )
    if case.startswith("cancel"):
        return (
            not last["ok"]
            and last["error"] == "illegal_transition"
            and not r["messages"]
            and "SIG-COMPLETE" not in r["signals"]
            and r["history"] == ["cancel_task"]
            and last["local"] == last["remote"] == last["project"] == "cancelled"
            and r["reason"] == "stop"
            and r["continuation"] is None
        )
    if case.startswith("project"):
        correct = (
            first["ok"]
            if case == "project_ok"
            else (not first["ok"] and first["retryable"] and not first["synced"])
        )
        if case in ("project_ack", "project_new"):
            return bool(
                correct and not last["ok"] and last["winner_unchanged"]
                and last["planned_for"] == A and last["project_title"] == "Updated by peer"
                and last["project_puts"] == 2 and last["task_puts"] == 2
                and len(r["messages"]) == 1 and r["conflicts"] == 1
            )
        if case == "project_down":
            repaired = not last["ok"] and last["retryable"] and last["planned_for"] == A
        elif case == "project_cancel":
            repaired = (
                not last["ok"]
                and last["project"] == "cancelled"
                and last["cancellation"] == {"reason": "stop"}
            )
        else:
            repaired = last["ok"] and last["synced"] and last["planned_for"] == B
        if case in ("project_conflict", "project_cancel"):
            repaired = repaired and last["project_title"] == "Updated by peer"
        return bool(
            correct
            and repaired
            and len(r["messages"]) == 1
            and last["reused"]
            and last["assignee"] == B
        )
    return (
        last["ok"]
        and last["synced"]
        and last["local"] == last["remote"] == last["project"] == "submitted"
        and len(r["messages"]) == 1
        and r["signals"] == ["SIG-COMPLETE"]
    )


if __name__ == "__main__":
    suite = sys.argv[1]
    cases = {
        "cancel": [
            "normal",
            "peer_cas",
            "cancel_before",
            "cancel_before_read",
            "cancel_cas",
            "split_before_put",
            "split_after_put",
        ],
        "delegate": [
            "project_ok",
            "project_503",
            "project_down",
            "project_conflict",
            "project_cancel",
            "project_ack",
            "project_new",
        ],
    }[suite]
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    assert Path(server.__file__).resolve() == root / "plugins/teamharness/mcp/server.py"
    with HTTPServer(("127.0.0.1", 0), Handler) as http:
        base = "http://127.0.0.1:" + str(http.server_port)
        threading.Thread(target=http.serve_forever, daemon=True).start()
        for case in cases:
            for trial in range(1, int(sys.argv[2]) + 1):
                with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
                    result = run(case, Path(tmp))
                print(
                    json.dumps(
                        dict(
                            sha=sha,
                            case=case,
                            trial=trial,
                            passed=check(case, result),
                            **result,
                        )
                    ),
                    flush=True,
                )
        http.shutdown()
