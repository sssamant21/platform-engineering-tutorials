#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
python3 -m unittest -v test_tenant_gate test_review
for name in orders billing emergency retire;do python3 review.py "fixtures/$name.json";done
rc=0
python3 review.py fixtures/unsafe.json || rc=$?
[[ $rc == 1 ]] || { echo 'Expected policy denial' >&2; exit 1; }
python3 - <<'PY'
from review import read,review
if review(read('fixtures/unsafe.json'))['failed']!=['tenant_or_environment']:
    raise SystemExit('Expected scope denial')
PY
