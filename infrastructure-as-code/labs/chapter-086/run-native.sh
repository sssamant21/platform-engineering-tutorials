#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
engine=${1:-terraform}
case "$engine" in
  terraform) suffix=tftest ;;
  tofu) suffix=tofutest ;;
  *) exit 2 ;;
esac
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp native/main.tf native/*.rego "$work/"
cp native/backup.tftest.hcl "$work/backup.$suffix.hcl"
cd "$work"
unset TF_CLI_ARGS TF_CLI_ARGS_init TF_CLI_ARGS_plan TF_CLI_ARGS_test TF_DATA_DIR TF_WORKSPACE TF_VAR_retention_days
export CHECKPOINT_DISABLE=1
"$engine" fmt -check
"$engine" init -backend=false -input=false
"$engine" validate
"$engine" test
opa check --strict ./*.rego
opa test --fail-on-empty ./*.rego
rc=0
"$engine" plan -input=false -detailed-exitcode -out=preview.bin || rc=$?
[[ $rc == 2 ]] || { echo "Expected a planned create" >&2; exit 1; }
"$engine" show -json preview.bin >preview.json
decision=$(opa eval --fail --format=raw -d backup.rego -i preview.json 'data.chapter086.allow')
[[ "$decision" == true ]] || { echo "Preview denied" >&2; exit 1; }
echo "PASS $engine preview allowed"
