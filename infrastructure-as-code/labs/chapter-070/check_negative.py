"""Compile an offline cross-subscription variant and require a hold."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from multicloud_gate import ROOT, SOURCES, parse
from arm_review import check


def verify(params):
    with tempfile.TemporaryDirectory(prefix="chapter070-") as tmp:
        folder = Path(tmp)
        for name in SOURCES:
            dest = folder / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, dest)
        main = folder / "azure/main.bicep"
        source = main.read_text()
        other = "11111111-1111-1111-1111-111111111111"
        main.write_text(
            source.replace(
                "scope: targetRg",
                f"scope: resourceGroup('{other}', targetRg.name) // scope: targetRg",
            )
        )
        subprocess.run(
            [
                "bicep",
                "build",
                "azure/main.bicep",
                "--no-restore",
                "--outfile",
                "mutated.json",
            ],
            cwd=folder,
            check=True,
            timeout=90,
        )
        template = parse((folder / "mutated.json").read_text(encoding="utf-8-sig"))
        if template["resources"][0].get("subscriptionId") != other:
            raise RuntimeError("wrong mutation")
        if not check(template, params, "azure"):
            raise RuntimeError("scope change accepted")
        print("PASS compiled cross-subscription override denied")


if __name__ == "__main__":
    verify(parse(Path(sys.argv[1]).read_text(encoding="utf-8-sig")))
