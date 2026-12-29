"""Strictly check literal YAML in PowerShell here-strings with sample values."""
from collections import Counter
from pathlib import Path
import re
import kubernetes_validate as kv
import yaml
from markdown_it import MarkdownIt

parser = MarkdownIt()
counts = Counter()
excluded = Counter()
expected = Counter()
for p in sorted((Path(__file__).resolve().parents[1] / 'chapters').glob('*.md')):
    n = p.name[:3]
    for t in parser.parse(p.read_text(encoding='utf8')):
        if t.type != 'fence' or t.info != 'powershell':
            continue
        for m in re.finditer(r"""@(['"])\n(.*?)\n\1@""", t.content, re.S):
            if 'apiVersion:' not in m[2]:
                continue
            source = m[2]
            if m[1] == '"':
                for key, value in {'$ro':'false', '$selector':'{}', '$Claim':'rwo-data',
                                   '$Name':'sample', '$ClassName':'sample-sc', '$Mode':'ReadWriteOnce',
                                   '$nonce':'sample', '$snapClass':'sample-snap', '$restoreSize':'2Gi', '$sc':'sample-sc'}.items():
                    source = source.replace(key, value)
                if '$' in source:
                    raise ValueError((n, [x for x in source.splitlines() if '$' in x]))
            for obj in yaml.safe_load_all(source):
                kind = obj['kind']
                loc = (n, t.map[0]+1, kind)
                try:
                    kv.validate(obj, '1.37.0', strict=True)
                except kv.SchemaNotFoundError:
                    excluded[kind] += 1
                    continue
                except kv.ValidationError as exc:
                    field = {'005':"'three'",'011':'totallyNotAValidField'}.get(n)
                    if kind != 'Deployment' or not field or field not in str(exc):
                        raise
                    expected[n] += 1
                    continue
                counts['valid'] += 1
                if kind in ('Deployment','StatefulSet','DaemonSet'):
                    spec = obj['spec']
                    labels = spec['template']['metadata']['labels']
                    for k, v in spec['selector'].get('matchLabels', {}).items():
                        if labels.get(k) != v:
                            raise ValueError((loc, k, v))
                        counts['selector pairs'] += 1
                if kind == 'Pod':
                    spec = obj['spec']
                    volumes = {v['name'] for v in spec.get('volumes', [])}
                    for c in spec['containers'] + spec.get('initContainers', []):
                        for mount in c.get('volumeMounts', []):
                            if mount['name'] not in volumes:
                                raise ValueError((loc, mount['name']))
                            counts['mounts'] += 1
print(counts, excluded, expected)
if expected != {'005':1, '011':1}:
    raise ValueError('Check intentional failures')
