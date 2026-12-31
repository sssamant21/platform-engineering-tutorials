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
sys.path.insert(0, sys.argv[1])
from deployment_gate import TARGETS, preflight
from rollout import NOW, fixture

first = Path("first.plan").read_bytes()
second = Path("second.plan").read_bytes()
for job in TARGETS:
    approved = fixture(job, first)
    changed = fixture(job, second)
    for current, data, record, expected in [
        (approved, first, approved, "REVIEW_READY"),
        (approved, second, approved, "NO_GO"),
        (changed, second, approved, "NO_GO"),
        (changed, second, changed, "REVIEW_READY"),
    ]:
        result = preflight(job, current, data, record, NOW)
        if result["decision"] != expected:
            sys.exit("unexpected plan decision")
    print(job, "PASS: original, substituted, stale approval and reapproved plan")
PY
