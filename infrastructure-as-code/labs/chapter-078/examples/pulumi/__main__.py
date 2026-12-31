import os
from pathlib import Path
import pulumi

root = Path.cwd().resolve()
if (
    os.getenv("CH078_ROOT") != str(root)
    or pulumi.get_project() != "iac-ch078"
    or pulumi.get_stack() != "offline-dev-stack"
    or os.getenv("PULUMI_BACKEND_URL") != (root.parent / "state").as_uri()
):
    raise RuntimeError("Use the isolated preview runner")
release = pulumi.ComponentResource("iac:lab:Release", "demo")
release.register_outputs({})
