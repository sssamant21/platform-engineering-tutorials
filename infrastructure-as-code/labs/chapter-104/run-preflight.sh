#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
python3 -m unittest -v test_chaos_gate test_replay
python3 replay.py fixtures/safe.json
rc=0
python3 replay.py fixtures/unsafe.json || rc=$?
[[ $rc == 1 ]] || { echo 'Expected policy denial' >&2; exit 1; }
python3 - <<'PY'
from replay import read,review
if set(review(read('fixtures/unsafe.json'))['failed'])!={'telemetry'}:
    raise SystemExit('Expected telemetry abort')
PY
