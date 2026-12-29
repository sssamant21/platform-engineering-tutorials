"""Offline 041–050 regression for a trusted checkout on isolated Linux.
Supply the reviewed argo-cd-10.20.14.tgz as the only argument.
Requires Bash, Helm, kubectl, argocd, jq and Python 3.12 with PyYAML.
Executes lesson scripts. Temporary directories alone provide no isolation.
"""

from pathlib import Path
from collections import Counter
import hashlib, json, os, sys, tempfile, shutil
import yaml
from test_gitops_helm import blocks, charts, put, run, ENVS

SHA = "b" * 40


def one(n, pattern):
    (s,) = [s for s in blocks(n) if pattern in s]
    return s


def policy():
    for n, totals in [(46, (10, 135)), (48, (2, 20)), (50, (4, 38))]:
        policy = next(s for s in blocks(n, "yaml") if "policy.csv:" in s)
        put("argocd-rbac-cm.yaml", policy)
        results = run(one(n, "check_access()"))
        counts = Counter(s.split()[-1] for s in results.splitlines())
        assert (counts["Yes"], counts["No"]) == totals
        print(n, totals, "allow/deny")


def ha(file):
    assert (
        hashlib.sha256(file.read_bytes()).hexdigest()
        == "7968492da54e6185dfcdb87d51b15cea29b8a07025e263111d20bc77a2e5fb43"
    )
    put("argocd-ha-values.yaml", blocks(47, "yaml")[0])
    run(one(47, "helm template argocd"), chart=str(file))
    docs = list(yaml.safe_load_all(Path("rendered-argocd.yaml").read_text()))

    def group(kinds):
        return {o["metadata"]["name"]: o for o in docs if o["kind"] in kinds}

    pods = group(["Deployment", "StatefulSet"])
    pdb = group(["PodDisruptionBudget"])
    assert len(pdb) == 5 and len(pods) == 8
    covered = set()
    for budget in pdb.values():
        selector = budget["spec"]["selector"]["matchLabels"]
        (name,) = [
            name
            for name, o in pods.items()
            if selector.items() <= o["spec"]["template"]["metadata"]["labels"].items()
        ]
        covered.add(name)
        expected = 3 if "redis-ha" in name else 2
        assert (
            pods[name]["spec"]["replicas"] == expected
            and budget["spec"]["minAvailable"] == expected - 1
        )
        assert pods[name]["spec"]["template"]["spec"]["affinity"]["podAntiAffinity"][
            "requiredDuringSchedulingIgnoredDuringExecution"
        ]
    assert set(pods) - covered == {
        "argocd-" + x
        for x in ("application-controller", "dex-server", "notifications-controller")
    }
    key = "applicationsetcontroller.enable.leader.election"
    assert group(["ConfigMap"])["argocd-cmd-params-cm"]["data"][key] == "true"
    env = pods["argocd-applicationset-controller"]["spec"]["template"]["spec"][
        "containers"
    ][0]["env"]
    assert any(
        x.get("valueFrom", {}).get("configMapKeyRef", {}).get("key") == key for x in env
    )
    print(len(docs), "HA objects, five PDBs, three singleton controllers/services")


def invalid(p, cmd, before, after):
    old = p.read_text()
    assert before in old
    put(p, old.replace(before, after, 1))
    run(cmd, True)
    put(p, old)


def inventory():
    charts()
    put("tests/check-apps.py", blocks(40, "python")[0])
    put("tests/trace-apps.py", blocks(36, "python")[0])
    put("tests/preflight.sh", one(40, "python tests/check-apps.py"))
    put("tests/ownership.py", blocks(41, "python")[0])
    put("projects/demo-platform.yaml", blocks(41, "yaml")[3])
    for env in ENVS:
        put(
            f"apps/demo-app-{env}.yaml",
            blocks(41, "yaml")[0]
            .replace("-dev", "-" + env)
            .replace("/dev/", "/" + env + "/"),
        )
        put(f"inventory/{env}.json", json.dumps({"name": env}))
    run(one(41, "ownership.py"))
    for template, old, replacement in [
        ("service.yaml", "apiVersion: v1", "apiVersion: custom.example/v1"),
        ("configmap.yaml", "}}-config", "}}-wrong"),
    ]:
        invalid(Path("charts/demo-app/templates") / template, "python tests/ownership.py",
                old, replacement)
    for n, file, tool in [
        (42, "demo-environments", "check-set"),
        (43, "demo-git-environments", "check-git"),
    ]:
        p = put(f"applicationsets/{file}.yaml", blocks(n, "yaml")[0])
        put(f"tests/{tool}.py", blocks(n, "python")[0])
        cmd = f"python tests/{tool}.py"
        run(one(n, "tests/ownership.py"))
        for before, after in [
            ("create-update", "sync"),
            ("demo-platform", "other"),
            ("missingkey=error", "missingkey=zero"),
            ("preserveResourcesOnDeletion: true", "preserveResourcesOnDeletion: false"),
            ("argocd", "other"),
        ]:
            invalid(p, cmd, before, after)
        if n == 43:
            invalid(Path("inventory/dev.json"), cmd, '"dev"', '"test"')
            invalid(Path("inventory/dev.json"), cmd, "{", '{"name":"dev",')
            put("inventory/extra.json", "{}")
            run(cmd, True)
            Path("inventory/extra.json").unlink()
        run(cmd)
    print("041–043 ownership, list and Git fixtures")
    shutil.copytree("charts", "platform-helm-charts/charts")
    shutil.copytree("environments", "demo-gitops-values/environments")
    Path("release").mkdir()
    os.chdir("release")
    project, parent = blocks(45, "yaml")
    assert yaml.safe_load(project) == yaml.safe_load(blocks(44, "yaml")[4])
    assert yaml.safe_load(parent) == yaml.safe_load(blocks(44, "yaml")[-1])
    p = put("argocd/projects/demo-platform.yaml", project)
    a = put("argocd/applicationsets/demo-multisource.yaml", parent)
    put("tools/validate-inventory.py", blocks(45, "python")[0])
    cmd = "python tools/validate-inventory.py "
    run(cmd + "--offline")
    run(cmd + SHA, True)
    for path, before, after in [
        (p, "demo-prod", "argocd"),
        (p, "kind: Service}", "kind: Secret}"),
        (a, "ref: values", "ref: other"),
        (a, "name: test", "name: dev"),
        (a, "targetRevision: 0.1.0", "targetRevision: 1.0.0"),
    ]:
        invalid(path, cmd + "--offline", before, after)
    put(a, parent.replace("0" * 40, SHA))
    run(cmd + SHA)
    for n in (44, 45):
        run(one(n, "helm package") + '\ncp "$out"/*.yaml .')
        for env in ENVS:
            docs = list(yaml.safe_load_all(Path(env + ".yaml").read_text()))
            assert len(docs) == (4 if env in ("dev", "test") else 6)
            assert all(x["metadata"]["namespace"] == "demo-" + env for x in docs)
    os.chdir("..")
    print("044–045 package, paired sources and inventory")


def projects():
    p = put("demo-platform.yaml", blocks(46, "yaml")[2])
    put("check.py", blocks(46, "python")[0])
    run("python check.py")
    invalid(p, "python check.py", "spec:", "spec: {}\nspec:")
    invalid(p, "python check.py", "demo-dev", "argocd")
    put("canary.py", blocks(48, "python")[0])
    put("tenant-dev.yaml", blocks(48, "yaml")[2])
    put("insecure-project.yaml", blocks(48, "yaml")[3])
    run(
        'python canary.py tenant-dev.yaml; rc=0; python canary.py insecure-project.yaml || rc=$?; test "$rc" = 42'
    )
    for n in [49, 50]:
        sa, r, b = yaml.safe_load_all(blocks(n, "yaml")[0])
        assert b["subjects"] == [
            dict(
                kind="ServiceAccount",
                name=sa["metadata"]["name"],
                namespace="fleet-system",
            )
        ]
        assert (
            b["roleRef"]["name"] == r["metadata"]["name"]
            and b["metadata"]["namespace"] == r["metadata"]["namespace"]
        )
        grants = {
            (g, res, v)
            for rule in r["rules"]
            for g in rule["apiGroups"]
            for res in rule["resources"]
            for v in rule["verbs"]
        }
        expected = {
            (g, res, v)
            for g, res in [
                ("", "services"),
                ("apps", "deployments"),
                ("", "pods"),
                ("apps", "replicasets"),
            ]
            for v in (
                ["get", "list", "watch"]
                if res in ("pods", "replicasets")
                else ["get", "list", "watch", "create", "update", "patch"]
            )
        }
        assert grants == expected
    print("046, 048–050 project checks and namespace grants")


def object_fixture(n, index):
    return yaml.safe_load(blocks(n, "yaml")[index].replace("0" * 40, SHA))


def generated(n, env):
    doc = object_fixture(n, 0 if n in (42, 43) else -1)
    app = json.loads(json.dumps(doc["spec"]["template"]).replace("{{ .name }}", env))
    app["metadata"]["ownerReferences"] = [
        dict(
            name=doc["metadata"]["name"],
            kind="ApplicationSet", apiVersion="argoproj.io/v1alpha1",
            controller=True,
            uid="parent",
        )
    ]
    sync = dict(status="Synced", revision=SHA)
    if n == 45:
        sync = dict(status="Synced", revisions=["0.1.0", SHA])
    app["status"] = dict(
        sync=sync,
        health=dict(status="Healthy"),
        operationState=dict(phase="Succeeded", syncResult=sync),
    )
    return app


def guards():
    stub = "lab_argo() { cat response.json; }\n"
    for n in (42, 43, 45):
        apps = [generated(n, e) for e in ENVS]
        script = one(n, "as $children")
        prefix = 'created_uid=parent\nlab_kube(){ if [[ "$*" == *applicationsets.* ]]; then echo parent; else cat response.json; fi; }\n'
        if n == 45:
            prefix += 'exec <<< "' + SHA + '"\n'
        for case in ("ok", "missing", "wrong", "auto", "owner", "extra", "active", "version", "field", "multiple"):
            data = json.loads(json.dumps(apps))
            if case == "active":
                data[0]["status"]["operationState"]["phase"] = "Running"
            if case == "version":
                data[0]["metadata"]["ownerReferences"][0]["apiVersion"] = "other/v1"
            if case == "field":
                data[0]["spec"]["revisionHistoryLimit"] = 0
            if case == "missing":
                data.pop()
            if case == "owner":
                data[0]["metadata"]["ownerReferences"][0]["uid"] = "wrong"
            if case == "auto":
                data[0]["spec"]["syncPolicy"] = {"automated": {}}
            if case == "extra":
                data.append(data[0])
            if case == "wrong":
                data[0]["spec"]["destination"]["namespace"] = "argocd"
            put("response.json", json.dumps(dict(items=data)) * (2 if case == "multiple" else 1))
            run(prefix + script, case != "ok")
        if n != 45:
            put("response.json", json.dumps(apps[0]) * 2)
            run(stub + one(n, "verify_target()") + "\nverify_target", True,
                parent_uid="parent", repo=apps[0]["spec"]["source"]["repoURL"],
                app="demo-app-dev", revision=SHA)
            put("response.json", json.dumps(apps[0]))
            for uid in ["parent", "wrong"]:
                run(
                    stub + one(n, "verify_target()") + "\nverify_target",
                    uid != "parent",
                    parent_uid=uid,
                    repo=apps[0]["spec"]["source"]["repoURL"],
                    app="demo-app-dev",
                    revision=SHA,
                )
    for n in (44, 47):
        data = generated(45, "dev" if n == 44 else "staging")
        script = one(n, "verify_pair()" if n == 44 else "check_staging()")
        if n == 44:
            script = script.split("rc=0")[0]
        script = (
            stub
            + "exec <<< '"
            + (SHA + "\nparent" if n == 44 else "parent\n" + SHA)
            + "'\n"
            + script
        )
        for case in ("ok", "source", "revision", "owner", "warning", "active", "finalizer", "version", "field", "multiple"):
            app = json.loads(json.dumps(data))
            if case == "active":
                app["status"]["operationState"]["phase"] = "Terminating"
            if case == "finalizer":
                app["metadata"]["finalizers"] = ["resources-finalizer.argocd.argoproj.io"]
            if case == "field":
                app["spec"]["revisionHistoryLimit"] = 0
            if case == "version":
                app["metadata"]["ownerReferences"][0]["apiVersion"] = "other/v1"
            if case == "source":
                app["spec"]["sources"][0]["repoURL"] = "https://wrong.invalid"
            if case == "revision":
                app["status"]["sync"]["revisions"].reverse()
            if case == "owner":
                app["metadata"]["ownerReferences"][0]["uid"] = "other"
            if case == "warning":
                app["status"]["conditions"] = [dict(type="SharedResourceWarning")]
            put("response.json", json.dumps(app) * (2 if case == "multiple" else 1))
            run(script, case != "ok")
    print("56 simulated child, owner and revision checks")


def tenants():
    y = blocks(50, "yaml")
    image = "registry.training.invalid/platform/web@sha256:" + "d" * 64
    stub = """
 readonly server=argocd.training.invalid
 verify_remote() { return 0; }
 lab_argo() {
 case "$2" in
  get) cat app.json ;;
  diff) return 42 ;;
  sync|wait) return 0 ;;
  *) return 3 ;;
 esac
 }
 remote_kube() {
 case "$*" in
 *"get service "*) cat service.json ;;
 *"get deploy "*) cat deployment.json ;;
 *"rollout status "*) return 0 ;;
 *"get endpointslices "*) cat slices.json ;;
 *) return 3 ;;
 esac
 }
"""
    for letter in ("a", "b"):
        team = "team-" + letter
        ns = team + "-dev"
        endpoint = "https://cluster-" + letter + "-staging.example.invalid"

        def tenant(s):
            return s.replace("team-a", team).replace(
                "cluster-a-staging", "cluster-" + letter + "-staging"
            )

        for path, body in zip(
            [
                "base/deployment",
                "base/service",
                "base/kustomization",
                "overlays/staging/kustomization",
            ],
            y[3:7],
            strict=True,
        ):
            put("apps/demo-web/" + path + ".yaml", tenant(body))
        docs = list(
            yaml.safe_load_all(run("kubectl kustomize apps/demo-web/overlays/staging"))
        )
        dep, svc = sorted(docs, key=lambda o: o["kind"])
        assert dep["metadata"]["namespace"] == svc["metadata"]["namespace"] == ns
        pod = dep["spec"]["template"]
        assert svc["spec"]["selector"] == pod["metadata"]["labels"]
        assert (
            svc["spec"]["ports"][0]["targetPort"]
            == pod["spec"]["containers"][0]["ports"][0]["containerPort"]
        )
        pod["spec"]["containers"][0]["image"] = image
        dep["metadata"]["generation"] = 2
        dep["status"] = dict(
            observedGeneration=2,
            updatedReplicas=2,
            availableReplicas=2,
            readyReplicas=2,
        )
        app = yaml.safe_load(tenant(y[-1]).replace("0" * 40, SHA))
        assert (
            app["spec"]["destination"]
            in yaml.safe_load(tenant(y[1]))["spec"]["destinations"]
        )
        app["status"] = dict(
            sync=dict(status="Synced", revision=SHA),
            health=dict(status="Healthy"),
            operationState=dict(phase="Succeeded", syncResult=dict(revision=SHA)),
        )
        cmd = (
            stub
            + "exec <<< '"
            + "\n".join([team, image, SHA, team + "-demo " + SHA])
            + "'\n"
            + one(50, "verify_app()")
            + one(50, "lab_argo app sync")
        )
        for case in (
            "ok", "api", "project", "stale", "image", "health", "active", "finalizer",
            "exposure", "publish", "selector", "headless", "target", "multiple", "extra",
            "empty", "duplicate", "unready", "terminating", "port", "namespace",
        ):
            obj = json.loads(json.dumps(app))
            live = json.loads(json.dumps(dep))
            service = json.loads(json.dumps(svc))
            fields = service["spec"]
            fields.update(type="ClusterIP", clusterIP="10.0.0.3")
            fields["ports"][0]["protocol"] = "TCP"
            if case == "exposure":
                fields["externalIPs"] = ["192.0.2.1"]
            if case == "publish":
                fields["publishNotReadyAddresses"] = True
            if case == "selector":
                fields["selector"] = {"app": "other"}
            if case == "headless":
                fields["clusterIP"] = "None"
            if case == "target":
                fields["ports"][0]["targetPort"] = 9090
            if case == "extra":
                obj["spec"]["revisionHistoryLimit"] = 0
            put("service.json", json.dumps(service) * (2 if case == "multiple" else 1))
            endpoints = [
                dict(conditions=dict(ready=True, terminating=False),
                     targetRef=dict(kind="Pod", namespace=ns, uid=uid))
                for uid in ["one", "two"]
            ]
            if case == "active":
                obj["status"]["operationState"]["phase"] = "Running"
            if case == "finalizer":
                obj["metadata"]["finalizers"] = ["resources-finalizer.argocd.argoproj.io"]
            if case == "duplicate":
                endpoints[1] = endpoints[0]
            if case == "unready":
                endpoints[0]["conditions"]["ready"] = False
            if case == "terminating":
                endpoints[0]["conditions"]["terminating"] = True
            if case == "namespace":
                endpoints[0]["targetRef"]["namespace"] = "other"
            port = 8081 if case == "port" else 8080
            item = dict(ports=[dict(port=port, protocol="TCP")], endpoints=endpoints)
            put("slices.json", json.dumps(dict(items=[] if case == "empty" else [item, item])))
            if case == "project":
                obj["spec"]["project"] = "other"
            if case == "stale":
                live["status"]["observedGeneration"] = 1
            if case == "health":
                obj["status"]["health"]["status"] = "Degraded"
            if case == "image":
                live["spec"]["template"]["spec"]["containers"][0][
                    "image"
                ] = "unexpected"
            put("app.json", json.dumps(obj))
            put("deployment.json", json.dumps(live))
            run(cmd, case != "ok", endpoint="wrong" if case == "api" else endpoint)
    print("Two Kustomize overlays and 42 simulated tenant workflows")


def operations():
    stub = """
 lab_kube() { echo https://central.example.invalid; }
 kubectl() {
  case "$*" in
   *"config view"*) echo "$fixture_api" ;;
   *"get namespace demo-dev"*) echo "$fixture_uid" ;;
   *"get namespace fleet-system"*) return 0 ;;
   *) return 3 ;;
  esac
 }
"""
    url = "https://remote.example.invalid"
    for target, actual, uid, fail in [
        (url, url, "ns1", False),
        (url, url, "ns2", True),
        (url, "wrong", "ns1", True),
        (
            "https://central.example.invalid",
            "https://central.example.invalid",
            "ns1",
            True,
        ),
    ]:
        run(
            stub + f"exec <<< 'remote\n{target}\nns1'\n" + one(49, "verify_remote()"),
            fail,
            fixture_api=actual,
            fixture_uid=uid,
            ctx="central",
        )
    fixture = dict(
        metadata=dict(name="tenant-dev-demo", namespace="argocd"),
        spec=dict(
            project="tenant-dev",
            source=dict(
                repoURL="https://gitlab.example.internal/platform/team-dev-gitops.git",
                path="canary",
                targetRevision=SHA,
            ),
            destination=dict(
                server="https://kubernetes.default.svc", namespace="demo-dev"
            ),
        ),
        status=dict(
            sync=dict(revision=SHA, status="Synced"),
            resources=[
                dict(
                    name="audit-canary",
                    namespace="demo-dev",
                    kind="ConfigMap",
                    status="Synced",
                )
            ],
        ),
    )
    put("canary.json", json.dumps(fixture))
    script = (
        "lab_argo(){ cat canary.json; }\nlab_kube(){ cat cm.json; }\nexec <<< '"
        + SHA
        + "'\n"
        + one(48, "check_app()")
    )
    for spec in [
        {},
        {"immutable": True},
        {"binaryData": {"extra": "YQ=="}},
        {"metadata": {"uid": "uid"}},
    ]:
        put(
            "cm.json",
            json.dumps(
                dict(
                    metadata=dict(uid="uid", resourceVersion="5"),
                    data=dict(marker="baseline"),
                )
                | spec
            ),
        )
        run(script, bool(spec))
    put("cm.json", json.dumps(dict(metadata=dict(uid="uid", resourceVersion="5"),
                                   data=dict(marker="baseline"))))
    put("canary.json", json.dumps(fixture) * 2)
    run(script, True)
    put("canary.json", json.dumps(fixture))
    original = Path("cm.json").read_text()
    put("cm.json", original * 2)
    run(script, True)
    put("cm.json", original)
    fixture["status"]["operationState"] = dict(phase="Terminating")
    put("canary.json", json.dumps(fixture))
    run(script, True)
    fixture["status"].pop("operationState")
    fixture["metadata"]["finalizers"] = ["resources-finalizer.argocd.argoproj.io"]
    put("canary.json", json.dumps(fixture))
    run(script, True)
    print("Four remote identity and eight canary checks")


def disruptions():
    # Never submit an eviction. Capture the request using a shell fixture.
    name = "argocd-server-123-xx"
    stub = """
    lab_kube(){
      case "$*" in
        *"get pods "*"json") cat pods.json ;;
        *"get pdb "*"json") cat budget.json ;;
        "create --raw "*) cat > request.json ;;
        *"get "*) return 0 ;;
        *) return 3 ;;
      esac
    }
    """
    cmd = (
        stub
        + "exec <<< '"
        + name
        + "\n"
        + name
        + "'\n"
        + one(47, "server_uid()")
        + one(47, 'kind:"Eviction"')
    )
    selector = {
        "app.kubernetes.io/name": "argocd-server",
        "app.kubernetes.io/instance": "argocd",
    }
    for case in ("ok", "nodes", "budget", "selector", "generation", "uid", "empty-node", "multiple"):
        pods = [
            dict(
                metadata=dict(name=n, uid=n),
                spec=dict(nodeName="one" if case == "nodes" else n),
                status=dict(conditions=[dict(type="Ready", status="True")]),
            )
            for n in (name, "second")
        ]
        budget = dict(
            metadata=dict(generation=1),
            spec=dict(minAvailable=1, selector=dict(matchLabels=selector)),
            status=dict(
                observedGeneration=1,
                expectedPods=2,
                currentHealthy=2,
                disruptionsAllowed=1,
            ),
        )
        if case == "budget":
            budget["status"]["disruptionsAllowed"] = 0
        if case == "selector":
            budget["spec"]["selector"] = {}
        if case == "generation":
            budget["status"]["observedGeneration"] = 0
        if case == "uid":
            pods[1]["metadata"]["uid"] = pods[0]["metadata"]["uid"]
        if case == "empty-node":
            pods[1]["spec"]["nodeName"] = ""
        put("pods.json", json.dumps({"items": pods}))
        put("budget.json", json.dumps(budget) * (2 if case == "multiple" else 1))
        p = Path("request.json")
        p.unlink(missing_ok=True)
        run(cmd, case != "ok")
        assert p.exists() == (case == "ok")
        if p.exists():
            assert (
                json.loads(p.read_text())["deleteOptions"]["preconditions"]["uid"]
                == name
            )
    parent = object_fixture(49, 2)
    cluster_stub = """
    lab_kube(){
      case "$*" in
        *"get applicationsets."*) echo parent ;;
        *"get applications."*) cat response.json ;;
        *) return 3 ;;
      esac
    }
    """
    cmd = cluster_stub + "exec <<< 'parent\n" + SHA + "'\n" + one(49, "check_fleet()")
    for case in ("ok", "owner", "extra", "missing", "endpoint", "sync", "active", "version", "field", "multiple"):
        apps = []
        for provider in ("eks", "aks"):
            app = json.loads(
                json.dumps(parent["spec"]["template"])
                .replace("{{ .nameNormalized }}", provider + "-staging")
                .replace(
                    "{{ .server }}", "https://" + provider + "-staging.example.invalid"
                )
            )
            app["metadata"]["ownerReferences"] = [
                dict(
                    kind="ApplicationSet", apiVersion="argoproj.io/v1alpha1",
                    name="team-a-staging-fleet",
                    uid="parent",
                    controller=True,
                )
            ]
            app["status"] = dict(sync=dict(status="Synced", revision=SHA))
            apps.append(app)
        if case == "owner":
            apps[0]["metadata"]["ownerReferences"][0]["name"] = "other"
        if case == "extra":
            apps.append(apps[0])
        if case == "missing":
            apps.pop()
        if case == "version":
            apps[0]["metadata"]["ownerReferences"][0]["apiVersion"] = "other/v1"
        if case == "field":
            apps[0]["spec"]["revisionHistoryLimit"] = 0
        if case == "endpoint":
            apps[0]["spec"]["destination"] = apps[1]["spec"]["destination"]
        if case == "active":
            apps[0]["status"]["operationState"] = dict(phase="Running")
        if case == "sync":
            apps[0]["spec"]["syncPolicy"] = {"automated": {}}
        put("response.json", json.dumps({"items": apps}) * (2 if case == "multiple" else 1))
        run(cmd, case != "ok")
    print("Eight eviction and ten fleet scenarios")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    chart = Path(sys.argv[1]).resolve(strict=True)
    with tempfile.TemporaryDirectory() as d:
        os.chdir(d)
        path = os.environ["PATH"]
        os.environ.clear()
        os.environ.update(HOME=d, TMPDIR=d, KUBECONFIG="/dev/null", PATH=path)
        disruptions()
        Path("tenant-fixtures").mkdir()
        os.chdir("tenant-fixtures")
        tenants()
        os.chdir(d)
        operations()
        inventory()
        projects()
        guards()
        policy()
        ha(chart)
