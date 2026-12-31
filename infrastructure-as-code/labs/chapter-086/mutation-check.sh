#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp native/backup_test.rego "$work/"
sed 's/days >= 7/days >= 6/' native/backup.rego >"$work/backup.rego"
opa check --strict "$work"/*.rego
rc=0
opa test --fail-on-empty "$work"/*.rego >"$work/result" || rc=$?
cat "$work/result"
[[ $rc == 2 ]] && grep -q 'test_short: FAIL' "$work/result" || exit 1
echo 'PASS weakened minimum detected'
