#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 security_gate.py fixtures/safe.json policy.json
rc=0
python3 security_gate.py fixtures/unsafe.json policy.json || rc=$?
[[ $rc == 1 ]] || { echo "Expected explicit policy denial" >&2; exit 1; }
python3 -m unittest -v test_security_gate.py test_findings.py test_supply_chain.py test_boundaries.py
python3 -m py_compile security_gate.py findings.py supply_chain.py test_security_gate.py test_findings.py test_supply_chain.py test_boundaries.py
echo 'Offline checks complete; no infrastructure or real credentials touched'
