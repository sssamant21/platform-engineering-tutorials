#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
if (( $# > 1 )) || [[ $# == 1 && $1 != --policy-only ]]; then exit 2; fi
fixture() {
  python3 quality_gate.py "fixtures/architecture-$1.json" "fixtures/plan-$2.json" quality-policy.json
}
reject() {
  if fixture "$@"; then
    echo "Unexpected policy acceptance" >&2
    exit 1
  else
    [[ $? == 1 ]] || exit 2
  fi
}
fixture safe safe
reject unsafe safe
reject safe destructive
python3 -m unittest -v test_quality_gate.py
if [[ ${1:-} == --policy-only ]]; then
  echo "Python checks only. Terraform checks pending."
  exit 0
fi
command -v terraform >/dev/null || { echo "Terraform required" >&2; exit 1; }
terraform fmt -check -recursive
terraform init -input=false
terraform validate
terraform test -json | python3 check_runs.py
# Use only in a fresh, reviewed checkout with the local backend.
private=$(mktemp -d)
trap 'rm -f "$private/dev.tfplan" "$private/plan.json"; rmdir "$private"' EXIT
terraform plan -input=false -var-file=environments/dev.tfvars -out="$private/dev.tfplan" >/dev/null
terraform show -json "$private/dev.tfplan" > "$private/plan.json"
python3 quality_gate.py --initial-dev "$private/plan.json"
