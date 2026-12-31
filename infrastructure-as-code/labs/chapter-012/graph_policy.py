"""Educational dependency-inventory validator; not a Terraform DOT parser."""
from graphlib import CycleError, TopologicalSorter
import json
import sys
from pathlib import Path

def validate(data):
    if not isinstance(data, dict):
        return ["inventory must be object"]
    errors = []
    if data.get("environment") not in ("dev", "staging", "prod"):
        errors.append("invalid environment")
    if type(data.get("auto_apply")) is not bool:
        errors.append("auto_apply must be boolean")
    if data.get("environment") == "prod" and data.get("auto_apply") is not False:
        errors.append("production auto_apply prohibited")
    nodes = data.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        return errors + ["nodes must be nonempty list"]
    graph = {}
    for i, node in enumerate(nodes):
        if not isinstance(node, dict) or not isinstance(node.get("id"), str) or not node["id"].strip() or node["id"] != node["id"].strip():
            errors.append(f"nodes[{i}]: invalid id")
            continue
        name = node["id"]
        if name in graph:
            errors.append(f"duplicate id: {name}")
        deps = node.get("depends_on")
        if not isinstance(deps, list) or any(not isinstance(d, str) or not d.strip() for d in deps):
            errors.append(f"{name}: invalid depends_on")
            deps = []
        if len(deps) != len(set(deps)):
            errors.append(f"{name}: duplicate dependency")
        graph[name] = deps
        kind, action = node.get("kind"), node.get("action")
        if kind not in ("metadata", "service", "audit", "database", "rds"):
            errors.append(f"{name}: unknown kind")
        if action not in ("create", "update", "no-op", "delete", "replace"):
            errors.append(f"{name}: unknown action")
        if type(node.get("dbre_approved")) is not bool:
            errors.append(f"{name}: dbre_approved must be boolean")
        if (data.get("environment") == "prod" and kind in ("database", "rds")
                and action in ("delete", "replace") and node.get("dbre_approved") is not True):
            errors.append(f"{name}: destructive database change requires DBRE approval")
    for name, deps in graph.items():
        for dep in deps:
            if dep not in graph:
                errors.append(f"{name}: missing dependency {dep}")
    try:
        TopologicalSorter(graph).prepare()
    except CycleError:
        errors.append("cycle detected in dependency graph")
    return errors


def unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate inventory field")
    return result


def main(argv):
    if len(argv) != 2:
        print("Usage: python3 graph_policy.py graph.json")
        return 1
    try:
        errors = validate(json.loads(Path(argv[1]).read_text(encoding="utf-8"), object_pairs_hook=unique_fields))
    except (OSError, ValueError, RecursionError):
        print("DENY: unreadable or invalid inventory")
        return 1
    for error in errors:
        print("DENY:", error)
    if errors:
        return 1
    print("PASS: dependency inventory policy")
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
