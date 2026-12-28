"""Offline supplement to gitops/check_gitops.py. See gitops/READINESS.md for scope."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib

import hcl2
from jsonschema import Draft4Validator
import kubernetes_validate as kv
from kubernetes_validate.utils import SchemaNotFoundError
import promql_parser
import yaml

ROOT = Path(__file__).resolve().parents[1] / "gitops"


def blocks(path):
    lines = path.read_text(encoding="utf8").splitlines()
    fence = None
    for k, line in enumerate(lines, 1):
        if fence:
            if line.strip() == fence:
                yield start, language, "\n".join(lines[start:k-1]) + "\n"
                fence = None
        elif line.startswith(('```', '~~~')):
            fence, language, start = line[:3], line[3:], k
    if fence:
        raise ValueError(f"Unterminated block in {path}")


def load_crds(folder):
    expected = json.loads(Path(__file__).with_name("gitops-crds.json").read_text())
    validators = {}
    for path in sorted(folder.glob("*.yaml")):
        for doc in yaml.safe_load_all(path.read_text(encoding="utf8")):
            if not isinstance(doc, dict) or doc.get("kind") != "CustomResourceDefinition":
                continue
            spec = doc["spec"]
            kind = spec["names"]["kind"]
            if kind not in expected:
                continue
            digest = hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()
            if digest != expected[kind]["sha256"]:
                raise ValueError(f"Schema changed for {kind}. Review the upstream diff.")
            for version in spec["versions"]:
                if version["served"]:
                    key = (spec["group"] + "/" + version["name"], kind)
                    validators[key] = Draft4Validator(version["schema"]["openAPIV3Schema"])
    missing = set(expected) - {kind for _, kind in validators}
    if missing:
        raise ValueError(f"Missing schemas {sorted(missing)}")
    return validators


def check_overlay(files, executable):
    # Use a temporary directory and only the three local resources from this lab.
    with tempfile.TemporaryDirectory() as work:
        for name, text in files.items():
            (Path(work) / name).write_text(text, encoding="utf8")
        config = yaml.safe_load(files["kustomization.yaml"])
        if config != dict(apiVersion="kustomize.config.k8s.io/v1beta1", kind="Kustomization",
                          resources=["reader.yaml", "vault.yaml"], patches=[{"path": "mount.yaml"}]):
            raise ValueError("Unexpected Chapter 074 overlay inputs")
        out = subprocess.check_output([executable, "kustomize", work], text=True)
        deployment, = [o for o in yaml.safe_load_all(out) if o["kind"] == "Deployment"]
        kv.validate(deployment, "1.35.0", strict=True)
        pod = deployment["spec"]["template"]["spec"]
        reader, = [c for c in pod["containers"] if c["name"] == "reader"]
        mount, = [m for m in reader["volumeMounts"] if m["name"] == "vault"]
        volume, = [v for v in pod["volumes"] if v["name"] == mount["name"]]
        if not (mount["readOnly"] and volume["csi"]["readOnly"] and
                volume["csi"]["volumeAttributes"]["secretProviderClass"] ==
                yaml.safe_load(files["vault.yaml"])["metadata"]["name"]):
            raise ValueError("Unexpected CSI mount")


def inventory(path, examples, writer):
    # A line can contain several claims. Never turn segmentation into a review result.
    chapter = path.name[:3]
    section = ""
    skip = 0
    for k, line in enumerate(path.read_text(encoding="utf8").splitlines(), 1):
        if k <= skip or not line.strip():
            continue
        if k in examples:
            lang, text = examples[k]
            skip = k + text.count("\n") + 1
            writer.writerow([chapter, section, k, skip, lang, "example"])
        elif line.startswith("#"):
            section = line.lstrip("# ").strip()
        elif not re.fullmatch(r"[-| :]+", line):
            writer.writerow([chapter, section, k, k, "text", line])


def check_composition(resources, executable):
    # Render only the local bases and overlays from the learning path.
    for n in (50, 51, 55):
        base = resources[51 if n == 55 else n]
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root / "base").mkdir()
            for kind in ("Deployment", "Service", "Kustomization"):
                doc, = [o for o in base if o["kind"] == kind and "namespace" not in o]
                if kind == "Kustomization" and doc.get("resources") != ["deployment.yaml", "service.yaml"]:
                    raise ValueError("Unexpected base")
                (root / "base" / (kind.lower() + ".yaml")).write_text(yaml.safe_dump(doc))
            overlays = [o for o in resources[n] if o["kind"] == "Kustomization" and "namespace" in o]
            if len(overlays) != (1 if n == 50 else 2):
                raise ValueError(f"Unexpected overlay count in {n}")
            for pos, config in enumerate(overlays):
                if config["resources"] != ["../../base"]:
                    raise ValueError("Unexpected overlay source")
                path = root / "overlays" / str(pos)
                path.mkdir(parents=True)
                (path / "kustomization.yaml").write_text(yaml.safe_dump(config))
                rendered = subprocess.check_output([executable, "kustomize", str(path)], text=True)
                docs = list(yaml.safe_load_all(rendered))
                deployment, = [d for d in docs if d["kind"] == "Deployment"]
                service, = [d for d in docs if d["kind"] == "Service"]
                for doc in docs:
                    kv.validate(doc, "1.35.0", strict=True)
                    if doc["metadata"]["namespace"] != config["namespace"]:
                        raise ValueError("Namespace mismatch")
                template = deployment["spec"]["template"]
                if not service["spec"]["selector"].items() <= template["metadata"]["labels"].items():
                    raise ValueError("Service selector mismatch")
                if n != 50:
                    image, = config["images"]
                    expected = image["name"] + "@" + image["digest"]
                    if (template["spec"]["containers"][0]["image"] != expected or
                            deployment["spec"]["replicas"] != config["replicas"][0]["count"]):
                        raise ValueError("Unexpected image or replica count")
    template, = [o for o in resources[63] if o["kind"] == "ConstraintTemplate"]
    kind = template["spec"]["crd"]["spec"]["names"]["kind"]
    constraint, = [o for o in resources[63] if o["kind"] == kind]
    if template["metadata"]["name"] != kind.lower() or constraint["spec"]["enforcementAction"] != "dryrun":
        raise ValueError("Constraint binding or enforcement changed")
    backend, = [o for o in resources[78] if o["kind"] == "BackendConfig"]
    svc, = [o for o in resources[78] if o["kind"] == "Service" and o["metadata"]["name"] == "ingress-api"]
    port, = svc["spec"]["ports"]
    mapping = json.loads(svc["metadata"]["annotations"]["cloud.google.com/backend-config"])
    if (mapping["ports"][str(port["port"])] != backend["metadata"]["name"] or
            backend["spec"]["healthCheck"]["port"] != port["targetPort"] or
            backend["metadata"]["namespace"] != svc["metadata"]["namespace"]):
        raise ValueError("BackendConfig mismatch")


def check_jobs(doc, totals, chapters, chapter):
    if not isinstance(doc, dict):
        return
    for job in doc.values():
        if not isinstance(job, dict) or "script" not in job:
            continue
        totals["job mappings"] += 1
        chapters.add(chapter)
        for field in ("before_script", "script", "after_script"):
            if field in job:
                commands = job[field] if isinstance(job[field], list) else [job[field]]
                subprocess.run(["bash", "--noprofile", "--norc", "-n"], input="\n".join(commands),
                               text=True, check=True, env={"PATH": "/usr/bin:/bin"})
        if "stages" in doc and job.get("stage", "test") not in doc["stages"] + [".pre", ".post"]:
            raise ValueError("Stage missing from this example")
        for need in job.get("needs", []):
            name = need.get("job") if isinstance(need, dict) else need
            if name not in doc:
                totals["needs outside snippet"] += 1


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("crds", type=Path)
    parser.add_argument("--kubectl", default="kubectl")
    parser.add_argument("--inventory", type=Path, help="Write source locations for manual review")
    args = parser.parse_args()
    validators = load_crds(args.crds)
    count = Counter()
    skip = Counter()
    chapters = set()
    files = {}
    resources = {n: [] for n in (50, 51, 55, 63, 78)}
    parsers = {"hcl": hcl2.loads, "toml": tomllib.loads, "promql": promql_parser.parse}
    paths = sorted(ROOT.glob("*/[0-9][0-9][0-9]-*.md"))
    if [int(p.name[:3]) for p in paths] != list(range(1, 101)):
        raise ValueError("Incomplete chapter set")
    if args.inventory:
        with args.inventory.open("x", newline="", encoding="utf8") as stream:
            writer = csv.writer(stream)
            writer.writerow(["chapter", "heading", "start", "end", "format", "source"])
            for path in paths:
                inventory(path, {k: (l, s) for k, l, s in blocks(path)}, writer)
    for path in paths:
        for line, lang, text in blocks(path):
            count["blocks"] += 1
            try:
                if lang in parsers:
                    parsers[lang](text)
                    count[lang] += 1
                if lang != "yaml" or "!reference" in text or text.startswith("{{- if"):
                    continue
                docs = list(yaml.safe_load_all(text))
                if path.name.startswith("074-"):
                    file = {"ServiceAccount": "reader.yaml", "SecretProviderClass": "vault.yaml",
                            "Deployment": "mount.yaml", "Kustomization": "kustomization.yaml"}.get(
                                docs[0].get("kind") if isinstance(docs[0], dict) else None)
                    if file:
                        files[file] = text
                for obj in docs:
                    check_jobs(obj, count, chapters, path.name[:3])
                    if not isinstance(obj, dict) or not {"apiVersion", "kind"} <= obj.keys():
                        continue
                    n = int(path.name[:3])
                    if n in resources:
                        resources[n].append(obj)
                    key = obj["apiVersion"], obj["kind"]
                    if path.name.startswith("074-") and key[1] == "Deployment" and "selector" not in obj["spec"]:
                        count["patch"] += 1
                    elif key in validators:
                        validators[key].validate(obj)
                        count["custom"] += 1
                    else:
                        try:
                            kv.validate(obj, "1.35.0", strict=True)
                            count["native"] += 1
                        except SchemaNotFoundError:
                            skip[key] += 1
            except Exception as error:
                raise ValueError(f"{path.name} line {line}") from error
    count["chapters with job mappings"] = len(chapters)
    check_overlay(files, args.kubectl)
    check_composition(resources, args.kubectl)
    print(dict(count), "six overlays and two resource relationships passed")
    print("Outside schema coverage", sum(skip.values()), dict(skip))
    if count["patch"] != 1 or count["native"] < 163 or count["custom"] < 84 or sum(skip.values()) > 10:
        sys.exit("Unexpected schema coverage. Review changes before updating totals.")


if __name__ == "__main__":
    main()
