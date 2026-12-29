"""Exercise Chapter 019/020 Job generation against a loopback CronJob fixture."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import json
import os
import re
import shlex
import subprocess

import kubernetes_validate as kv
import yaml

api = {'name':'batch','versions':[{'groupVersion':'batch/v1','version':'v1'}]}
api['preferredVersion']=api['versions'][0]
docs={
    '/api':dict(kind='APIVersions',apiVersion='v1',versions=['v1']),
    '/api/v1':dict(kind='APIResourceList',apiVersion='v1',groupVersion='v1',resources=[]),
    '/apis':dict(kind='APIGroupList',apiVersion='v1',groups=[api]),
    '/apis/batch/v1':dict(kind='APIResourceList',apiVersion='v1',groupVersion='batch/v1',
                           resources=[dict(kind=k,name=k.lower()+'s',singularName=k.lower(),
                                           namespaced=True,verbs=['get','list','create']) for k in ('Job','CronJob')])
}


class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        path=self.path.split('?')[0]
        if path not in docs:
            self.send_error(404)
            return
        data=json.dumps(docs[path]).encode()
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)


with TemporaryDirectory() as home, ThreadingHTTPServer(('127.0.0.1',0),Fixture) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    config=Path(home)/'config'
    config.write_text(json.dumps(dict(apiVersion='v1',kind='Config',clusters=[
        dict(name='fixture',cluster=dict(server='http://127.0.0.1:'+str(server.server_port)))],
        contexts=[dict(name='fixture',context=dict(cluster='fixture'))],
        **{'current-context':'fixture'})),encoding='utf8')
    env=dict(os.environ,HOME=home,NO_PROXY='127.0.0.1',no_proxy='127.0.0.1',KUBECONFIG=str(config))
    folder=Path(__file__).resolve().parents[1]/'chapters'
    for n in (19,20):
        text=next(folder.glob(f'0{n}*')).read_text(encoding='utf8')
        cron=yaml.safe_load(re.search(r"@'\n(apiVersion: batch/v1\nkind: CronJob\n.*?)\n'@",text,re.S)[1])
        name=cron['metadata']['name']
        cron['metadata']['uid']='a0123456-0000-0000-0000-000000000001'
        cron['spec']['suspend']=n==20
        docs[f'/apis/batch/v1/namespaces/ch0{n}/cronjobs/{name}']=cron
        args=shlex.split(re.search(r'^Invoke-Ch0\d+Kubectl (-n \w+ create job .+)$',text,re.M)[1])
        result=subprocess.check_output(['kubectl','--kubeconfig',str(config),*args,'--dry-run=client','-o','json'],
                                       env=env,timeout=35)
        job=json.loads(result)
        kv.validate(job,'1.37.0',strict=True)
        m=job['metadata']
        owner,=m['ownerReferences']
        if not (owner['controller'] and owner['uid']==cron['metadata']['uid'] and
                m['annotations']['cronjob.kubernetes.io/instantiate']=='manual' and
                'batch.kubernetes.io/cronjob-scheduled-timestamp' not in m['annotations'] and
                job['spec']['template']['spec']['containers'][0]['command']==
                cron['spec']['jobTemplate']['spec']['template']['spec']['containers'][0]['command']):
            raise ValueError(n)
        print(m['name'],'PASS')
    server.shutdown()
