#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
if (( $# > 1 )) || [[ $# == 1 && $1 != --policy-only ]]; then exit 2; fi
python3 deployment_gate.py fixtures/safe.json policy.json
if python3 deployment_gate.py fixtures/unsafe.json policy.json; then
  echo 'Unexpected approval' >&2
  exit 1
else
  [[ $? == 1 ]] || exit 2
fi
python3 review_rollout.py fixtures/complete.json
for scenario in partial canary-failed; do
  if python3 review_rollout.py "fixtures/$scenario.json"; then exit 1
  else [[ $? == 1 ]] || exit 2
  fi
done
bash -n examples/readonly-azure-diagnostics.sh.example
python3 -m unittest discover -v
if [[ ${1:-} == --policy-only ]]; then
  echo 'Policy-only run. Native build pending.'
  exit 0
fi
version=$(bicep --version)
echo "$version"
[[ $version == 'Bicep CLI version 0.50.24 '* ]] || { echo 'Use the reviewed Bicep CLI 0.50.24' >&2; exit 2; }
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
bicep lint main.bicep --no-restore
bicep lint modules/private-storage.bicep --no-restore
bicep build main.bicep --no-restore --outfile "$work/main.json"
bicep build-params parameters/lab.bicepparam --no-restore --outfile "$work/params.json"
python3 arm_review.py "$work/main.json" "$work/params.json" canary
bicep build-params parameters/wave.bicepparam --no-restore --outfile "$work/wave.json"
python3 arm_review.py "$work/main.json" "$work/wave.json" wave
python3 check_negative.py "$work/params.json"
echo 'PASS local checks only. No Azure deployment.'
