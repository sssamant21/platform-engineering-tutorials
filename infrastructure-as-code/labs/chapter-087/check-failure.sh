#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R native/module native/go.mod native/go.sum "$work/"
sed 's/got != run/got != "deliberate-mismatch"/' native/lease_test.go > "$work/lease_test.go"
cd "$work"
rc=0
go test -mod=readonly -count=1 -timeout 3m -v . >result.log 2>&1 || rc=$?
if [[ $rc != 1 ]] || grep -q 'state not verified empty' result.log; then
  cat result.log
  exit 1
fi
for engine in terraform tofu; do
  grep -q -- "--- FAIL: TestLease/$engine " result.log
  grep -q "TestLease/$engine .*Destroy complete! Resources: 1 destroyed" result.log
done
[[ $(grep -c 'ownership mismatch:' result.log) == 2 ]]
echo "PASS both deliberate assertion failures retained and local cleanup verified"
