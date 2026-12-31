#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if (( $# > 1 )) || [[ $# == 1 && $1 != --policy-only ]]; then exit 2; fi
check_fixture() {
  python3 acceptance_gate.py "fixtures/acceptance-$1.json" "fixtures/plan-$2.json" policy/acceptance-policy.json fixtures/state.json
}
check_fixture safe safe
expect_denial() {
  if check_fixture "$@"; then
    echo "Unsafe fixture accepted" >&2
    exit 1
  else
    [[ $? == 1 ]] || exit 2
  fi
}
expect_denial unsafe safe
expect_denial safe destructive
python3 snapshot_summary.py fixtures/state.json >/dev/null
python3 -m unittest -v test_acceptance_gate.py
[[ ${1:-} != --policy-only ]] || exit 0
CLI="${IAC_CLI:-terraform}"
if command -v "$CLI" >/dev/null 2>&1; then
  "$CLI" fmt -check -recursive
  "$CLI" init -backend=false -input=false
  "$CLI" validate
else
  echo "ERROR: $CLI unavailable; Terraform validation skipped" >&2
  exit 1
fi
