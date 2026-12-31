"""Disposable Linux x86-64 integration test. Run from a trusted virtualenv."""

import hashlib, json, os, secrets, shutil, subprocess, sys, tempfile
from pathlib import Path
from importlib.metadata import version

ROOT = Path(__file__).resolve().parent


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def run(base):
    project = base / "project"
    state = base / "state"
    project.mkdir()
    state.mkdir()
    for name in (
        "Pulumi.yaml",
        "__main__.py",
        "components.py",
        "requirements.txt",
    ):
        shutil.copyfile(ROOT / name, project / name)
    (project / ".venv").symlink_to(sys.prefix, target_is_directory=True)
    archive = base / "command.tgz"
    shutil.copyfile(os.environ["CH072_PLUGIN_ARCHIVE"], archive)
    check(
        hashlib.sha256(archive.read_bytes()).hexdigest()
        == "f866ea8bf091d23630771ab64981d7e983a0f0b5c228407450662c3b04b28561",
        "provider checksum",
    )
    env = dict(
        HOME=str(base),
        PATH=str(Path(sys.prefix) / "bin") + ":/usr/bin:/bin",
        PULUMI_HOME=str(base / "cli"),
        PULUMI_BACKEND_URL=state.as_uri(),
        CH072_LAB=str(project),
        PULUMI_CONFIG_PASSPHRASE=secrets.token_urlsafe(32),
        PULUMI_SKIP_UPDATE_CHECK="true",
        PULUMI_DISABLE_AUTOMATIC_PLUGIN_ACQUISITION="true",
        PYTHONDONTWRITEBYTECODE="1",
        LANG="C.UTF-8",
    )
    cli = shutil.which("pulumi")

    def call(*args):
        return subprocess.check_output(
            [cli, *args, "--non-interactive"],
            cwd=project,
            env=env,
            text=True,
            timeout=120,
        ).strip()

    check(call("version") == "v3.283.0", "CLI version")
    call("plugin", "install", "resource", "command", "1.3.0", "--file", str(archive))
    call("login", state.as_uri())

    def identity():
        check(
            json.loads(call("whoami", "--json"))["url"] == state.as_uri(),
            "backend mismatch",
        )

    identity()
    call("stack", "init", "dev", "--secrets-provider", "passphrase")

    def stack(*args):
        return call(*args, "--stack", "dev")

    def resources():
        return json.loads(stack("stack", "export"))["deployment"].get("resources", [])

    def graph(protected):
        rows = resources()
        by_name = {r["urn"].split("::")[-1]: r for r in rows}
        check(len(rows) == len(by_name) == 6, "unexpected resource count")
        parent = by_name["demo"]
        provider = by_name["local-lab"]
        check(
            parent["type"] == "iac:lab:Service"
            and parent["outputs"]["health"] == "healthy",
            "component",
        )
        check(
            provider["type"] == "pulumi:providers:command"
            and provider["inputs"]["version"] == "1.3.0",
            "provider version",
        )
        primary, audit, monitor = [
            by_name["demo-" + suffix] for suffix in ("primary", "audit", "monitor")
        ]
        for child in (primary, audit, monitor):
            check(
                child["type"] == "command:local:Command"
                and child["parent"] == parent["urn"],
                "parent",
            )
            check(
                child["provider"] == provider["urn"] + "::" + provider["id"],
                "provider inheritance",
            )
        check(primary.get("protect", False) is protected, "primary protection")
        check(
            set(monitor["dependencies"]) == {primary["urn"], audit["urn"]},
            "monitor dependencies",
        )
        check(
            monitor["propertyDependencies"]["environment"] == [primary["urn"]],
            "data dependency",
        )
        check(
            monitor["inputs"]["environment"]["TARGET"] == "primary-ready"
            and monitor["outputs"]["stdout"] == "healthy",
            "monitor result",
        )
        return {r["urn"]: r.get("id") for r in rows}

    stack("preview")
    stack("up", "--yes")
    ids = graph(True)
    check(
        json.loads(stack("stack", "output", "--json")) == {"health": "healthy"},
        "stack output",
    )
    stack("preview", "--expect-no-changes")
    check(graph(True) == ids, "identity drift")
    print(
        "PASS provider, parents, protection, dependency edges, outputs and no-op preview"
    )
    result = subprocess.run(
        [
            cli,
            "destroy",
            "--preview-only",
            "--non-interactive",
            "--stack",
            "dev",
            "--color",
            "never",
        ],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    report = (result.stdout + result.stderr).lower()
    check(
        result.returncode != 0 and "demo-primary" in report and "protected" in report,
        "expected protected deletion denial: " + report,
    )
    check(graph(True) == ids, "preview modified resources")
    print("PASS protected destroy preview rejected")
    identity()
    env["CH072_TEARDOWN"] = "yes"
    stack("up", "--yes")
    check(graph(False) == ids, "unexpected replacement during teardown")
    identity()
    stack("destroy", "--yes")
    check(not resources(), "cleanup")
    print("PASS isolated teardown, stable IDs and empty checkpoint")


if __name__ == "__main__":
    check(
        sys.prefix != sys.base_prefix
        and version("pulumi") == "3.283.0"
        and version("pulumi-command") == "1.3.0",
        "activate the pinned virtualenv",
    )
    with tempfile.TemporaryDirectory(prefix="ch072-") as tmp:
        run(Path(tmp).resolve())
