"""Exercise two MCP workspaces and read the Controller event timeline."""
import os, sys, tempfile, json, subprocess, urllib.request
from pathlib import Path
from unittest.mock import patch
root=Path.cwd()
sys.path.insert(0,str(root/'plugins/teamharness/mcp'))
import server
assert Path(server.__file__).resolve()==root/'plugins/teamharness/mcp/server.py'
rev=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
base=sys.argv[1]
key='shared/tasks/t1/meta.json'
task_url=base+'/api/v1/tasks/t1/meta'
def get():
    with urllib.request.urlopen(task_url) as response:
        return response.headers['ETag'],response.read()
def trial(w,case,n):
    history=[dict(action='progress',seq=i+1,note=str(i),ts='2026-01-01T00:00:00Z',actor='worker:alice',**{'from':'in_progress','to':'in_progress'}) for i in range(n)]
    task=dict(project_id='p1',task_id='t1',status='in_progress',assigned_to='@alice:example.test',history_seq=n,history=history,room_id='!room:example.test')
    project=dict(project_id='p1',team_id='alpha-team',title='Pilot',status='active',plan_type='dag',tasks=[dict(task_id='t1',title='Test',status='in_progress',depends_on=[])])
    with urllib.request.urlopen(base+'/fixture',json.dumps(dict(project=project,task=task)).encode()) as response:
        assert response.status==204
    pending=case!='serial'
    commit=server.sync._commit_task_meta
    calls=[]
    puts=[]
    def filesync(args):
        nonlocal pending
        action,path=args['action'],args['path']
        if action=='pull':
            dest=Path(args['workspaceDir'])
            if path=='shared/tasks/t1':
                path=key
                data=get()[1]
            else:
                assert path=='shared/projects/p1/meta.json'
                data=json.dumps(project).encode()
            (dest/path).parent.mkdir(parents=True,exist_ok=True)
            (dest/path).write_bytes(data)
            return {'ok':True}
        if action=='push':
            assert 'meta.json' in args['exclude']
            return {'ok':True}
        assert path==key and action in ('etag','cat')
        if pending and case=='after_pull' and action=='etag':
            pending=False
            call('B')
        etag,data=get()
        return dict(ok=True,etag=etag,content=data.decode())
    def put(*args,**kwargs):
        nonlocal pending
        if pending and case=='before_put':
            pending=False
            call('B')
        r=commit(*args,**kwargs)
        assert r.get('ok') or r.get('conflict'),r
        puts.append('ok' if r.get('ok') else '409')
        return r
    def call(note):
        op=dict(workspaceDir=str(w/note),role='worker',action='report_progress',payload=dict(taskId='t1',projectId='p1',note=note))
        r=json.loads(server.call_tool('taskflow',op)['content'][0]['text'])
        assert r['ok'] and r['synced'],r
        calls.append([note,r['task']['history_seq']])
    env=dict(AGENTTEAMS_AGENT_ROLE='worker',AGENTTEAMS_WORKER_NAME='alice',AGENTTEAMS_MATRIX_DOMAIN='example.test',AGENTTEAMS_CONTROLLER_URL=base,NO_PROXY='127.0.0.1')
    with patch.dict(os.environ,env,clear=True),patch.object(server,'_filesync',filesync),patch.object(server.sync,'_commit_task_meta',put):
        if case=='serial':call('B')
        call('A')
        with urllib.request.urlopen(base+'/api/v1/projects/p1/events?limit=100&team=alpha-team') as response:
            events=json.load(response)['events']
        final=json.loads(get()[1])
    assert len(calls)==2 and puts.count('409')==int(case=='before_put')
    assert len(events)==len(final['history']) and final['status']=='in_progress' and final['assigned_to']==task['assigned_to']
    return dict(sha=rev,case=case,initial=n,successful=calls,puts=puts,events=len(events),tail=[[e['seq'],e['note']] for e in events[-2:]],history_seq=final['history_seq'])
for n in (0,50):
    for case in ('serial','after_pull','before_put'):
        for i in range(int(sys.argv[2])):
            with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
                print(json.dumps(dict(trial=i+1,**trial(Path(tmp),case,n))),flush=True)
