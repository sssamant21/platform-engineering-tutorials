#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
engine=${1:-terraform}
case "$engine" in
  terraform|tofu) ;;
  *) exit 2 ;;
esac
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp native/main.tf "$work/"
echo approved > "$work/marker.txt"
cd "$work"
unset TF_DATA_DIR TF_WORKSPACE TF_CLI_ARGS TF_CLI_ARGS_init TF_CLI_ARGS_apply TF_CLI_ARGS_plan TF_CLI_ARGS_show TF_CLI_ARGS_destroy
export CHECKPOINT_DISABLE=1
"$engine" init -backend=false -input=false -no-color
"$engine" apply -input=false -auto-approve -no-color
[[ $(cat marker.txt) == approved ]]
plan() {
  local file=$1 expected=$2 rc=0
  shift 2
  "$engine" plan -input=false -detailed-exitcode -no-color -out="$file" "$@" || rc=$?
  [[ $rc == "$expected" ]] || { echo "Unexpected status $rc for $file" >&2; exit 1; }
}
plan unchanged 0
cp terraform.tfstate baseline
plan replacement 2 -replace=terraform_data.record
mv main.tf main.disabled
sed '/^resource /,/^}/d' main.disabled >empty.tf
plan refresh_removed 0 -refresh-only
plan removed 2
mv main.disabled main.tf
rm empty.tf
echo changed > marker.txt
plan observation 2 -refresh-only
plan correction 2
cmp baseline terraform.tfstate
for name in observation correction replacement removed; do
  "$engine" show -json "$name" >"$name.json"
done
python3 - <<'PY'
import json
from pathlib import Path
for name,expected in [('replacement',['delete','create']),('removed',['delete'])]:
    rows=json.loads(Path(name+'.json').read_bytes())['resource_changes']
    if len(rows)!=1 or rows[0]['address']!='terraform_data.record' or rows[0]['change']['actions']!=expected:
        raise SystemExit('Unexpected actions in '+name)
print('Confirmed replacement and removal plans without applying either')
obs=json.loads(Path('observation.json').read_bytes())
fix=json.loads(Path('correction.json').read_bytes())
if obs.get('resource_drift') or obs.get('resource_changes'):
    raise SystemExit("Unexpected remote change")
out=obs['output_changes']['observed']
if (out['before'],out['after'])!=('approved','changed'):
    raise SystemExit("Unexpected output comparison")
rows=fix['resource_changes']
if len(rows)!=1 or rows[0]['address']!='terraform_data.record' or rows[0]['change']['actions']!=['update']:
    raise SystemExit("Expected one update")
change=rows[0]['change']
if (change['before']['input'],change['after']['input'])!=('approved','changed'):
    raise SystemExit("Unexpected record transition")
print("Output changed, no provider drift, one proposed update")
PY
[[ $(cat marker.txt) == changed ]]
echo approved > marker.txt
plan restored 0
"$engine" destroy -auto-approve -input=false -no-color
remaining=$("$engine" state list)
[[ -z "$remaining" && $(cat marker.txt) == approved ]]
echo "PASS $engine local drift and teardown"
