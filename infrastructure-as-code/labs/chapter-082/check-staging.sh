#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $# == 1 ]] || exit 2
decision=$(opa eval --fail --format=json -d examples/guardrails.rego -i "$1" 'data.iac.security.allow' | python3 staging.py) || exit 2
case "$decision" in
  true) echo "ALLOW staging preview" ;;
  false) echo "DENY staging preview" >&2; exit 1 ;;
  *) exit 2 ;;
esac
