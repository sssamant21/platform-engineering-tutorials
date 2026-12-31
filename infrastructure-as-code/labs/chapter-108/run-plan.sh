#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
engine=${1:-terraform}
case "$engine" in terraform|tofu) ;; *) exit 2 ;; esac
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1
cp -R native/. "$work/"
cd "$work"
unset TF_WORKSPACE TF_DATA_DIR TF_CLI_ARGS TF_CLI_ARGS_plan TF_CLI_ARGS_init TF_CLI_ARGS_show TF_VAR_design TF_CLI_ARGS_validate TF_CLI_ARGS_fmt
export CHECKPOINT_DISABLE=1
"$engine" fmt -recursive -check
"$engine" init -backend=false -input=false -no-color
"$engine" validate -no-color
python3 - "$engine" <<'PY'
from review import target
import subprocess,json,sys
from pathlib import Path
exe=sys.argv[1]
def design_for(t,k):
    return dict(target(t,'stage',k),principal=t+'-stage-operator')
base=design_for('orders','web')
for key,updates,reason in [
 ('orders',{},None),('billing',design_for('billing','web'),None),
 ('orders-db',design_for('orders','postgres'),None),('billing-db',design_for('billing','postgres'),None),
 ('prod',dict(environment='prod'),'Unknown staging'),
 ('unknown',dict(tenant='unregistered'),'Unknown staging'),
 ('kind',dict(kind='other'),'Unknown staging'),
 ('principal',dict(principal='billing-stage-operator'),'Tenant binding'),
 ('admin',dict(principal='orders-stage-admin'),'Tenant binding'),
 ('namespace',dict(namespace='billing-stage'),'Tenant binding'),
 ('key',dict(key_alias='billing-stage-key'),'Tenant binding'),
 ('state',dict(state_key='billing/stage/web/terraform.tfstate'),'Tenant binding'),
 ('wrong-db',dict(state_key='orders/stage/postgres/terraform.tfstate'),'Tenant binding'),
 ('null',dict(namespace=None),'Tenant binding')]:
    design={**base,**updates}
    Path('lab.tfvars.json').write_text(json.dumps(dict(design=design)))
    result=subprocess.run([exe,'plan','-input=false','-no-color','-var-file=lab.tfvars.json','-out=review'],capture_output=True,text=True)
    if reason:
        if result.returncode!=1 or reason not in result.stderr:raise SystemExit(key+': unexpected validation result '+result.stderr)
    else:
        if result.returncode:raise SystemExit(result.stderr)
        obj=json.loads(subprocess.check_output([exe,'show','-json','review']))
        if obj['planned_values']['outputs']['scope']['value']!=design:raise SystemExit('unexpected proposal')
    print('PASS',exe,key)
PY
