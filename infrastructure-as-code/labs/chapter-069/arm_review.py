"""Compare native build output with the approved exercise, ignoring compiler metadata."""

import json
from pathlib import Path
import sys
from deployment_gate import parse, ROOT, PLAN


def normalize(value):
    """Omit only the pinned compiler stamp on the root and its single module."""
    from copy import deepcopy

    result = deepcopy(value)
    if not isinstance(result, dict):
        return result
    templates = [result]
    resources = result.get("resources")
    if isinstance(resources, list) and len(resources) == 1 and isinstance(resources[0], dict):
        props = resources[0].get("properties")
        if isinstance(props, dict) and isinstance(props.get("template"), dict):
            templates.append(props["template"])
    for template in templates:
        meta = template.get("metadata")
        if not isinstance(meta, dict) or set(meta) != {"_generator"}:
            continue
        stamp = meta["_generator"]
        if (
            isinstance(stamp, dict)
            and set(stamp) == {"name", "version", "templateHash"}
            and stamp["name"] == "bicep"
            and stamp["version"] == "0.50.24.23643"
            and isinstance(stamp["templateHash"], str)
            and stamp["templateHash"].isascii()
            and stamp["templateHash"].isdigit()
        ):
            del template["metadata"]
    return result


def check(template, inputs, stage):
    expected = parse((ROOT / "fixtures/reviewed-arm.json").read_text())
    if json.dumps(normalize(template), sort_keys=True) != json.dumps(
        expected, sort_keys=True
    ):
        return ["unexpected compiled template"]
    target = next((x for x in PLAN["targets"] if x["stage"] == stage), None)
    if not target:
        return ["unknown stage"]
    values = dict(
        environment="lab",
        resourceGroupName=target["group"],
        location=target["location"],
        storageAccountName=target["storage"],
    )
    if not isinstance(inputs, dict) or inputs.get("parameters") != {
        k: {"value": v} for k, v in values.items()
    }:
        return ["wrong parameters for " + stage]
    try:
        if not template["$schema"].endswith("/subscriptionDeploymentTemplate.json#"):
            return ["root scope"]
        (module,) = template["resources"]
        if (
            module["properties"]["mode"] != "Incremental"
            or "subscriptionId" in module
            or module["resourceGroup"] != "[parameters('resourceGroupName')]"
        ):
            return ["module target"]
        (account,) = module["properties"]["template"]["resources"]
        props = account["properties"]
        if (
            props["supportsHttpsTrafficOnly"] is not True
            or props["minimumTlsVersion"] != "TLS1_2"
            or props["allowBlobPublicAccess"] is not False
            or props["allowSharedKeyAccess"] is not False
            or props["publicNetworkAccess"] != "Disabled"
        ):
            return ["storage security"]
    except (TypeError, ValueError, IndexError, KeyError, AttributeError):
        return ["invalid resource structure"]
    return []


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(2)
    try:
        issues = check(
            parse(Path(sys.argv[1]).read_text(encoding="utf-8-sig")),
            parse(Path(sys.argv[2]).read_text(encoding="utf-8-sig")),
            sys.argv[3],
        )
    except (OSError, ValueError, RecursionError):
        raise SystemExit(2)
    print(
        "DENY " + ", ".join(issues)
        if issues
        else "PASS ARM scope and " + sys.argv[3] + " parameters"
    )
    raise SystemExit(int(bool(issues)))
