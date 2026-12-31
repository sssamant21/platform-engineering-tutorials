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
unset TF_WORKSPACE TF_DATA_DIR TF_CLI_ARGS TF_CLI_ARGS_plan TF_CLI_ARGS_init TF_CLI_ARGS_show TF_VAR_tags TF_VAR_optional_tags
export CHECKPOINT_DISABLE=1
"$engine" fmt -check
"$engine" init -backend=false -input=false -no-color
"$engine" validate -no-color
python3 - "$engine" <<'PY'
import json,subprocess,sys
from pathlib import Path
exe=sys.argv[1]
base=dict(owner='platform-sre',environment='lab',cost_center=' Data ',application='training',managed_by='terraform')
for case,value,reason in [('valid',base,None),('blank',dict(base,owner=' '),'Each required tag'),('null',dict(base,owner=None),'Each required tag'),('unknown',dict(base,cost_center='ghost'),'Select a registered'),('missing',{k:v for k,v in base.items() if k!='owner'},'owner')]:
    Path('lab.tfvars.json').write_text(json.dumps(dict(tags=value,optional_tags=dict(cost_center='override',project='demo'))))
    result=subprocess.run([exe,'plan','-input=false','-no-color','-var-file=lab.tfvars.json','-out=review'],capture_output=True,text=True)
    if reason:
        if result.returncode!=1 or reason not in result.stderr:raise SystemExit(case+': unexpected validation result '+result.stderr)
    else:
        result.check_returncode()
        obj=json.loads(subprocess.check_output([exe,'show','-json','review']))
        tags=obj['planned_values']['outputs']['effective_tags']['value']
        if tags!=dict(base,cost_center='data',project='demo'):raise SystemExit('incorrect precedence')
    print('PASS',exe,case)
PY
