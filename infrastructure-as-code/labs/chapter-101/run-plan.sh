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
base=dict(primary='site-a',recovery='site-b',interval=10,copy_delay=5,bootstrap=10,platform=20,data=35,validation=15,independent_key=True)
for key,value,reason in [
 ('data',35,None),('platform',33,None),('data',12,None),
 ('recovery','site-a','Invalid recovery domain'),('independent_key',False,'Invalid recovery domain'),
 ('interval',0,'Invalid minutes'),('copy_delay',-1,'Invalid minutes'),('validation',0,'Invalid minutes'),
 ('data',20.5,'Invalid minutes'),('copy_delay',6,'Exceeds recovery budget'),
 ('platform',36,'Exceeds recovery budget'),('data',36,'Exceeds recovery budget')]:
    design={**base,key:value}
    Path('lab.tfvars.json').write_text(json.dumps(dict(design=design)))
    result=subprocess.run([exe,'plan','-input=false','-no-color','-var-file=lab.tfvars.json','-out=review'],capture_output=True,text=True)
    if reason:
        if result.returncode!=1 or reason not in result.stderr:raise SystemExit('unexpected validation result '+result.stderr)
    else:
        if result.returncode:raise SystemExit(result.stderr)
        obj=json.loads(subprocess.check_output([exe,'show','-json','review']))
        expected=dict(gap=15,elapsed=25+max(design['platform'],design['data']))
        if obj['planned_values']['outputs']['estimate']['value']!=expected:raise SystemExit('wrong output')
    print('PASS',exe,key,value)
PY
