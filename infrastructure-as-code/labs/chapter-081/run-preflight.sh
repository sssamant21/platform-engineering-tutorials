#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 security_gate.py fixtures/safe.json policy.json
rc=0
python3 security_gate.py fixtures/unsafe.json policy.json || rc=$?
[[ $rc == 1 ]] || { echo "Expected explicit policy denial" >&2; exit 1; }
python3 -m unittest -v test_security_gate.py test_threat_model.py test_rotation.py test_boundaries.py
python3 -m py_compile security_gate.py threat_model.py rotation.py test_security_gate.py test_threat_model.py test_rotation.py test_boundaries.py
echo 'Offline checks complete; no cloud, cluster, database or secrets touched'
