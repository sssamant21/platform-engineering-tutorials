import os
from pathlib import Path

import pulumi
from pulumi_command import local

root = Path.cwd().resolve()
environment = pulumi.Config().require("environment")
if (
    pulumi.get_project() != "iac-ch071-pulumi"
    or pulumi.get_stack() != "dev"
    or environment != "lab"
    or os.getenv("CH071_LAB") != str(root)
    or os.getenv("PULUMI_BACKEND_URL") != (root.parent / "state").as_uri()
):
    raise RuntimeError("Use the isolated chapter 071 runner")

marker = local.Command(
    "local-marker",
    create="python3 marker.py create",
    delete="python3 marker.py delete",
    triggers=[environment],
    opts=pulumi.ResourceOptions(version="1.3.0"),
)
pulumi.export("environment", environment)
pulumi.export("marker", marker.stdout.apply(lambda path: path.strip()))
