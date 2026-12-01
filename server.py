"""Single HTTP application for video, fiction and Agent decomposition."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs, quote, unquote
from urllib.request import urlopen, build_opener, ProxyHandler
import webbrowser

from workspace import Workspace

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get('DECONSTRUCT_DATA', ROOT/'data'))
APP_ID = 'deconstruct-v1'
workspace = None
DATA_ID = hashlib.sha256(os.fsencode(DATA.resolve())).hexdigest()[:20]


def build_id():
    files = [ROOT/name for name in ('server.py','workspace.py','report_formats.py',
                                    'web/index.html','web/app.js','web/charts.js','web/style.css',
                                    'web/deconstruct.ico')]
    files += sorted((ROOT/'processors').rglob('*.py'))
    return hashlib.sha256(b''.join(p.read_bytes() for p in files if p.is_file())).hexdigest()[:20]


BOOT_BUILD = build_id()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def local(self):
        host = self.headers.get('Host', '')
        return host in {f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'} and self.headers.get('Origin','http://'+host)=='http://'+host

    def reply(self, value, status=200, mime='application/json', filename=None):
        payload = value if isinstance(value,bytes) else json.dumps(value,ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Content-Length',str(len(payload)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        if filename:
            self.send_header('Content-Disposition',"attachment; filename=deconstruct-report.md; filename*=UTF-8''"+quote(filename,safe=''))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if not self.local():
            return self.reply({'error':'仅供本机访问。'},403)
        path = urlsplit(self.path).path
        assets = {'/':('index.html','text/html'),'/app.js':('app.js','text/javascript'),
                  '/charts.js':('charts.js','text/javascript'),
                  '/favicon.ico':('deconstruct.ico','image/x-icon'),
                  '/style.css':('style.css','text/css')}
        if path in assets:
            name,mime=assets[path]
            return self.reply((ROOT/'web'/name).read_bytes(),mime=mime)
        if path=='/api/health':
            return self.reply({'app':APP_ID,'build':BOOT_BUILD,'data':DATA_ID})
        try:
            if path=='/api/reports':
                return self.reply(workspace.list())
            if path=='/api/collections':
                return self.reply(workspace.collections())
            match=re.fullmatch(r'/api/reports/(video|book|agent)/([a-f0-9]{32})(/download)?',path)
            if match:
                kind,key,download=match.groups()
                item=workspace.get(kind,key)
                if download:
                    if item['status'] != 'completed' and not (kind == 'book' and item['markdown'] and (
                        item.get('chapter_notes') or item['status'] == 'paused'
                    )):
                        raise ValueError('报告完成后即可导出。')
                    return self.reply(item['markdown'].encode('utf-8'),mime='text/markdown',filename=item['title'][:100]+'.md')
                return self.reply(item)
        except (ValueError,OSError) as error:
            return self.reply({'error':str(error)},404)
        return self.reply({'error':'未找到页面。'},404)

    def do_POST(self):
        if not self.local():
            return self.reply({'error':'请求来源无效。'},403)
        path=urlsplit(self.path).path
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=40*1024*1024:
                raise ValueError('请提交40MB以内的文件或内容。')
            payload=self.rfile.read(length)
            if path=='/api/reports/book':
                query=parse_qs(urlsplit(self.path).query)
                # Provider settings stay in the request/task memory, never in persisted metadata.
                settings=json.loads(unquote(self.headers.get('X-AI-Settings','%7B%7D')))
                return self.reply(dict(workspace.books.start(payload,query.get('title',['小说.pdf'])[0],config=settings),kind='book'),202)
            data=json.loads(payload)
            if not isinstance(data, dict):
                raise ValueError('请求内容无效。')
            match=re.fullmatch(r'/api/reports/book/([a-f0-9]{32})/continue',path)
            if match:
                return self.reply(workspace.books.continue_chapters(match[1]),202)
            match=re.fullmatch(r'/api/collections/(video|book|agent)',path)
            if match:
                return self.reply(workspace.create_collection(match[1],data),201)
            match=re.fullmatch(r'/api/reports/(video|book|agent)/([a-f0-9]{32})/placement',path)
            if match:
                workspace.place_report(match[1],match[2],data.get('collection'))
                return self.reply({'ok':True})
            match=re.fullmatch(r'/api/reports/(video|agent)',path)
            if match:
                return self.reply(workspace.start(match[1],data),202)
            match=re.fullmatch(r'/api/reports/video/([a-f0-9]{32})/(term|retry|revise)',path)
            if match:
                key,action=match.groups()
                if action=='term':
                    workspace.video.term(key,data)
                elif action=='retry':
                    workspace.video.retry(key)
                else:
                    return self.reply({'id':workspace.video.revise(key),'kind':'video'},202)
                return self.reply({'ok':True})
            raise ValueError('未找到该操作。')
        except (ValueError,KeyError,TypeError,OSError) as error:
            return self.reply({'error':str(error)[:400]},400)


def running_address(ports, *, warn_previous_build=False):
    opener=build_opener(ProxyHandler({}))
    for port in ports:
        address=f'http://127.0.0.1:{port}'
        try:
            with opener.open(address+'/api/health',timeout=0.5) as response:
                status=json.load(response)
        except (OSError,ValueError):
            continue
        if isinstance(status,dict) and status.get('app')==APP_ID and status.get('data')==DATA_ID:
            if status.get('build')==BOOT_BUILD:
                return address
            if warn_previous_build:
                raise SystemExit('发现旧版解构仍在运行。等正在生成的任务结束后，请关闭标题为「解构 deconstruct」的旧命令窗口，再从桌面打开。关闭浏览器标签页不会停止旧服务。')
    return None


def open_address(address, launch_browser):
    print(address,flush=True)
    if launch_browser:
        webbrowser.open(address)


class LocalServer(ThreadingHTTPServer):
    # Windows can allow a second listener to bind when SO_REUSEADDR is set.
    allow_reuse_address = False


def main():
    global workspace
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=8796)
    parser.add_argument('--open',action='store_true')
    options=parser.parse_args()
    ports=range(options.port,options.port+12)
    existing=running_address(ports,warn_previous_build=options.open)
    if existing:
        open_address(existing,options.open)
        return
    server=None
    for port in ports:
        try:
            server=LocalServer(('127.0.0.1',port),Handler)
            break
        except OSError:
            continue
    if server is None:
        raise SystemExit('没有可用端口，请关闭旧窗口后重试。')
    DATA.mkdir(parents=True,exist_ok=True)
    instance=(DATA/'instance.lock').open('a+b')
    try:
        import msvcrt
        if instance.tell()==0:
            instance.write(b'0');instance.flush()
        instance.seek(0);msvcrt.locking(instance.fileno(),msvcrt.LK_NBLCK,1)
    except OSError:
        server.server_close()
        instance.close()
        # A simultaneous launch may have acquired the lock before HTTP is ready.
        deadline=time.monotonic()+4
        while True:
            existing=running_address(ports,warn_previous_build=options.open)
            if existing:
                open_address(existing,options.open)
                return
            if not options.open or time.monotonic()>=deadline:
                break
            time.sleep(0.2)
        raise SystemExit('这套解构工作台已经打开。更新后请关闭旧工作台窗口再启动。')
    workspace=Workspace(DATA)
    address=f'http://127.0.0.1:{server.server_port}'
    open_address(address,options.open)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        server.server_close();instance.close()


if __name__=='__main__':
    main()
