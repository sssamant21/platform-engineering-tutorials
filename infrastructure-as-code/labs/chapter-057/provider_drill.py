"""Optional Linux x86-64 test using reviewed Random provider archives."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import socket
import sys
import tempfile

from drill import require, VERSIONS
from compatibility_gate import parse

HASHES = {
    "3.6.3": "4b4c11ccfba7319e901df2dac836b1ae8f12185e37249e8d870ee10bb87a13fe",
    "3.7.2": "7b8434212eef0f8c83f5a90c6d76feaf850f6502b61b53c329e85b3b281cba34",
}


def exercise(base, tool, archives, install_only):
    host = "registry.terraform.io" if tool == "terraform" else "registry.opentofu.org"
    source = host + "/hashicorp/random"
    mirror = base / "mirror"
    packages = mirror / source
    packages.mkdir(parents=True)
    work = base / "root"
    work.mkdir()
    config = base / "mirror.tfrc"
    config.write_text(
        "provider_installation {\n filesystem_mirror {\n path = "
        + json.dumps(str(mirror))
        + "\n }\n}\n"
    )
    env = dict(
        PATH=os.environ["PATH"],
        HOME=str(base),
        TF_CLI_CONFIG_FILE=str(config),
        CHECKPOINT_DISABLE="1",
    )

    def cli(*args, status=0):
        r = subprocess.run(
            [tool, *args], cwd=work, env=env, capture_output=True, timeout=60
        )
        require(
            r.returncode == status,
            tool + " " + args[0] + " failed " + r.stderr.decode()[:300],
        )
        return r.stdout

    require(
        parse(cli("version", "-json"))["terraform_version"] == VERSIONS[tool],
        "wrong CLI",
    )
    schemas = []
    for version, digest in HASHES.items():
        filename = f"terraform-provider-random_{version}_linux_amd64.zip"
        data = (archives / filename).read_bytes()
        require(hashlib.sha256(data).hexdigest() == digest, "archive mismatch")
        (packages / filename).write_bytes(data)
        (work / "main.tf").write_text("""terraform {
  required_providers {
    random = {
      source  = "hashicorp/random"
      version = "= VERSION"
    }
  }
}
resource "random_id" "sample" { byte_length = 8 }
""".replace("VERSION", version))
        cli("init", "-input=false", "-upgrade")
        lock = (work / ".terraform.lock.hcl").read_text()
        require(
            source in lock and version in lock and "h1:" in lock,
            "unexpected provider selection",
        )
        cli("init", "-input=false", "-lockfile=readonly")
        require((work / ".terraform.lock.hcl").read_text() == lock, "lock file changed")
        if install_only:
            print(tool, "PASS installation and read-only lock check", version)
            continue
        cli("validate")
        schema = parse(cli("providers", "schema", "-json"))["provider_schemas"][source][
            "resource_schemas"
        ]["random_id"]
        schemas.append(schema)
        if version == "3.6.3":
            cli("apply", "-input=false", "-auto-approve")
            baseline = parse(cli("show", "-json"))["values"]["root_module"][
                "resources"
            ][0]["values"]["id"]
    if install_only:
        return
    cli("plan", "-input=false", "-detailed-exitcode", "-out=verified.tfplan")
    rows = parse(cli("show", "-json", "verified.tfplan"))["resource_changes"]
    require(
        len(rows) == 1
        and rows[0]["address"] == "random_id.sample"
        and rows[0]["change"]["actions"] == ["no-op"]
        and rows[0]["change"]["after"]["id"] == baseline,
        "unexpected upgrade change",
    )
    print(
        tool,
        "PASS pinned Random upgrade with unchanged ID, schema versions",
        [s["version"] for s in schemas],
        "full schema equal",
        schemas[0] == schemas[1],
    )
    f = work / "main.tf"
    f.write_text(f.read_text().replace("byte_length = 8", "byte_length = 16"))
    cli("plan", "-input=false", "-detailed-exitcode", "-out=deny.tfplan", status=2)
    rows = parse(cli("show", "-json", "deny.tfplan"))["resource_changes"]
    require(
        len(rows) == 1
        and rows[0]["change"]["actions"] == ["delete", "create"]
        and ["byte_length"] in rows[0]["change"]["replace_paths"],
        "expected replacement",
    )
    print(tool, "PASS byte_length replacement detected and withheld")


if __name__ == "__main__":
    if len(sys.argv) != 2 and not (
        len(sys.argv) == 3 and sys.argv[2] == "--install-only"
    ):
        raise SystemExit("Supply a directory with both reviewed ZIP files")
    if len(sys.argv) == 2:
        with tempfile.TemporaryDirectory() as tmp:
            try:
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
                    probe.bind(str(Path(tmp) / "provider.sock"))
                    probe.listen(1)
            except OSError as exc:
                raise SystemExit(
                    f"Provider runtime unavailable: local Unix socket check failed ({exc}). "
                    "Use --install-only for package checks. Runtime remains pending."
                ) from exc
    for tool in VERSIONS:
        with tempfile.TemporaryDirectory() as tmp:
            exercise(Path(tmp), tool, Path(sys.argv[1]).resolve(), len(sys.argv) == 3)
