"""Offline checks for the actual examples in 011–020. Run with the curriculum dependencies."""
import copy
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

import kubernetes_validate as kv
import yaml
from markdown_it import MarkdownIt

root = Path(__file__).resolve().parents[1]
files = sorted((root / 'chapters').glob('*.md'))[10:20]
counts = Counter()
objects = {}
updates = []


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def validate(obj):
    for version in ('1.34.0','1.37.0'):
        kv.validate(obj,version,strict=True)


def merge(obj, patch):
    for key,value in patch.items():
        if isinstance(value,dict):
            merge(obj.setdefault(key,{}),value)
        else:
            obj[key] = value


def apply(obj,patch):
    if isinstance(patch,dict):
        merge(obj,patch)
        return
    # Only the three literal test/replace patches on probe paths.
    for op in patch:
        keys = op['path'].strip('/').split('/')
        parent = obj
        for key in keys[:-1]:
            parent = parent[int(key)] if isinstance(parent,list) else parent[key]
        if op['op']=='test':
            check(parent[keys[-1]] == op['value'],op)
        else:
            check(op['op']=='replace' and keys[-1] in parent,op)
            parent[keys[-1]]=op['value']


def inspect(obj):
    if isinstance(obj,list):
        for item in obj:
            inspect(item)
    elif isinstance(obj,dict):
        cmd=obj.get('command',[])
        if cmd[:2] in (['sh','-c'],['/bin/sh','-c'],['sh','-ec']):
            subprocess.run(['sh','-n'],input=cmd[2],text=True,check=True)
            counts['shell']+=1
        for value in obj.values():
            inspect(value)


for file in files:
    n=int(file.name[:3])
    counts['chapters']+=1
    for t in MarkdownIt().parse(file.read_text(encoding='utf8')):
        if t.type!='fence':
            continue
        if t.info=='powershell':
            docs=re.findall(r"@'\n(.*?)\n'@",t.content,re.S)
            for patch in re.findall(r"^'([\[{].*)'\s*\|",t.content,re.M):
                action=re.search(r' patch (\w+) ([\w-]+) --type=',t.content)
                check(action,(n,patch))
                updates.append((n,action[1],action[2],json.loads(patch)))
        elif t.info=='yaml':
            docs=[t.content]
        else:
            continue
        for raw in docs:
            for obj in yaml.safe_load_all(raw):
                if not isinstance(obj,dict) or 'kind' not in obj:
                    counts['fragments']+=1
                    continue
                kind=obj['kind']
                name=obj['metadata']['name']
                ns=obj['metadata'].get('namespace')
                if n==11 and name in ('invalid','invalid-field'):
                    try:
                        validate(obj)
                    except kv.SchemaNotFoundError:
                        check(obj['apiVersion']=='apps/v99',obj)
                        obj['apiVersion']='apps/v1'
                    except kv.ValidationError as exc:
                        check('totallyNotAValidField' in str(exc),exc)
                        del obj['spec']['totallyNotAValidField']
                    else:
                        raise ValueError('Negative example unexpectedly passed')
                    validate(obj)
                    counts['negative and repaired']+=1
                    continue
                validate(obj)
                counts['valid']+=1
                inspect(obj)
                objects[n,ns,kind.lower(),name]=obj
                if kind in ('DaemonSet','Deployment','StatefulSet'):
                    spec=obj['spec']
                    check(spec['selector']['matchLabels'].items() <= spec['template']['metadata']['labels'].items(),name)
                    counts['selectors']+=1
                if name=='oversized':
                    control=copy.deepcopy(obj)
                    resources=control['spec']['containers'][0]['resources']
                    check(resources['requests']['cpu']==resources['limits']['cpu']=='2',n)
                    resources['requests']['cpu']='100m'
                    validate(control)
                    counts['quota controls']+=1


def backends(ch,ns,service):
    return [v for (a,b,k,_),v in objects.items() if (ch,ns)==(a,b) and k in ('deployment','statefulset')
            and service['spec']['selector'].items() <= v['spec']['template']['metadata']['labels'].items()]


for (n,ns,kind,name),obj in objects.items():
    if kind=='service':
        matches=backends(n,ns,obj)
        check(len(matches)==1,(n,ns,name))
        counts['services']+=1
        if matches[0]['kind']=='StatefulSet':
            check(obj['spec']['clusterIP']=='None' and matches[0]['spec']['serviceName']==name,(n,name))
            counts['headless']+=1
    if kind=='resourcequota':
        total=0
        for (a,b,k,_),work in objects.items():
            if (a,b)!=(n,ns) or k not in ('deployment','pod') or work['metadata']['name']=='oversized':
                continue
            spec=work['spec']
            pod=spec['template']['spec'] if k=='deployment' else spec
            for container in pod['containers']:
                total+=int(container['resources']['requests']['cpu'].removesuffix('m'))*spec.get('replicas',1)
        cap=int(obj['spec']['hard']['requests.cpu'])*1000
        check(total=={12:50,15:60}[n] and total+100<=cap<total+2000,(n,total,cap))
        counts['budgets']+=1
for n,kind,name,patch in updates:
    ns='ch012-dev' if n==12 else f'ch{n:03}'
    obj=copy.deepcopy(objects[n,ns,kind,name])
    apply(obj,patch)
    validate(obj)
    if kind=='service':
        check(not backends(n,ns,obj),n)
    counts['patched']+=1
print(counts)
check((counts['services'],counts['headless'],counts['negative and repaired'],counts['budgets'],counts['patched'])==(11,4,2,2,13),counts)
