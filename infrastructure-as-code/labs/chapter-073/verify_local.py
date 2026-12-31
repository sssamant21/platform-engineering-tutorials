"""Round-trip one synthetic checkpoint between two private file backends."""

import json, os, secrets, shutil, subprocess, sys, tempfile
from pathlib import Path
from importlib.metadata import version
import yaml

ROOT = Path(__file__).resolve().parent
URN = "urn:pulumi:dev::iac-ch073-pulumi::pulumi:pulumi:Stack::iac-ch073-pulumi-dev"


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def inspect_export(raw):
    deployment = json.loads(raw)["deployment"]
    check(
        deployment["secrets_providers"]["type"] == "passphrase",
        "unexpected secrets provider",
    )
    rows = deployment["resources"]
    check(
        len(rows) == 1
        and rows[0]["urn"] == URN
        and rows[0]["type"] == "pulumi:pulumi:Stack",
        "unexpected checkpoint scope",
    )
    outputs = rows[0]["outputs"]
    check(
        outputs["environment"] == "lab" and bool(outputs["derived"]["ciphertext"]),
        "missing encrypted output",
    )


def run(base):
    cli = shutil.which("pulumi")
    check(cli is not None, "install Pulumi CLI")
    password = secrets.token_urlsafe(36)
    probe = secrets.token_hex(24)

    def clean(data):
        check(probe not in data and password not in data, "sensitive value detected")
        return data

    for phase in ("source", "restore"):
        home = base / phase
        project = home / "project"
        state = home / "state"
        project.mkdir(parents=True)
        state.mkdir()
        for filename in ("Pulumi.yaml", "__main__.py", "requirements.txt"):
            shutil.copyfile(ROOT / filename, project / filename)
        (project / ".venv").symlink_to(sys.prefix, target_is_directory=True)
        cfg = project / "Pulumi.dev.yaml"
        env = dict(
            HOME=str(home),
            PATH=str(Path(sys.prefix) / "bin") + ":/usr/bin:/bin",
            PULUMI_HOME=str(home / "cli"),
            PULUMI_BACKEND_URL=state.as_uri(),
            CH073_LAB=str(project),
            PULUMI_CONFIG_PASSPHRASE=password,
            PULUMI_SKIP_UPDATE_CHECK="true",
            PULUMI_DISABLE_AUTOMATIC_PLUGIN_ACQUISITION="true",
            PYTHONDONTWRITEBYTECODE="1",
            LANG="C.UTF-8",
        )

        def call(*args, stdin="", expect_error=None):
            result = subprocess.run(
                [cli, *args, "--non-interactive", "--color", "never"],
                env=env,
                cwd=project,
                input=stdin,
                capture_output=True,
                text=True,
                timeout=120,
            )
            clean(result.stdout)
            clean(result.stderr)
            if expect_error:
                check(
                    result.returncode != 0
                    and expect_error in result.stdout + result.stderr,
                    "wrong rejection",
                )
            else:
                check(
                    result.returncode == 0,
                    "failed " + " ".join(args[:2]) + " in " + phase,
                )
            return result.stdout.strip()

        def stack(*args, **kw):
            return call(*args, "--stack", "dev", **kw)

        def identity():
            check(
                json.loads(call("whoami", "--json"))["url"] == state.as_uri(),
                "unexpected backend",
            )

        check(call("version") == "v3.283.0", "CLI version")
        call("login", state.as_uri())
        identity()
        call("stack", "init", "dev", "--secrets-provider", "passphrase")
        if phase == "source":
            stack("config", "set", "environment", "prod", "--plaintext")
            stack("preview", expect_error="Use the isolated chapter 073 runner")
            label = yaml.safe_load((ROOT / cfg.name).read_text())["config"][
                "iac-ch073-pulumi:environment"
            ]
            check(label == "lab", "unexpected label")
            stack("config", "set", "environment", label, "--plaintext")
            stack("config", "set", "probe", "public-test", "--plaintext")
            stack("preview", expect_error="Expected secret configuration")
            stack("config", "set", "probe", "--secret", stdin=probe)
            settings = clean(cfg.read_text())
            check(
                bool(
                    yaml.safe_load(settings)["config"]["iac-ch073-pulumi:probe"][
                        "secure"
                    ]
                ),
                "expected secret config",
            )
            stack("preview")
            stack("up", "--yes")
            print(
                "PASS rejected invalid environment and plaintext probe, applied secret config"
            )
        else:
            check(
                not json.loads(stack("stack", "export"))["deployment"].get("resources"),
                "destination is not empty",
            )
            cfg.write_text(settings)
            inspect_export(snapshot)
            identity()
            stack("stack", "import", stdin=snapshot)
        output = json.loads(stack("stack", "output", "--json"))
        check(
            output == {"environment": "lab", "derived": "[secret]"},
            "unexpected default output",
        )
        raw = stack("stack", "export")
        inspect_export(raw)
        if phase == "source":
            snapshot = raw
        stack("preview", "--expect-no-changes")
        print("PASS", phase, "scope, masked output, ciphertext and no-op preview")
    print("PASS restored into a fresh file backend")


if __name__ == "__main__":
    check(
        sys.prefix != sys.base_prefix
        and version("pulumi") == "3.283.0"
        and version("PyYAML") == "6.0.5",
        "activate pinned virtualenv",
    )
    with tempfile.TemporaryDirectory(prefix="ch073-") as tmp:
        run(Path(tmp).resolve())
