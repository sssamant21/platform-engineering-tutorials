#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export AWS_EC2_METADATA_DISABLED=true
expect_hold() {
  if "$@"; then
    echo 'Unexpected acceptance' >&2
    exit 1
  else
    [[ $? == 1 ]] || exit 2
  fi
}
gate=(python3 stackset_gate.py parent-template.json child-template.json)
"${gate[@]}" fixtures/safe.json policy.json
expect_hold "${gate[@]}" fixtures/unsafe.json policy.json
python3 review_operation.py fixtures/complete.json update-067-complete
expect_hold python3 review_operation.py fixtures/partial.json update-067-partial
bash -n examples/readonly-stackset-diagnostics.sh.example
python3 -m unittest discover -v
cfn-lint -r us-east-1 us-west-2 -t parent-template.json child-template.json
echo 'PASS offline checks only. No AWS service requests.'
