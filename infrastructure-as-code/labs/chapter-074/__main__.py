"""Synthetic component only. No cloud provider."""

import os
from pathlib import Path
import pulumi

root = Path.cwd().resolve()
cfg = pulumi.Config()
if (
    pulumi.get_project() != "iac-ch074-pulumi"
    or pulumi.get_stack() != "dev"
    or cfg.require("environment") != "lab"
    or os.getenv("CH074_LAB") != str(root)
    or os.getenv("PULUMI_BACKEND_URL") != (root.parent / "state").as_uri()
):
    raise RuntimeError("Run the isolated lab")
release = pulumi.ComponentResource("iac:lab:Release", cfg.require("release"))
release.register_outputs({})
pulumi.export("environment", "lab")
