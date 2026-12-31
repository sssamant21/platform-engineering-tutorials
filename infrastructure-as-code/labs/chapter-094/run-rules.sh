#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
promtool check rules rules.yml
promtool test rules rules.test.yml
amtool check-config alertmanager.yml
route() {
  local receiver=$1
  shift
  amtool config routes test --config.file=alertmanager.yml --verify.receivers="$receiver" "$@"
}
route oncall severity=page service=payments
route dbre severity=page team=dbre
route monitoring severity=telemetry
route workqueue severity=ticket
route triage severity=unknown
