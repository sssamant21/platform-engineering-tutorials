#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
python3 -m unittest -v test_backup_gate test_drill
python3 drill.py fixtures/safe.json
rc=0
python3 drill.py fixtures/unsafe.json || rc=$?
[[ $rc == 1 ]] || { echo 'Expected policy denial' >&2; exit 1; }
python3 - <<'PY'
from drill import read,review
if set(review(read('fixtures/unsafe.json'))['failed'])!={'copy'}:
    raise SystemExit('Expected a copy failure')
PY
