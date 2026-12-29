"""Run with assertions enabled on reviewed chapters only. Uses loopback and promtool 3.5."""
from pathlib import Path
from itertools import product
from tempfile import TemporaryDirectory
from http.client import HTTPConnection
from http.server import HTTPServer
from threading import Thread
from contextlib import redirect_stdout
import io
import json
import re
import subprocess
import sys
import time

import kubernetes_validate as kv
import yaml

root = Path(__file__).resolve().parents[1] / 'chapters'


def blocks(n, language):
    text = next(root.glob(f'0{n}-*.md')).read_text(encoding='utf8')
    return re.findall(r'^```' + language + r'\n(.*?)^```', text, re.M | re.S)


def example(n):
    env = {"__name__": "test"}
    code, = blocks(n, 'python')
    exec(code, env)
    return env


def invalid(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(args)


docs = []
for n in range(51, 61):
    for block in blocks(n, 'yaml'):
        for obj in yaml.safe_load_all(block):
            if 'apiVersion' in obj:
                for version in ('1.34.0', '1.37.0'):
                    kv.validate(obj, version, strict=True)
                docs.append(obj)
print(len(docs), 'objects on both baselines')
evaluate = example(51)['evaluate']
for counts in list(product(range(6), repeat=3))[1:]:
    q, survivors, safe = evaluate(counts)
    assert q == (sum(counts) + 2) // 2
    assert survivors == [sum(counts[:i] + counts[i+1:]) for i in range(3)]
    assert safe == (max(counts) * 2 < sum(counts))
for counts in ([], [0], [True], [-1, 3], [2.1]):
    invalid(evaluate, counts)

zone = example(54)['zone_check']
for ready, cpu, surge in product(product(range(4), repeat=3), (10000, 15000, 16000), (0, 2000)):
    rows = zone(list(zip("ABC", ready, [cpu]*3)), 30000, surge=surge)
    for i, (_, left, margin, ok, fits) in enumerate(rows):
        assert left == sum(ready[:i] + ready[i+1:]) and ok == (left >= 2)
        assert margin == 2 * cpu - 30000 - surge and fits == (2 * cpu >= 30000 + surge)
print('215 voting layouts, 5 invalid inputs and 384 capacity scenarios passed')

server = next(d for d in docs if d['kind'] == 'Deployment' and d['metadata']['namespace'] == 'ch053')
code = server['spec']['template']['spec']['containers'][0]['args'][0]
code = code.replace('("0.0.0.0", 8080)', '("127.0.0.1", 0)').replace('server.timeout =', 'print(server.server_port)\n    server.timeout =')
assert '0.0.0.0' not in code
with subprocess.Popen([sys.executable, '-u', '-c', code], stdout=subprocess.PIPE, text=True) as p:
    try:
        conn = HTTPConnection('127.0.0.1', int(p.stdout.readline()), timeout=20)
        conn.request("GET", "/slow")
        assert p.stdout.readline().strip() == 'slow started'
        time.sleep(5)
        p.terminate()
        response = conn.getresponse()
        assert response.status == 200 and response.read() == b'ok\n'
        assert p.wait(timeout=10) == 0
        assert p.stdout.read().splitlines() == ['draining', 'slow completed', 'stopped']
        conn.close()
    finally:
        if p.poll() is None:
            p.kill()
print('SIGTERM during slow request passed')

summary = example(55)['summarize']
assert summary([('ok', x) for x in range(1, 21)] + [('transport_error', 1)]) == (20, 21, 19)
assert summary([('bad_response', 10)]) == (0, 1, None)
for rows in ([], [('ok', -2)], [('ok', float('nan'))], [('unknown', 1)]):
    invalid(summary, rows)
timeline = example(56)['timeline']
event = dict(metadata={}, involvedObject=dict(kind='Pod', uid='one'), reason='Failed')
doc = dict(kind='EventList', apiVersion='v1', items=[event])
for field, label in [('creationTimestamp', 'created'), ('firstTimestamp', 'legacy-first'),
                     ('eventTime', 'first'), ('lastTimestamp', 'legacy-last')]:
    (event['metadata'] if label == 'created' else event)[field] = '2026-01-02T05:00:00+05:00'
    assert timeline(doc, 'one')[0][:2] == ('2026-01-02T00:00:00.000000+00:00', label)
event['series'] = dict(count=4, lastObservedTime='2026-01-02T00:01:00Z')
assert timeline(doc, 'one')[0][1:] == ('series-last', 'Failed', 4)
assert timeline(doc, 'other') == []
for count in (0, -1, True, None):
    event['series']['count'] = count
    invalid(timeline, doc, 'one')
print('6 probe summary and 10 Event cases passed')

capture = example(58)['Capture']
labels = dict(alertname='test', team='training', cluster='lab', service='example-api')
with HTTPServer(('127.0.0.1', 0), capture) as listener:
    listener.timeout = 3
    for group, statuses, truncated, expected in [
        ('firing', ['firing'], 0, 200), ('resolved', ['resolved'], 0, 200),
        ('firing', ['resolved', 'firing'], 0, 200), ('resolved', ['firing'], 0, 400),
        ('firing', ['resolved'], 0, 400), ('firing', ['firing'], False, 400),
        ('firing', ['firing'], 1, 400), ('firing', [], 0, 400)]:
        payload = dict(receiver='training-webhook', version='4', status=group, truncatedAlerts=truncated,
                       alerts=[dict(labels=labels, status=status) for status in statuses])
        with redirect_stdout(io.StringIO()):
            t = Thread(target=listener.handle_request)
            t.start()
            c = HTTPConnection(*listener.server_address, timeout=5)
            c.request('POST', '/alerts', body=json.dumps(payload))
            assert c.getresponse().status == expected
            c.close()
            t.join()
print('8 webhook checks passed')

metrics = example(60)['metrics']
series = {}
for second in range(0, 1501, 30):
    for line in metrics(second).decode().splitlines():
        if line.startswith('#'):
            continue
        name, value = line.split()
        series.setdefault(name.replace('{', '{job="ch060-training",'), []).append(value)
exprs = blocks(60, 'promql')
checks = []
for minute, error, latency, compliance in [(5, 0, .095, 1), (15, .1, .65, .9), (24, 0, .095, 1)]:
    for expr, value in zip(exprs, [100, error, latency, compliance]):
        checks.append(dict(expr=expr, eval_time=f'{minute}m', exp_samples=[dict(labels='{}', value=value)]))
rule = yaml.safe_load(blocks(60, 'yaml')[1])['groups'][0]['rules'][0]
fired = dict(exp_labels=rule['labels'], exp_annotations=rule['annotations'])
alerts = [dict(eval_time=f'{minute}m', alertname=rule['alert'], exp_alerts=[fired] if minute == 15 else [])
          for minute in (10, 15, 24)]
with TemporaryDirectory() as folder:
    path = Path(folder)
    (path/'rules.yaml').write_text(blocks(60, 'yaml')[1])
    case = dict(interval='30s', input_series=[dict(series=k, values=' '.join(v)) for k,v in series.items()],
                promql_expr_test=checks, alert_rule_test=alerts)
    (path/'test.yaml').write_text(yaml.safe_dump(dict(rule_files=['rules.yaml'], evaluation_interval='30s',
                                                     fuzzy_compare=True, tests=[case])))
    subprocess.run(['promtool', 'test', 'rules', 'test.yaml'], cwd=folder, check=True)
print('12 SLI values and 3 alert states passed')
