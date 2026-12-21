from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
import threading
class Only(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ['/before.js','/after.js','/screen.css']:return self.send_error(404)
        return super().do_GET()
server=ThreadingHTTPServer(('127.0.0.1',0),Only)
threading.Thread(target=server.serve_forever,daemon=True).start()
host='http://127.0.0.1:'+str(server.server_port)
from pathlib import Path
from playwright.sync_api import sync_playwright
import json
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path='/usr/bin/chromium')
    print(browser.version, flush=True)
    import re
    fixtures={s:json.loads(Path('evidence/'+s+'.json').read_text()) for s in ['before','node','after','receipt','replacement']}
    for size in (1440,390):
        for version in ('before','after'):
            page=browser.new_page(viewport={'width':size,'height':965},locale='zh-CN')
            page.set_default_timeout(15000)
            page.on('pageerror',lambda e: print('error',e,flush=True))
            posts=[]
            def handle(route):
                url=route.request.url
                if '/retry-execution/' in url:
                    posts.append((url,route.request.post_data_json))
                    route.fulfill(json=fixtures['receipt'])
                elif '/api/' in url:
                    if '/main/meta/' in url:
                        data=fixtures['after' if posts else 'before']
                    elif fixtures['node']['task_id'] in url:
                        data=fixtures['node']
                    elif fixtures['replacement']['task_id'] in url:
                        data=fixtures['replacement']
                    else:data={'task':{}}
                    route.fulfill(json=data)
                elif url==host+'/':
                    route.fulfill(content_type='text/html',body='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/screen.css"><body><main id="root" style="margin:auto;padding:20px"></main><script src="/'''+version+'''.js"></script></body></html>''')
                elif url.startswith(host):route.continue_()
                else:route.abort()
            page.route('**/*',handle)
            page.goto(host+'/')
            page.get_by_role('tab',name='拓扑图').click()
            page.get_by_role('button',name=re.compile('testing · 进行中')).click()
            page.get_by_role('heading',name='testing',exact=True).wait_for()
            page.get_by_text(fixtures['node']['task_id'], exact=True).wait_for()
            action=page.get_by_role('button',name='重新执行节点 testing')
            def capture(stage):
                page.mouse.move(4,4)
                page.wait_for_timeout(300)
                width=page.locator('body').evaluate('(el)=>el.scrollWidth')
                print(size,stage,len(posts),width,flush=True)
                assert width<=size
                page.screenshot(path=f'evidence/{stage}-{size}.png',full_page=True,animations='disabled')
            if version=='before':
                assert action.count()==0 and not posts
                capture('before')
            else:
                action.wait_for()
                capture('after')
                action.click()
                submit=page.get_by_role('button',name='确认重新执行')
                assert submit.is_disabled() and not posts
                page.get_by_label('重新执行原因').fill('test run stalled')
                capture('confirm')
                submit.click()
                page.get_by_role('button',name=re.compile('testing · 已派发')).click()
                page.get_by_text(fixtures['replacement']['task_id'],exact=True).wait_for()
                assert action.count()==0
                assert len(posts)==1 and posts[0][0].endswith('/'+fixtures['node']['task_id']+'/retry-execution/?team=alpha')
                assert posts[0][1]=={'mainTaskId':'main','generation':1,'reason':'test run stalled'}
                capture('replaced')
            page.close()
    browser.close()
