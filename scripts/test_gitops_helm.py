"""Offline lab regression. Execute trusted chapter code only in an isolated checkout.
Requires Helm, Argo CD CLI, kubectl, jq, Git, Bash, Python 3.12 and PyYAML.
"""

from pathlib import Path
import json, os, re, subprocess, tempfile
import yaml

ROOT = Path(__file__).resolve().parents[1] / "gitops"
ENVS = "dev test staging prod".split()


def blocks(n, lang="bash"):
    (p,) = ROOT.glob(f"*/{n:03}-*.md")
    return re.findall(r"^```" + lang + r"\n(.*?)^```$", p.read_text(), re.M | re.S)


def put(p, s):
    p = Path(p)
    p.parent.mkdir(exist_ok=True, parents=True)
    p.write_text(s)
    return p


def run(s, fail=False, **env):
    p = subprocess.run(
        ["bash", "-euo", "pipefail", "-c", s],
        capture_output=True,
        text=True,
        timeout=300,
        env={**os.environ, **env},
    )
    if bool(p.returncode) != fail:
        raise RuntimeError((s[:90], p.returncode, p.stdout[-350:], p.stderr[-800:]))
    return p.stdout


def matrix(values):
    for env, body in zip(ENVS, values, strict=True):
        put(f"environments/{env}/values.yaml", body)


def charts():
    c = Path("charts/demo-app")
    t = c / "templates"
    v = blocks(31, "yaml")
    put(c / "Chart.yaml", v[0])
    put(c / "values.yaml", v[1])
    put(c / "values.schema.json", blocks(31, "json")[0])
    for f, s in zip(
        [
            "_helpers.tpl",
            "serviceaccount.yaml",
            "configmap.yaml",
            "deployment.yaml",
            "service.yaml",
        ],
        blocks(31, "gotemplate"),
        strict=True,
    ):
        put(t / f, s)
    matrix(v[2:6])
    run(blocks(31)[1])
    for port in (65535, 65536):
        run("helm template demo-dev charts/demo-app --set-string "
            f"image.repository=registry.example.com:{port}/team/demo", fail=port > 65535)
    print("031 matrix and registry ports")
    x = blocks(32, "yaml")
    put(c / "values.yaml", v[1] + x[0])
    matrix(x[1:5])
    for name, s in zip(["replicas", "image", "network"], x[5:8], strict=True):
        put(f"tests/negative-values/invalid-{name}.yaml", s)
    h, cm, dep, hpa, pdb, network, guards = blocks(32, "gotemplate")[2:]
    for f, s in zip(
        [
            "_helpers.tpl",
            "configmap.yaml",
            "deployment.yaml",
            "hpa.yaml",
            "pdb.yaml",
            "networkpolicy.yaml",
        ],
        [h, cm, guards + dep, hpa, pdb, network],
        strict=True,
    ):
        put(t / f, s)
    schema = blocks(32, "json")[0]
    put(c / "values.schema.json", schema)
    put("tests/negative.sh", blocks(32)[1])
    run(blocks(32)[0])
    run("sh tests/negative.sh")
    print("032 matrix and negative suite")
    lib = Path("charts/platform-common")
    lv = blocks(33, "yaml")
    put(lib / "Chart.yaml", lv[0])
    lh, include, labels = blocks(33, "gotemplate")
    put(lib / "templates/_helpers.tpl", lh)
    put(c / "Chart.yaml", v[0] + lv[1])
    sch = json.loads(schema)
    sch["properties"].update(json.loads("{" + blocks(33, "json")[0] + "}"))
    put(c / "values.schema.json", json.dumps(sch))
    run(blocks(33)[0])
    put(t / "_helpers.tpl", h + include)
    put(
        t / "deployment.yaml",
        (guards + dep).replace(
            labels.splitlines(True)[0] + labels.splitlines(True)[1], labels, 1
        ),
    )
    run(blocks(33)[1])
    run(blocks(33)[3])
    line = "sha256sum dist/demo-app-0.1.0.tgz | cmp - dist/SHA256SUMS"
    if line not in next(s for s in blocks(33) if "mkdir pulled" in s):
        raise ValueError("Missing package comparison")
    run("sha256sum charts/demo-app/Chart.yaml > dist/SHA256SUMS")
    run(line, fail=True)
    run(blocks(33)[3])
    print("033 local library, package and checksum binding")
    put("tests/render.sh", blocks(35)[3])
    put("tests/verify-render.py", blocks(35, "python")[0])
    run(blocks(35)[4])
    run("python tests/verify-render.py offline")
    run(
        "python tests/verify-render.py release",
        True,
        APPROVED_IMAGE="registry.example.com/training/demo-app@sha256:" + "a" * 64,
    )
    print("035 package matrix")


def lifecycle():
    # Restrict this test to the chart this run just built. Never install it.
    base, change, _ = blocks(34, "yaml")
    image = "registry.training.invalid/team/demo@sha256:" + "b" * 64
    base += (
        "image:\n  repository: registry.training.invalid/team/demo\n  digest: sha256:"
        + "b" * 64
        + "\n"
    )
    put("environments/dev/helm-lab-values.yaml", base)
    put("environments/dev/helm-lab-upgrade.yaml", change)
    snippets = blocks(34)
    setup = (
        snippets[0]
        + snippets[2][snippets[2].index("render_lab()") :]
        + snippets[3].split("lab_kube create")[0]
        + snippets[6]
    )
    fault = next(x for x in snippets if "tarfile.open" in x)
    fault = fault[fault.index('python - "$pkg"') :]
    check = next(x for x in snippets if "PYROLL" in x)
    check = check[
        check.index('check_lab_image "$lab/rollback.yaml"') : check.index(
            'read -r -p "Confirm revision'
        )
    ]
    # The extracted fragments must never include a live cluster command.
    if any(
        x in setup + fault + check
        for x in (
            "lab_kube ",
            "release_helm ",
            "kubectl ",
            "helm upgrade ",
            "helm install ",
        )
    ):
        raise ValueError("Unexpected cluster command in offline exercise")
    for fixture in ("upgrade", "base", "fault"):
        run(
            setup + fault + f'cp "$lab/{fixture}.yaml" "$lab/rollback.yaml"\n' + check,
            fixture != "upgrade",
            APPROVED_IMAGE=image,
        )
    print("034 synthetic rollback comparison")


def argo():
    project = blocks(36, "yaml")[1]
    app = blocks(36, "yaml")[0]
    for env in ENVS:
        put(
            f"apps/demo-app-{env}.yaml",
            app.replace("-dev", "-" + env).replace("/dev/", "/" + env + "/"),
        )
    put("projects/demo-platform.yaml", project)
    put("tests/trace-apps.py", blocks(36, "python")[0])
    put("tests/check-apps.py", blocks(40, "python")[0])
    put("argocd-rbac-cm.yaml", blocks(37, "yaml")[0])
    print(run(next(b for b in blocks(37) if "check_access()" in b)))
    run(blocks(38)[-2])
    run(blocks(39)[0] + next(b for b in blocks(39) if "baseline.json" in b))
    print(run(next(b for b in blocks(40) if "check-apps.py" in b)))
    print(run(next(b for b in blocks(40) if "git init" in b)))


def reject_files():
    path = Path("rendered-prod.yaml")
    original = path.read_text()
    docs = list(yaml.safe_load_all(original))
    from copy import deepcopy

    for kind, field, value in [
        ("Deployment", "metadata.namespace", "demo-dev"),
        ("Deployment", "spec.template.spec.containers.0.command", ["echo"]),
        (
            "Deployment",
            "spec.template.spec.containers.0.securityContext.allowPrivilegeEscalation",
            True,
        ),
        ("Deployment", "spec.replicas", 4),
        ("Service", "spec.externalIPs", ["192.0.2.1"]),
        ("Service", "spec.ports.0.targetPort", "wrong"),
        (
            "HorizontalPodAutoscaler",
            "spec.metrics.0.resource.target.averageUtilization",
            95,
        ),
        (
            "HorizontalPodAutoscaler",
            "spec.behavior.scaleDown.stabilizationWindowSeconds",
            0,
        ),
        ("PodDisruptionBudget", "spec.minAvailable", 1),
    ]:
        modified = deepcopy(docs)
        cursor = next(o for o in modified if o["kind"] == kind)
        *parents, last = field.split(".")
        for key in parents:
            cursor = cursor[int(key) if key.isdigit() else key]
        cursor[last] = value
        put(path, yaml.safe_dump_all(modified))
        run("python tests/verify-render.py offline", True)
    put(path, original + "\n---\nkind: Secret\n")
    run("python tests/verify-render.py offline", True)
    put(path, original)
    run("python tests/verify-render.py offline")
    print("Ten candidate mutations rejected")
    project = Path("projects/demo-platform.yaml")
    app = Path("apps/demo-app-dev.yaml")
    for p, before, after in [
        (project, "kind: Service}", "kind: Secret}"),
        (
            project,
            "clusterResourceWhitelist: []",
            "clusterResourceWhitelist: [{group: '*', kind: '*'}]",
        ),
        (project, "  description:", "  roles: []\n  description:"),
        (app, "spec:", "spec:\n  syncPolicy: {automated: {}}"),
        (app, "namespace: demo-dev", "namespace: demo-prod"),
        (app, "gitlab.example.com", "wrong.invalid"),
        (app, "spec:", "operation: {}\nspec:"),
        (app, "spec:", "spec:\n  sources: []"),
        (app, "  project:", "  project: wrong\n  project:"),
    ]:
        src = p.read_text()
        put(p, src.replace(before, after))
        for tool in ("check-apps", "trace-apps"):
            run(f"python tests/{tool}.py", True)
        put(p, src)
    overlay = Path("environments/dev/values.yaml")
    saved = overlay.read_text()
    overlay.unlink()
    run("python tests/trace-apps.py", True)
    put(overlay, saved)
    run("python tests/check-apps.py && python tests/trace-apps.py")
    print("Nine policy mutations and absent overlay rejected")


def sync_checks():
    from copy import deepcopy

    app = yaml.safe_load(blocks(39, "yaml")[1])
    repo = app["spec"]["source"]["repoURL"]
    sha = "b" * 40
    app["status"] = {"sync": {"revision": sha, "status": "OutOfSync"}}
    helper = next(s for s in blocks(39) if "verify_target()" in s)
    helper = helper[helper.index("verify_target()") : helper.index("review_diff()")]
    stub = "lab_argo() { cat fixture.json; }\n"
    for path, value in [
        ("", None),
        ("metadata.deletionTimestamp", "pending"),
        ("metadata.ownerReferences", [{}]),
        ("spec.project", "other"),
        ("spec.destination.namespace", "demo-prod"),
        ("spec.source.targetRevision", "dev"),
        ("spec.sources", [{}]),
        ("spec.revisionHistoryLimit", 0),
        ("spec.syncPolicy", {"automated": {}}),
        ("operation", {}),
        ("status.sync.revision", "c" * 40),
        ("status.operationState", {"phase": "Running"}),
        ("status.conditions", [{"type": "ComparisonError"}]),
    ]:
        fixture = deepcopy(app)
        if path:
            cursor = fixture
            *parents, last = path.split(".")
            for key in parents:
                cursor = cursor[key]
            cursor[last] = value
        put("fixture.json", json.dumps(fixture))
        run(
            stub + helper + "verify_target",
            bool(path),
            app="demo-app-dev",
            repo=repo,
            revision=sha,
        )
    block = next(s for s in blocks(39) if ".status.operationState.syncResult" in s)
    jq = block[block.index("lab_argo app get") :]
    app["status"].update(
        sync=dict(status="Synced", revision=sha),
        health=dict(status="Healthy"),
        operationState=dict(
            phase="Succeeded",
            operation=dict(sync=dict(revision=sha)),
            syncResult=dict(revision=sha),
        ),
    )
    for path in (
        "",
        "health.status",
        "operationState.phase",
        "operationState.syncResult.revision",
        "operationState.operation.sync.revision",
        "sync.status",
    ):
        fixture = deepcopy(app)
        if path:
            cursor = fixture["status"]
            *parents, last = path.split(".")
            for key in parents:
                cursor = cursor[key]
            cursor[last] = "unexpected"
        put("fixture.json", json.dumps(fixture))
        run(stub + jq, bool(path), app="demo-app-dev", revision=sha)
    put("fixture.json", (json.dumps(app) + "\n") * 2)
    run(stub + helper + "verify_target", True, app="demo-app-dev", repo=repo, revision=sha)
    run(stub + jq, True, app="demo-app-dev", revision=sha)
    for rc in (0, 42, 20):
        compare = next(s for s in blocks(38) if "compare_dev()" in s)
        run("lab_argo() { return " + str(rc) + "; }\n" + compare, fail=rc == 20)
    print("21 synthetic sync conditions and three diff exits")


def decisions():
    scope = {}
    exec(blocks(40, "python")[-1], scope)
    defaults = dict(
        scores=[10, 10, 15, 10, 10, 10, 10, 15, 5, 5],
        gates=["PASS"] * 12,
        controls=["PASS"] * 8,
        recovered_cases=["A", "B", "C", "D"],
        evidence_complete=True,
        signed_off=True,
    )
    for changes, expected in [
        ({}, "PASS"),
        (dict(scores=[0, 5] + defaults["scores"][2:]), "PASS"),
        (dict(scores=[0, 4] + defaults["scores"][2:]), "NOT READY"),
        (dict(gates=["FAIL"]), "NOT READY"),
        (dict(controls=["NOT TESTED"] * 8), "INCOMPLETE"),
        (dict(recovered_cases="ABCD"), "INCOMPLETE"),
        (dict(recovered_cases=["a", " A", "B", "C"]), "INCOMPLETE"),
        (dict(signed_off=False), "INCOMPLETE"),
        (dict(evidence_complete=False), "INCOMPLETE"),
        (dict(scores=[]), "INCOMPLETE"),
    ]:
        if scope["decision"](**(defaults | changes)) != expected:
            raise ValueError(changes)
    print("10 assessment cases")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        os.chdir(d)
        path = os.environ["PATH"]
        os.environ.clear()
        os.environ["PATH"] = path
        os.environ.update(
            HOME=d, TMPDIR=d, KUBECONFIG="/dev/null", GIT_CONFIG_NOSYSTEM="1"
        )
        charts()
        lifecycle()
        argo()
        reject_files()
        sync_checks()
        decisions()
