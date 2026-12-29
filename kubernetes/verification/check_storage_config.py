"""Use a reviewed checkout without credentials. Pass the VolumeSnapshot CRD file."""
from collections import Counter
from pathlib import Path
import hashlib, jsonschema, os, re, shutil, subprocess, sys, tempfile
import yaml
import kubernetes_validate as kv

if not __debug__:
    raise RuntimeError("Assertions required")
stats=Counter()
crd=yaml.safe_load(Path(sys.argv[1]).read_text(encoding='utf8'))
assert crd['metadata']['name']=='volumesnapshots.snapshot.storage.k8s.io'
schema=next(v['schema']['openAPIV3Schema'] for v in crd['spec']['versions'] if v['name']=='v1' and v['served'])
chapters={n:next((Path(__file__).resolve().parents[1]/'chapters').glob(f'0{n}-*')).read_text(encoding='utf8') for n in range(31,41)}

def validate(obj):
    for version in ('1.34.0','1.37.0'):
        kv.validate(obj,version,strict=True)

def run(*args,**kw):
    return subprocess.check_output(args,text=True,**kw)

def rendered(text):
    items={o['kind']:o for o in yaml.safe_load_all(text) if o}
    for o in items.values():
        validate(o)
        stats['rendered objects']+=1
    if 'Deployment' in items:
        d=items['Deployment']['spec']
        labels=d['template']['metadata']['labels']
        assert d['selector']['matchLabels'].items()<=labels.items()
        svc=items['Service']['spec']
        assert svc['selector'].items()<=labels.items()
        c=d['template']['spec']['containers'][0]
        assert any(svc['ports'][0]['targetPort'] in [p['containerPort'],p.get('name')] for p in c['ports'])
    return items

def check_manifests():
    subs={'$Name':'sample','$ClassName':'sample-sc','$Mode':'ReadWriteOnce','$selector':'{"kubernetes.io/hostname":"worker"}',
          '$Claim':'rwo-data','$ro':'false','$sc':'sample-sc','$nonce':'test','$snapClass':'snap','$restoreSize':'2Gi'}
    for n in range(31,41):
        blocks=re.findall(r"""@['"]\n((?:kind: Cluster\n)?apiVersion:.*?)\n['"]@""",chapters[n],re.S)
        if n<38: blocks+=re.findall(r'```yaml\n(apiVersion:.*?)\n```',chapters[n],re.S)
        for raw in blocks:
            for k,v in subs.items():
                raw=raw.replace(k,v)
            for obj in yaml.safe_load_all(raw):
                kind=obj['kind']
                if kind=='Cluster':
                    assert obj['nodes']==[{'role':'control-plane'}]
                    stats['kind layouts']+=1
                elif kind=='VolumeSnapshot':
                    jsonschema.Draft4Validator(schema).validate(obj)
                    assert obj['spec']['source']=={'persistentVolumeClaimName':'source-data'}
                    stats['snapshot CRD']+=1
                else:
                    validate(obj)
                    stats['native']+=1
                if kind=='Pod':
                    spec=obj['spec']
                    for c in spec['containers']:
                        for m in c.get('volumeMounts',[])+c.get('volumeDevices',[]):
                            assert m['name'] in [v['name'] for v in spec['volumes']]
                        cmd=c.get('command',[])
                        if cmd and cmd[0]=='sh' and 'c' in cmd[1] and len(cmd)>2:
                            run('sh','-n',input=cmd[2])
                            stats['shell syntax']+=1
                if n==33 and obj['metadata'].get('name')=='sample':
                    if kind=='PersistentVolumeClaim':
                        for mode in ['ReadWriteOncePod','ReadWriteMany','ReadOnlyMany']:
                            obj['spec']['accessModes']=[mode]
                            validate(obj)
                            stats['mode variants']+=1
                    else:
                        spec['containers'][0]['volumeMounts'][0]['readOnly']=True
                        spec['volumes'][0]['persistentVolumeClaim']['readOnly']=True
                        validate(obj)
                        stats['mode variants']+=1

def charts():
    assert run('helm','version','--short').startswith('v4.')
    for n,release,path,repo,tag in [(38,'demo','ch038-web','nginx','stable-alpine'),(40,'capstone','ch040/chart','busybox','1.36.1')]:
        for variant in (['default','cli','prod','bad'] if n==38 else ['default','bad']):
            opts=[]
            if variant=='cli':
                opts=['--set','replicaCount=3']
            if n==38 and variant in ['prod','bad']:
                opts=['-f','ch038-prod-like-values.yaml']
            if variant=='bad':
                opts+=['--set-string',f'image.tag=ch0{n}-absent','--set-string','image.pullPolicy=Never']
            run('helm','lint',path,'--strict',*opts)
            data=rendered(run('helm','template',release,path,'-n',f'ch0{n}',*opts))
            assert set(data)=={'Deployment','Service'}
            expected='demo-ch038-web' if n==38 else 'capstone-app'
            assert all(o['metadata']['name']==expected for o in data.values())
            d=data['Deployment']['spec']
            assert d['replicas']==(3 if n==38 and variant!='default' else 2)
            c=d['template']['spec']['containers'][0]
            assert c['image']==repo+':'+(f'ch0{n}-absent' if variant=='bad' else tag)
            assert c['imagePullPolicy']==('Never' if variant=='bad' else 'IfNotPresent')
            if n==40:
                assert {e['valueFrom']['configMapKeyRef']['key'] for e in c['env']}=={'APP_MODE','REQUIRED_SETTING'}
                assert all(e['valueFrom']['configMapKeyRef']['name']=='ch040-settings' for e in c['env'])
                run('sh','-n',input=c['command'][2])
                run('sh','-n',input=c['readinessProbe']['exec']['command'][2])
            stats['Helm lint and render']+=1

def overlays():
    def build(path):
        items=rendered(run('kubectl','kustomize',str(path)))
        stats['Kustomize builds']+=1
        return items
    base=Path('ch039/base')
    stage=Path('ch039/overlays/staging')
    prod=stage.parent/'production'
    k=stage/'kustomization.yaml'
    build(base)
    def check(path,count,level=None):
        out=build(path)
        prefix='prod' if path==prod else 'staging'
        ns='ch039-production' if path==prod else 'ch039-staging'
        assert all(o['metadata']['namespace']==ns for o in out.values())
        d=out['Deployment']
        assert d['metadata']['name']==prefix+'-web' and d['spec']['replicas']==count
        c=d['spec']['template']['spec']['containers'][0]
        if level:
            cm=out['ConfigMap']
            assert c['envFrom'][0]['configMapRef']['name']==cm['metadata']['name']
            assert cm['data']=={'APP_MODE':path.name,'LOG_LEVEL':level}
            return cm['metadata']['name']
        return c
    check(stage,1)
    check(prod,3)
    snippets=re.findall(r'```yaml\n(.*?)\n```',chapters[39],re.S)
    replacement,env,stg,production=snippets[-4:]
    k.write_text(replacement+'\n')
    c=check(stage,1)
    assert c['image']=='nginx:stable' and c['readinessProbe']['initialDelaySeconds']==3
    for path,extra in [(stage,stg),(prod,production)]:
        patch=path/f'patch-{path.name}.yaml'
        key='        - name: nginx'
        assert patch.read_text().count(key)==1
        patch.write_text(patch.read_text().replace(key,key+'\n'+env))
        with (path/'kustomization.yaml').open('a') as f:
            f.write('\n'+extra+'\n')
    old=check(stage,1,'info')
    stable=check(prod,3,'warn')
    backup=k.read_text()
    k.write_text(backup.replace('LOG_LEVEL=info','LOG_LEVEL=debug'))
    assert check(stage,1,'debug')!=old and check(prod,3,'warn')==stable
    rejected=stage.parent/'rejected'
    shutil.copytree(stage,rejected)
    patch=rejected/'patch-staging.yaml'
    patch.write_text(patch.read_text().replace('replicas: 1','replicas: 0'))
    check(rejected,0)
    probe=rejected/'patch-readiness.yaml'
    original=probe.read_text()
    assert 'value: nginx' in original
    probe.write_text(original.replace('value: nginx','value: wrong-container'))
    failed=subprocess.run(['kubectl','kustomize',str(rejected)],capture_output=True,text=True)
    assert failed.returncode and 'test' in failed.stderr.lower(),failed.stderr
    stats['negative patch']+=1
    k.write_text(backup)
    assert check(stage,1,'info')==old and check(prod,3,'warn')==stable
    for mode in ['lab','fault','lab']:
        cm=build('ch040/config/overlays/'+mode)['ConfigMap']
        assert cm['metadata']['name']=='ch040-settings' and cm['metadata']['namespace']=='ch040'
        assert cm['data']==({'APP_MODE':'lab'} if mode=='fault' else {'APP_MODE':'lab','REQUIRED_SETTING':'healthy'})

def rotation():
    root=Path('authority')
    root.mkdir()
    code=re.search(r"@'\n(import hashlib.*?)\n'@",chapters[37],re.S)[1].replace('/authority','authority')
    probe=re.search(r"\$check = @'\n(.*?)\n'@",chapters[40],re.S)[1].replace('/authority/','authority/')
    tokens={'A':'demo-v1','B':'demo-v2','unknown':'demo-other'}
    for v in 'AB':
        (root/v).write_text(hashlib.sha256(tokens[v].encode()).hexdigest())
    for phase in ['A','AB','B','invalid']:
        for field in ['versions','policy']:
            (root/field).write_text(phase)
        for version,token in tokens.items():
            allowed=phase!='invalid' and version in phase
            decision=f"{phase} {version} "+('accepted' if allowed else 'rejected')
            for test,args in [('inspect',[sys.executable,'-c',code,'inspect']),('ready',[sys.executable,'-c',code]),('shell',['sh','-c',probe])]:
                result=subprocess.run(args,env={'PATH':os.environ['PATH'],'TOKEN':token,'APP_TOKEN':token},capture_output=True,text=True)
                status=(3 if version=='unknown' else 4 if phase=='invalid' else 0) if test=='shell' else (2 if phase=='invalid' else int(test=='ready' and not allowed))
                assert result.returncode==status and not result.stderr,(phase,version,test)
                assert result.stdout.strip()==(decision if status==0 and test!='ready' else '')
                stats['rotation checks']+=1

check_manifests()
with tempfile.TemporaryDirectory() as work:
    original=Path.cwd()
    try:
        os.chdir(work)
        for n in [38,39,40]:
            for name,body in re.findall(r'Save `(ch0[34][089][^\x60]+)`[.:]\n\n```(?:yaml|gotemplate)\n(.*?)\n```',chapters[n],re.S):
                path=Path(name)
                assert path.resolve().is_relative_to(Path.cwd())
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_text(body+'\n',encoding='utf8')
        for name in ['authority','rotation-pod']:
            validate(yaml.safe_load(Path(f'ch040/{name}.yaml').read_text()))
            stats['native']+=1
        charts()
        overlays()
        rotation()
    finally:
        os.chdir(original)
print(stats)
