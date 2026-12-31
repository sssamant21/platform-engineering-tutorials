#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
if (( $# > 1 )) || [[ $# == 1 && $1 != --policy-only ]]; then exit 2; fi
python3 governance_gate.py fixtures/safe.json policy.json
if python3 governance_gate.py fixtures/unsafe.json policy.json; then
  echo "Unexpected acceptance" >&2
  exit 1
else
  [[ $? == 1 ]] || exit 2
fi
python3 -m unittest -v test_governance_gate.py
if [[ ${1:-} == --policy-only ]]; then exit 0; fi
python3 -u verify_local.py
bash examples/vault-rehearsal.sh.example
