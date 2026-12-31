#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 identity_gate.py fixtures/safe.json policy.json
rc=0
python3 identity_gate.py fixtures/unsafe.json policy.json || rc=$?
[[ $rc == 1 ]] || { echo "Expected explicit policy denial" >&2; exit 1; }
python3 -m unittest -v test_identity_gate.py test_iam.py test_rbac.py test_boundaries.py
python3 -m py_compile identity_gate.py iam.py rbac.py test_identity_gate.py test_iam.py test_rbac.py test_boundaries.py
echo 'Offline checks complete; no IAM, Kubernetes or database mutations'
