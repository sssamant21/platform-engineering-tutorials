#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 compliance_gate.py fixtures/safe.json policy.json
rc=0
python3 compliance_gate.py fixtures/unsafe.json policy.json || rc=$?
[[ $rc == 1 ]] || { echo "Expected explicit policy denial" >&2; exit 1; }
python3 -m unittest -v test_compliance_gate.py test_mapping_gate.py test_evidence_chain.py test_exception_gate.py test_integration.py
python3 -m py_compile compliance_gate.py mapping_gate.py evidence_chain.py exception_gate.py test_compliance_gate.py test_mapping_gate.py test_evidence_chain.py test_exception_gate.py test_integration.py
echo 'Offline compliance tests complete; no external certification or cloud mutation'
