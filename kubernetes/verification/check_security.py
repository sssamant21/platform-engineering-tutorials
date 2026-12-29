"""Reviewed sources only. Offline using cel-python, PyYAML and kubernetes-validate."""
import itertools
import re
from pathlib import Path

import celpy
import kubernetes_validate as kv
import yaml

root = Path(__file__).resolve().parents[1] / "chapters"
texts = {n: next(root.glob(f"0{n}-*.md")).read_text(encoding="utf8") for n in range(41, 51)}
approved = "docker.io/library/python@sha256:" + "1" * 64
docs = {}
for n, text in texts.items():
    docs[n] = []
    for source in re.findall(r"^```yaml\n(.*?)^```", text, re.M | re.S):
        for d in yaml.safe_load_all(source.replace("APPROVED_REFERENCE", approved)):
            if d["kind"] == "Cluster":
                continue
            for version in ("1.34.0", "1.37.0"):
                kv.validate(d, version, strict=True)
            docs[n].append(d)
print("Standalone objects on both baselines", sum(map(len, docs.values())))


def objects(kind):
    return {d["metadata"]["name"]: d for d in docs[n] if d["kind"] == kind}


# Enumerate grants for the exact names in these examples. No ambient authorizers.
count = 0
for n in (41, 42, 45):
    ns = f"ch0{n}"
    subjects = objects("ServiceAccount")
    bindings = objects("RoleBinding")
    roles = {**objects("Role"), **objects("ClusterRole")}
    assert all(not sa["automountServiceAccountToken"] for sa in subjects.values())
    expected = {
        "incident-reader-pod-observer": ("incident-reader", "pods", ["get", "list"], None),
        "incident-reader-log": ("incident-reader", "pods/log", ["get"], "log-source"),
        "incident-reader-config": ("incident-reader", "configmaps", ["list"], None),
        "accidental-secret-grant": ("incident-reader", "secrets", ["list"], None),
        "app-reader-configmap-reader": ("app-reader", "configmaps", ["get"], "app-settings"),
        "excessive-binding": ("app-identity", "configmaps secrets", ["get", "list"], None),
        "app-configmap-observer": ("app-reader", "configmaps", ["get"], "app-settings"),
    }
    assert len(bindings) == {41: 4, 42: 1, 45: 2}[n]
    for key, b in bindings.items():
        user, resources, verbs, name = expected[key]
        assert b["metadata"]["namespace"] == ns == subjects[user]["metadata"]["namespace"]
        assert b["subjects"] == [dict(kind="ServiceAccount", name=user, namespace=ns)]
        role = roles[b["roleRef"]["name"]]
        assert b["roleRef"]["kind"] == role["kind"]
        assert role["kind"] == "ClusterRole" or role["metadata"]["namespace"] == ns
        rule = dict(apiGroups=[""], resources=resources.split(), verbs=verbs)
        if name:
            rule["resourceNames"] = [name]
        assert role["rules"] == [rule]
        count += 1
print("Exact binding and grant checks", count)

cases = 0
for n in (44, 45):
    policy, = objects("ValidatingAdmissionPolicy").values()
    binding, = objects("ValidatingAdmissionPolicyBinding").values()
    spec = policy["spec"]
    assert spec["failurePolicy"] == "Fail"
    assert binding["spec"]["policyName"] == policy["metadata"]["name"]
    assert set(binding["spec"]["validationActions"]) == {"Warn", "Audit"}
    labels = binding["spec"]["matchResources"]["namespaceSelector"]["matchLabels"]
    assert labels == {"kubernetes.io/metadata.name": f"ch0{n}"}
    rules = spec["matchConstraints"]["resourceRules"]
    assert {(r, op) for rule in rules for r in rule["resources"] for op in rule["operations"]} == {
        ("pods", "CREATE"), ("pods", "UPDATE"), ("pods/ephemeralcontainers", "UPDATE")}
    env = celpy.Environment()
    def compile_rule(r):
        return env.program(env.compile(r["expression"]))
    variables = {r["name"]: compile_rule(r).evaluate({}) for r in spec["variables"]}
    assert variables == {"approved": approved}
    checks = list(map(compile_rule, spec["validations"]))
    for values in itertools.product(range(1, 4), range(4), range(4)):
        pod = {}
        for field, value in zip(("containers", "initContainers", "ephemeralContainers"), values):
            if value:
                pod[field] = [{"image": approved}]
                if value > 1:
                    pod[field].append({"image": "unapproved" if value == 2 else approved.replace("@", ":tag@")})
        data = {"object": celpy.json_to_cel({"spec": pod}), "variables": celpy.json_to_cel(variables)}
        assert [bool(p.evaluate(data)) for p in checks] == [v <= 1 for v in values]
        cases += 1
print("CEL Pod cases", cases)

rows = re.findall(r"^\| (?:All|Mixed) 1\.3[56].*?\| (.*?) \| (.*?) \| (.*?) \|$", texts[48], re.M)
assert len(rows) == 3, rows
for servers, row in zip(((35,), (35, 36), (36,)), rows):
    for (older, newer), cell in zip(((3, 0), (1, 1), (1, 0)), row):
        valid = [v for v in range(30, 40) if all(s - older <= v <= s + newer for s in servers)]
        assert cell == (f"1.{valid[0]} only" if len(valid) == 1 else f"1.{min(valid)}–1.{max(valid)}"), cell
print("Upgrade range cells", len(rows) * 3)
