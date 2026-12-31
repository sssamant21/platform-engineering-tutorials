#!/usr/bin/env bash
set -euo pipefail
case "${1:-}" in
  terraform|tofu) tool=$1 ;;
  *) echo "Choose terraform or tofu" >&2; exit 2 ;;
esac
here=$(cd "$(dirname "$0")" && pwd)
umask 077
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
unset TF_CLI_ARGS TF_CLI_ARGS_plan TF_CLI_ARGS_init TF_WORKSPACE
export TF_DATA_DIR="$work/data" CHECKPOINT_DISABLE=1
printf 'output "example" { value = "first" }\n' > main.tf
"$tool" init -input=false -no-color >init.log
"$tool" plan -input=false -no-color -out=first.plan >first.log
printf 'output "example" { value = "second" }\n' > main.tf
"$tool" plan -input=false -no-color -out=second.plan >second.log
python3 -B - "$here" <<'PY'
import sys
from pathlib import Path
from dataclasses import replace
sys.path.insert(0, sys.argv[1])
from examples import BASE, SAFE, NOW, records
from governance_gate import digest, evaluate

first = Path("first.plan").read_bytes()
second = Path("second.plan").read_bytes()
request = replace(BASE, artifact_digest=digest(first))
approvals = records(request)
updated = replace(request, artifact_digest=digest(second))
for subject, data, reviewers, expected in [
    (request, first, approvals, "REVIEW_READY"),
    (request, second, approvals, "NO_GO"),
    (updated, second, approvals, "NO_GO"),
    (updated, second, records(updated), "REVIEW_READY"),
]:
    result = evaluate(subject, data, reviewers, SAFE, NOW)
    if result["decision"] != expected:
        sys.exit("unexpected artifact review")
    print("PASS", expected, result["failed_controls"])
PY
