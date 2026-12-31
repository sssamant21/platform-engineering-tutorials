"""Run only the reviewed local Chapter 059 exercises in a fresh temporary tree."""

import os
import json
from fcntl import lockf, LOCK_EX, LOCK_NB
import time
from approval import evidence, permit, policy, digest
from pathlib import Path
import shutil
import subprocess
import tempfile

from orchestration_gate import ADDRESSES, CONTROLS, expected, parse, same

ROOT = Path(__file__).resolve().parent
RENDER = ("terragrunt", "render", "--disable-dependent-modules", "--json")


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def call(folder, *args, deny=None):
    r = subprocess.run(args, cwd=folder, capture_output=True, timeout=60)
    if deny:
        check(
            r.returncode != 0
            and deny in (r.stderr + r.stdout).decode(errors="replace"),
            "Expected rejection: " + deny,
        )
    elif r.returncode:
        raise RuntimeError(
            " ".join(args[:3]) + " failed: " + r.stderr.decode(errors="replace")[-800:]
        )
    return r.stdout


def contracts(base):
    work = base / "contracts"
    work.mkdir()
    for f in (
        "versions.tf",
        "variables.tf",
        "main.tf",
        "outputs.tf",
        "environments/dev.tfvars",
        "environments/prod.tfvars",
    ):
        shutil.copyfile(ROOT / f, work / Path(f).name)
    call(work, "tofu", "init", "-input=false")
    call(work, "tofu", "validate")
    opts = ("tofu", "plan", "-no-color", "-input=false", "-var-file=prod.tfvars")
    call(work, *opts)
    data = expected("prod")
    for key in ("state_namespace", "labels"):
        data.pop(key)
    for k in CONTROLS:
        data.update(data.pop(k))
    for k, v in data.items():
        value = str(not v).lower() if type(v) == bool else "wrong"
        call(
            work,
            *opts,
            "-var",
            k + "=" + value,
            deny=(
                "orchestration safeguards required"
                if type(v) == bool
                else "matching lab environment"
            ),
        )
    print("PASS simulated prod plan and", len(data), "negative input cases")
    call(
        work, "tofu", "plan", "-input=false", "-var-file=dev.tfvars", "-out=dev.tfplan"
    )
    rows = parse(call(work, "tofu", "show", "-json", "dev.tfplan"))["resource_changes"]
    check(
        len(rows) == 4
        and {r["address"] for r in rows} == ADDRESSES
        and all(r["change"]["actions"] == ["create"] for r in rows),
        "wrong contract plan",
    )
    call(work, "tofu", "apply", "-input=false", "dev.tfplan")
    call(
        work,
        "tofu",
        "plan",
        "-input=false",
        "-detailed-exitcode",
        "-var-file=dev.tfvars",
    )
    print("PASS four local contracts and clean replan")


def example_keys(base):
    tree = base / "review"
    tree.mkdir()
    examples = ROOT / "examples"
    shutil.copyfile(examples / "root.hcl.example", tree / "root.hcl")
    keys = set()
    for name in ("dev", "prod"):
        group = tree / name / ("acct-" + name) / "us-east-1"
        for unit in ("network", "database"):
            folder = group / unit
            folder.mkdir(parents=True)
            config = (examples / unit / "terragrunt.hcl.example").read_text()
            if unit == "database":
                # Render the actual key expression without fetching any remote outputs.
                config = config.replace(
                    'dependency "network" {',
                    'dependency "network" {\n  skip_outputs = true\n  mock_outputs = { private_subnet_ids = ["synthetic"] }',
                )
            (folder / "terragrunt.hcl").write_text(config)
            doc = parse(call(folder, *RENDER))
            backend = doc["remote_state"]["config"]
            key = backend["key"]
            check(
                key == f"iac/{name}/acct-{name}/us-east-1/{unit}/terraform.tfstate"
                and key not in keys
                and backend["encrypt"] is True
                and backend["use_lockfile"] is True
                and doc["inputs"]["environment"] == name,
                "backend collision or wrong target",
            )
            keys.add(key)
    print("PASS four distinct S3 keys rendered offline using synthetic subnet output")


def inspect(folder, unit, inputs, action):
    doc = parse(call(folder, "tofu", "show", "-json", "unit.tfplan"))
    rows = doc["resource_changes"]
    check(
        doc["format_version"] == "1.2"
        and doc["terraform_version"] == "1.11.5"
        and doc["errored"] is False
        and all(doc.get(k, []) == [] for k in ("resource_drift", "deferred_changes", "action_invocations"))
        and len(rows) == 1,
        "unexpected unit plan",
    )
    item = rows[0]
    c = item["change"]
    check(
        item["address"] == "terraform_data." + unit
        and item["provider_name"] == "terraform.io/builtin/terraform"
        and item.get("mode") == "managed"
        and item.get("type") == "terraform_data"
        and item.get("name") == unit
        and not {"index", "module_address"}.intersection(item)
        and "generated_config" not in c
        and "previous_address" not in item
        and "deposed" not in item
        and "importing" not in c
        and c["actions"] == [action]
        and c["after"].get("triggers_replace") is None
        and (c["before"] is None if action == "create" else same(c["before"], c["after"]))
        and same(c["after"]["input"], inputs)
        and not c["after_unknown"].get("input"),
        "unexpected unit changes",
    )
    if unit == "database":
        check(
            c["after"]["input"]["ready"] is True
            and len(doc["checks"]) == 1
            and all(x["status"] == "pass" for x in doc["checks"]),
            "database not ready",
        )


def exercise(base, name):
    group = base / "live" / name
    group.mkdir(parents=True)
    (group / "environment.hcl").write_text('locals { environment = "' + name + '" }\n')
    net, db = group / "network", group / "database"
    for unit in (net, db):
        unit.mkdir()
        src = ROOT / "sandbox" / unit.name
        shutil.copyfile(src / "terragrunt.hcl.example", unit / "terragrunt.hcl")
        shutil.copyfile(src / "main.tf", unit / "main.tf")
    state = base / "states" / name
    nfile = state / "network/terraform.tfstate"
    dfile = state / "database/terraform.tfstate"
    ni = dict(environment=name, owner="platform", unit_path=name + "/network")
    check(parse(call(net, *RENDER))["inputs"] == ni, "include mismatch")
    call(net, "terragrunt", "run", "--", "plan", "-input=false", "-out=unit.tfplan")
    inspect(net, "network", ni, "create")
    call(net, "terragrunt", "run", "--", "apply", "-input=false", "unit.tfplan")
    snapshot = nfile.read_bytes()
    with nfile.open("r+b") as stream:
        lockf(stream, LOCK_EX | LOCK_NB)
        call(
            net,
            "tofu",
            "plan",
            "-input=false",
            "-no-color",
            "-lock-timeout=0s",
            deny="Error acquiring the state lock",
        )
    check(nfile.read_bytes() == snapshot, "lock test changed state")
    print("PASS", name, "local lock contention")
    network_id = parse(snapshot)["outputs"]["network_id"]["value"]
    di = dict(
        environment=name,
        owner="dbre",
        unit_path=name + "/database",
        network_id=network_id,
        network_environment=name,
        contract_version="v1",
    )
    check(
        same(parse(call(db, *RENDER))["inputs"], dict(di, ready=False)),
        "dependency or override mismatch",
    )
    graph = call(group, "terragrunt", "dag", "graph")
    check(b'"database" -> "network"' in graph, "missing edge")
    queue = (
        "terragrunt",
        "run",
        "--all",
        "--parallelism",
        "1",
        "--",
        "plan",
        "-input=false",
        "-out=unit.tfplan",
    )
    call(group, *queue, deny="Lab readiness approval missing")
    check(
        nfile.read_bytes() == snapshot and not dfile.exists(),
        "partial failure changed state",
    )
    config = db / "terragrunt.hcl"
    valid_config = config.read_text()
    config.write_text(
        valid_config.replace("outputs.network_id", "outputs.missing_network_id")
    )
    call(
        db,
        "terragrunt",
        "run",
        "--",
        "plan",
        "-input=false",
        deny='attribute named "missing_network_id"',
    )
    config.write_text(valid_config)
    print("PASS", name, "missing upstream output rejected")
    config.write_text(config.read_text().replace("= false", "= true"))
    di["ready"] = True
    # The database can now plan. A failing network must still block it.
    rejected = db / "unit.tfplan"
    rejected.unlink(missing_ok=True)
    bad = net / "failure.auto.tfvars"
    bad.write_text("healthy = false\n")
    call(group, *queue, deny="Lab network health check failed")
    check(
        not rejected.exists() and not dfile.exists() and nfile.read_bytes() == snapshot,
        "dependent unit was not blocked",
    )
    bad.unlink()
    print("PASS", name, "upstream failure blocked downstream plan")
    call(group, *queue)
    inspect(net, "network", ni, "no-op")
    inspect(db, "database", di, "create")

    def review():
        return dict(
            approved=True,
            event="reviewed_commit",
            cloud_credentials=False,
            issued=int(time.time()),
            evidence=evidence(group, state),
        )

    def valid(record):
        return permit(
            policy(), record, evidence(group, state), int(time.time()),
            state_root=base / "states",
        )

    original = review()
    check(valid(original), "expected initially valid review")
    override = db / "unexpected.auto.tfvars"
    override.write_text('owner = "other"\n')
    check(not valid(original) and not valid(review()), "unexpected override accepted")
    override.unlink()
    check(valid(original), "review failed after removing override")
    print("PASS", name, "unreviewed override denied even with matching records")
    # A real output-only network write invalidates the downstream plan.
    src = net / "main.tf"
    src.write_text(src.read_text().replace('"v1"', '"v2"'))
    call(net, "terragrunt", "run", "--", "plan", "-input=false", "-out=unit.tfplan")
    inspect(net, "network", ni, "no-op")
    delta = parse(call(net, "tofu", "show", "-json", "unit.tfplan"))["output_changes"]
    check(
        set(delta) == {"network_id", "network_environment", "contract_version"}
        and delta["network_environment"]["actions"] == ["no-op"]
        and delta["network_environment"]["after"] == name
        and delta["network_id"]["actions"] == ["no-op"]
        and delta["contract_version"]["actions"] == ["update"]
        and delta["contract_version"]["before"] == "v1"
        and delta["contract_version"]["after"] == "v2",
        "wrong output delta",
    )
    check(not valid(original), "changed source accepted")
    # Separate the source change from the subsequent state-only change.
    comparison = review()
    check(valid(comparison), "invalid comparison setup")
    call(net, "terragrunt", "run", "--", "apply", "-input=false", "unit.tfplan")
    observed = evidence(group, state)
    changed = {k for k in observed if observed[k] != comparison["evidence"][k]}
    check(changed == {"upstream"} and not valid(comparison), "stale state accepted")
    print("PASS", name, "upstream state alone invalidated comparison record")
    updated = nfile.read_bytes()
    prior, after = parse(snapshot), parse(updated)
    check(
        after["lineage"] == prior["lineage"]
        and after["serial"] > prior["serial"]
        and after["outputs"]["network_id"]["value"] == network_id
        and after["outputs"]["contract_version"]["value"] == "v2",
        "network identity changed",
    )
    check(
        not valid(original)
        and evidence(group, state)["plan"] == original["evidence"]["plan"],
        "stale downstream plan allowed",
    )
    snapshot = updated
    (db / "unit.tfplan").unlink()
    di["contract_version"] = "v2"
    call(group, *queue)
    inspect(net, "network", ni, "no-op")
    inspect(db, "database", di, "create")
    fresh = review()
    check(valid(fresh), "review mismatch")
    call(db, "terragrunt", "run", "--", "apply", "-input=false", "unit.tfplan")
    check(not valid(fresh), "create approval replayed")
    print(
        "PASS", name, "stale database plan denied, new output consumed, replay denied"
    )
    call(group, *queue)
    inspect(net, "network", ni, "no-op")
    inspect(db, "database", di, "no-op")
    current = parse(call(db, "tofu", "show", "-json", str(dfile)))
    rows = current["values"]["root_module"]["resources"]
    check(
        nfile.read_bytes() == snapshot
        and len(rows) == 1
        and same(rows[0]["values"]["input"], di),
        "state mismatch",
    )
    print(
        "PASS",
        name,
        "include, dependency, partial failure, recovery and two no-op plans",
    )
    restore = base / ("restore-" + name)
    restore.mkdir()
    backup = dfile.read_bytes()
    restored = restore / "terraform.tfstate"
    restored.write_bytes(backup)
    check(digest(restored.read_bytes()) == digest(backup), "backup mismatch")
    shutil.copyfile(db / "main.tf", restore / "main.tf")

    (restore / "inputs.auto.tfvars.json").write_text(json.dumps(di))
    call(restore, "tofu", "init", "-input=false")
    call(restore, "tofu", "plan", "-input=false", "-detailed-exitcode")
    copy = parse(call(restore, "tofu", "show", "-json"))
    check(same(copy["values"], current["values"]), "restored inventory differs")
    print("PASS", name, "isolated local database contract restore")
    backedge = net / "terragrunt.hcl"
    clean = backedge.read_text()
    with backedge.open("a") as stream:
        stream.write('\ndependencies { paths = ["../database"] }\n')
    call(group, *queue, deny="cycle detected during queue construction")
    backedge.write_text(clean)
    print("PASS", name, "dependency cycle rejected")
    return [parse(f.read_bytes())["lineage"] for f in (nfile, dfile)]


def cross_environment(base):
    db = base / "live/staging/database"
    config = db / "terragrunt.hcl"
    clean = config.read_text()
    states = sorted((base / "states").glob("*/*/terraform.tfstate"))
    snapshots = {p: p.read_bytes() for p in states}
    check(len(states) == 4, "unexpected local state count")
    dev = parse(snapshots[base / "states/dev/network/terraform.tfstate"])
    wrong_id = dev["outputs"]["network_id"]["value"]
    plan = ("terragrunt", "run", "--", "plan", "-input=false", "-no-color")
    try:
        config.write_text(clean.replace('"../network"', '"../../dev/network"'))
        inputs = parse(call(db, *RENDER))["inputs"]
        check(
            inputs["environment"] == "staging"
            and inputs["network_environment"] == "dev"
            and inputs["network_id"] == wrong_id,
            "incorrect cross-environment test setup",
        )
        call(db, *plan, deny="Network and database environments must match.")
    finally:
        config.write_text(clean)
    call(db, *plan, "-detailed-exitcode")
    net = db.parent / "network"
    meta = db.parent / "environment.hcl"
    original = meta.read_bytes()
    try:
        meta.write_text('locals { environment = "dev" }\n')
        call(net, *plan, deny="Network metadata must match the lab unit path.")
    finally:
        meta.write_bytes(original)
    call(net, *plan, "-detailed-exitcode")
    print("PASS staging rejected dev metadata and recovered")
    check(all(p.read_bytes() == before for p, before in snapshots.items()),
          "unexpected state write during failed plan or recovery")
    print("PASS staging rejected dev network, restored clean plan and four unchanged states")


def main(base):
    path = os.environ["PATH"]
    os.environ.clear()
    os.environ.update(
        PATH=path,
        HOME=str(base),
        CHECKPOINT_DISABLE="1",
        TG_NON_INTERACTIVE="true",
        TG_NO_COLOR="true",
        TG_TF_PATH=shutil.which("tofu", path=path),
        LAB_STATE_DIR=str(base / "states"),
    )
    check(
        call(base, "terragrunt", "--version").strip() == b"terragrunt version v0.93.8",
        "expected Terragrunt 0.93.8",
    )
    check(
        parse(call(base, "tofu", "version", "-json"))["terraform_version"] == "1.11.5",
        "expected OpenTofu 1.11.5",
    )
    contracts(base)
    example_keys(base)
    (base / "live").mkdir()
    shutil.copyfile(ROOT / "sandbox/root.hcl", base / "live/root.hcl")
    ids = exercise(base, "dev") + exercise(base, "staging")
    check(len(set(ids)) == 4 and all(ids), "state lineage collision")
    print("PASS four isolated local state histories")
    cross_environment(base)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="chapter059-") as temp:
        main(Path(temp))
