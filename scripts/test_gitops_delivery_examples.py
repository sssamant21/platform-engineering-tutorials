"""Offline tests of trusted GitOps 021–030 snippets. Requires Bash, curl, jq and the example checker dependencies."""
from base64 import b64encode
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread

from check_gitops_examples import ROOT, blocks


def examples(n, language):
    path, = ROOT.glob(f"*/{n:03}-*.md")
    return [s for _, lang, s in blocks(path) if lang == language]


def one(n, language, marker):
    snippet, = [s for s in examples(n, language) if marker in s]
    return snippet


def run(args, expected=0, **env):
    result = subprocess.run(args, cwd=work, timeout=15, capture_output=True,
                            env=dict(PATH=os.environ["PATH"], work=str(work), **env))
    if result.returncode not in ((1, 63) if expected == 'oversize' else (expected,)):
        raise AssertionError((args[0], expected, result.returncode, result.stderr[-350:]))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b'{"status":"ok"}' if self.path == '/healthz' else b'{"environment":"dev","feature_enabled":false}'
        mode = self.server.mode
        self.send_response(302 if mode == 'redirect' else 200)
        if mode == 'redirect':
            self.send_header("Location", "/healthz")
        self.end_headers()
        if mode == 'duplicate':
            body = body.replace(b'{', b'{"status":"bad",' if self.path == '/healthz' else b'{"environment":"bad",')
        elif mode == 'numeric':
            body = body.replace(b'false', b'0')
        elif mode == 'oversize':
            body += b' ' * 4100
        elif mode == 'malformed':
            body = b'{'
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def http_checks():
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            for n in (21, 26, 27, 28, 30):
                marker = 'status=$(curl' if n == 21 else "python - <<'PYTHON'"
                source = one(n, 'bash', marker)
                source = source[source.index(marker):].split('docker logs')[0]
                source = source.replace('8080', str(server.server_port))
                modes = ['ok', 'redirect', 'duplicate', 'oversize', 'malformed']
                if n in (27, 30):
                    modes.append('numeric')
                for mode in modes:
                    server.mode = mode
                    run(['bash', '-ec', source], 0 if mode == 'ok' else 'oversize' if n == 21 and mode == 'oversize' else 1)
        finally:
            server.shutdown()
            thread.join()


def scans():
    (work / 'gate.py').write_text(one(22, 'python', 'def evaluate('))
    clean, blocked = map(json.loads, examples(22, 'json'))
    row = clean['Results'][0]
    for value, code in [(clean, 0), (blocked, 1), (dict(clean, Results=[row, row]), 2),
                        (dict(clean, Results=[dict(row, Type='alpine')]), 2),
                        (dict(clean, Results=[dict(row, Class='lang-pkgs')]), 2),
                        (dict(clean, extra=float('nan')), 2),
                        ('{"SchemaVersion":2,' + json.dumps(clean)[1:], 2)]:
        (work / 'report.json').write_text(value if isinstance(value, str) else json.dumps(value))
        run([sys.executable, 'gate.py', 'report.json', 'demo-app:fixture'], code)


def statements():
    source = one(23, 'bash', 'jq -es')
    repo = 'registry.example.org/training/demo'
    digest = 'a' * 64
    predicate, = examples(23, 'json')
    (work / 'training-provenance.json').write_text(predicate)
    for mode in ['ok', 'digest', 'predicate', 'multiple']:
        statement = dict(_type='https://in-toto.io/Statement/v1',
                         predicateType='https://example.com/training/provenance/v1',
                         predicate={} if mode == 'predicate' else json.loads(predicate),
                         subject=[dict(name=repo, digest=dict(sha256='b'*64 if mode == 'digest' else digest))])
        envelope = dict(payloadType='application/vnd.in-toto+json',
                        payload=b64encode(json.dumps(statement).encode()).decode())
        (work / 'verified-envelopes.json').write_text((json.dumps(envelope)+'\n') * (2 if mode == 'multiple' else 1))
        run(['bash', '-c', source[source.index('jq -es'):]], 0 if mode == 'ok' else 1,
            IMAGE_REPO=repo, IMAGE_DIGEST='sha256:'+digest)
    line, = {line for s in examples(23, 'bash') for line in s.splitlines()
             if line.startswith('DOCKER_CONFIG="$reader" cosign verify --key ./cosign.pub ')}
    run(['bash', '-c', 'cosign() { return 1; }\n' + line + '\nexit 0'], 1)


def policies():
    for n in (24, 25):
        scope = {'__name__': 'lesson'}
        exec(one(n, 'python', 'def evaluate('), scope)
        policy, good, bad = map(json.loads, examples(n, 'json'))
        changed = deepcopy(policy)
        changed['demo-prod']['bypass'] = True
        cases = [(good, policy, False), (bad, policy, True), (dict(good, bypass=True), policy, True),
                 (good, changed, True)]
        if n == 25:
            extra = deepcopy(good)
            extra['stages']['demo-prod']['bypass'] = True
            cases.append((extra, policy, True))
        for record, rules, deny in cases:
            errors = scope['evaluate'](record, 'demo-prod', rules)
            if bool(errors) != deny:
                raise AssertionError((n, errors, deny))


def rollout():
    refs = one(29, 'bash', 'valid_ref() {')
    change = one(29, 'bash', 'change_image() (')
    source = refs[refs.index('valid_ref() {'):].split('create_lab()')[0]
    source += change[change.index('change_image() ('):].split('read -r -p')[0]
    source += """
lab() {
    case "$1" in
        get) if [[ "$*" == *jsonpath* ]]; then echo "$new"; else cat live.json; fi ;;
        patch) if [[ "$*" == *--dry-run* ]]; then return "$result"; fi
               touch wrote ;;
    esac
    return 0
}
if change_image "$old" "$new"; then exit 0; else exit 1; fi
"""
    prefix = 'registry.example.org/team/demo@sha256:'
    old, new = prefix + 'a'*64, prefix + 'b'*64
    for result, observed, expected in [(1, old, 1), (0, new, 1), (0, old, 0)]:
        container = dict(name='demo-app', image=observed)
        live = dict(metadata=dict(resourceVersion='71'), spec=dict(template=dict(spec=dict(containers=[container]))))
        (work / 'live.json').write_text(json.dumps(live))
        (work / 'wrote').unlink(missing_ok=True)
        run(['bash', '-c', source], expected, result=str(result), old=old, new=new)
        if (work / 'wrote').exists() != (expected == 0):
            raise AssertionError('unexpected write behavior')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        for check in (http_checks, scans, statements, policies, rollout):
            check()
            print(check.__name__, 'passed')
