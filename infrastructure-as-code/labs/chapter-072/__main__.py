import os
from pathlib import Path
import pulumi
from pulumi_command import Provider
from components import LabService

root = Path.cwd().resolve()
if (
    pulumi.get_project() != "iac-ch072-pulumi"
    or pulumi.get_stack() != "dev"
    or os.getenv("CH072_LAB") != str(root)
    or os.getenv("PULUMI_BACKEND_URL") != (root.parent / "state").as_uri()
):
    raise RuntimeError("Use the isolated chapter 072 runner")
provider = Provider("local-lab", opts=pulumi.ResourceOptions(version="1.3.0"))
service = LabService(
    "demo", provider=provider, protect_primary=os.getenv("CH072_TEARDOWN") != "yes"
)
pulumi.export("health", service.health)
