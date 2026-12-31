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
unset TF_WORKSPACE TF_DATA_DIR TF_CLI_ARGS TF_CLI_ARGS_plan TF_CLI_ARGS_init TF_CLI_ARGS_show TF_VAR_cost_tags TF_VAR_budget_cents TF_VAR_thresholds
export CHECKPOINT_DISABLE=1
"$engine" fmt -check
"$engine" init -backend=false -input=false -no-color
"$engine" validate -no-color
python3 - "$engine" <<'PY'
import json,subprocess,sys
from pathlib import Path
exe=sys.argv[1]
tags=dict(owner='platform-sre',environment='staging',cost_center='payments',application='training',managed_by='terraform')
for case,t,n,reason in [
 ('valid',tags,9,None),('unchanged',tags,10,None),
 ('blank',dict(tags,owner=' '),9,'Required metadata'),
 ('null',dict(tags,owner=None),9,'Required metadata'),
 ('loss',tags,8,'Insufficient failover'),
 ('singleton',tags,1,'Invalid fleet'),('fraction',tags,9.5,'Invalid fleet'),
 ('prod',dict(tags,environment='production'),9,'Invalid staging'),('owner',dict(tags,owner='other'),9,'Invalid staging'),
 ('growth',tags,11,'Invalid fleet')]:
    data=dict(cost_tags=t,target_nodes=n)
    Path('lab.tfvars.json').write_text(json.dumps(data))
    result=subprocess.run([exe,'plan','-input=false','-no-color','-var-file=lab.tfvars.json','-out=review'],capture_output=True,text=True)
    if reason:
        if result.returncode!=1 or reason not in result.stderr:raise SystemExit(case+': unexpected validation result '+result.stderr)
    else:
        if result.returncode:raise SystemExit(result.stderr)
        obj=json.loads(subprocess.check_output([exe,'show','-json','review']))
        if obj['planned_values']['outputs']['proposal']['value']!=dict(tags=t,target_nodes=n):raise SystemExit('wrong output')
    print('PASS',exe,case)
PY
