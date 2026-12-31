#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
if (( $# > 1 )) || [[ $# == 1 && $1 != --policy-only ]]; then exit 2; fi
fixture() {
  python3 capstone_gate.py "fixtures/capstone-$1.json" "fixtures/plan-$2.json" capstone-policy.json
}
reject() {
  if fixture "$@"; then echo "Unexpected acceptance" >&2; exit 1
  else [[ $? == 1 ]] || exit 2
  fi
}
fixture safe safe
reject unsafe safe
reject safe destructive
python3 -m unittest -v test_capstone_gate.py
if [[ ${1:-} == --policy-only ]]; then echo "Python only"; exit 0; fi
if [[ -n "$(compgen -A variable TF_ || true)" ]]; then echo "Use a clean shell without TF_ overrides" >&2; exit 2; fi
terraform fmt -check -recursive
gate="$PWD/capstone_gate.py"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cp main.tf variables.tf outputs.tf versions.tf environments/dev.tfvars environments/prod.tfvars "$tmp/"
cd "$tmp"
terraform init -input=false
terraform validate
terraform plan -input=false -var-file=dev.tfvars -out=dev.tfplan >/dev/null
terraform show -json dev.tfplan > dev-plan.json
python3 "$gate" --initial-dev dev-plan.json
python3 "$(dirname "$gate")/verify_inputs.py"
terraform apply -input=false dev.tfplan
terraform state list
terraform plan -input=false -detailed-exitcode -var-file=dev.tfvars >/dev/null
terraform plan -destroy -input=false -var-file=dev.tfvars -out=cleanup.tfplan >/dev/null
terraform apply -input=false cleanup.tfplan
remaining=$(terraform state list)
[[ -z "$remaining" ]]
echo "PASS isolated contract lifecycle"
