"""Run a temporary Pulumi preview and two local template checks."""

import json, os, secrets, shutil, subprocess, sys, tempfile
from pathlib import Path
from importlib.metadata import version

ROOT = Path(__file__).resolve().parent / "examples"


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def check_template(result):
    expected = {
        "type": "Microsoft.OperationalInsights/workspaces",
        "apiVersion": "2023-09-01",
        "name": "lab078-logs",
        "location": "[resourceGroup().location]",
        "properties": {"retentionInDays": 30, "sku": {"name": "PerGB2018"}},
    }
    check(
        set(result) == {"$schema", "contentVersion", "metadata", "resources"}
        and result["$schema"] == "https://schema.management.azure.com/schemas/2019-04-01/deploymentTemplate.json#"
        and result["contentVersion"] == "1.0.0.0"
        and json.dumps(result["resources"], sort_keys=True) == json.dumps([expected], sort_keys=True),
        "compiled ARM scope or workspace mismatch",
    )


def exercise(home):
    project = home / "project"
    state = home / "state"
    state.mkdir()
    project.mkdir()
    for name in ("Pulumi.yaml", "__main__.py"):
        shutil.copyfile(ROOT / "pulumi" / name, project / name)
    (project / ".venv").symlink_to(sys.prefix, target_is_directory=True)
    env = dict(
        HOME=str(home),
        PATH=str(Path(sys.prefix) / "bin") + ":/usr/bin:/bin",
        PULUMI_HOME=str(home / "cli"),
        PULUMI_BACKEND_URL=state.as_uri(),
        CH078_ROOT=str(project),
        PULUMI_CONFIG_PASSPHRASE=secrets.token_urlsafe(32),
        PULUMI_SKIP_UPDATE_CHECK="true",
        PULUMI_DISABLE_AUTOMATIC_PLUGIN_ACQUISITION="true",
        PYTHONDONTWRITEBYTECODE="1",
        LANG="C.UTF-8",
        AWS_EC2_METADATA_DISABLED="true",
    )

    def run(tool, *args, deny=None):
        exe = shutil.which(tool)
        check(exe is not None, "missing " + tool)
        r = subprocess.run(
            [exe, *args],
            cwd=project,
            env=env,
            text=True,
            capture_output=True,
            timeout=120,
        )
        if deny:
            check(
                r.returncode != 0 and deny in r.stdout + r.stderr,
                "expected rejection " + deny,
            )
        elif r.returncode:
            raise RuntimeError(tool + " failed: " + (r.stderr + r.stdout)[-400:])
        return r.stdout.strip()

    def pulumi(*args):
        return run("pulumi", *args, "--non-interactive")

    check(pulumi("version") == "v3.283.0", "CLI version")
    pulumi("login", state.as_uri())
    check(
        json.loads(pulumi("whoami", "--json"))["url"] == state.as_uri(),
        "unexpected backend",
    )
    name = "offline-dev-stack"
    pulumi("stack", "init", name, "--secrets-provider", "passphrase")
    doc = json.loads(pulumi("preview", "--stack", name, "--json"))
    prefix = f"urn:pulumi:{name}::iac-ch078::"
    expected = {
        prefix + "pulumi:pulumi:Stack::iac-ch078-" + name,
        prefix + "iac:lab:Release::demo",
    }
    check(
        len(doc["steps"]) == 2
        and {s["urn"] for s in doc["steps"] if s["op"] == "create"} == expected,
        "preview scope",
    )
    check(
        not json.loads(pulumi("stack", "export", "--stack", name))["deployment"].get(
            "resources"
        ),
        "unexpected deployment",
    )
    print("PASS Pulumi preview, two proposed creates and empty checkpoint", flush=True)
    template = ROOT / "template.yaml"
    run("cfn-lint", "-t", str(template))
    bad = home / "bad.yaml"
    bad.write_text(template.read_text().replace("RetentionInDays", "InvalidRetention"))
    run("cfn-lint", "-t", str(bad), deny="E3002")
    print("PASS CloudFormation lint and invalid property rejection", flush=True)
    check("0.50.24" in run("bicep", "--version"), "Bicep version")
    result = json.loads(
        run("bicep", "build", str(ROOT / "main.bicep"), "--stdout", "--no-restore")
    )
    check_template(result)
    for override in ({"name": "other"}, {"scope": "other"},
                     {"properties": {"retentionInDays": 30, "sku": {"name": "other"}}}):
        changed = dict(result, resources=[dict(result["resources"][0], **override)])
        try:
            check_template(changed)
        except RuntimeError:
            continue
        raise RuntimeError("unexpected workspace accepted")
    print("PASS workspace name, scope and SKU changes rejected", flush=True)
    bad = home / "bad.bicep"
    bad.write_text("output bad int = 'wrong'\n")
    run("bicep", "build", str(bad), "--stdout", "--no-restore", deny="BCP033")
    print("PASS Bicep compilation and invalid type rejection")


if __name__ == "__main__":
    check(
        sys.prefix != sys.base_prefix
        and version("pulumi") == "3.283.0"
        and version("cfn-lint") == "1.64.0",
        "activate lab virtualenv",
    )
    with tempfile.TemporaryDirectory(prefix="ch078-") as tmp:
        exercise(Path(tmp).resolve())
