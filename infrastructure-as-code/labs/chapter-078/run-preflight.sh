#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 governance_gate.py fixtures/safe.json policy.json
rc=0
python3 governance_gate.py fixtures/unsafe.json policy.json || rc=$?
[[ $rc == 1 ]] || { echo "Expected policy denial" >&2; exit 1; }
python3 -m unittest -v test_governance_gate.py test_pipeline.py
python3 -m py_compile governance_gate.py pipeline.py native.py test_governance_gate.py test_pipeline.py
if [[ $# == 1 && $1 == --native ]]; then
  python3 native.py
elif [[ $# != 0 ]]; then
  echo "Usage: bash run-preflight.sh [--native]" >&2
  exit 2
else
  echo "PASS offline checks only"
fi
