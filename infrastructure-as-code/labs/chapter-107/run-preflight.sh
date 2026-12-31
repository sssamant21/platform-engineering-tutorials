#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
python3 -m unittest -v test_catalog_gate test_portal
python3 portal.py fixtures/orders.json dev-11 fixtures/orders-review.json
python3 portal.py fixtures/search.json dev-22 fixtures/search-review.json
python3 retry_demo.py
rc=0
python3 portal.py fixtures/unsafe.json dev-11 || rc=$?
[[ $rc == 1 ]] || { echo 'Expected policy denial' >&2; exit 1; }
python3 - <<'PY'
from portal import read,plan
if plan(read('fixtures/unsafe.json'),'dev-11').get('code')!='schema':
    raise SystemExit('Expected invalid form')
PY
