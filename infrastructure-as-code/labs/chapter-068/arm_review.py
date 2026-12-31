"""Compare native build output with the approved exercise, ignoring compiler metadata."""

import json
from pathlib import Path
import re
import sys
from bicep_gate import parse, ROOT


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


def check(template, inputs):
    expected = parse((ROOT / "fixtures/reviewed-arm.json").read_text())
    actual = {"template": normalize(template), "inputs": inputs}
    if json.dumps(actual, sort_keys=True) != json.dumps(expected, sort_keys=True):
        return ["compiled template or parameters differ from reviewed ARM"]
    try:
        account_name = inputs["parameters"]["storageAccountName"]["value"]
        if not isinstance(account_name, str) or not re.fullmatch(
            "[a-z0-9]{3,24}", account_name
        ):
            return ["invalid storage name"]
        module = template["resources"][0]
        if (
            module["properties"]["mode"] != "Incremental"
            or "subscriptionId" in module
            or "resourceGroup" in module
        ):
            return ["deployment scope or mode"]
        account, service, container = module["properties"]["template"]["resources"]
        props = account["properties"]
        if (
            props["supportsHttpsTrafficOnly"] is not True
            or props["minimumTlsVersion"] != "TLS1_2"
            or props["allowBlobPublicAccess"] is not False
            or props["allowSharedKeyAccess"] is not False
            or props["publicNetworkAccess"] != "Disabled"
        ):
            return ["storage controls"]
        if (
            container["properties"]["publicAccess"] != "None"
            or not service["dependsOn"]
            or not container["dependsOn"]
        ):
            return ["child relationships or public access"]
        retention = service["properties"]["deleteRetentionPolicy"]
        if retention["enabled"] is not True or retention["days"] != 7:
            return ["retention policy"]
    except (KeyError, IndexError, TypeError, ValueError):
        return ["invalid ARM structure"]
    return []


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(2)
    try:
        issues = check(
            *(parse(Path(x).read_text(encoding="utf-8-sig")) for x in sys.argv[1:])
        )
    except (ValueError, OSError, RecursionError):
        raise SystemExit(2)
    print("DENY " + ", ".join(issues) if issues else "PASS compiled ARM and parameters")
    raise SystemExit(int(bool(issues)))
