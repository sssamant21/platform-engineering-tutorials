#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export AWS_EC2_METADATA_DISABLED=true
expect_denial() {
  if "$@"; then
    echo "Unexpected acceptance" >&2
    exit 1
  else
    [[ $? == 1 ]] || exit 2
  fi
}
python3 template_gate.py template.json fixtures/change-safe.json policy.json
expect_denial python3 template_gate.py template.json fixtures/change-unsafe.json policy.json
python3 review_change.py fixtures/create-demo.json
expect_denial python3 review_change.py fixtures/review-database.json
bash -n examples/readonly-diagnostics.sh.example
python3 -m unittest discover -v
cfn-lint -r us-east-1 -t template.json examples/production-rds-policy.json.example
echo 'PASS offline only. No AWS service requests.'
