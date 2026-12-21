import json,pathlib
for n in ('before','after','node','replacement','receipt'):
 obj=json.load(open('main-results/'+n+'.json'))
 keys={'task_kind','task_id','main_task_id','team_id','status','spec','title','assigned_to','step_id','depends_on','parent_task_id','revision_of'}
 def trim(l):return {k:v for k,v in l.items() if k in keys}
 clean=trim(obj)
 if 'execution' in obj:clean['execution']={k:obj['execution'][k] for k in ['state','generation']}
 if 'tasks' in obj:clean['tasks']=[trim(d) for d in obj['tasks']]
 if n=='receipt':clean=obj
 pathlib.Path('evidence/'+n+'.json').write_text(json.dumps(clean,indent=2,sort_keys=True)+'\n')
