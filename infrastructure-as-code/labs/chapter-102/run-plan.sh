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
unset TF_WORKSPACE TF_DATA_DIR TF_CLI_ARGS TF_CLI_ARGS_plan TF_CLI_ARGS_init TF_CLI_ARGS_show TF_VAR_design TF_CLI_ARGS_validate TF_CLI_ARGS_fmt
export CHECKPOINT_DISABLE=1
"$engine" fmt -check
"$engine" init -backend=false -input=false -no-color
"$engine" validate -no-color
python3 - "$engine" <<'PY'
import json,subprocess,sys
from pathlib import Path
exe=sys.argv[1]
base=dict(source_account='app-102',target_account='vault-102',source_region='us-east-1',target_region='us-west-2',independent_key=True,locked=True,interval=15,copy_delay=10,retention_days=30)
for key,value,reason in [
 ('interval',15,None),('interval',20,None),('retention_days',31,None),
 ('target_account','app-102','Invalid recovery domain'),('target_region','us-east-1','Invalid recovery domain'),
 ('independent_key',False,'Invalid recovery domain'),('locked',False,'Invalid lock policy'),
 ('retention_days',29,'Invalid lock policy'),('interval',0,'Invalid backup timing'),
 ('interval',15.5,'Invalid backup timing'),('copy_delay',11,'Invalid backup timing'),
 ('interval',21,'Exceeds recovery budget')]:
    design={**base,key:value}
    Path('lab.tfvars.json').write_text(json.dumps(dict(design=design)))
    result=subprocess.run([exe,'plan','-input=false','-no-color','-var-file=lab.tfvars.json','-out=review'],capture_output=True,text=True)
    if reason:
        if result.returncode!=1 or reason not in result.stderr:raise SystemExit('unexpected validation result '+result.stderr)
    else:
        if result.returncode:raise SystemExit(result.stderr)
        obj=json.loads(subprocess.check_output([exe,'show','-json','review']))
        expected=design["interval"]+design["copy_delay"]
        if obj['planned_values']['outputs']['estimate']['value']!=expected:raise SystemExit('wrong output')
    print('PASS',exe,key,value)
PY
