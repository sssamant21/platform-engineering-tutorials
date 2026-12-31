#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 telemetry_gate.py fixtures/safe.json policy.json
rc=0
python3 telemetry_gate.py fixtures/unsafe.json policy.json || rc=$?
[[ $rc == 1 ]] || { echo "Expected explicit denial" >&2; exit 1; }
python3 -m unittest -v test_telemetry_gate.py test_slo_engine.py test_cardinality_gate.py test_dashboard_gate.py test_integration.py
python3 -m py_compile telemetry_gate.py slo_engine.py cardinality_gate.py dashboard_gate.py test_telemetry_gate.py test_slo_engine.py test_cardinality_gate.py test_dashboard_gate.py test_integration.py
echo 'Offline observability checks complete; no Prometheus, OTLP, cloud or DB access'
