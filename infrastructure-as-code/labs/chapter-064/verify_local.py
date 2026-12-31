"""Exercise only the reviewed Chapter 064 lab in private temporary storage."""

from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from governance_gate import parse

ROOT = Path(__file__).resolve().parent
SCRIPT = "inventory/dynamic_inventory.py"
HOSTS = ["lab_a", "lab_b"]
VALUES = dict(
    ansible_connection="local",
    ansible_python_interpreter="{{ ansible_playbook_python }}",
    lab_tenant="sandbox",
)
EXPECTED = {h: VALUES.copy() for h in HOSTS}


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def verify(work):
    for name in (
        "ansible.cfg",
        SCRIPT,
        "playbooks/security.yml",
        "examples/production-inventory-policy.yml.example",
    ):
        src = ROOT / name
        require(src.resolve() == src and src.is_file(), name)
        dst = work / name
        dst.parent.mkdir(exist_ok=True)
        shutil.copy(src, dst)
    env = dict(
        HOME=str(work),
        PATH=os.environ["PATH"],
        LANG="C.UTF-8",
        ANSIBLE_NOCOLOR="1",
        ANSIBLE_CONFIG=str(work / "ansible.cfg"),
    )

    def run(*args, deny=None):
        r = subprocess.run(
            args, cwd=work, env=env, text=True, capture_output=True, timeout=120
        )
        require(
            (
                (r.returncode == 2 and deny in r.stdout + r.stderr)
                if deny
                else r.returncode == 0
            ),
            "command failed: " + args[0] + " " + str(deny),
        )
        return r.stdout

    require("[core 2.20.12]" in run("ansible", "--version"), "version")
    require(os.access(work / SCRIPT, os.X_OK), "missing inventory execute bit")
    raw = parse(run(SCRIPT, "--list"))
    require(
        raw
        == {
            "_meta": {"hostvars": EXPECTED},
            "sandbox": {"hosts": HOSTS, "vars": {"ansible_connection": "local"}},
            "all": {"children": ["sandbox"]},
        },
        "script contract",
    )
    for name in HOSTS + ["unknown"]:
        require(
            parse(run(SCRIPT, "--host", name)) == EXPECTED.get(name, {}), "host lookup"
        )
    run(SCRIPT, "--bad", deny="Only --list")

    def resolved(src):
        data = parse(run("ansible-inventory", "-i", src, "--list"))
        require(
            set(data) == {"_meta", "all", "sandbox"}
            and data["sandbox"] == {"hosts": HOSTS}
            and data["all"] == {"children": ["ungrouped", "sandbox"]},
            "group scope",
        )
        hosts = data["_meta"]["hostvars"]
        require(hosts == EXPECTED, "resolved identity")
        return hosts

    hosts = resolved(SCRIPT)

    def snapshot(name, values):
        (work / name).write_text(
            json.dumps(
                {"all": {"children": {"sandbox": {"hosts": values}}}}, sort_keys=True
            )
        )

    snapshot("approved.yml", hosts)
    resolved("approved.yml")
    path = work / "approved.yml"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    print("PASS script, lookups, invalid arguments and resolved snapshot", digest)
    play = (
        "ansible-playbook",
        "-i",
        "approved.yml",
        "playbooks/security.yml",
        "--limit",
        "sandbox",
    )
    run(*play, "--syntax-check")
    listed = run(*play, "--list-hosts")
    require(
        "hosts (2):" in listed
        and sorted(re.findall(r"^\s+(lab_[ab])\s*$", listed, re.M)) == HOSTS,
        "targets",
    )
    box = work / "sandbox"
    for override in (
        dict(lab_tenant="other"),
        dict(ansible_connection="ssh"),
        dict(ansible_become=True),
        dict(ansible_host="other"),
    ):
        snapshot("invalid.yml", dict(hosts, lab_b=dict(VALUES, **override)))
        run(*play[:2], "invalid.yml", *play[3:], deny="INVALID_IDENTITY")
        require(not box.exists(), "partial write")
    run(*play[:-1], "lab_a", deny="INVALID_SCOPE")
    require(not box.exists(), "partial target wrote")
    print(
        "PASS second-alias tenant, transport, privilege, address and partial-scope denials"
    )

    def apply(counts, preview=False):
        require(
            hashlib.sha256(path.read_bytes()).hexdigest() == digest, "snapshot drift"
        )
        out = run(*play, *(["--check"] if preview else []))
        actual = re.findall(
            r"^(lab_[ab])\s+: ok=\d+\s+changed=(\d+)\s+unreachable=0\s+failed=0",
            out,
            re.M,
        )
        require(actual == list(zip(HOSTS, counts)), out[-320:])
        if not preview:
            require(box.stat().st_mode & 0o777 == 0o750, "directory")
            for h in HOSTS:
                f = box / (h + ".policy")
                require(
                    f.read_bytes()
                    == f"host={h}\ntenant=sandbox\nmanaged_by=ansible\n".encode()
                    and f.stat().st_mode & 0o777 == 0o640,
                    h,
                )
        print("PASS", "check" if preview else "apply", counts)

    apply("22", True)
    require(not box.exists(), "check wrote")
    apply("21")
    apply("00")
    a, b = [box / (h + ".policy") for h in HOSTS]
    b.write_text("drift")
    apply("01")
    b.unlink()
    b.symlink_to(a)
    run(*play, deny="UNSAFE_MARKER")
    b.unlink()
    os.link(a, b)
    run(*play, deny="UNSAFE_MARKER")
    box.rename(work / "saved")
    box.symlink_to(work / "saved")
    run(*play, deny="UNSAFE_DIRECTORY")
    print("PASS links and drift")
    (work / "review.yml").write_text(
        "database:\n  hosts:\n    a: {ansible_connection: local}\n    b: {ansible_connection: local}\n"
    )
    review = (
        "ansible-playbook",
        "-i",
        "review.yml",
        "examples/production-inventory-policy.yml.example",
    )
    args = {
        x: True
        for x in (
            "change_approved",
            "dbre_approved",
            "backup_verified",
            "inventory_approved",
        )
    }
    run(*review, "-e", json.dumps(args), deny="REVIEW_DENIED")
    for limit, override in (
        ("b", {}),
        ("a", {"ansible_host": "other"}),
        ("a", {"ansible_become": True}),
        ("a", {"ansible_connection": "ssh"}),
    ):
        run(*review, "--limit", limit, "-e", json.dumps({**args, **override}),
            deny="REVIEW_DENIED")
    print("PASS wrong alias, host override, escalation and connection declarations rejected")
    run(
        *review,
        "--limit",
        "a",
        "-e",
        json.dumps(dict(args, change_approved="true")),
        deny="REVIEW_DENIED",
    )
    require(
        "Policy gate only" in run(*review, "--limit", "a", "-e", json.dumps(args)),
        "review",
    )
    print("PASS simulated approval and scope")


if __name__ == "__main__":
    require(os.geteuid() != 0, "Use a non-root account")
    with tempfile.TemporaryDirectory(prefix="scope064-") as d:
        verify(Path(d))
