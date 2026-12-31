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
base=dict(environment='staging',cluster='isolated-104',namespace='orders-dr',targets=['orders-0'],fault='dependency-delay',duration_seconds=30,stop_switch=True,auto_start=False)
for key,updates,reason in [
 ('approved',{},None),('short',dict(duration_seconds=1),None),
 ('prod',dict(environment='production'),'Invalid scope'),
 ('shared',dict(cluster='shared'),'Invalid scope'),
 ('all',dict(namespace='*'),'Invalid scope'),
 ('empty',dict(targets=[]),'Unexpected targets'),
 ('expanded',dict(targets=['orders-0','orders-1']),'Unexpected targets'),
 ('node',dict(fault='node-loss'),'Unexpected targets'),
 ('stop',dict(stop_switch=False),'Unsafe drill'),
 ('auto',dict(auto_start=True),'Unsafe drill'),
 ('zero',dict(duration_seconds=0),'Unsafe drill'),
 ('fraction',dict(duration_seconds=1.5),'Unsafe drill'),
 ('expired',dict(duration_seconds=31),'Unsafe drill'),
 ('null',dict(duration_seconds=None),'Unsafe drill')]:
    design={**base,**updates}
    Path('lab.tfvars.json').write_text(json.dumps(dict(design=design)))
    result=subprocess.run([exe,'plan','-input=false','-no-color','-var-file=lab.tfvars.json','-out=review'],capture_output=True,text=True)
    if reason:
        if result.returncode!=1 or reason not in result.stderr:raise SystemExit('unexpected validation result '+result.stderr)
    else:
        if result.returncode:raise SystemExit(result.stderr)
        obj=json.loads(subprocess.check_output([exe,'show','-json','review']))
        expected=design
        if obj['planned_values']['outputs']['intent']['value']!=expected:raise SystemExit('wrong output')
    print('PASS',exe,key)
PY
