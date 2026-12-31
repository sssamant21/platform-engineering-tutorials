"""Disposable Linux exercise. Only the reviewed built-in terraform_data example runs."""

import hashlib, json, os, shutil, subprocess, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERSIONS = {"terraform": "1.14.4", "tofu": "1.11.4"}
SOURCE = "380be81ae7f7763602b2eced849a2c7f38d334b654d59477db39bbe407516606"
ADDRESS = "terraform_data.metadata"


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inspect_plan(doc, version):
    # This contract is scoped to the initial create in the two pinned CLIs.
    check(version in VERSIONS.values() and isinstance(doc, dict), "unsupported plan")
    check(
        doc.get("format_version") == "1.2"
        and doc.get("terraform_version") == version
        and doc.get("errored") is False,
        "unexpected plan format, status or version",
    )
    for key in ("complete", "applyable"):
        if version == VERSIONS["terraform"] or key in doc:
            check(doc.get(key) is True, "missing or negative " + key)
    for key in ("deferred_changes", "resource_drift", "action_invocations"):
        check(doc.get(key, []) == [], "unexpected " + key)
    check(doc.get("variables") == {"environment": {"value": "lab"}}, "wrong inputs")
    checks = doc.get("checks")
    check(
        isinstance(checks, list) and len(checks) == 1
        and isinstance(checks[0], dict) and checks[0].get("status") == "pass"
        and checks[0].get("address") == {
            "kind": "var", "name": "environment", "to_display": "var.environment"
        }
        and checks[0].get("instances") == [
            {"address": {"to_display": "var.environment"}, "status": "pass"}
        ],
        "expected the environment validation to pass",
    )
    rows = doc.get("resource_changes")
    check(isinstance(rows, list) and len(rows) == 1 and isinstance(rows[0], dict),
          "unexpected resource count")
    identity = {k: v for k, v in rows[0].items() if k != "change"}
    check(identity == {
        "address": ADDRESS, "mode": "managed", "type": "terraform_data",
        "name": "metadata", "provider_name": "terraform.io/builtin/terraform",
    }, "unexpected resource identity")
    expected = {
        "actions": ["create"], "before": None,
        "after": {"input": {"environment": "lab", "owner": "sre-dbre"},
                  "triggers_replace": None},
        "after_unknown": {"id": True, "input": {}, "output": True},
        "before_sensitive": False, "after_sensitive": {"input": {}, "output": {}},
    }
    output = {"environment": {
        "actions": ["create"], "before": None, "after_unknown": True,
        "before_sensitive": False, "after_sensitive": False,
    }}
    for observed, wanted in ((rows[0].get("change"), expected),
                             (doc.get("output_changes"), output)):
        check(json.dumps(observed, sort_keys=True) == json.dumps(wanted, sort_keys=True),
              "unexpected operation, unknown field or output")


def verify_file(path, expected):
    check(
        not path.is_symlink() and path.is_file() and digest(path) == expected,
        "artifact mismatch",
    )


def exercise(name, version, work):
    import fcntl

    exe = shutil.which(name)
    check(exe is not None, "missing " + name)
    env = dict(
        PATH="/usr/bin:/bin",
        HOME=str(work),
        CHECKPOINT_DISABLE="1",
        TF_IN_AUTOMATION="1",
        TF_INPUT="0",
    )

    def run(*args, code=0, reason=None):
        r = subprocess.run(
            [exe, *args], cwd=work, env=env, capture_output=True, text=True, timeout=60
        )
        check(
            r.returncode == code
            and (not reason or reason in (r.stdout + r.stderr).lower()),
            f"{name} {args[0]} unexpected result {r.returncode}, expected {code} {reason or ''}",
        )
        return r.stdout

    main = work / "main.tf"
    shutil.copyfile(ROOT / "examples/main.tf", main)
    verify_file(main, SOURCE)
    check(
        json.loads(run("version", "-json"))["terraform_version"] == version,
        "wrong tool version",
    )
    run("fmt", "-check")
    run("init", "-input=false", "-lockfile=readonly", "-no-color")
    run("validate", "-no-color")
    run("workspace", "new", "lab")

    def target():
        verify_file(main, SOURCE)
        check(run("workspace", "show").strip() == "lab", "workspace changed")

    target()
    plan = (
        "plan",
        "-input=false",
        "-no-color",
        "-detailed-exitcode",
        "-lock-timeout=1s",
    )
    run(*plan, "-var=environment=prod", code=1, reason="only lab/dev allowed")
    # Two independently generated proposals from the same state generation.
    reviews = {}
    for filename in ("approved.tfplan", "sibling.tfplan"):
        path = work / filename
        run(*plan, "-out=" + filename, code=2)
        checksum = digest(path)
        inspect_plan(json.loads(run("show", "-json", filename)), version)
        verify_file(path, checksum)
        reviews[filename] = checksum
    altered = work / "altered.tfplan"
    altered.write_bytes((work / "approved.tfplan").read_bytes() + b"changed")
    try:
        verify_file(altered, reviews["approved.tfplan"])
    except RuntimeError:
        pass
    else:
        raise RuntimeError("modified plan accepted")

    def apply(filename, **kw):
        target()
        verify_file(work / filename, reviews[filename])
        run("apply", "-input=false", "-no-color", "-lock-timeout=1s", filename, **kw)

    apply("approved.tfplan")
    check(
        json.loads(run("output", "-json", "environment")) == "lab", "unexpected result"
    )
    state = work / "terraform.tfstate.d/lab/terraform.tfstate"
    prior = digest(state)
    apply("sibling.tfplan", code=1, reason="saved plan is stale")
    run(*plan, "-replace=" + ADDRESS, "-out=replace.tfplan", code=2)
    replacement = json.loads(run("show", "-json", "replace.tfplan"))
    actions = replacement["resource_changes"][0]["change"]["actions"]
    check(
        actions in (["delete", "create"], ["create", "delete"]), "replacement missing"
    )
    try:
        inspect_plan(replacement, version)
    except RuntimeError:
        pass
    else:
        raise RuntimeError("replacement allowed")
    with state.open("r+b") as stream:
        fcntl.lockf(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run(*plan, code=1, reason="state lock")
    run(*plan, code=0)
    check(digest(state) == prior, "state changed unexpectedly")
    print(
        "PASS",
        name,
        version,
        "exit codes, artifact, saved apply, stale rejection, replacement, lock and no-op",
    )


if __name__ == "__main__":
    for name, version in VERSIONS.items():
        with tempfile.TemporaryDirectory(prefix="ch077-") as tmp:
            exercise(name, version, Path(tmp).resolve())
