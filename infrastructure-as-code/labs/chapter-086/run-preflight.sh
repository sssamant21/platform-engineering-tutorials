#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 test_gate.py fixtures/safe.json policy.json
rc=0
python3 test_gate.py fixtures/unsafe.json policy.json || rc=$?
[[ $rc == 1 ]] || { echo "Expected explicit policy denial" >&2; exit 1; }
python3 -m unittest -v test_test_gate.py test_coverage_gate.py test_pipeline.py test_boundaries.py
python3 -m py_compile test_gate.py coverage_gate.py pipeline.py test_test_gate.py test_coverage_gate.py test_pipeline.py test_boundaries.py
echo 'Offline checks complete; no cloud or database mutation'
