#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if (( $# > 1 )) || [[ $# == 1 && $1 != --policy-only ]]; then
  echo "Usage: bash run-preflight.sh [--policy-only]" >&2
  exit 2
fi
python3 data_contract_policy.py sample-contract.json data-contract-policy.json prod CHG-DEMO-PROD
python3 -m unittest -v test_data_contract_policy.py
if [[ ${1:-} == --policy-only ]]; then
  echo "POLICY ONLY: fixture checks, no engine validation"
  exit 0
fi
CLI="${IAC_CLI:-terraform}"
case "$CLI" in
  terraform|tofu) ;;
  *) echo "Expected terraform or tofu" >&2; exit 1 ;;
esac
command -v "$CLI" >/dev/null || { echo "Missing $CLI" >&2; exit 1; }
"$CLI" fmt -check -recursive
"$CLI" init -backend=false -input=false
"$CLI" validate
"$CLI" graph > graph.dot
test -s graph.dot
