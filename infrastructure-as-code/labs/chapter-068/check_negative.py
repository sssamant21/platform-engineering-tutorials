"""Demonstrate that a valid build can violate the storage policy."""

import shutil
import subprocess
import tempfile
from pathlib import Path

from arm_review import check
from bicep_gate import ROOT, SOURCES, parse


def verify():
    with tempfile.TemporaryDirectory(prefix="chapter068-") as tmp:
        folder = Path(tmp)
        for name in SOURCES:
            dest = folder / name
            dest.parent.mkdir(exist_ok=True)
            shutil.copyfile(ROOT / name, dest)
        module = folder / "modules/storage.bicep"
        original = module.read_text()
        setting = "publicNetworkAccess: 'Disabled'"
        if original.count(setting) != 1:
            raise RuntimeError("expected one network control")
        module.write_text(
            original.replace(setting, "publicNetworkAccess: 'Enabled' // " + setting)
        )
        subprocess.run(
            [
                "bicep",
                "build",
                "main.bicep",
                "--no-restore",
                "--outfile",
                "mutated.json",
            ],
            cwd=folder,
            check=True,
            timeout=90,
        )
        template = parse((folder / "mutated.json").read_text(encoding="utf-8-sig"))
        nested = template["resources"][0]["properties"]["template"]
        if nested["resources"][0]["properties"]["publicNetworkAccess"] != "Enabled":
            raise RuntimeError("mutation did not compile as expected")
        params = parse((ROOT / "fixtures/reviewed-arm.json").read_text())["inputs"]
        if not check(template, params):
            raise RuntimeError("public network mutation passed")
        print("PASS compiled public-network mutation rejected")


if __name__ == "__main__":
    verify()
