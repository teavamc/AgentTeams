"""Drive projectflow against the local Go handlers and MinIO, with a deterministic interleaving."""
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import urllib.error
import urllib.request

from minio import Minio
import pytest

sys.path.insert(0, str(Path("plugins/tests/teamharness/mcp").resolve()))
import test_continuation as fixture

server = fixture.server
assert Path(server.sync.__file__).resolve().is_relative_to(Path.cwd())
client = Minio(os.environ["PROBE_S3"], access_key=os.environ["MINIO_ROOT_USER"],
               secret_key=os.environ["MINIO_ROOT_PASSWORD"], secure=False)
client.make_bucket("probe")
prefix = "teams/alpha/"


def put(path, data):
    client.put_object("probe", prefix + path, io.BytesIO(data), len(data))


def get(path):
    response = client.get_object("probe", prefix + path)
    try:
        return response.read()
    finally:
        response.close()
        response.release_conn()


def filesync(args):
    # Use the Python SDK instead of shelling out to mc. Only derived files
    # use push. Both metadata writes must go through the HTTP client.
    action, path = args["action"], args["path"]
    local = Path(args["workspaceDir"]) / path
    if action == "cat":
        return dict(ok=True, content=get(path).decode())
    if action == "etag":
        return dict(ok=True, etag=client.stat_object("probe", prefix + path).etag)
    if action == "pull":
        if not path.endswith(".json"):
            path += "/meta.json"
            local = local / "meta.json"
        local.write_bytes(get(path))
    elif action == "push":
        for file in local.rglob("*") if local.is_dir() else [local]:
            if file.is_file() and file.name not in args.get("exclude", []):
                assert file.name != "meta.json"
                put(str(file.relative_to(args["workspaceDir"])), file.read_bytes())
    else:
        raise ValueError(action)
    return dict(ok=True)


def run(mode, root, mp):
    project, task = fixture._write_project_and_task(root)
    with pytest.MonkeyPatch.context() as setup:
        fixture.authoritative_project_pull.__wrapped__(setup)
        fixture.authoritative_task_pull.__wrapped__(setup)
        fixture.successful_side_effects.__wrapped__(setup)
        submitted = fixture._submit(root, task)
        assert submitted["ok"], submitted
    sid = submitted["task"]["submission_id"]
    pk = f"shared/projects/{project}/meta.json"
    tk = f"shared/tasks/{task}/meta.json"
    for path in (pk, tk):
        meta = json.loads((root / path).read_bytes())
        meta["team_id"] = "alpha"
        put(path, json.dumps(meta).encode())
    mp.setattr(server, "_filesync", filesync)
    http = []
    send = urllib.request.urlopen

    def cancel():
        path = f"/api/v1/projects/{project}/tasks/{task}/cancel"
        if mode == "split":
            path += "?split=1"
        req = urllib.request.Request(os.environ["AGENTTEAMS_CONTROLLER_URL"] + path,
                                     data=json.dumps(dict(reason="operator", submissionId=sid)).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with send(req, timeout=10) as response:
                http.append(f"cancel={response.status}")
                assert mode != "split"
        except urllib.error.HTTPError as e:
            assert mode == "split" and e.code == 500 and b"injected task write failure" in e.read(), e
            http.append("cancel=500")
        assert json.loads(get(pk))["tasks"][0]["status"] == "cancelled"
        assert json.loads(get(tk))["status"] == ("submitted" if mode == "split" else "cancelled")

    def record(request, *args, **kwargs):
        name = "project" if "/projects/" in request.full_url else "task"
        if name == "project" and not http and mode in ("conflict", "split"):
            cancel()
        if name == "project" and mode == "last":
            if len(http) == 2:
                cancel()
            else:
                project_meta = json.loads(get(pk))
                project_meta["title"] = f"edit {len(http)}"
                put(pk, json.dumps(project_meta).encode())
        try:
            response = send(request, *args, **kwargs)
        except urllib.error.HTTPError as e:
            http.append(f"{name}={e.code}")
            raise
        http.append(f"{name}={response.status}")
        return response

    mp.setattr(urllib.request, "urlopen", record)
    if mode == "before":
        cancel()
    if mode == "snapshot":
        sync = server._sync_project

        def intercept(*args, **kwargs):
            cancel()
            return sync(*args, **kwargs)

        mp.setattr(server, "_sync_project", intercept)
    result = fixture._tool_payload("projectflow", dict(
        role="leader", action="accept_task_result", workspaceDir=str(root),
        payload=dict(projectId=project, taskId=task, submissionId=sid,
                     resultStatus="SUCCESS", summary="Ready.")))
    node = json.loads(get(pk))["tasks"][0]
    row = json.loads(get(tk))
    retry = None
    if mode == "split":
        req = urllib.request.Request(
            os.environ["AGENTTEAMS_CONTROLLER_URL"] + f"/api/v1/projects/{project}/tasks/{task}/cancel",
            data=json.dumps(dict(reason="operator", submissionId=sid)).encode(),
            headers={"Content-Type": "application/json"})
        try:
            with send(req, timeout=10) as response:
                retry = response.status
        except urllib.error.HTTPError as exc:
            retry = exc.code
        if retry == 200:
            assert json.loads(get(pk))["tasks"][0]["status"] == "cancelled"
            assert json.loads(get(tk))["status"] == "cancelled"
    print(json.dumps(dict(case=mode, http=http, cancel_retry=retry, ok=result["ok"], accepted=result.get("accepted"),
                          synced=result.get("synced"), error=result.get("error"),
                          node=node["status"], decision=bool(node.get("cancellation")),
                          task=row["status"], history=[x["action"] for x in row["history"]])),
          flush=True)


for iteration in range(int(os.getenv("REPEATS", "10"))):
    for case in ("normal", "before", "snapshot", "conflict", "split", "last"):
        with tempfile.TemporaryDirectory() as directory, pytest.MonkeyPatch.context() as patch:
            run(case, Path(directory), patch)
