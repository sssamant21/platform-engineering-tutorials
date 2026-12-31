#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if (( $# > 1 )) || [[ $# == 1 && $1 != --policy-only ]]; then
  echo "Usage: bash run-preflight.sh [--policy-only]" >&2
  exit 2
fi
python3 preflight.py readiness.json
python3 -m unittest -v test_preflight.py
if [[ ${1:-} == --policy-only ]]; then
  echo "POLICY ONLY: no engine checks or deployment approval"
  exit 0
fi
engine=$(python3 -c 'import json; print(json.load(open("readiness.json"))["engine"])')
expected=$(python3 -c 'import json; print(json.load(open("readiness.json"))["cli_version"])')
case "$engine" in
  terraform) label=Terraform ;;
  tofu) label=OpenTofu ;;
  *) exit 1 ;;
esac
if ! command -v "$engine" >/dev/null; then
  echo "FAIL: missing $engine" >&2
  exit 1
fi
banner=$("$engine" version)
if [[ "$(printf '%s' "$banner" | sed -n '1p' | tr -d '\r')" != "$label v$expected" ]]; then
  echo "FAIL: unexpected engine or version" >&2
  exit 1
fi
"$engine" fmt -check
"$engine" init -backend=false -input=false
"$engine" validate
echo "PASS: local checks only, no deployment approval"
