"""Exercise trusted Chapter 062 inputs in a private, non-root temporary directory."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
from role_gate import parse

ROOT = Path(__file__).resolve().parent
FILES = (
    "ansible.cfg",
    "inventory.ini",
    "playbooks/site.yml",
    "group_vars/all.yml",
    "playbooks/reuse.yml",
    "roles/service_config/templates/service.conf.j2",
    "roles/service_config/defaults/main.yml",
    "roles/service_config/tasks/main.yml",
    "roles/service_config/handlers/main.yml",
    "roles/service_config/meta/main.yml",
    "roles/service_config/files/validate_config.py",
    "examples/rolling-db.yml.example",
    "examples/readonly-diagnostics.sh.example",
)


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def verify(work):
    for rel in FILES:
        src = ROOT / rel
        require(src.resolve() == src and src.is_file(), "unexpected source path")
        dest = work / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
    env = dict(
        HOME=str(work),
        PATH=os.environ["PATH"],
        LANG="C.UTF-8",
        ANSIBLE_CONFIG=str(work / "ansible.cfg"),
        ANSIBLE_NOCOLOR="1",
        PYTHONDONTWRITEBYTECODE="1",
    )

    def run(*args, deny=None):
        r = subprocess.run(
            args, cwd=work, env=env, text=True, capture_output=True, timeout=90
        )
        if deny:
            require(
                r.returncode != 0 and deny in r.stdout + r.stderr,
                "expected denial: " + deny,
            )
        elif r.returncode:
            raise RuntimeError(
                f"{args[0]} exited {r.returncode}: " + (r.stdout + r.stderr)[-1300:]
            )
        return r.stdout + (r.stderr if deny else "")

    require(
        "[core 2.20.12]" in run("ansible", "--version"), "use the pinned ansible-core"
    )
    inv = work / "inventory.ini"
    original = inv.read_bytes()

    def inventory_ok():
        if inv.read_text().splitlines() != [
            "[sandbox]",
            "localhost ansible_connection=local",
        ]:
            return False
        doc = parse(run("ansible-inventory", "-i", "inventory.ini", "--list"))
        return (
            set(doc) == {"_meta", "all", "sandbox"}
            and doc["sandbox"] == {"hosts": ["localhost"]}
            and doc["_meta"]["hostvars"]
            == {
                "localhost": {
                    "ansible_connection": "local",
                    "ansible_python_interpreter": "{{ ansible_playbook_python }}",
                    "service_name": "chapter062-demo",
                    "service_owner": "platform-sre-dbre",
                    "service_port": 18062,
                }
            }
        )

    require(inventory_ok(), "unexpected inventory or host variables")
    for invalid in (
        original + b"other ansible_connection=local\n",
        original.replace(b"local\n", b"ssh\n"),
        original.replace(b"localhost", b"alias"),
        original.rstrip() + b" ansible_become=true\n",
    ):
        inv.write_bytes(invalid)
        require(not inventory_ok(), "unexpected inventory accepted")
    inv.write_bytes(original)
    require(inventory_ok(), "inventory restore failed")
    listed = run("bash", "examples/readonly-diagnostics.sh.example")
    require(re.search(r"hosts \(1\):\s+localhost\s", listed), "wrong play target")
    require(
        '"pong"'
        in run(
            "ansible",
            "-i",
            "inventory.ini",
            "sandbox",
            "--limit",
            "localhost",
            "-m",
            "ansible.builtin.ping",
        ),
        "local ping failed",
    )
    print("PASS local inventory, four inventory denials, target list, syntax and ping")
    play = (
        "ansible-playbook",
        "-i",
        "inventory.ini",
        "playbooks/site.yml",
        "--limit",
        "localhost",
    )
    folder = work / "sandbox"
    target = folder / "service.conf"

    def apply(expected, preview=False, command=play):
        out = run(*command, *(["--check", "--diff"] if preview else []))
        recaps = re.findall(
            r"^localhost\s+: ok=\d+\s+changed=(\d+)\s+unreachable=0\s+failed=0\s+skipped=\d+\s+rescued=0\s+ignored=0",
            out,
            re.M,
        )
        require(recaps == [str(expected)], "unexpected recap: " + out[-250:])
        require(
            out.count("LAB_CONFIGURATION_UPDATED")
            == int(bool(expected) and not preview),
            "unexpected handler execution",
        )
        return out

    def content(port, name="chapter062-demo"):
        want = f"# Managed by Chapter 062 role\nservice_name={name}\nservice_port={port}\nservice_owner=platform-sre-dbre\n".encode()
        require(target.read_bytes() == want, "content mismatch")
        require(
            stat.S_IMODE(folder.stat().st_mode) == 0o750
            and stat.S_IMODE(target.stat().st_mode) == 0o640,
            "mode mismatch",
        )
        return hashlib.sha256(target.read_bytes()).hexdigest()

    for key, value in (
        ("service_port", 1023),
        ("service_port", 65536),
        ("service_port", "18062"),
        ("service_port", True),
        ("service_owner", "other"),
        ("service_name", "valid\nextra=bad"),
        ("service_config_root", str(work / "other")),
    ):
        run(
            *play,
            "-e",
            json.dumps({key: value}),
            deny="Local scope or input contract violated",
        )
        require(
            not folder.exists() and not (work / "other").exists(),
            "bad input wrote files",
        )
    outside = work / "sentinel"
    outside.mkdir()
    folder.symlink_to(outside, target_is_directory=True)
    run(*play, deny="Unsafe directory")
    folder.unlink()
    require(not list(outside.iterdir()), "link target modified")
    print("PASS seven invalid inputs and linked directory denied")
    apply(2, True)
    require(not folder.exists(), "preview wrote the managed path")
    apply(2)
    baseline = content(18062)
    apply(0)
    require(content(18062) == baseline, "second run changed content")
    print(
        "PASS fresh check=2 apply=2 repeat=0, file modes, full content and handler counts"
    )
    target.write_text("drift\n")
    preview = apply(1, True)
    require(
        "-drift" in preview
        and "+service_port=18062" in preview
        and target.read_text() == "drift\n",
        "unexpected drift preview",
    )
    apply(1)
    require(content(18062) == baseline, "drift repair failed")
    config = work / "group_vars/all.yml"
    saved = config.read_bytes()
    config.write_bytes(saved.replace(b"18062", b"18063"))
    apply(1)
    require(content(18063) != baseline, "port change missing")
    config.write_bytes(saved)
    apply(1)
    require(content(18062) == baseline, "rollback failed")
    apply(0)
    print("PASS drift preview and repair, port change, rollback and convergence")
    reuse = tuple(
        "playbooks/reuse.yml" if item == "playbooks/site.yml" else item for item in play
    )
    run(*reuse, "--syntax-check")
    config.write_bytes(
        b'---\nansible_python_interpreter: "{{ ansible_playbook_python }}"\n'
    )
    apply(1)
    content(18060, "chapter062-default")
    config.write_bytes(saved)
    apply(1)
    content(18062)
    require("ROLE_ATTEMPT_FINISHED" in apply(1, command=reuse), "always marker missing")
    content(18064)
    apply(0, command=reuse)
    extra = reuse + ("-e", json.dumps({"service_port": 18065}))
    apply(1, command=extra)
    content(18065)
    apply(1)
    require(content(18062) == baseline, "baseline restore failed")
    print(
        "PASS defaults, inventory, play and extra variables, static and dynamic reuse"
    )
    template = work / "roles/service_config/templates/service.conf.j2"
    original_template = template.read_bytes()
    for candidate in (
        original_template + b"unknown_key=bad\n",
        original_template.replace(b"{{ service_port }}", b"18066"),
        original_template.replace(b"{{ service_name }}", b"other-service"),
    ):
        template.write_bytes(candidate)
        failed = run(*reuse, deny="INVALID_DEMO_CONFIGURATION")
        require(
            "ROLE_FAILED_REVIEW_DESTINATION" in failed
            and "ROLE_ATTEMPT_FINISHED" in failed
            and "LAB_CONFIGURATION_UPDATED" not in failed
            and "changed=0" in failed,
            "unexpected failure handling",
        )
        require(content(18062) == baseline, "candidate replaced good file")
    template.write_bytes(original_template)
    apply(0)
    print(
        "PASS three invalid candidates rejected, rescue and always ran, last good file retained"
    )
    target.unlink()
    sentinel = outside / "canary"
    sentinel.write_text("untouched")
    target.symlink_to(sentinel)
    run(*play, deny="Unsafe file")
    target.unlink()
    os.link(sentinel, target)
    run(*play, deny="Unsafe file")
    require(sentinel.read_text() == "untouched", "linked file changed")
    print("PASS symlink and hard link denied")
    (work / "review.ini").write_text(
        "[database]\ncanary ansible_connection=local\npeer ansible_connection=local\n"
    )
    review = (
        "ansible-playbook",
        "-i",
        "review.ini",
        "examples/rolling-db.yml.example",
    )
    run(*review, "--syntax-check")
    approvals = {
        k: True
        for k in (
            "dbre_approved",
            "change_approved",
            "backup_verified",
            "replica_health_verified",
        )
    }
    run(
        *review, "-e", json.dumps(approvals), deny="Canary scope or declaration missing"
    )
    run(*review, "--limit", "canary", deny="Canary scope or declaration missing")
    run(
        *review,
        "--limit",
        "canary",
        "-e",
        json.dumps(dict(approvals, dbre_approved="true")),
        deny="Canary scope or declaration missing",
    )
    for limit, overrides in (
        ("peer", {}),
        ("canary", {"ansible_host": "peer"}),
        ("canary", {"ansible_become": True}),
    ):
        run(
            *review, "--limit", limit, "-e", json.dumps({**approvals, **overrides}),
            deny="Canary scope or declaration missing",
        )
    result = run(*review, "--limit", "canary", "-e", json.dumps(approvals))
    require(
        "Review only." in result
        and re.search(r"^canary\s+: ok=2\s+changed=0\s+unreachable=0\s+failed=0", result, re.M), "unexpected canary result"
    )
    print("PASS discussion-only canary scope and simulated approval tests")


if __name__ == "__main__":
    require(os.geteuid() != 0, "Use a non-root account")
    with tempfile.TemporaryDirectory(prefix="chapter061-") as d:
        verify(Path(d))
