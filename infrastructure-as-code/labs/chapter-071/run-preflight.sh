#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 pulumi_gate.py fixtures/safe.json policy.json
if python3 pulumi_gate.py fixtures/unsafe.json policy.json; then
  echo "ERROR: unsafe fixture passed" >&2
  exit 1
fi
python3 -m unittest -v test_pulumi_gate.py
python3 -m py_compile __main__.py marker.py verify_local.py pulumi_gate.py test_pulumi_gate.py
echo "PASS offline checks"
if [[ $# == 1 && $1 == --native ]]; then
  python3 verify_local.py
elif [[ $# != 0 ]]; then
  echo "Usage: bash run-preflight.sh [--native]" >&2
  exit 2
fi
