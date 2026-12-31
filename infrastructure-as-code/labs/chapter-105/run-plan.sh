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
base=dict(environment='staging',source='east',target='west',copy_interval=10,copy_delay=5,detect_and_fence=10,bootstrap=10,restore=25,validate=15,isolated=True,independent_key=True,automatic_promotion=False)
for key,updates,reason in [
 ('boundary',{},None),('faster',dict(copy_interval=5,restore=10),None),
 ('production',dict(environment='production'),'Invalid recovery scope'),
 ('same',dict(target='east'),'Invalid recovery scope'),
 ('shared',dict(isolated=False),'Unsafe recovery policy'),
 ('keys',dict(independent_key=False),'Unsafe recovery policy'),
 ('auto',dict(automatic_promotion=True),'Unsafe recovery policy'),
 ('zero',dict(copy_interval=0),'Invalid timing'),
 ('negative',dict(copy_delay=-1),'Invalid timing'),
 ('fractional',dict(bootstrap=1.5),'Invalid timing'),
 ('null',dict(validate=None),'Invalid timing'),
 ('rpo',dict(copy_delay=6),'Exceeds recovery budget'),
 ('rto',dict(restore=26),'Exceeds recovery budget'),
 ('both',dict(copy_interval=11,validate=16),'Exceeds recovery budget')]:
    design={**base,**updates}
    Path('lab.tfvars.json').write_text(json.dumps(dict(design=design)))
    result=subprocess.run([exe,'plan','-input=false','-no-color','-var-file=lab.tfvars.json','-out=review'],capture_output=True,text=True)
    if reason:
        if result.returncode!=1 or reason not in result.stderr:raise SystemExit('unexpected validation result '+result.stderr)
    else:
        if result.returncode:raise SystemExit(result.stderr)
        obj=json.loads(subprocess.check_output([exe,'show','-json','review']))
        expected=dict(gap=design["copy_interval"]+5,elapsed=35+design["restore"])
        if obj['planned_values']['outputs']['estimate']['value']!=expected:raise SystemExit('wrong output')
    print('PASS',exe,key)
PY
