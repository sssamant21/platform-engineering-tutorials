#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 capstone_gate.py fixtures/safe.json policy.json
rc=0
python3 capstone_gate.py fixtures/unsafe.json policy.json || rc=$?
[[ $rc == 1 ]] || { echo "Expected explicit policy denial" >&2; exit 1; }
python3 -m unittest -v test_capstone_gate.py test_coverage_gate.py test_drift_decision.py test_reconciliation.py test_audit_chain.py test_integration.py
python3 -m py_compile capstone_gate.py coverage_gate.py drift_decision.py reconciliation.py audit_chain.py test_capstone_gate.py test_coverage_gate.py test_drift_decision.py test_reconciliation.py test_audit_chain.py test_integration.py
python3 restore_lab.py
echo 'Offline capstone checks complete; temporary SQLite only, no remote changes'
