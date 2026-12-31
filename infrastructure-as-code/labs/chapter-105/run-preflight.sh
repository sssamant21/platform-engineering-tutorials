#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
python3 -m unittest -v test_acceptance_gate test_capstone
python3 capstone.py fixtures/safe.json
rc=0
python3 capstone.py fixtures/unsafe.json || rc=$?
[[ $rc == 1 ]] || { echo 'Expected policy denial' >&2; exit 1; }
python3 - <<'PY'
from capstone import read,review
if set(review(read('fixtures/unsafe.json'))['failed'])!={'rollback'}:
    raise SystemExit('Expected rollback denial')
PY
