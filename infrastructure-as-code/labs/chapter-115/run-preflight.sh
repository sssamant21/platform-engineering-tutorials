#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
python3 -m unittest discover -p 'test_*.py' -v
python3 review.py CHG-115 fixtures/payments.json
python3 review.py CHG-116 fixtures/runner.json
expect_status() {
  local status=0
  python3 review.py CHG-115 "$2" || status=$?
  if [[ $status != "$1" ]]; then
    echo "Unexpected exit $status for $2" >&2
    exit 1
  fi
}
expect_status 1 fixtures/unsafe.json
expect_status 2 /dev/null
echo "PASS: unsafe and invalid packets rejected"
