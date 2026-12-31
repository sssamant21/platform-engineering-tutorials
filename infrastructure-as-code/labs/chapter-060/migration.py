"""Disposable local-only migration. Run through run-preflight.sh with reviewed files."""

import hashlib
from copy import deepcopy
import shutil
import subprocess
import tempfile
from pathlib import Path
from capstone_gate import ADDRESSES, CONTROLS, expected, parse, same

ROOT = Path(__file__).resolve().parent
VERSIONS = {"terraform": "1.12.2", "tofu": "1.11.5"}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def run(folder, tool, *args, status=0):
    result = subprocess.run([tool, *args], cwd=folder, capture_output=True, timeout=60)
    require(
        result.returncode == status,
        f"{tool} {args[0]} returned {result.returncode}, expected {status}",
    )
    return result.stdout


def variables(env):
    values = expected(env)
    values.pop("labels")
    values.pop("state_namespace")
    for k in CONTROLS:
        values.update(values.pop(k))
    return values


def inspect(plan, tool, canary=False, written=False):
    require(
        plan["terraform_version"] == VERSIONS[tool]
        and plan["format_version"] == "1.2"
        and plan["errored"] is False,
        "unexpected plan header",
    )
    if tool == "terraform":
        require(
            plan["complete"] is True and plan["applyable"] is False,
            "unexpected baseline status",
        )
    for k in ("resource_drift", "deferred_changes", "action_invocations"):
        require(plan.get(k, []) == [], "unexpected operation")
    require(
        same(plan["variables"], {k: {"value": v} for k, v in variables("dev").items()}),
        "wrong dev inputs",
    )
    changes = plan["resource_changes"]
    require(
        len(changes) == len(ADDRESSES) and {r["address"] for r in changes} == ADDRESSES,
        "inventory mismatch",
    )
    checks = plan["checks"]
    require(
        len(checks) == len(ADDRESSES)
        and {c["address"]["to_display"] for c in checks} == ADDRESSES
        and all(c["status"] == "pass" for c in checks),
        "contract checks failed",
    )
    inventory = {}
    for r in changes:
        c = r["change"]
        require(
            r["provider_name"] == "terraform.io/builtin/terraform"
            and r["mode"] == "managed"
            and r["type"] == "terraform_data"
            and r["address"] == "terraform_data." + r["name"]
            and not {"previous_address", "deposed", "index", "module_address"}.intersection(r),
            "unexpected resource",
        )
        require(
            c["actions"] == ["no-op"]
            and c["after_unknown"] == {}
            and "importing" not in c and "generated_config" not in c
            and same(c["before"], c["after"]),
            "resource change",
        )
        value = c["after"]
        require(
            isinstance(value["id"], str) and value["id"]
            and same(value["input"], value["output"]),
            "missing ID or inconsistent contract",
        )
        inventory[r["name"]] = value
    require(len({v["id"] for v in inventory.values()}) == len(ADDRESSES), "duplicate ID")
    outputs = plan["output_changes"]
    require(
        set(outputs)
        == {s + "_contract" for s in CONTROLS}
        | ({"migration_marker"} if canary or written else set()),
        "output inventory",
    )
    for name in inventory:
        o = outputs[name]
        require(
            o["actions"] == ["no-op"]
            and o["after_unknown"] is False
            and o["before_sensitive"] is False
            and o["after_sensitive"] is False
            and same(o["before"], o["after"])
            and same(o["after"], inventory[name]["output"]),
            "output mismatch",
        )
    if canary or written:
        marker = outputs["migration_marker"]
        require(
            marker["actions"] == (["create"] if canary else ["no-op"])
            and marker.get("before") == (None if canary else "tofu-local")
            and marker["after"] == "tofu-local"
            and marker["after_unknown"] is False
            and marker["after_sensitive"] is False,
            "expected marker only",
        )
    return inventory


def plan(folder, tool, canary=False, written=False):
    run(
        folder,
        tool,
        "plan",
        "-input=false",
        "-detailed-exitcode",
        "-var-file=dev.tfvars",
        "-out=local.tfplan",
        status=2 if canary else 0,
    )
    raw = parse(run(folder, tool, "show", "-json", "local.tfplan"))
    inventory = inspect(raw, tool, canary, written)
    if written:
        challenge_written(raw, inventory)
    return inventory


def challenge_written(raw, inventory):
    """Mutate in-memory copies only. Never write a modified plan to disk."""

    def wrong_id(p):
        change = p["resource_changes"][0]["change"]
        for side in ("before", "after"):
            change[side]["id"] += "-changed"

    def output(p):
        return p["output_changes"]["state_contract"]

    cases = {
        "changed ID": wrong_id,
        "unknown output": lambda p: output(p).update(after_unknown=True),
        "sensitive output": lambda p: output(p).update(after_sensitive=True),
        "changed output": lambda p: output(p).update(after={}),
        "missing marker": lambda p: p["output_changes"].pop("migration_marker"),
        "wrong marker": lambda p: p["output_changes"]["migration_marker"].update(after="wrong"),
        "replacement": lambda p: p["resource_changes"][0]["change"].update(actions=["delete", "create"]),
        "indexed": lambda p: p["resource_changes"][0].update(index=0),
        "nested": lambda p: p["resource_changes"][0].update(module_address="module.other"),
        "generated": lambda p: p["resource_changes"][0]["change"].update(generated_config="other"),
        "wrong name": lambda p: p["resource_changes"][0].update(name="other"),
    }
    for label, mutate in cases.items():
        candidate = deepcopy(raw)
        mutate(candidate)
        try:
            observed = inspect(candidate, "tofu", written=True)
        except RuntimeError:
            continue
        require(not same(observed, inventory), "missed mutation: " + label)
    print("PASS", len(cases), "post-write plan mutations rejected")


def init(base, name, tool, snapshot=None):
    folder = base / name
    folder.mkdir()
    for f in (
        "main.tf",
        "variables.tf",
        "versions.tf",
        "outputs.tf",
        "environments/dev.tfvars",
        "environments/prod.tfvars",
    ):
        shutil.copyfile(ROOT / f, folder / Path(f).name)
    if snapshot is not None:
        (folder / "terraform.tfstate").write_bytes(snapshot)
    run(folder, tool, "init", "-input=false")
    run(folder, tool, "validate")
    return folder


def negative(folder, tool):
    opts = ("plan", "-input=false", "-no-color", "-var-file=prod.tfvars")
    run(folder, tool, *opts)
    for key, val in variables("prod").items():
        bad = str(not val).lower() if isinstance(val, bool) else "wrong"
        result = subprocess.run(
            [tool, *opts, "-var", f"{key}={bad}"],
            cwd=folder,
            capture_output=True,
            timeout=60,
        )
        require(
            result.returncode == 1
            and (
                b"capstone safeguards required" in result.stderr
                or b"matching lab environment" in result.stderr
            ),
            f"missing rejection for {key}",
        )
    print(tool, "rejected", len(variables("prod")), "invalid prod inputs")


def challenge(folder, tool):
    """Test the exact local reader with an unapplied replacement and corrupted copies."""
    clean = parse(run(folder, tool, "show", "-json", "local.tfplan"))
    inspect(clean, tool)
    run(
        folder,
        tool,
        "plan",
        "-input=false",
        "-var-file=dev.tfvars",
        "-detailed-exitcode",
        "-replace=terraform_data.recovery_contract",
        "-out=reject.tfplan",
        status=2,
    )
    actual = parse(run(folder, tool, "show", "-json", "reject.tfplan"))
    require(
        any(
            r["address"] == "terraform_data.recovery_contract"
            and set(r["change"]["actions"]) == {"create", "delete"}
            for r in actual["resource_changes"]
        ),
        "replacement not reproduced",
    )
    (folder / "reject.tfplan").unlink()

    def reject(doc):
        try:
            inspect(doc, tool)
        except RuntimeError:
            return
        raise RuntimeError("unsafe plan accepted")

    reject(actual)
    mutations = [
        lambda p: p.update(errored=True),
        lambda p: p.update(format_version="9.9"),
        lambda p: p["resource_changes"].pop(),
        lambda p: p["resource_changes"][0].update(
            address=p["resource_changes"][1]["address"]
        ),
        lambda p: p["resource_changes"][0].update(provider_name="unexpected"),
        lambda p: p["resource_changes"][0].update(
            previous_address="terraform_data.legacy"
        ),
        lambda p: p["resource_changes"][0]["change"].update(
            after_unknown={"input": True}
        ),
        lambda p: p["resource_changes"][0]["change"].update(
            actions=["create", "delete"]
        ),
        lambda p: p["resource_changes"][0]["change"].update(
            actions=["delete", "create"]
        ),
        lambda p: p["checks"][0].update(status="unknown"),
        lambda p: p["output_changes"]["state_contract"].update(actions=["update"]),
        lambda p: p.update(resource_drift=[{}]),
        lambda p: p["variables"]["environment"].update(value="prod"),
    ]
    for mutation in mutations:
        sample = deepcopy(clean)
        mutation(sample)
        reject(sample)
    print(
        tool,
        "PASS unapplied replacement and",
        len(mutations),
        "plan mutations rejected",
    )


def drill(base):
    for tool, version in VERSIONS.items():
        require(
            parse(run(base, tool, "version", "-json"))["terraform_version"] == version,
            "incorrect " + tool + " version",
        )
    src = init(base, "source", "terraform")
    negative(src, "terraform")
    run(
        src,
        "terraform",
        "plan",
        "-input=false",
        "-var-file=dev.tfvars",
        "-out=create.tfplan",
    )
    run(src, "terraform", "apply", "-input=false", "create.tfplan")
    baseline = plan(src, "terraform")
    challenge(src, "terraform")
    original = src / "terraform.tfstate"
    snapshot = original.read_bytes()
    digest = hashlib.sha256(snapshot).digest()
    backup = base / "backup.tfstate"
    backup.write_bytes(snapshot)
    before = parse(snapshot)
    require(before["lineage"] and before["serial"] > 0, "invalid source state")
    target = init(base, "candidate", "tofu", snapshot)
    require(same(baseline, plan(target, "tofu")), "candidate differs")
    challenge(target, "tofu")
    print("PASS five matching native no-op resources and outputs")
    (target / "marker.tf").write_text(
        'output "migration_marker" { value = "tofu-local" }\n'
    )
    require(same(baseline, plan(target, "tofu", True)), "unexpected marker plan")
    run(target, "tofu", "apply", "-input=false", "local.tfplan")
    after = parse((target / "terraform.tfstate").read_bytes())
    require(
        after["lineage"] == before["lineage"]
        and after["serial"] > before["serial"]
        and after["outputs"]["migration_marker"]["value"] == "tofu-local",
        "missing candidate write",
    )
    require(
        same(baseline, plan(target, "tofu", written=True)),
        "post-write inventory differs from Terraform baseline",
    )
    print(
        "PASS candidate output write, stable lineage, increased serial and clean replan"
    )
    restored = backup.read_bytes()
    require(
        hashlib.sha256(restored).digest() == digest
        and original.read_bytes() == snapshot,
        "source or backup changed",
    )
    recovery = init(base, "recovery", "terraform", restored)
    require(same(baseline, plan(recovery, "terraform")), "restore mismatch")
    print("PASS isolated Terraform restore from original backup")
    negative(init(base, "inputs", "tofu"), "tofu")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="chapter060-") as tmp:
        drill(Path(tmp))
