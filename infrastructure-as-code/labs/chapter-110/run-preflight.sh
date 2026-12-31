#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
python3 -m unittest discover -p 'test_*.py' -v
for target in orders billing search; do
  python3 review.py "$target" "fixtures/$target.json"
done
expect_status() {
  local expected=$1 actual=0
  python3 review.py orders "$2" || actual=$?
  if [[ $actual != "$expected" ]]; then
    echo "Expected $expected, got $actual for $2" >&2
    exit 1
  fi
}
expect_status 1 fixtures/unsafe.json
expect_status 2 /dev/null
echo "PASS: expected denial and invalid input distinguished"
