#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if (( $# > 1 )) || [[ $# == 1 && $1 != --policy-only ]]; then
  echo "Usage: bash run-preflight.sh [--policy-only]" >&2
  exit 2
fi
python3 state_ops_policy.py sample-operations-safe.json sample-safe-plan.json state-ops-policy.json
expect_denial() {
  local rc=0
  python3 state_ops_policy.py "$1" "$2" state-ops-policy.json || rc=$?
  [[ $rc == 1 ]] || { echo "Expected policy denial" >&2; exit 1; }
}
expect_denial sample-operations-unsafe.json sample-safe-plan.json
expect_denial sample-operations-safe.json sample-destructive-plan.json
python3 -m unittest -v test_state_ops_policy.py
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
