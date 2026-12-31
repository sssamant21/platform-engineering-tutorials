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
limits=[50,80,100]
for case,t,budget,levels,reason in [
 ('valid',tags,400000,limits,None),
 ('blank',dict(tags,owner=' '),400000,limits,'Required metadata'),
 ('null',dict(tags,owner=None),400000,limits,'Required metadata'),
 ('zero',tags,0,limits,'positive whole'),
 ('fractional',tags,0.25,limits,'positive whole'),
 ('missing',tags,400000,[80,100],'approved threshold'),
 ('reordered',tags,400000,[80,50,100],'approved threshold'),
 ('duplicate',tags,400000,[50,80,80],'approved threshold')]:
    Path('lab.tfvars.json').write_text(json.dumps(dict(cost_tags=t,budget_cents=budget,thresholds=levels)))
    result=subprocess.run([exe,'plan','-input=false','-no-color','-var-file=lab.tfvars.json','-out=review'],capture_output=True,text=True)
    if reason:
        if result.returncode!=1 or reason not in result.stderr:raise SystemExit(case+': unexpected validation result '+result.stderr)
    else:
        if result.returncode:raise SystemExit(result.stderr)
        obj=json.loads(subprocess.check_output([exe,'show','-json','review']))
        if obj['planned_values']['outputs']['proposal']['value']!=dict(tags=tags,thresholds=limits,budget_cents=budget):raise SystemExit('wrong output')
    print('PASS',exe,case)
PY
