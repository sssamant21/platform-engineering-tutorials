"""Standalone synthetic exercise. Never pass production credentials."""

from pathlib import Path
import os
import secrets
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def exercise(work):
    env = dict(
        HOME=str(work),
        PATH=os.environ["PATH"],
        LANG="C.UTF-8",
        ANSIBLE_CONFIG=str(ROOT / "ansible.cfg"),
        ANSIBLE_NOCOLOR="1",
    )
    token = b"demo-" + secrets.token_hex(32).encode()
    data = b"lab_value: " + token + b"\n"
    keys = [secrets.token_hex(32).encode() for _ in range(2)]
    for name, key in zip(("old", "new"), keys):
        with (work / name).open("xb") as f:
            f.write(key + b"\n")
        require((work / name).stat().st_mode & 0o777 == 0o600, "password mode")

    def run(*args, stdin=b"", expect="ok"):
        r = subprocess.run(
            args, cwd=work, env=env, input=stdin, capture_output=True, timeout=60
        )
        require(
            all(key not in r.stdout + r.stderr for key in keys), "password in output"
        )
        require(
            token not in r.stderr and (expect == "view" or token not in r.stdout),
            "unexpected value disclosure",
        )
        if expect == "deny":
            require(
                r.returncode != 0
                and b"decrypt" in r.stderr.lower()
                and not r.stdout.strip(),
                "unexpected denial",
            )
        else:
            require(r.returncode == 0, "failed step " + str(args[1]))
            if expect == "view":
                require(r.stdout.rstrip(b"\n") == data.rstrip(b"\n"), "round trip")
        return r.stdout

    def view(identity, expect="view"):
        run("ansible-vault", "view", "--vault-id", identity, "demo.yml", expect=expect)

    run(
        "ansible-vault",
        "encrypt",
        "--vault-id",
        "lab@old",
        "--output",
        "demo.yml",
        "-",
        stdin=data,
    )
    encrypted = (work / "demo.yml").read_bytes()
    require(
        encrypted.startswith(b"$ANSIBLE_VAULT;1.2;AES256;lab\n")
        and token not in encrypted,
        "encrypted file",
    )
    view("lab@old")
    view("other@old", "deny")
    view("lab@new", "deny")
    run(
        "ansible-vault",
        "rekey",
        "--vault-id",
        "lab@old",
        "--new-vault-id",
        "lab@new",
        "demo.yml",
    )
    view("lab@new")
    view("lab@old", "deny")
    result = run(
        "ansible-playbook",
        "-i",
        "localhost,",
        str(ROOT / "playbooks/vault.yml"),
        "--limit",
        "localhost",
        "--vault-id",
        "lab@new",
        "-e",
        "@demo.yml",
    )
    require(b"VAULT_CONSUMED" in result, "consumption")
    print(
        "PASS Vault round trip, strict label, wrong password, rekey, old password denial and protected consumption"
    )


if __name__ == "__main__":
    require(os.geteuid() != 0, "use a regular account")
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="vault064-", dir="/tmp") as d:
        exercise(Path(d))
