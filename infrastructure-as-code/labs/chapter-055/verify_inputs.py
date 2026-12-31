"""Run from the isolated preflight directory against the reviewed local root."""

import json
import subprocess
from pathlib import Path


def plan(*args):
    return subprocess.run(
        [
            "terraform",
            "plan",
            "-input=false",
            "-no-color",
            "-var-file=prod.tfvars",
            *args,
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def main():
    plan().check_returncode()
    values = json.loads(Path("dev-plan.json").read_text())["variables"]
    cases = {
        key: str(not obj["value"]).lower()
        for key, obj in values.items()
        if type(obj["value"]) is bool
    }
    cases.update(
        environment="prdo",
        cluster_name="sample-iac-dev-055",
        namespace="wrong",
        owner=" ",
        change_ticket=" ",
    )
    if set(cases) != set(values):
        raise SystemExit("Update negative tests for the changed input schema")
    for key, value in cases.items():
        result = plan("-var", f"{key}={value}")
        expected = (
            "Invalid value for variable" if key == "owner" else "precondition failed"
        )
        if result.returncode != 1 or expected not in result.stderr:
            raise SystemExit(f"Expected contract rejection for {key}")
    print(f"PASS simulated prod plan and {len(cases)} negative input cases")


if __name__ == "__main__":
    main()
