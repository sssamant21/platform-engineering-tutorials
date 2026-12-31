#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 resource_gate.py fixtures/safe.json policy.json
rc=0
python3 resource_gate.py fixtures/unsafe.json policy.json || rc=$?
[[ $rc == 1 ]] || { echo "Expected an explicit policy denial" >&2; exit 1; }
python3 -m unittest -v test_resource_gate.py
python3 -m py_compile components.py __main__.py resource_gate.py test_resource_gate.py test_components.py verify_local.py
if [[ $# == 1 && $1 == --offline ]]; then
  echo "Policy only. SDK and native checks skipped."
  exit 0
fi
if [[ $# != 0 && ( $# != 1 || $1 != --native ) ]]; then
  echo "Usage: bash run-preflight.sh [--offline|--native]" >&2
  exit 2
fi
python3 -m unittest -v test_components.py
if [[ $# == 1 ]]; then
  python3 verify_local.py
else
  echo "Policy and mocks passed. Native checks skipped."
fi
