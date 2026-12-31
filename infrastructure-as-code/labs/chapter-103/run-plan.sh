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
base=dict(environment='staging',source='east',target='west',source_writable=True,target_writable=False,route='east',max_lag=15,auto_promote=False)
for key,updates,reason in [
 ('primary',{},None),('freeze',dict(source_writable=False,route='none'),None),
 ('recovery',dict(source_writable=False,target_writable=True,route='west'),None),
 ('production',dict(environment='production'),'Invalid scope'),
 ('same',dict(target='east'),'Invalid scope'),
 ('automatic',dict(auto_promote=True),'Unsafe policy'),
 ('lag',dict(max_lag=16),'Unsafe policy'),
 ('dual',dict(target_writable=True),'Conflicting writer intent'),
 ('unrouted',dict(route='none'),'Conflicting writer intent'),
 ('premature',dict(route='west'),'Conflicting writer intent'),
 ('frozen_route',dict(source_writable=False),'Conflicting writer intent'),
 ('unknown',dict(source_writable=None),'Conflicting writer intent')]:
    design={**base,**updates}
    Path('lab.tfvars.json').write_text(json.dumps(dict(design=design)))
    result=subprocess.run([exe,'plan','-input=false','-no-color','-var-file=lab.tfvars.json','-out=review'],capture_output=True,text=True)
    if reason:
        if result.returncode!=1 or reason not in result.stderr:raise SystemExit('unexpected validation result '+result.stderr)
    else:
        if result.returncode:raise SystemExit(result.stderr)
        obj=json.loads(subprocess.check_output([exe,'show','-json','review']))
        expected=design["route"]
        if obj['planned_values']['outputs']['intent']['value']!=expected:raise SystemExit('wrong output')
    print('PASS',exe,key)
PY
