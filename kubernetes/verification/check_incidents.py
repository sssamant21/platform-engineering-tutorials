"""Run against reviewed chapters with assertions enabled. No cluster access."""
import io
import math
import re
import socket
import subprocess
import sys
from contextlib import redirect_stdout
from copy import deepcopy
from hashlib import sha256
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch

import jsonschema
import kubernetes_validate as kv
import yaml

root = Path(__file__).resolve().parents[1] / "chapters"


def blocks(n, language):
    s = next(root.glob(f"0{n}-*.md")).read_text(encoding="utf8")
    return re.findall(r"^```" + language + r"\n(.*?)^```", s, re.M | re.S)


def validate(obj):
    for version in ("1.34.0", "1.37.0"):
        kv.validate(obj, version, strict=True)


docs = {}
snippets = {}
queries = []
for n in range(61, 71):
    queries.extend(blocks(n, "promql"))
    for i, b in enumerate(blocks(n, "yaml")):
        for obj in yaml.safe_load_all(b):
            if 'kind' not in obj:
                snippets[n, i] = obj
                continue
            key = (n, obj['kind'], obj['metadata']['name'])
            assert key not in docs
            docs[key] = obj
            if obj['kind'] not in ('NodePool', 'VerticalPodAutoscaler'):
                validate(obj)
assert len(docs) == 23 and len(snippets) == 8
# Pinned upstream OpenAPI schemas, without server defaulting, admission or CEL.
for path, digest, kind in zip(sys.argv[1:3],
        ['893b556b1a92c38ac417369c61abe2dadea7dec3661b3c74a450b6e540287064',
         '01f6d3342d3b2133d2c7f1e7191a4349bb9143259116fdc69f0b4344fffd2038'],
        ['VerticalPodAutoscaler', 'NodePool'], strict=True):
    data = Path(path).read_bytes()
    assert sha256(data).hexdigest() == digest
    crd, = [o['spec'] for o in yaml.safe_load_all(data) if o and o['spec']['names']['kind'] == kind]
    schema, = [v['schema']['openAPIV3Schema'] for v in crd['versions'] if v['name'] == 'v1']
    obj, = [o for o in docs.values() if o['kind'] == kind]
    assert obj['apiVersion'] == crd['group'] + '/v1'
    validator = jsonschema.Draft4Validator(schema)
    validator.validate(obj)
    if kind == 'VerticalPodAutoscaler':
        validator.validate({**obj, **snippets[67, 2]})
        validator.validate({**obj, 'spec': {**obj['spec'], **snippets[67, 3]}})
    else:
        assert obj['spec']['template']['spec']['nodeClassRef']['kind'] == 'EC2NodeClass'

for i in range(2, 6):
    h = deepcopy(docs[66, 'HorizontalPodAutoscaler', 'cpu-demo'])
    h['spec'].update(snippets[66, i])
    validate(h)
probe = deepcopy(docs[62, 'Pod', 'bad-config'])
probe['spec']['containers'][0].update(snippets[62, 4])
validate(probe)
cfg = deepcopy(docs[62, 'ConfigMap', 'demo-config'])
cfg['data'].update(snippets[62, 2]['data'])
validate(cfg)
print('21 built-ins, 2 CRs and 8 contextual fragments passed')
for n, marker in [(63, 'ch063 simulated failure'), (65, 'ch065-failure')]:
    cmd = docs[n, 'Pod', 'crash-demo']['spec']['containers'][0]['command']
    assert cmd == ['/bin/sh', '-c', f"echo '{marker}'; exit 42"] or cmd == ['/bin/sh', '-c', f'echo {marker}; exit 42']
    result = subprocess.run(cmd, text=True, capture_output=True)
    assert result.returncode == 42 and result.stdout.strip() == marker
container = probe['spec']['containers'][0]
ref = container['env'][0]['valueFrom']['configMapKeyRef']
assert ref['name'] == cfg['metadata']['name'] and ref['key'] not in docs[62, 'ConfigMap', 'demo-config']['data']
for value, expected in [('wrong', False), (cfg['data'][ref['key']], True)]:
    r = subprocess.run(container['command'] + container['args'], env={'REQUIRED_SETTING': value},
                       text=True, capture_output=True)
    assert (r.returncode == 0 and r.stdout.strip() == 'configuration verified') == expected

dns = docs[64, 'Pod', 'dns-debug']['spec']['containers'][0]['args'][0]
for suffix, ip1, ip2, ok in [('lab.local.', '1', '1', True), ('LOCAL', '1', '1', True),
                             ('cluster.local', '1', '2', False), ('lab.local', None, None, False),
                             ('lab.local', '1', None, False), ('', '1', '1', False)]:
    def lookup(name, port, type):
        if name != 'kubernetes.default':
            assert name == 'kubernetes.default.svc.' + suffix.lower().rstrip('.') + '.'
        ip = ip2 if name == 'kubernetes.default' else ip1
        if not ip:
            raise socket.gaierror(-2, 'missing')
        return [(0, 0, 0, '', ('192.0.2.' + ip, port))]
    with patch.object(Path, 'read_text', return_value=f'search ch064.svc.{suffix}'), \
            patch.object(socket, 'getaddrinfo', lookup), redirect_stdout(io.StringIO()):
        try:
            exec(dns, {})
        except (SystemExit, ValueError):
            assert not ok
        else:
            assert ok
print('2 command failures, 2 configuration outcomes and 6 resolver cases passed')


class Fault(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(self.server.code)
        self.send_header('Content-Length', str(self.server.length))
        self.end_headers()
        self.wfile.write(self.server.body)


for n, app in [(66, 'cpu-demo'), (70, 'scaling-demo')]:
    template = docs[n, 'Deployment', app]['spec']['template']
    worker = template['spec']['containers'][0]
    service = docs[n, 'Service', app]['spec']
    hpa = docs[n, 'HorizontalPodAutoscaler', app]['spec']
    assert hpa['scaleTargetRef']['name'] == app and service['selector'] == template['metadata']['labels']
    assert service['ports'][0]['targetPort'] == worker['readinessProbe']['httpGet']['port'] == 8080
    client = docs[n, 'Pod', 'load-client']['spec']
    assert client['restartPolicy'] == 'Never' and client['activeDeadlineSeconds'] == 360
    api = {'__name__': 'test'}
    load = {'__name__': 'test'}
    exec(worker['args'][0], api)
    exec(client['containers'][0]['args'][0], load)
    assert load['run'].__defaults__ == (app, 180, 900)
    for handler in [api['Handler'], Fault]:
        with HTTPServer(('127.0.0.1', 0), handler) as http:
            thread = Thread(target=http.serve_forever, daemon=True)
            thread.start()
            host = '127.0.0.1:' + str(http.server_port)
            try:
                if handler is Fault:
                    for http.code, http.length, http.body in [(503, 2, b'ok'), (200, 2, b'no'),
                                                              (200, 3, b'ok'), (200, 3, b'ok!')]:
                        with redirect_stdout(io.StringIO()) as log:
                            assert not load['run'](host, attempts=5)
                        assert log.getvalue().startswith('success 0 errors 3 ')
                else:
                    for route, code in [('/ready', 200), ('/unknown', 404)]:
                        c = HTTPConnection(host, timeout=5)
                        c.request('GET', route)
                        assert c.getresponse().status == code
                        c.close()
                    with redirect_stdout(io.StringIO()) as log:
                        assert load['run'](host, attempts=3)
                    assert log.getvalue().startswith('success 3 errors 0 ')
            finally:
                http.shutdown()
                thread.join()
print('14 loopback cases across both servers and load clients passed')

assert (101*100)//150 == 67 and 200*100//400 == 50
assert math.ceil(4*90/60) == 6 and 63/60 < 1.1
assert (300-100-20)//20-3 == 6 and (400-40-80)//26 == 10
assert (350-100)//20 == 12 and 20*20+100-350 == 150
assert min(3200//500, 12//2, 8, 5) == 5 and math.ceil(12/5) == 3
assert 2500*40*1024*8/1e6 == 819.2 and math.isclose(819.2*1.2, 983.04)
assert (1000-650-150-80)//10 == 12 and 50*1024//16 == 3200
assert 78/.75 == 104 and math.ceil(55/.85/2/10) == 4 and 55+8-60 == 3
assert 60*1.25 == 75 and round(100*(90-75)/90, 1) == 16.7
print('Utilization, connections, placement, network, storage and growth arithmetic passed')
assert len(queries) == 27
rules = {'groups': [{'name':'syntax', 'rules':[
    {'record':f'lab:query_{i}', 'expr':expr} for i, expr in enumerate(queries)]}]}
subprocess.run(['promtool','check','rules','/dev/stdin'], input=yaml.safe_dump(rules),
               text=True, check=True)

# Boundary cases from the Chapter 065 and 070 incident worksheets.
assert (120 + 2280) / (12000 + 8000) == .12 and 2280 / 2400 == .95
assert 120 / 12000 == .01 and 2280 / 8000 == .285
assert [bad / 5000 < .005 for bad in [24, 25, 12, 9]] == [True, False, True, True]
assert (15*20 + 10*40 + 10*60 + 10*20)*60 - 500 == 89500
assert 35/3600 < .01 <= 36/3600
assert [desired + math.ceil(desired*.25) + 2 for desired in [8, 9, 20]] == [12, 14, 27]
assert 250//27 == 9 and 2*4 <= 9 < 2*5
assert math.ceil(4*37/60) == math.ceil(4*37.5/60) == 3
slots = min(3200//500, 12, 8)
assert slots == 6 and math.ceil(12/slots) == 2 and math.ceil(7/slots) + math.ceil(5/slots) == 3
print('Incident and capacity boundary checks passed')
