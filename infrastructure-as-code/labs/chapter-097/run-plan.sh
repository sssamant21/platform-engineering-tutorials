#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
engine=${1:-terraform}
case "$engine" in terraform|tofu) ;; *) exit 2 ;; esac
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp native/main.tf "$work/"
cd "$work"
unset TF_WORKSPACE TF_DATA_DIR TF_CLI_ARGS TF_CLI_ARGS_plan TF_CLI_ARGS_init TF_CLI_ARGS_show TF_VAR_cost_tags TF_VAR_shared_weights
export CHECKPOINT_DISABLE=1
"$engine" fmt -check
"$engine" init -backend=false -input=false -no-color
"$engine" validate -no-color
python3 - "$engine" <<'PY'
import json,subprocess,sys
from pathlib import Path
exe=sys.argv[1]
tags=dict(owner='platform',environment='lab',cost_center='payments',application='training',managed_by='terraform')
w=dict(payments=2,analytics=1)
for case,t,weights,reason in [
 ('valid',tags,w,None),
 ('blank',dict(tags,owner=' '),w,'Required metadata'),
 ('null',dict(tags,owner=None),w,'Required metadata'),
 ('reserved',dict(tags,cost_center='__unallocated__'),w,'registered team'),
 ('missing',tags,dict(payments=2),'both teams'),
 ('zero',tags,dict(w,analytics=0),'both teams'),
 ('fractional',tags,dict(w,payments=1.5),'both teams'),
 ('unknown',tags,dict(w,other=2),'both teams')]:
    Path('lab.tfvars.json').write_text(json.dumps(dict(cost_tags=t,shared_weights=weights)))
    result=subprocess.run([exe,'plan','-input=false','-no-color','-var-file=lab.tfvars.json','-out=review'],capture_output=True,text=True)
    if reason:
        if result.returncode!=1 or reason not in result.stderr:raise SystemExit(case+': unexpected validation result '+result.stderr)
    else:
        if result.returncode:raise SystemExit(result.stderr)
        obj=json.loads(subprocess.check_output([exe,'show','-json','review']))
        if obj['planned_values']['outputs']['allocation']['value']!=dict(tags=tags,weights=w):raise SystemExit('wrong plan output')
    print('PASS',exe,case)
PY
