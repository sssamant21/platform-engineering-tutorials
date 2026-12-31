#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if (( $# > 1 )) || [[ $# == 1 && $1 != --policy-only ]]; then
  echo "Usage: bash run-preflight.sh [--policy-only]" >&2
  exit 2
fi
python3 validate_transformations.py environments/dev.tfvars.json transformation-policy.json
python3 validate_transformations.py environments/prod.tfvars.json transformation-policy.json
python3 -m unittest -v test_validate_transformations.py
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
