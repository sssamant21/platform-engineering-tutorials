#!/usr/bin/env bash
set -euo pipefail
case "${1:-}" in
  terraform|tofu) tool=$1 ;;
  *) echo "Choose terraform or tofu" >&2; exit 2 ;;
esac
command -v "$tool" >/dev/null
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
unset TF_CLI_ARGS TF_CLI_ARGS_plan TF_CLI_ARGS_init TF_WORKSPACE
export TF_DATA_DIR="$work/data" CHECKPOINT_DISABLE=1
printf 'terraform {}\n' > main.tf
"$tool" init -input=false -no-color > init.log
check_plan() {
  local expected=$1 code=0
  "$tool" plan -input=false -no-color -detailed-exitcode > plan.log 2>&1 || code=$?
  if [[ $code != "$expected" ]]; then
    echo "Expected $expected, received $code" >&2
    exit 1
  fi
  echo "PASS $tool exit $code"
}
check_plan 0
printf 'output "review_only" { value = "sample" }\n' >> main.tf
check_plan 2
printf 'variable "required_value" { type = string }\n' >> main.tf
unset TF_VAR_required_value
check_plan 1
grep -q 'required_value' plan.log
