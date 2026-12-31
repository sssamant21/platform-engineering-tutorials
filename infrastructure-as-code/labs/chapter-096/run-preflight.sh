#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 billing_gate.py fixtures/safe.json policy.json
rc=0
python3 billing_gate.py fixtures/unsafe.json policy.json || rc=$?
[[ $rc == 1 ]] || { echo "Expected explicit denial" >&2; exit 1; }
python3 -m unittest -v test_billing_gate.py test_allocate.py test_anomaly.py test_optimization.py test_integration.py
python3 -m py_compile billing_gate.py allocate.py anomaly.py optimization.py test_billing_gate.py test_allocate.py test_anomaly.py test_optimization.py test_integration.py bridge.py
python3 bridge.py
echo 'Offline synthetic FinOps checks complete; NOT native billing acceptance'
