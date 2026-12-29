"""Generate lab objects using the installed kubectl against loopback discovery only."""
import json
import os
import re
import shlex
import subprocess
import tempfile
import threading
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import kubernetes_validate as kv
from markdown_it import MarkdownIt


class Discovery(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split('?')[0]
        docs = {
            '/api':dict(kind='APIVersions',apiVersion='v1',versions=['v1']),
            '/apis':dict(kind='APIGroupList',apiVersion='v1',groups=[]),
            '/api/v1':dict(kind='APIResourceList',apiVersion='v1',groupVersion='v1',
                           resources=[dict(kind='Pod',name='pods',namespaced=True,verbs=['create'])]),
        }
        if path not in docs:
            self.send_error(404)
            return
        data = json.dumps(docs[path]).encode()
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)


counts = Counter()
with tempfile.TemporaryDirectory() as home, ThreadingHTTPServer(('127.0.0.1',0),Discovery) as server:
    threading.Thread(target=server.serve_forever,daemon=True).start()
    env = dict(os.environ,HOME=home,KUBECONFIG=home+'/config',NO_PROXY='127.0.0.1',no_proxy='127.0.0.1')
    parser = MarkdownIt()
    for p in sorted((Path(__file__).resolve().parents[1]/'chapters').glob('*.md'))[:10]:
        for t in parser.parse(p.read_text(encoding='utf8')):
            if t.type != 'fence' or t.info not in ('powershell','bash'):
                continue
            for line in t.content.splitlines():
                match = re.fullmatch(r'(?:Invoke-Ch\d+\w+|k8lab) ((?:-n ch[\w-]+ )?(?:create namespace |create deployment |run ).*)',line)
                if not match:
                    continue
                args=shlex.split(match[1].removesuffix(' &&'))
                cmd=['kubectl','--server=http://127.0.0.1:'+str(server.server_port),*args]
                end=cmd.index('--') if '--' in cmd else len(cmd)
                cmd[end:end]=['--dry-run=client','-o','json']
                obj=json.loads(subprocess.check_output(cmd,env=env,timeout=30))
                kv.validate(obj,'1.37.0',strict=True)
                kind=obj['kind']
                counts[kind]+=1
                if kind=='Deployment':
                    name=obj['metadata']['name']
                    spec=obj['spec']
                    if spec['replicas']!=2 or spec['selector']['matchLabels']!={'app':name} or spec['template']['metadata']['labels']['app']!=name:
                        raise ValueError(p)
                if kind=='Pod':
                    if obj['spec']['restartPolicy']!='Never' or obj['spec']['containers'][0]['command']!=args[args.index('--')+1:]:
                        raise ValueError(p)
    server.shutdown()
if counts != {'Namespace':9,'Deployment':6,'Pod':3}:
    raise ValueError(counts)
print(counts)
