"""Local module move and POSIX lock contention exercises."""

import subprocess
from compatibility_gate import parse


def check(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def exercise(base, tool, run):
    from fcntl import lockf, LOCK_EX, LOCK_NB

    root = base / ("move-" + tool)
    child = root / "unit"
    child.mkdir(parents=True)
    (child / "main.tf").write_text("""variable "label" { type = string }
resource "terraform_data" "record" { input = var.label }
output "id" { value = terraform_data.record.id }
""")
    config = root / "main.tf"
    config.write_text("""module "old" {
  source = "./unit"
  label = "stable"
}
output "record_id" { value = module.old.id }
""")

    def init():
        run(root, tool, "init", "-input=false")
        run(root, tool, "validate")

    def changes():
        run(root, tool, "plan", "-input=false", "-out=move.tfplan")
        return parse(run(root, tool, "show", "-json", "move.tfplan"))[
            "resource_changes"
        ]

    init()
    run(root, tool, "apply", "-input=false", "-auto-approve")
    state = root / "terraform.tfstate"
    before = parse(state.read_bytes())
    identity = before["outputs"]["record_id"]["value"]
    with state.open("r+b") as stream:
        lockf(stream, LOCK_EX | LOCK_NB)
        blocked = subprocess.run(
            [tool, "plan", "-input=false", "-no-color", "-lock-timeout=0s"],
            cwd=root,
            capture_output=True,
            timeout=30,
        )
        check(
            blocked.returncode == 1
            and b"acquiring the state lock" in blocked.stderr.lower(),
            "expected lock denial",
        )
    run(root, tool, "plan", "-input=false", "-detailed-exitcode")
    config.write_text(config.read_text().replace("old", "new"))
    init()
    old = "module.old.terraform_data.record"
    new = "module.new.terraform_data.record"
    unsafe = changes()
    check(
        len(unsafe) == 2
        and {r["address"]: r["change"]["actions"] for r in unsafe}
        == {old: ["delete"], new: ["create"]},
        "expected destructive rename",
    )
    (root / "move.tfplan").unlink()
    (root / "move.tf").write_text("""moved {
  from = module.old
  to   = module.new
}
""")
    # A valid mapping can also carry an unintended in-place update.
    renamed = config.read_text()
    config.write_text(renamed.replace('"stable"', '"changed"'))
    mixed = changes()
    check(
        len(mixed) == 1
        and mixed[0]["previous_address"] == old
        and mixed[0]["address"] == new
        and mixed[0]["change"]["actions"] == ["update"]
        and mixed[0]["change"]["before"]["id"] == identity
        and mixed[0]["change"]["after"]["id"] == identity
        and mixed[0]["change"]["before"]["input"] == "stable"
        and mixed[0]["change"]["after"]["input"] == "changed",
        "expected a move with a separate input update",
    )
    (root / "move.tfplan").unlink()
    print(tool, "PASS mixed move and update detected and withheld")
    config.write_text(renamed)
    safe = changes()
    check(
        len(safe) == 1
        and safe[0]["previous_address"] == old
        and safe[0]["address"] == new
        and safe[0]["change"]["actions"] == ["no-op"]
        and safe[0]["change"]["after"]["id"] == identity
        and safe[0]["change"]["before"] == safe[0]["change"]["after"]
        and safe[0]["change"]["after_unknown"] == {},
        "unsafe move",
    )
    run(root, tool, "apply", "-input=false", "move.tfplan")
    after = parse(state.read_bytes())
    check(
        after["lineage"] == before["lineage"]
        and after["serial"] > before["serial"]
        and after["outputs"]["record_id"]["value"] == identity
        and run(root, tool, "state", "list").decode().strip() == new,
        "state mismatch",
    )
    run(root, tool, "plan", "-input=false", "-detailed-exitcode")
    print(
        tool,
        "PASS local lock denial and release, destructive rename rejected, module move preserved ID",
    )
