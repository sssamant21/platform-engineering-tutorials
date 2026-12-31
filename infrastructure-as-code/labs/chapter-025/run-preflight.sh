#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if (( $# > 1 )) || [[ $# == 1 && $1 != --policy-only ]]; then
  echo "Usage: bash run-preflight.sh [--policy-only]" >&2
  exit 2
fi
python3 capstone_policy.py provider-manifest.json sample-safe-plan.json capstone-policy.json --initial
rc=0
python3 capstone_policy.py provider-manifest.json sample-replacement-plan.json capstone-policy.json || rc=$?
if [[ $rc != 3 ]]; then
  echo "Expected a specific application replacement denial" >&2
  exit 1
fi
python3 -m unittest -v test_capstone_policy.py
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
