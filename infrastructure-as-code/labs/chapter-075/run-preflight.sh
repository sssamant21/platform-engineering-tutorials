#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 enterprise_gate.py fixtures/safe.json policy.json
rc=0
python3 enterprise_gate.py fixtures/unsafe.json policy.json || rc=$?
[[ $rc == 1 ]] || { echo "Expected an explicit policy denial" >&2; exit 1; }
python3 -m unittest -v test_enterprise_gate.py test_orchestrator.py
python3 -m py_compile *.py policy/__main__.py
if [[ $# == 0 ]]; then
  echo "PASS offline tests. Mocks and native previews skipped."
elif [[ $# == 1 && ( $1 == --mocks || $1 == --native ) ]]; then
  python3 -m unittest -v test_components.py
  if [[ $1 == --native ]]; then python3 automation_preview.py; fi
else
  echo "Usage: bash run-preflight.sh [--mocks|--native]" >&2
  exit 2
fi
