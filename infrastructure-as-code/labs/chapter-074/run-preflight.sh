#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 delivery_gate.py fixtures/safe.json policy.json
rc=0
python3 delivery_gate.py fixtures/unsafe.json policy.json || rc=$?
[[ $rc == 1 ]] || { echo "Expected an explicit policy denial" >&2; exit 1; }
python3 -m unittest -v test_delivery_gate.py test_pipeline.py
python3 -m py_compile *.py policy/__main__.py
if [[ $# == 1 && $1 == --native ]]; then
  python3 automation_preview.py
elif [[ $# != 0 ]]; then
  echo "Usage: bash run-preflight.sh [--native]" >&2
  exit 2
else
  echo "PASS offline checks only. Native policy preview skipped."
fi
