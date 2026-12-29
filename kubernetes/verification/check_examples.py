"""Run from kubernetes/ with kubectl and pwsh on PATH. Reads help only."""
import csv
import json
import re
import subprocess
import sys
from collections import Counter
from functools import cache
from pathlib import Path

from markdown_it import MarkdownIt

parser = MarkdownIt("commonmark").enable("table")
here = Path(__file__).resolve().parent
blocks = []
rows = []
unexpected = []
cli = re.compile(r'(?<![\w-])(?:kubectl|Invoke-Ch\d+(?:Kubectl|Kind|Minikube))\s+(.*)', re.I)
verb = re.compile(r'^(?:--?(?:kubeconfig|context|namespace|n|as|as-group|request-timeout|cluster|user)(?:=|\s+)\S+\s+)*([a-z][a-z-]*)(?:\s+([a-z][a-z-]*))?\b')
groups = set("auth certificate config create rollout set top".split())


@cache
def options(path):
    result = subprocess.run(['kubectl', *path, *([] if path == ('options',) else ['--help'])], capture_output=True, text=True, check=True)
    return set(re.findall(r'(?m)^\s+(?:-\w, )?(--[\w-]+)\b', result.stdout))


common = options(('options',))
for p in sorted((here.parent / 'chapters').glob('*.md')):
    number = p.name[:3]
    counts = Counter()
    for t in parser.parse(p.read_text(encoding="utf-8")):
        if t.type == 'heading_open' and t.tag == 'h2':
            counts['sections'] += 1
        if t.type != 'fence':
            continue
        counts[t.info] += 1
        if t.info == 'powershell':
            blocks.append(dict(chapter=number, line=t.map[0]+1, code=t.content))
            if re.search(r'^kind create cluster ', t.content, re.M):
                counts['kind'] += 1
        if t.info not in ('powershell', 'bash'):
            continue
        for i, line in enumerate(t.content.splitlines(), t.map[0]+2):
            if line.strip().startswith('#'):
                continue
            m = cli.search(line)
            if not m:
                continue
            cmd = m[1].split(' -- ', 1)[0].split('|', 1)[0]
            v = verb.match(cmd)
            if not v or v[1] not in ('get describe logs apply diff delete scale wait exec expose run version '
                                    'port-forward cordon uncordon drain label annotate patch replace explain '
                                    'taint api-resources api-versions cluster-info debug events edit cp proxy '
                                    'auth certificate config create rollout set top').split():
                counts['skipped'] += 1
                continue
            path = (v[1],)
            if v[1] in groups and v[2]:
                path += (v[2],)
                if path in [('create', 'service'), ('create', 'secret')]:
                    sub = re.match(r'\s+([a-z-]+)\b', cmd[v.end():])
                    if sub:
                        path += (sub[1],)
            flags = set(re.findall(r'(?<!\S)--[a-zA-Z][\w-]*', cmd))
            missing = flags - common - options(path)
            if missing:
                unexpected.append((number, i, path, sorted(missing)))
            counts['commands'] += 1
            counts['long_flags'] += len(flags)
    rows.append([number, *[counts[k] for k in 'sections powershell bash yaml python promql sql kind commands long_flags skipped'.split()]])
print('Candidate exceptions', unexpected, file=sys.stderr)
print('Help calls', options.cache_info(), file=sys.stderr)
subprocess.run(['pwsh', '-NoProfile', '-File', str(here/'parse.ps1')],
               input=json.dumps(blocks), text=True, check=True, stdout=sys.stderr)
if unexpected:
    sys.exit(1)
out = csv.writer(sys.stdout, lineterminator='\n')
out.writerow('chapter sections powershell bash yaml python promql sql kind commands long_flags skipped'.split())
out.writerows(rows)
