#!/usr/bin/env bash
set -euo pipefail
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
cat >rules.toml <<'RULE'
[[rules]]
id = "training-only"
description = "Harmless chapter marker"
regex = 'CH83_DEMO_[A-Z]{6}'
RULE
scan() {
  gitleaks stdin --no-banner --config rules.toml --redact=100 --exit-code 23
}
printf '%s\n' 'ordinary training text' | scan
rc=0
printf '%s%s\n' 'CH83_DEMO_' 'SAMPLE' | scan || rc=$?
[[ $rc == 23 ]] || { echo "Expected a marker finding" >&2; exit 1; }
echo "PASS clean text and training marker"
