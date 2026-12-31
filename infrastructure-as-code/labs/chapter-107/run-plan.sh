#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
engine=${1:-terraform}
case "$engine" in terraform|tofu) ;; *) exit 2 ;; esac
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1
cp -R native/. "$work/"
cd "$work"
unset TF_WORKSPACE TF_DATA_DIR TF_CLI_ARGS TF_CLI_ARGS_plan TF_CLI_ARGS_init TF_CLI_ARGS_show TF_VAR_design TF_CLI_ARGS_validate TF_CLI_ARGS_fmt
export CHECKPOINT_DISABLE=1
"$engine" fmt -recursive -check
"$engine" init -backend=false -input=false -no-color
"$engine" validate -no-color
python3 - "$engine" <<'PY'
import json,subprocess,sys
from pathlib import Path
exe=sys.argv[1]
from portal import read,plan,ROOT
from artifact import checksum,matches
orders=read(ROOT/'fixtures/orders.json')
search=read(ROOT/'fixtures/search.json')
for case,base,changes,reason in [
    ('orders',orders,{},None),('search',search,{},None),
    ('orders-limit',orders,{'replicas':4},None),('search-limit',search,{'replicas':5},None),
    ('production',orders,{'environment':'prod'},'Invalid environment'),
    ('wildcard',orders,{'environment':'*'},'Invalid environment'),
    ('negative',orders,{'replicas':-1},'Invalid environment'),
    ('fraction',orders,{'replicas':3.5},'Invalid environment'),
    ('null',orders,{'replicas':None},'Invalid environment'),
    ('unknown',orders,{'service':'other'},'Catalog or budget'),
    ('region',orders,{'region':'us-west-2'},'Catalog or budget'),
    ('release',orders,{'template':'v9.0.0'},'Catalog or budget'),
    ('unversioned',orders,{'template':'latest'},'Catalog or budget'),
    ('capacity',orders,{'replicas':2},'Catalog or budget'),
    ('over',orders,{'replicas':5},'Catalog or budget'),
    ('search-over',search,{'replicas':6},'Catalog or budget')]:
    form={**base,**changes}
    r=plan(form,'dev-11' if base==orders else 'dev-22')
    design={k:v for k,v in form.items() if k!='request_id'}
    Path('lab.tfvars.json').write_text(json.dumps(dict(design=design)))
    result=subprocess.run([exe,'plan','-input=false','-no-color','-var-file=lab.tfvars.json','-out=review'],capture_output=True,text=True)
    if reason:
        if r['decision']!='NO_GO' or result.returncode!=1 or reason not in result.stderr:raise SystemExit(case+': unexpected validation result '+result.stderr)
    else:
        if result.returncode:raise SystemExit(result.stderr)
        obj=json.loads(subprocess.check_output([exe,'show','-json','review']))
        if obj['planned_values']['outputs']['proposal']['value']!=r['bundle']['proposal']:raise SystemExit('wrong output')
        receipt=dict(engine=exe,proposal_digest=r['digest'],plan_sha256=checksum('review'))
        if not matches('review',exe,r['digest'],receipt):raise SystemExit('plan mismatch')
        Path('altered').write_bytes(Path('review').read_bytes()+b'x')
        if matches('altered',exe,r['digest'],receipt):raise SystemExit('altered plan accepted')
        print('local plan SHA256',receipt['plan_sha256'])
    print('PASS',exe,case)
PY
