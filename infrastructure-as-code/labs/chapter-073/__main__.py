"""No provider resources. This program accepts only the isolated lab layout."""

import os
from pathlib import Path
import pulumi

root = Path.cwd().resolve()
config = pulumi.Config()
environment = config.require("environment")
if (
    pulumi.get_project() != "iac-ch073-pulumi"
    or pulumi.get_stack() != "dev"
    or os.getenv("CH073_LAB") != str(root)
    or os.getenv("PULUMI_BACKEND_URL") != (root.parent / "state").as_uri()
    or environment != "lab"
):
    raise RuntimeError("Use the isolated chapter 073 runner")
if not pulumi.runtime.is_config_secret("iac-ch073-pulumi:probe"):
    raise RuntimeError("Expected secret configuration")
probe = config.require_secret("probe")
pulumi.export("environment", environment)
# Only a disposable synthetic value is used to test secret propagation.
pulumi.export("derived", probe.apply(lambda x: "derived-" + x))
