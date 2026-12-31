#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 delivery_gate.py fixtures/safe.json policy.json
rc=0
python3 delivery_gate.py fixtures/unsafe.json policy.json || rc=$?
[[ $rc == 1 ]] || { echo "Expected policy denial" >&2; exit 1; }
python3 -m unittest -v test_delivery_gate.py test_promotion.py
python3 -m py_compile delivery_gate.py promotion.py native.py test_delivery_gate.py test_promotion.py
if [[ $# == 1 && $1 == --native ]]; then
  python3 native.py
elif [[ $# != 0 ]]; then
  echo "Usage: bash run-preflight.sh [--native]" >&2
  exit 2
else
  echo "PASS offline checks only"
fi
