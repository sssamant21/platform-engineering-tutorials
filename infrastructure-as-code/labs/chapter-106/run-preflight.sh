#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
python3 -m unittest -v test_platform_gate test_review
python3 review.py fixtures/payments.json
python3 review.py fixtures/search.json
rc=0
python3 review.py fixtures/unsafe.json || rc=$?
[[ $rc == 1 ]] || { echo 'Expected policy denial' >&2; exit 1; }
python3 - <<'PY'
from review import read,review
if set(review(read('fixtures/unsafe.json'))['failed_controls'])!={'classification','dbre_approval'}:
    raise SystemExit('Expected database classification and approval failures')
PY
