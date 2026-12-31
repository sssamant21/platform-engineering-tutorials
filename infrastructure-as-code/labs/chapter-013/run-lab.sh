#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
CLI="${IAC_CLI:-terraform}"
case "$CLI" in
  terraform|tofu) ;;
  *) echo "Expected terraform or tofu" >&2; exit 1 ;;
esac
python3 plan_policy.py sample-plan.json plan-policy.json
python3 -m unittest -v test_plan_policy.py
command -v "$CLI" >/dev/null || { echo "Missing $CLI" >&2; exit 1; }
if [[ -e chapter013.tfplan || -L chapter013.tfplan ]]; then
  echo "Existing plan path: stop and review before rerunning" >&2
  exit 1
fi
"$CLI" fmt -check
"$CLI" init -input=false
"$CLI" validate
"$CLI" plan -input=false -out=chapter013.tfplan
"$CLI" show -json chapter013.tfplan | python3 plan_policy.py - plan-policy.json
printf '%s\n' "Preflight only. Review the saved plan and target independently. No apply performed."
