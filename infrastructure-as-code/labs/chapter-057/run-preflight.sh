#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
if (( $# > 1 )) || [[ $# == 1 && $1 != --policy-only ]]; then exit 2; fi
fixture() {
  python3 compatibility_gate.py "fixtures/compatibility-$1.json" "fixtures/plan-$2.json" compatibility-policy.json
}
reject() {
  if fixture "$@"; then echo "Unexpected pass" >&2; exit 1
  else [[ $? == 1 ]] || exit 2
  fi
}
fixture safe safe
reject unsafe safe
reject safe destructive
python3 -m unittest -v test_compatibility_gate.py
if [[ ${1:-} == --policy-only ]]; then exit 0; fi
if [[ -n "$(compgen -A variable TF_ || true)$(compgen -A variable TOFU_ || true)" ]]; then
  echo "Remove CLI overrides in a clean shell" >&2
  exit 2
fi
export CHECKPOINT_DISABLE=1
bash examples/opentofu-readonly-audit.sh.example
python3 drill.py
