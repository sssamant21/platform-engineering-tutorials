#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
python3 -m unittest -v test_dr_gate test_rehearsal
python3 rehearsal.py fixtures/safe.json
rc=0
python3 rehearsal.py fixtures/unsafe.json || rc=$?
[[ $rc == 1 ]] || { echo 'Expected policy denial' >&2; exit 1; }
python3 - <<'PY'
from rehearsal import read,review
if set(review(read('fixtures/unsafe.json'))['failed_controls'])!={'rto','fenced'}:
    raise SystemExit('Expected both an RTO breach and missing fencing')
PY
