"""Educational graph-manifest and plan-action policy, not a Terraform DOT parser."""
import json
import sys
from pathlib import Path

import re

CHAIN = ("foundation", "database", "application", "monitoring", "audit")
ADDRESSES = {"terraform_data." + n for n in CHAIN}
EDGES = set(zip(CHAIN, CHAIN[1:]))


def unique(items):
    obj = {}
    for k, v in items:
        if k in obj:
            raise ValueError("duplicate JSON key")
        obj[k] = v
    return obj


def matches(item, remaining):
    if not isinstance(item, dict):
        return False
    address = item.get("address")
    if not isinstance(address, str) or address not in remaining:
        return False
    remaining.remove(address)
    return (item.get("mode") == "managed" and item.get("type") == "terraform_data"
            and item.get("name") == address.split(".")[1] and "index" not in item
            and "module_address" not in item and "deposed" not in item)


def check_configuration(plan):
    config = plan.get("configuration")
    root = config.get("root_module") if isinstance(config, dict) else None
    if not isinstance(root, dict) or root.get("module_calls") or not isinstance(root.get("resources"), list):
        return ["expected flat lab configuration"]
    remaining = ADDRESSES.copy()
    implicit, explicit = set(), set()
    for item in root["resources"]:
        if not matches(item, remaining):
            return ["unexpected or duplicate configuration address"]
        expressions = item.get("expressions")
        obj = expressions.get("input") if isinstance(expressions, dict) else None
        refs = obj.get("references") if isinstance(obj, dict) else None
        deps = item.get("depends_on", [])
        if not isinstance(refs, list) or not isinstance(deps, list):
            return ["missing references or malformed dependencies"]
        for ref in refs:
            if not isinstance(ref, str):
                return ["invalid reference"]
            if ref in ("var.environment", "var.owner", "var.change_ticket"):
                continue
            address = ".".join(ref.split(".")[:2])
            if address not in ADDRESSES:
                return ["unsupported input reference"]
            implicit.add((address.split(".")[1], item["name"]))
        for dep in deps:
            if not isinstance(dep, str) or dep not in ADDRESSES:
                return ["invalid explicit dependency"]
            explicit.add((dep.split(".")[1], item["name"]))
    last = {("monitoring", "audit")}
    if remaining or implicit != EDGES - last or explicit != last:
        return ["configuration dependencies differ from lab"]
    return []


def validate(graph, plan, policy):
    if not all(isinstance(v, dict) for v in (graph, plan, policy)):
        return ["graph, plan and policy must be objects"]
    errors = []
    required = policy.get("required_nodes")
    required_edges = policy.get("required_edges")
    maximum = policy.get("max_nodes")
    expected = [{"before": a, "after": b} for a, b in zip(CHAIN, CHAIN[1:])]
    if (required != list(CHAIN) or required_edges != expected or type(maximum) is not int
            or maximum != len(CHAIN) or policy.get("deny_deletes") is not True):
        return ["invalid lab policy"]
    nodes = graph.get("nodes")
    edges = graph.get("edges")
    if not isinstance(nodes, list) or not nodes or any(not isinstance(x, str) or not x for x in nodes):
        return ["nodes must be a nonempty list of names"]
    if len(nodes) != len(set(nodes)):
        errors.append("duplicate nodes")
    if len(nodes) > maximum:
        return ["node count exceeds cap"]
    if not isinstance(edges, list):
        return errors + ["edges must be a list"]
    node_set = set(nodes)
    if not set(required).issubset(node_set):
        errors.append("required nodes missing")
    pairs = []
    for i, edge in enumerate(edges):
        if not isinstance(edge, dict) or not isinstance(edge.get("before"), str) or not isinstance(edge.get("after"), str):
            errors.append(f"edge[{i}]: invalid structure")
            continue
        before, after = edge["before"], edge["after"]
        pairs.append((before, after))
        if before not in node_set or after not in node_set:
            errors.append(f"edge[{i}]: unknown node")
        if before == after:
            errors.append(f"edge[{i}]: self edge")
    if len(pairs) != len(set(pairs)):
        errors.append("duplicate edges")
    if set(pairs) - EDGES:
        errors.append("unexpected edge")
    for item in required_edges:
        if (item.get("before"), item.get("after")) not in pairs:
            errors.append("required edge missing")
    adjacency = {n: [] for n in nodes}
    for before, after in pairs:
        if before in node_set and after in node_set:
            adjacency[before].append(after)
    colors = {}
    def visit(node):
        state = colors.get(node, 0)
        if state == 1:
            return True
        if state == 2:
            return False
        colors[node] = 1
        if any(visit(child) for child in adjacency[node]):
            return True
        colors[node] = 2
        return False
    if any(visit(node) for node in nodes if colors.get(node, 0) == 0):
        errors.append("dependency cycle detected")
    if errors:
        return errors
    version = plan.get("format_version")
    if (not isinstance(version, str) or not re.fullmatch(r"1[.][0-9]+", version)
            or plan.get("errored", False) is not False or plan.get("complete", True) is not True
            or plan.get("applyable", True) is not True or plan.get("deferred_changes")
            or plan.get("action_invocations") or plan.get("resource_drift") or not isinstance(plan.get("resource_changes"), list)):
        return ["invalid initial plan"]
    remaining = ADDRESSES.copy()
    for item in plan["resource_changes"]:
        if (not matches(item, remaining) or "previous_address" in item
                or item.get("provider_name") != "terraform.io/builtin/terraform"):
            return ["unexpected or duplicate change address or provider"]
        change = item.get("change")
        if (not isinstance(change, dict) or change.get("actions") != ["create"]
                or change.get("before") is not None or "importing" in change or "generated_config" in change):
            return ["only initial creates allowed"]
    if remaining:
        return ["missing changes"]
    return check_configuration(plan)


def main(argv):
    if len(argv) != 4:
        print("Usage: python3 graph_policy.py <graph-json> <plan-json-or-> <policy-json>")
        return 1
    try:
        def read(path):
            text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
            return json.loads(text, object_pairs_hook=unique)
        graph, plan, policy = map(read, argv[1:])
        errors = validate(graph, plan, policy)
    except (OSError, ValueError, RecursionError) as exc:
        print("DENY:", type(exc).__name__)
        return 1
    for error in errors:
        print("DENY:", error)
    if errors:
        return 1
    print("PASS: educational graph and plan policy")
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
