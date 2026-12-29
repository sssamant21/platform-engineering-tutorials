"""Checks for Chapters 021–030. Use a reviewed checkout, without credentials.
Pass a directory containing standard-install.yaml, traefik-helm-chart-43.3.1/traefik
and cilium-1.20.6.tgz. See 021-030.md for exact sources and limitations.
"""
from pathlib import Path
import copy, json, shlex, re, sys, jsonschema, yaml, subprocess, tempfile, socket, threading, http.client
from collections import Counter
from http.server import HTTPServer
import kubernetes_validate as kv

if not __debug__:
    raise RuntimeError('Enable Python assertions')
base = Path(sys.argv[1]).resolve()
stats = Counter()
objects = {}
policies = []
crds = {(o['spec']['names']['kind'],v['name']):v['schema']['openAPIV3Schema']
        for o in yaml.load_all((base/'standard-install.yaml').read_text(),Loader=getattr(yaml,'CSafeLoader',yaml.SafeLoader)) if o and o.get('kind')=='CustomResourceDefinition'
        for v in o['spec']['versions'] if v['served']}

def validate(o):
    for ver in ['1.34.0','1.37.0']:
        kv.validate(o,ver,strict=True)

chapters = sorted((Path(__file__).resolve().parents[1]/'chapters').glob('*.md'))
for n in range(21,31):
    s=chapters[n-1].read_text(encoding='utf8')
    assert s.startswith(f'# Chapter 0{n}')
    files={}
    for m in re.finditer(r"^(@'|@\"|```yaml)\n(.*?)\n(?:'@|\"@|```)([^\n]*)",s,re.M|re.S):
        raw=m[2].replace('PLACEHOLDER','worker').replace('NODE_A','worker').replace('NODE_B','worker2')
        if m[3].endswith('.yaml'):
            files[m[3].split('\\')[-1]]=raw
        for o in yaml.safe_load_all(raw):
            kind=o.get('kind')
            if not kind:
                if 'service' in o:
                    values=raw
                else:
                    validate(dict(apiVersion='v1',kind='Pod',metadata=dict(name='example'),
                                  spec=dict(containers=[dict(name='app',image='nginx')],**o)))
                    stats['wrapped fragments']+=1
                continue
            spec=o.get('spec',{})
            name=o.get('metadata',{}).get('name')
            objects[n,kind,name]=o
            if kind=='Cluster':
                roles=Counter(x['role'] for x in o['nodes'])
                assert roles=={'control-plane':1,'worker':3 if n==23 else 2}
                assert o.get('networking',{}).get('disableDefaultCNI',False)==(n==30)
                stats['kind layouts']+=1
                continue
            if kind in ('Gateway','HTTPRoute'):
                jsonschema.Draft4Validator(crds[kind,'v1']).validate(o)
                stats['gateway schemas']+=1
                continue
            validate(o)
            stats['native']+=1
            if kind in ('Deployment','StatefulSet'):
                assert spec['selector']['matchLabels'].items()<=spec['template']['metadata']['labels'].items()
                stats['selectors']+=1
            if kind=='NetworkPolicy' and n==30:
                policies.append(o)
            if name=='oom-demo':
                c=spec['containers'][0]
                assert spec['restartPolicy']=='Never' and c['resources']['limits']['memory']=='32Mi'
                assert '96 * 1024 * 1024' in c['command'][-1]
                compile(c['command'][-1],'oom','exec')
                stats['bounded OOM definitions']+=1
    for src,steps in re.findall(r"\(Get-Content [.]\\([\w-]+.yaml) -Raw\)((?:[.]Replace\([^)]+\))+)",s):
        raw=files[src]
        for a,b in re.findall(r"Replace\('([^']+)','([^']+)'\)",steps):
            assert a in raw
            raw=raw.replace(a,b)
        dest=next(line.split("\\")[-1] for line in s.splitlines() if src+" -Raw)"+steps in line)
        files[dest]=raw
        validate(yaml.safe_load(raw))
        stats['derived']+=1

def render(name,chart,namespace,opts):
    data=subprocess.check_output(['helm','template',name,str(base/chart),'-n',namespace,
                                  '--kube-version','1.37.0',*opts],text=True)
    return {(o['kind'],o['metadata']['name']):o['spec'] if 'spec' in o else o
            for o in yaml.safe_load_all(data) if o}

with tempfile.TemporaryDirectory() as d:
    f=Path(d)/'values.yaml'
    f.write_text(values)
    t=render('traefik','traefik-helm-chart-43.3.1/traefik','edge',['-f',str(f),'--api-versions','gateway.networking.k8s.io/v1'])
    assert t['Service','traefik']['type']=='ClusterIP'
    assert {80,443}<={x['port'] for x in t['Service','traefik']['ports']}
    assert t['GatewayClass','traefik']['controllerName']=='traefik.io/gateway-controller'
    assert t['IngressClass','traefik']['controller']=='traefik.io/ingress-controller'
    assert not any(k=='Gateway' for k,_ in t)
    container=t['Deployment','traefik']['template']['spec']['containers'][0]
    port=objects[29,'Gateway','web-gateway']['spec']['listeners'][0]['port']
    assert any(x['name']=='web' and x['containerPort']==port for x in container['ports'])
    assert '--providers.kubernetesgateway' in container['args']
    c=render('cilium','cilium-1.20.6.tgz','kube-system',['--set','image.pullPolicy=IfNotPresent','--set','ipam.mode=kubernetes'])
    assert c['ConfigMap','cilium-config']['data']['ipam']=='kubernetes'
    assert ('DaemonSet','cilium') in c and ('Deployment','cilium-operator') in c
    stats['chart renders']=2

# Execute only the HTTP handler from this reviewed fixture, using a private marker and loopback.
code=objects[27,'Deployment','echo']['spec']['template']['spec']['containers'][0]['command'][-1]
with tempfile.TemporaryDirectory() as d:
    marker=Path(d)/'hold'
    scope={}
    exec(code.split('HTTPServer((')[0].replace('/tmp/hold',str(marker)),scope)
    with HTTPServer(('127.0.0.1',0),scope['Handler']) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            for held in [False,True,False]:
                marker.touch() if held else marker.unlink(missing_ok=True)
                for path in ['/','/ready']:
                    conn=http.client.HTTPConnection(*server.server_address,timeout=4)
                    conn.request('GET',path)
                    res=conn.getresponse()
                    assert res.status==(503 if held and path=='/ready' else 200)
                    if res.status==200:
                        assert res.read().decode().strip()==socket.gethostname()
                    conn.close()
                    stats['HTTP']+=1
        finally:
            server.shutdown()
            thread.join()

# Only model the matchLabels, numeric ports and Pod peers used here.
def match(sel,labels):
    assert set(sel)<={'matchLabels'}
    return sel.get('matchLabels',{}).items()<=labels.items()

namespaces={ns:{'kubernetes.io/metadata.name':ns} for ns in ['kube-system','ch030-app','ch030-client']}
clients={name:(o['metadata']['namespace'],o['metadata']['labels']) for (n,k,name),o in objects.items() if n==30 and k=='Pod'}
api=('ch030-app',objects[30,'Deployment','api']['spec']['template']['metadata']['labels'])
dns=('kube-system',{'k8s-app':'kube-dns'})

def allows(side,local,remote,port,proto):
    ns,labels=local
    peer,other=remote
    rules=[p['spec'] for p in active if p['metadata']['namespace']==ns and side in p['spec']['policyTypes']
           and match(p['spec']['podSelector'],labels)]
    for spec in rules:
        for rule in spec.get(side.lower(),[]):
            if {'port':port,'protocol':proto} not in rule['ports']:
                continue
            for r in rule['from' if side=='Ingress' else 'to']:
                if (match(r['namespaceSelector'],namespaces[peer]) if 'namespaceSelector' in r else ns==peer) and match(r['podSelector'],other):
                    return True
    return not rules

assert len(policies)==8 and len(clients)==3
for count,omit,group,expected in [(0,'','approved',set(clients)),(2,'','approved',set()),(4,'','approved',set()),
    (6,'','approved',{'client-allowed'}),(8,'','approved',{'client-internal','client-allowed'}),
    (8,'ingress','approved',{'client-internal'}),(8,'egress','approved',{'client-internal'}),
    (8,'','paused',{'client-internal'}),(8,'','approved',{'client-internal','client-allowed'})]:
    namespaces['ch030-client']['access-group']=group
    active=[p for p in policies[:count] if p['metadata']['name']!='allow-approved-api-'+omit]
    for name,client in clients.items():
        for dest,port,proto,want in [(api,80,'TCP',name in expected),(dns,53,'TCP',count!=2),(dns,53,'UDP',count!=2)]:
            got=allows('Ingress',dest,client,port,proto) and allows('Egress',client,dest,port,proto)
            assert want==got,(name,count,omit,group,port,proto)
            stats['policy model']+=1

# For a matching incoming Pod on distinct, equally resourced hostnames.
for n,deploy in [(23,'spread-min-domains'),(25,'strict-spread')]:
    dep=objects[n,'Deployment',deploy]['spec']
    tpl=dep['template']
    constraint=tpl['spec']['topologySpreadConstraints'][0]
    assert match(constraint['labelSelector'],tpl['metadata']['labels'])
    assert constraint['whenUnsatisfiable']=='DoNotSchedule'
    assert constraint['topologyKey']=='kubernetes.io/hostname'
    assert constraint['nodeAffinityPolicy']==constraint['nodeTaintsPolicy']=='Honor'
    size=dep['replicas']
    for domains in (size-1,size):
        counts=[1]*(size-1)+[0]*(domains-size+1)
        minimum=0 if domains<constraint['minDomains'] else min(counts)
        legal=[i for i,x in enumerate(counts) if x+1-minimum<=constraint['maxSkew']]
        assert legal==([] if domains<size else [size-1])
        stats['spread decisions']+=1

# Check both published negative patches against the success manifests.
chapter=chapters[28].read_text(encoding='utf8')
for payload,tag in re.findall(r"^'(\[.*\])' .*bad-(ingress|route)\.json",chapter,re.M):
    kind,name=('Ingress','web') if tag=='ingress' else ('HTTPRoute','web-route')
    variant=copy.deepcopy(objects[29,kind,name])
    op,=json.loads(payload)
    assert op['op']=='replace' and op['value']=='missing-service'
    node=variant
    for key in op['path'].split('/')[1:-1]:
        node=node[int(key)] if isinstance(node,list) else node[key]
    assert op['path'].endswith('/name') and node['name']=='web'
    node['name']=op['value']
    if kind=='Ingress':
        validate(variant)
    else:
        jsonschema.Draft4Validator(crds[kind,'v1']).validate(variant)
    stats['broken references']+=1
assert stats['broken references']==2
# Local trust and DNS SAN only. A matching certificate cannot prove live routing.
cmd=shlex.split(re.search(r'    (openssl req .*?)\n    if ',chapter,re.S)[1].replace(chr(96),''))
with tempfile.TemporaryDirectory() as d:
    subprocess.run(cmd,cwd=d,check=True,capture_output=True)
    for host,valid in [('web.ch029.test',True),('unmatched.ch029.test',False)]:
        result=subprocess.run(['openssl','verify','-CAfile','ch029.crt','-verify_hostname',host,'ch029.crt'],
                              cwd=d,capture_output=True,text=True)
        assert (result.returncode==0)==valid
        if not valid:
            assert 'hostname mismatch' in result.stderr
        stats['certificate names']+=1
print(stats)
