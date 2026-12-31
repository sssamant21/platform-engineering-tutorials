#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
engine=${1:-terraform}
case "$engine" in terraform|tofu) ;; *) exit 2 ;; esac
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1
python3 review.py fixtures/payments.json >/dev/null
python3 review.py fixtures/search.json >/dev/null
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
from review import ROOT,read,review,proposal
def design_for(name):
    doc=read(ROOT/'fixtures'/f'{name}.json')
    if review(doc)['decision']!='REVIEW_READY':raise SystemExit('fixture rejected')
    r=doc['request']
    return dict(team=r['team'],service=r['service'],environment=r['environment'],region=r['region'],tier=r['tier'],database=r['contains_database'],version=doc['proposal']['module_version'],monthly_usd=r['cost_estimate_usd'])
base=design_for('payments')
search=design_for('search')
for key,updates,reason in [
 ('payments',{},None),('search',search,None),('dev',dict(environment='dev'),None),('limit',dict(monthly_usd=10000),None),
 ('production',dict(environment='prod'),'Invalid environment'),
 ('negative',dict(monthly_usd=-1),'Invalid environment'),
 ('fraction',dict(monthly_usd=0.5),'Invalid environment'),
 ('unknown',dict(service='missing'),'Catalog mismatch'),
 ('owner',dict(team='discovery'),'Catalog mismatch'),
 ('region',dict(region='us-west-2'),'Catalog mismatch'),
 ('tier',dict(tier='standard'),'Catalog mismatch'),
 ('database',dict(database=False),'Catalog mismatch'),
 ('version',dict(version='latest'),'Catalog mismatch'),
 ('null',dict(version=None),'Catalog mismatch'),
 ('over',dict(monthly_usd=10001),'Catalog mismatch'),
 ('search-limit',dict(search,monthly_usd=2001),'Catalog mismatch')]:
    design={**base,**updates}
    Path('lab.tfvars.json').write_text(json.dumps(dict(design=design)))
    result=subprocess.run([exe,'plan','-input=false','-no-color','-var-file=lab.tfvars.json','-out=review'],capture_output=True,text=True)
    if reason:
        if result.returncode!=1 or reason not in result.stderr:raise SystemExit('unexpected validation result '+result.stderr)
    else:
        if result.returncode:raise SystemExit(result.stderr)
        obj=json.loads(subprocess.check_output([exe,'show','-json','review']))
        expected=proposal(design['service'],design['environment'],design['monthly_usd'])
        if obj['planned_values']['outputs']['proposal']['value']!=expected:raise SystemExit('wrong output')
    print('PASS',exe,key)
PY
