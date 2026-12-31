#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 ledger_gate.py fixtures/safe.json policy.json
rc=0
python3 ledger_gate.py fixtures/unsafe.json policy.json || rc=$?
[[ $rc == 1 ]] || { echo "Expected explicit denial" >&2; exit 1; }
python3 -m unittest -v test_ledger_gate.py test_allocate.py test_reconcile.py test_chargeback_gate.py test_integration.py
python3 -m py_compile ledger_gate.py allocate.py reconcile.py chargeback_gate.py test_ledger_gate.py test_allocate.py test_reconcile.py test_chargeback_gate.py test_integration.py showback.py
python3 chargeback_gate.py
echo 'Offline synthetic chargeback checks complete; NOT native finance acceptance'
