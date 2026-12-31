"""Run the reviewed exercise in a private non-root temporary directory."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from capstone_gate import parse

ROOT = Path(__file__).resolve().parent
HOSTS = ["canary_a", "canary_b"]


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def verify(work):
    for name in (
        "ansible.cfg",
        "inventory/hosts.ini",
        "inventory/group_vars/all.yml",
        "playbooks/capstone.yml",
        "backup-restore-drill.sh",
        "restore.py",
        "roles/capstone_config/defaults/main.yml",
        "roles/capstone_config/tasks/main.yml",
        "roles/capstone_config/handlers/main.yml",
        "roles/capstone_config/meta/main.yml",
        "roles/capstone_config/templates/service.conf.j2",
        "examples/production-dbre-rollout.yml.example",
    ):
        src = ROOT / name
        require(src.resolve() == src and src.is_file(), name)
        dst = work / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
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
            (r.returncode == 2 and deny in r.stdout) if deny else r.returncode == 0,
            (r.stdout + r.stderr)[-1400:],
        )
        return r.stdout

    require("[core 2.20.12]" in run("ansible", "--version"), "version")
    inv = work / "inventory/hosts.ini"
    require(
        inv.read_text().splitlines()
        == ["[sandbox]"] + [h + " ansible_connection=local" for h in HOSTS],
        "inventory source",
    )
    data = parse(run("ansible-inventory", "--list"))
    require(
        set(data) == {"_meta", "all", "sandbox"}
        and data["sandbox"] == {"hosts": HOSTS},
        "inventory groups",
    )
    expected = {
        h: dict(
            ansible_connection="local",
            ansible_python_interpreter="{{ ansible_playbook_python }}",
            service_port=18065,
            service_name="chapter065-demo",
            inject_failure=False,
        )
        for h in HOSTS
    }
    require(
        json.dumps(data["_meta"]["hostvars"], sort_keys=True)
        == json.dumps(expected, sort_keys=True),
        "host variables",
    )
    play = ("ansible-playbook", "playbooks/capstone.yml", "--limit", "sandbox")
    run(*play, "--syntax-check")
    require(
        re.search(
            r"hosts \(2\):\s+(?:canary_a\s+canary_b|canary_b\s+canary_a)\s*$",
            run(*play, "--list-hosts"),
        ),
        "targets",
    )
    print("PASS pinned version, local aliases, target list and syntax")
    box = work / "sandbox"
    a, b = [box / (h + ".conf") for h in HOSTS]

    def content(host, port=18065):
        return f"# Chapter 065 local capstone\nhost={host}\nservice=chapter065-demo\nport={port}\n".encode()

    def success(counts, changes, *args):
        out = run(*play, *args)
        require(
            re.findall(
                r"^canary_([ab])\s+: ok=\d+\s+changed=(\d+)\s+unreachable=0\s+failed=0\s+skipped=\d+\s+rescued=0\s+ignored=0",
                out,
                re.M,
            )
            == list(zip("ab", counts)),
            out[-540:],
        )
        require(
            re.findall("BATCH_START=canary_([ab])", out) == ["a", "b"], "batch order"
        )
        require(
            re.findall("APPLIED=canary_([ab])", out) == list(changes), "notifications"
        )
        if "--check" not in args:
            for h in HOSTS:
                f = box / (h + ".conf")
                require(
                    f"ok: [{h} -> localhost]" in out
                    and f.read_bytes() == content(h)
                    and f.stat().st_mode & 0o777 == 0o640,
                    h,
                )
            require(box.stat().st_mode & 0o777 == 0o750, "directory mode")
        print("PASS changes", counts, "handlers", changes or "none")

    for extra in (
        {"service_port": True},
        {"service_name": "invalid"},
        {"service_port": 1023},
        {"inject_failure": "true"},
        {"sandbox_root": "/tmp"},
    ):
        run(*play, "-e", json.dumps(extra), deny="INVALID_LAB_SCOPE")
    run(*play[:3], "canary_b", deny="INVALID_LAB_SCOPE")
    require(not box.exists(), "unexpected mutation")
    success("22", "", "--check", "--diff")
    require(not box.exists(), "check wrote files")
    success("21", "ab")
    success("00", "")
    baseline = [(f.read_bytes(), f.stat().st_mtime_ns) for f in (a, b)]
    result = run("bash", "backup-restore-drill.sh")
    require(
        "RESTORE_VERIFIED" in result
        and baseline == [(f.read_bytes(), f.stat().st_mtime_ns) for f in (a, b)],
        "restore altered source",
    )
    print(result.strip())
    b.write_bytes(b"drift\n")
    success("01", "", "--check", "--diff")
    require(b.read_bytes() == b"drift\n", "preview changed file")
    success("01", "b")
    print("PASS drift and selective repair")
    old = b.stat()
    out = run(
        *play,
        "-e",
        '{"inject_failure":true,"service_port":18066}',
        deny="INJECTED_CANARY_FAILURE",
    )
    require(
        all(
            x in out
            for x in [
                "ROLLOUT_HALTED=canary_a",
                "ATTEMPT_FINISHED=canary_a",
                "failed=1",
                "rescued=1",
            ]
        )
        and "BATCH_START=canary_b" not in out
        and "APPLIED=" not in out,
        "wrong failure",
    )
    marker = box / "canary_a.failed"
    require(
        marker.read_bytes() == b"failure=canary_a\n"
        and a.read_bytes() == content(HOSTS[0], 18066),
        "partial state",
    )
    require(
        b.read_bytes() == content(HOSTS[1])
        and (old.st_ino, old.st_mtime_ns) == (b.stat().st_ino, b.stat().st_mtime_ns),
        "second alias touched",
    )
    run(*play, deny="UNSAFE_PATH_OR_OPEN_INCIDENT")
    marker.rename(work / "reviewed.failed")
    success("10", "a")
    success("00", "")
    print(
        "PASS failure after write, rescue, always, untouched second alias, incident hold and recovery"
    )
    b.unlink()
    b.symlink_to(a)
    run(*play, deny="UNSAFE_PATH_OR_OPEN_INCIDENT")
    b.unlink()
    os.link(a, b)
    run(*play, deny="UNSAFE_PATH_OR_OPEN_INCIDENT")
    print("PASS symlink and hard link denied")
    (work / "review.ini").write_text(
        "[database]\na ansible_connection=local\nb ansible_connection=local\n"
    )
    review = (
        "ansible-playbook",
        "-i",
        "review.ini",
        "examples/production-dbre-rollout.yml.example",
    )
    args = {
        x: True
        for x in (
            "change_approved",
            "dbre_approved",
            "backup_verified",
            "quorum_verified",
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
        "No database changes performed"
        in run(*review, "--limit", "a", "-e", json.dumps(args)),
        "review",
    )
    print("PASS simulated approval and scope")


if __name__ == "__main__":
    require(os.geteuid() != 0, "Use a non-root account")
    with tempfile.TemporaryDirectory(prefix="rolling065-") as d:
        verify(Path(d))
