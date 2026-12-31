"""Disposable Linux x86-64 integration test. Run from a trusted virtualenv."""

import hashlib, json, os, secrets, shutil, subprocess, sys, tempfile
from pathlib import Path
from importlib.metadata import version
from marker import DATA, operate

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
        "Pulumi.dev.yaml",
        "__main__.py",
        "marker.py",
        "requirements.txt",
    ):
        shutil.copyfile(ROOT / name, project / name)
    (project / ".venv").symlink_to(sys.prefix, target_is_directory=True)
    archive = base / "command.tgz"
    shutil.copyfile(os.environ["CH071_PLUGIN_ARCHIVE"], archive)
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
        CH071_LAB=str(project),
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

    marker = project / "sandbox/marker.txt"
    stack("preview")
    check(not marker.exists(), "unexpected preview side effect")
    stack("up", "--yes")
    check(
        json.loads(stack("stack", "output", "--json"))
        == dict(environment="lab", marker="sandbox/marker.txt"),
        "outputs",
    )

    def resources():
        return sorted(
            r["type"]
            for r in json.loads(stack("stack", "export"))["deployment"].get(
                "resources", []
            )
        )

    check(
        resources()
        == ["command:local:Command", "pulumi:providers:command", "pulumi:pulumi:Stack"],
        "resource graph",
    )
    check(marker.read_bytes() == DATA, "marker")
    stamp = marker.stat().st_mtime_ns
    stack("preview", "--expect-no-changes")
    stack("up", "--yes", "--expect-no-changes")
    check(
        marker.read_bytes() == DATA and marker.stat().st_mtime_ns == stamp,
        "marker changed",
    )
    print("PASS create, graph, outputs and no-op update")
    marker.unlink()
    stack("refresh", "--preview-only", "--expect-no-changes")
    check(not marker.exists(), "unexpected repair")
    print("PASS missing marker escaped refresh preview, detected by filesystem probe")
    operate(project, "create")
    identity()
    stack("destroy", "--yes")
    check(not marker.exists() and "command:local:Command" not in resources(), "cleanup")
    print("PASS destroy and state verification")


if __name__ == "__main__":
    check(
        sys.prefix != sys.base_prefix
        and version("pulumi") == "3.283.0"
        and version("pulumi-command") == "1.3.0",
        "activate the pinned virtualenv",
    )
    with tempfile.TemporaryDirectory(prefix="ch071-") as tmp:
        run(Path(tmp).resolve())
