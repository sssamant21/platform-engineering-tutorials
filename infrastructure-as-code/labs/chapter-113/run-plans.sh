#!/usr/bin/env bash
set -euo pipefail
case "${1:-}" in
  terraform|tofu) tool=$1 ;;
  *) echo "Choose terraform or tofu" >&2; exit 2 ;;
esac
here=$(cd "$(dirname "$0")" && pwd)
umask 077
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
unset TF_CLI_ARGS TF_CLI_ARGS_plan TF_CLI_ARGS_init TF_CLI_ARGS_show TF_WORKSPACE
export TF_DATA_DIR="$work/data" CHECKPOINT_DISABLE=1
printf 'resource "terraform_data" "example" { input = "synthetic" }\n' >main.tf
"$tool" init -input=false -no-color >init.log
for mode in normal refresh; do
  flags=()
  expected=2
  count=1
  if [[ $mode == refresh ]]; then
    flags=(-refresh-only)
    expected=0
    count=0
  fi
  code=0
  "$tool" plan -input=false -no-color -detailed-exitcode "${flags[@]}" -out="$mode.plan" >plan.log || code=$?
  [[ $code == "$expected" ]] || { echo "Unexpected $mode exit $code" >&2; exit 1; }
  "$tool" show -json "$mode.plan" | python3 "$here/plan_summary.py" >summary.json
  python3 - "$count" <<'PY'
import json, sys
with open("summary.json") as f:
    if json.load(f) != dict(observed=0, proposed=int(sys.argv[1]), destructive=0, replacements=0):
        sys.exit("unexpected plan counts")
PY
  echo "PASS $tool $mode exit $code"
  cat summary.json
done
