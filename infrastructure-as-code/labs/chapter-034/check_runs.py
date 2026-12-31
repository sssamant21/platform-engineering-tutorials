"""Read Terraform test JSON lines without publishing raw test artifacts."""
import json
import sys
from quality_gate import unique, invalid

EXPECTED = {
    ("contracts.tftest.hcl", "dev_contracts"),
    ("mocks.tftest.hcl", "mocked_network_contract"),
    ("negative.tftest.hcl", "reject_zero_replicas"),
    ("negative.tftest.hcl", "reject_invalid_cidr"),
    ("negative.tftest.hcl", "reject_prod_without_backup"),
    ("negative.tftest.hcl", "reject_prod_without_encryption"),
    ("negative.tftest.hcl", "reject_prod_underreplicated"),
}


def passed(lines):
    seen = set()
    summary = None
    for line in lines:
        event = json.loads(line, object_pairs_hook=unique, parse_constant=invalid)
        if not isinstance(event, dict) or event.get("@level") == "error":
            return False
        kind = event.get("type")
        if kind == "test_run":
            run = event.get(kind)
            if not isinstance(run, dict) or summary is not None:
                return False
            if run.get("progress") != "complete":
                continue
            path = run.get("path")
            if not isinstance(path, str) or not isinstance(run.get("run"), str):
                return False
            parts = path.replace(chr(92), "/").split("/")
            if len(parts) != 2 or parts[0] != "tests":
                return False
            key = (parts[1], run["run"])
            if run.get("status") != "pass" or key in seen or key not in EXPECTED:
                return False
            seen.add(key)
        elif kind == "test_summary":
            if summary is not None:
                return False
            summary = event.get(kind)
            if not isinstance(summary, dict):
                return False
    counts = {"passed": len(EXPECTED), "failed": 0, "errored": 0, "skipped": 0}
    return (seen == EXPECTED and summary is not None and summary.get("status") == "pass"
            and all(type(summary.get(k)) is int and summary[k] == v for k, v in counts.items()))


if __name__ == "__main__":
    try:
        ok = passed(sys.stdin)
    except (ValueError, RecursionError):
        ok = False
    if not ok:
        raise SystemExit("Incomplete or failed Terraform tests. Inspect private test diagnostics.")
    print("All required Terraform runs passed.")
