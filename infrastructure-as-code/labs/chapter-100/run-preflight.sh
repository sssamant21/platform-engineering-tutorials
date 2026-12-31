#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
python3 -m unittest -v test_finops_gate test_capstone
python3 capstone.py fixtures/safe.json
rc=0
python3 capstone.py fixtures/unsafe.json || rc=$?
[[ $rc == 1 ]] || { echo 'Expected a policy denial' >&2; exit 1; }
python3 - <<'PY'
from capstone import read,review
result=review(read('fixtures/unsafe.json'))
if 'recovery' not in result['failed']:
    raise SystemExit('Expected recovery failure')
PY
echo 'Synthetic checks passed. Production acceptance pending.'
