#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 policy_gate.py fixtures/safe.json policy.json
rc=0
python3 policy_gate.py fixtures/unsafe.json policy.json || rc=$?
[[ $rc == 1 ]] || { echo "Expected explicit policy denial" >&2; exit 1; }
python3 -m unittest -v test_policy_gate.py test_exceptions.py test_promotion.py test_boundaries.py
python3 -m py_compile staging.py compare_engines.py policy_gate.py exceptions.py promotion.py test_policy_gate.py test_exceptions.py test_promotion.py test_boundaries.py
echo 'Offline checks complete; no cloud infrastructure modified'
