#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
if (( $# > 1 )) || [[ $# == 1 && $1 != --policy-only ]]; then exit 2; fi
python3 multicloud_gate.py fixtures/safe.json policy.json
if python3 multicloud_gate.py fixtures/unsafe.json policy.json; then
  echo 'Unexpected approval' >&2
  exit 1
else
  [[ $? == 1 ]] || exit 2
fi
python3 review_rollout.py fixtures/complete.json
for scenario in partial unhealthy continued; do
  if python3 review_rollout.py "fixtures/$scenario.json"; then exit 1
  else [[ $? == 1 ]] || exit 2
  fi
done
if python3 recovery.py fixtures/recovery.json; then exit 1
else [[ $? == 1 ]] || exit 2
fi
bash -n examples/readonly-cloud-diagnostics.sh.example
python3 -m unittest discover -v
if [[ ${1:-} == --policy-only ]]; then
  echo 'Policy-only run. Native build pending.'
  exit 0
fi
export AWS_EC2_METADATA_DISABLED=true
cfn-lint --version
cfn-lint -r us-east-1 -t aws/parent-template.json aws/child-template.json
version=$(bicep --version)
echo "$version"
[[ $version == 'Bicep CLI version 0.50.24 '* ]] || { echo 'Use the reviewed Bicep CLI 0.50.24' >&2; exit 2; }
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
bicep lint azure/main.bicep --no-restore
bicep lint azure/modules/private-storage.bicep --no-restore
bicep build azure/main.bicep --no-restore --outfile "$work/main.json"
bicep build-params azure/parameters/lab.bicepparam --no-restore --outfile "$work/params.json"
python3 arm_review.py "$work/main.json" "$work/params.json" azure
python3 check_negative.py "$work/params.json"
echo 'PASS local checks only. No Azure deployment.'
