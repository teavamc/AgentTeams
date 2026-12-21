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
    for size in [960,390]:
        for version in ['before','after']:
            page = browser.new_page(viewport={'width':size,'height':900}, locale='zh-CN')
            page.set_default_timeout(30000)
            page.on('pageerror', lambda e:print(e,flush=True))
            requests=[]
            def handle(route):
                url=route.request.url
                if '/api/' in url:print('request',url,flush=True)
                if '/monitoring/' in url or '/monitoring?' in url:
                    requests.append(url)
                    assert 'worker=dev' in url and 'limit=1' in url
                    stage=['restarted','control','replacement'][len(requests)-1]
                    route.fulfill(json=json.loads(Path('evidence/main-'+stage+'.json').read_text()),headers={'Cache-Control':'no-store'})
                elif '/api/' in url:route.fulfill(json={'task':{}})
                elif url.endswith('.js'):route.continue_(url=host+'/'+version+'.js')
                elif url.endswith('.css'):route.continue_()
                elif url==host+'/':
                    route.fulfill(content_type='text/html',body='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/screen.css"><body><main id="root" style="max-width:840px;margin:auto;padding:20px"></main><script src="/bundle.js"></script></body></html>''')
                else:route.abort()
            page.route('**/*',handle)
            page.goto(host+'/')
            page.get_by_text('安装项目依赖',exact=True).first.wait_for()
            button=page.get_by_role('button',name='Worker 运行诊断')
            assert not requests
            def capture(name):
                print(size,name,len(requests),page.locator('body').evaluate('(b)=>b.scrollWidth'),flush=True)
                assert page.locator('body').evaluate('(b)=>b.scrollWidth')<=size
                page.locator('main').screenshot(path=f'evidence/{name}-{size}.png',animations='disabled')
            if version=='before':
                assert not button.count()
                capture('before')
            else:
                button.click()
                page.get_by_text('OOMKilled',exact=False).wait_for()
                assert len(requests)==1
                capture('after')
                page.get_by_role('button',name='刷新', exact=True).click()
                page.get_by_text('Error',exact=True).wait_for()
                assert not page.get_by_text('OOMKilled',exact=False).count()
                capture('control')
                page.get_by_role('button',name='刷新',exact=True).click()
                page.get_by_text('当前内存上限 8.00 GiB').wait_for()
                assert not page.get_by_text('OOMKilled',exact=False).count()
                assert len(requests)==3
                capture('replacement')
            page.close()
    browser.close()
