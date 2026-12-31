"""Disposable Automation API previews with a mandatory local policy."""

import os, shutil, sys, tempfile, secrets, subprocess
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def preview(home):
    import pulumi.automation as auto

    project = home / "project"
    url = (home / "state").as_uri()
    check(os.environ["PULUMI_BACKEND_URL"] == url, "backend mismatch")
    opts = auto.LocalWorkspaceOptions(
        pulumi_home=str(home / "cli"), secrets_provider="passphrase"
    )
    stack = auto.create_stack(stack_name="dev", work_dir=str(project), opts=opts)
    check(stack.workspace.who_am_i().url == url and stack.name == "dev", "wrong stack")
    stack.set_config("environment", auto.ConfigValue(value="lab"))
    pack = [str(home / "policy")]
    stack.set_config("release", auto.ConfigValue(value="lab-denied"))
    try:
        stack.preview(policy_packs=pack, color="never")
    except auto.CommandError as err:
        if "CH074_EXPECTED_APPROVED_RELEASE" not in str(err):
            raise
    else:
        raise RuntimeError("mandatory policy failed open")
    print("PASS mandatory policy denied the unapproved release")
    stack.set_config("release", auto.ConfigValue(value="lab-approved"))
    events = []
    result = stack.preview(policy_packs=pack, color="never", on_event=events.append)
    check(result.change_summary == {"create": 2}, "unexpected changes")
    prefix = "urn:pulumi:dev::iac-ch074-pulumi::"
    expected = {
        prefix + "pulumi:pulumi:Stack::iac-ch074-pulumi-dev",
        prefix + "iac:lab:Release::lab-approved",
    }
    urns = [e.resource_pre_event.metadata.urn for e in events if e.resource_pre_event]
    check(len(urns) == 2 and set(urns) == expected, "unexpected preview scope")
    check(not stack.export_stack().deployment.get("resources"), "unexpected deployment")
    print("PASS approved preview and empty checkpoint")


def run():
    cli = shutil.which("pulumi")
    check(
        cli
        and sys.prefix != sys.base_prefix
        and version("pulumi") == "3.283.0"
        and version("pulumi-policy") == "1.22.0",
        "install pinned tools",
    )
    with tempfile.TemporaryDirectory(prefix="ch074-") as tmp:
        home = Path(tmp).resolve()
        project = home / "project"
        project.mkdir()
        (home / "state").mkdir()
        for name in ("__main__.py", "Pulumi.yaml", "requirements.txt"):
            shutil.copyfile(ROOT / name, project / name)
        (project / ".venv").symlink_to(sys.prefix, target_is_directory=True)
        (home / "policy").mkdir()
        for name in ("__main__.py", "PulumiPolicy.yaml"):
            shutil.copyfile(ROOT / "policy" / name, home / "policy" / name)
        env = dict(
            HOME=str(home),
            PATH=os.pathsep.join(
                [
                    str(Path(sys.prefix) / "bin"),
                    str(Path(cli).parent),
                    "/usr/bin",
                    "/bin",
                ]
            ),
            PULUMI_HOME=str(home / "cli"),
            PULUMI_BACKEND_URL=(home / "state").as_uri(),
            PULUMI_CONFIG_PASSPHRASE=secrets.token_urlsafe(36),
            PULUMI_SKIP_UPDATE_CHECK="true",
            PULUMI_DISABLE_AUTOMATIC_PLUGIN_ACQUISITION="true",
            CH074_LAB=str(project),
            PYTHONDONTWRITEBYTECODE="1",
            LANG="C.UTF-8",
        )
        check(
            subprocess.check_output(
                ["pulumi", "version"], env=env, cwd=home, text=True
            ).strip()
            == "v3.283.0",
            "CLI version",
        )
        subprocess.run(
            [
                sys.executable,
                "-I",
                "-c",
                "from pathlib import Path; import runpy; runpy.run_path("
                + repr(str(ROOT / "automation_preview.py"))
                + ")['preview'](Path.cwd())",
            ],
            env=env,
            cwd=home,
            check=True,
            timeout=150,
        )


if __name__ == "__main__":
    run()
