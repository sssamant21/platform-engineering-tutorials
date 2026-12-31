"""One synthetic component per disposable preview stack."""

import os
from pathlib import Path
import pulumi

root = Path.cwd().resolve()
if (
    pulumi.get_project() != "iac-ch075-pulumi"
    or pulumi.get_stack() not in ("dev-aws", "dev-azure", "dev-gcp")
    or os.getenv("CH075_LAB") != str(root)
    or os.getenv("PULUMI_BACKEND_URL") != (root.parent / "state").as_uri()
):
    raise RuntimeError("Run the isolated capstone runner")
target = pulumi.Config().require("target")
component = pulumi.ComponentResource("iac:lab:Target", target)
component.register_outputs({})
pulumi.export("target", target)
