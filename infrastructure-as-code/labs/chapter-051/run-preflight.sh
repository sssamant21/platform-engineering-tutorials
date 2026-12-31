#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
if (( $# > 1 )) || [[ $# == 1 && $1 != --policy-only ]]; then exit 2; fi
fixture() {
  python3 kubernetes_gate.py "fixtures/kubernetes-$1.json" "fixtures/plan-$2.json" kubernetes-policy.json
}
reject() {
  if fixture "$@"; then echo "Unexpected acceptance" >&2; exit 1
  else [[ $? == 1 ]] || exit 2
  fi
}
fixture safe safe
reject unsafe safe
reject safe destructive
python3 -m unittest -v test_kubernetes_gate.py
if [[ ${1:-} == --policy-only ]]; then echo "Python only"; exit 0; fi
terraform fmt -check -recursive
gate="$PWD/kubernetes_gate.py"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cp main.tf variables.tf outputs.tf versions.tf environments/dev.tfvars "$tmp/"
cd "$tmp"
terraform init -input=false
terraform validate
terraform plan -input=false -var-file=dev.tfvars -out=dev.tfplan >/dev/null
terraform show -json dev.tfplan > dev-plan.json
python3 "$gate" --initial-dev dev-plan.json
