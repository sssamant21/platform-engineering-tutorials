#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 stack_gate.py fixtures/safe.json policy.json
rc=0
python3 stack_gate.py fixtures/unsafe.json policy.json || rc=$?
[[ $rc == 1 ]] || { echo "Expected an explicit policy denial" >&2; exit 1; }
python3 -m unittest -v test_stack_gate.py
python3 -m py_compile __main__.py stack_gate.py test_stack_gate.py verify_local.py
if [[ $# == 1 && $1 == --native ]]; then
  python3 verify_local.py
elif [[ $# != 0 ]]; then
  echo "Usage: bash run-preflight.sh [--native]" >&2
  exit 2
else
  echo "PASS offline checks only. Native recovery skipped."
fi
