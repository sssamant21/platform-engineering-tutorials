#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if (( $# > 1 )) || [[ $# == 1 && $1 != --policy-only ]]; then exit 2; fi
python3 state_dr_policy.py sample-dr-safe.json sample-state.json dr-policy.json
if python3 state_dr_policy.py sample-dr-unsafe.json sample-state.json dr-policy.json; then
  echo "ERROR: unsafe DR manifest unexpectedly passed" >&2
  exit 1
else
  [[ $? == 1 ]] || exit 2
fi
python3 snapshot_manifest.py sample-state.json >/dev/null
python3 -m unittest -v test_state_dr_policy.py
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
