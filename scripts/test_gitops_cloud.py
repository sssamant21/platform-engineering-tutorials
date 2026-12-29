"""Offline 071–080 checks. Execute only trusted chapters in an isolated, credential-free checkout.
Pass the reviewed CRD folder used by check_gitops_examples.py. No cloud or cluster access required.
"""

from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone, timedelta
from pathlib import Path
import ast, json, os, re, subprocess, sys, tempfile
import yaml, hcl2, promql_parser
from check_gitops_examples import ROOT, blocks, load_crds, kv
from test_gitops_helm import put, run

paths = {n: next(ROOT.glob(f"*/{n:03}-*.md")) for n in range(71, 81)}


def code(n, lang, i=0):
    return [s for _, l, s in blocks(paths[n]) if l == lang][i]


def bash(n, i):
    return code(n, "bash", i)


def docs(n, i):
    return list(yaml.safe_load_all(code(n, "yaml", i)))


def save(name, obj):
    put(name, json.dumps(obj))


def static(folder):
    validators = load_crds(folder)
    c = Counter()
    for n, p in paths.items():
        c["sections"] += len(re.findall(r"^## \d+\.", p.read_text(), re.M))
        for _, lang, s in blocks(p):
            c[lang] += 1
            if lang == "bash":
                subprocess.run(["bash", "-n"], input=s, text=True, check=True)
            if lang == "hcl":
                hcl2.loads(s)
            if lang == "json":
                json.loads(s)
            if lang == "python":
                ast.parse(s)
            if lang != "yaml":
                continue
            for o in yaml.safe_load_all(s):
                c["documents"] += 1
                if "stages" in o:
                    for name, j in o.items():
                        if name in ["workflow", "stages"] or name.startswith("."):
                            continue
                        c["jobs"] += 1
                        rules = (
                            o[j["extends"]]["rules"] if "extends" in j else j["rules"]
                        )
                        assert rules and j["stage"] in o["stages"]
                        assert "merge_request_event" in o["workflow"]["rules"][0]["if"]
                        if j["stage"] in ("build", "verify", "plan", "promote"):
                            assert len(rules) == 1 and all(
                                t in rules[0]["if"]
                                for t in (
                                    'CI_COMMIT_REF_PROTECTED == "true"',
                                    "CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH",
                                    'CI_PIPELINE_SOURCE == "push"',
                                )
                            )
                        else:
                            assert rules == [dict(when="on_success")]
                        for dep in j.get("needs", []):
                            job = dep if isinstance(dep, str) else dep["job"]
                            assert o["stages"].index(o[job]["stage"]) < o[
                                "stages"
                            ].index(j["stage"])
                        for cmd in j["script"]:
                            subprocess.run(
                                ["bash", "-n"], input=cmd, text=True, check=True
                            )
                if "groups" in o or o.get("kind") == "Rules":
                    for r in o.get("spec", o)["groups"][0]["rules"]:
                        promql_parser.parse(r["expr"])
                        c["promql"] += 1
                if "apiVersion" not in o:
                    continue
                k = o["apiVersion"], o["kind"]
                if k in validators:
                    validators[k].validate(o)
                    c["CRD"] += 1
                elif k[1] in ("Kustomization", "BackendConfig") or (
                    n == 74 and k[1] == "Deployment" and "selector" not in o["spec"]
                ):
                    c["relationship only"] += 1
                else:
                    kv.validate(o, "1.35.0", strict=True)
                    c["native"] += 1
    print(c)


def name(o):
    return o["metadata"]["name"]


def contracts():
    from check_gitops_examples import check_overlay
    from ipaddress import ip_network, ip_address
    from itertools import combinations

    check_overlay(
        {
            p: code(74, "yaml", i)
            for i, p in enumerate(
                ["reader.yaml", "vault.yaml", "mount.yaml", "kustomization.yaml"], 1
            )
        },
        "kubectl",
    )
    for n in (71, 76):
        s = "\n".join(code(n, "hcl", i) for i in range(5))
        assert set(re.findall(r"var\.(\w+)", s)) == set(
            re.findall(r'variable "(\w+)"', s)
        )
        nets = list(map(ip_network, re.findall(r'"([0-9.]+/\d+)"', s)))
        if n == 71:
            assert nets.pop(1).subnet_of(nets[0])
            assert (
                ip_address(re.search(r'dns_service_ip\s+= "([0-9.]+)"', s)[1])
                in nets[-1]
            )
        else:
            assert set(re.findall(r'\brange_name\s+= "(.*?)"', s)) == set(
                re.findall(r'\w+_secondary_range_name\s+= "(.*?)"', s)
            )
        assert all(not x.overlaps(y) for x, y in combinations(nets, 2))

    def resources(n, i):
        return [
            next(iter(next(iter(x.values())).values()))
            for x in hcl2.loads(code(n, "hcl", i))["resource"]
        ]

    for n, i, limit in [(71, 4, 6), (72, 1, 8)]:
        (pool,) = resources(n, i)
        assert (
            pool["node_count"] == pool["min_count"] == 2
            and pool["max_count"] == limit
            and pool["auto_scaling_enabled"]
        )
    platform, apps = resources(76, 3)
    for pool in (apps, resources(77, 0)[0]):
        bounds = pool["autoscaling"][0]
        assert (
            "node_count" not in pool
            and pool["node_locations"] == platform["node_locations"]
        )
        assert [
            3 * (platform["node_count"] + bounds[x + "_node_count"])
            for x in ["min", "max"]
        ] == [6, 15]
    for n, i in [(71, 0), (74, 1), (76, 0), (79, 1), (79, 3)]:
        sa, *extra, d = docs(n, i)
        t = d["spec"]["template"]
        assert (
            name(sa) == t["spec"]["serviceAccountName"]
            and sa["metadata"]["namespace"] == d["metadata"]["namespace"]
        )
        if n < 76:
            assert t["metadata"]["labels"]["azure.workload.identity/use"] == "true"
            if n == 74:
                assert (
                    sa["metadata"]["annotations"]["azure.workload.identity/client-id"]
                    == docs(74, 2)[0]["spec"]["parameters"]["clientID"]
                )
        if extra:
            c = t["spec"]["volumes"][0]["csi"]
            assert (
                c["driver"] == "secrets-store-gke.csi.k8s.io"
                and c["volumeAttributes"]["secretProviderClass"] == name(extra[0])
                and extra[0]["spec"]["provider"] == "gke"
            )
    for n, h, p in [(72, 2, 3), (77, 1, 5)]:
        d = docs(n, 0)[0]
        assert docs(n, h)[0]["spec"]["scaleTargetRef"]["name"] == name(d)
        assert docs(n, p)[0]["spec"]["selector"] == d["spec"]["selector"]
    for n, i in [(73, 4), (78, 8)]:
        for j in (i, i + 2):
            sc = docs(n, j)[0]
            pvc, dep = docs(n, j + 1)
            assert pvc["spec"]["storageClassName"] == name(sc)
            assert dep["spec"]["template"]["spec"]["volumes"][0][
                "persistentVolumeClaim"
            ]["claimName"] == name(pvc)
        cls, snap, restore = docs(n, i + 4)
        assert cls["driver"] == docs(n, i)[0]["provisioner"]
        assert snap["spec"]["volumeSnapshotClassName"] == name(cls)
        assert snap["spec"]["source"]["persistentVolumeClaimName"] == name(
            docs(n, i + 1)[0]
        )
        assert restore["spec"]["dataSource"]["name"] == name(snap)
        services = {
            name(o): o["spec"]
            for j in range(i)
            for o in docs(n, j)
            if o["kind"] == "Service"
        }
        for dep in ([docs(73, 1)[0]] if n == 73 else [docs(k, 0)[0] for k in (77, 80)]):
            t = dep["spec"]["template"]
            api = t["spec"]["containers"][0]
            ports = {q["name"]: q["containerPort"] for q in api["ports"]}
            for svc in services.values():
                assert svc["selector"] == t["metadata"]["labels"]
                target = svc["ports"][0]["targetPort"]
                assert ports.get(target, target) == 8080
            if n == 78:
                assert ports[docs(79, 6)[0]["spec"]["endpoints"][0]["port"]] == 9090
                assert t["spec"]["nodeSelector"]["workload_tier"] == "applications"
                assert (
                    api["readinessProbe"]["httpGet"]["path"]
                    == docs(78, 3)[0]["spec"]["healthCheck"]["requestPath"]
                    == docs(78, 6)[1]["spec"]["default"]["config"]["httpHealthCheck"][
                        "requestPath"
                    ]
                )
        route = docs(n, i - 1)[0]["spec"]["rules"][0]["backendRefs"][0]
        ing = docs(n, 2 if n == 73 else 4)[0]["spec"]["rules"][0]["http"]["paths"][0][
            "backend"
        ]["service"]
        assert services[route["name"]]["ports"][0]["port"] == route["port"]
        assert services[ing["name"]]["ports"][0]["port"] == ing["port"]["number"]
    print(
        "Overlay, IaC, scaling, identity, storage, routing and monitoring contracts passed"
    )


def calculations():
    def func(n, key):
        ns = {}
        exec(code(n, "python"), ns)
        return ns[key]

    def invalid(f, *args, **kw):
        try:
            f(*args, **kw)
        except ValueError:
            return
        raise AssertionError(args)

    cap = func(72, "capacity")
    assert cap(3500, 8192, 20, 250, 256, 12) == (11, 2)
    assert cap(3000, 6144, 20, 500, 1536, 24, 0) == (4, 6)
    assert cap(3000, 6144, 2, 500, 1536, 5, 0) == (2, 3)
    assert cap(0, 0, 0, 1, 1, 0) == (0, 0)
    for x in (-1, False, 0, 1.5):
        invalid(cap, 1, 1, 1, x, 1, 2)
    invalid(cap, 1, 1, 1, 1, 1, 1, 100)
    invalid(cap, 0, 1, 1, 1, 1, 1)
    for n, key, service in [
        (75, "recovery_check", "service"),
        (80, "assess", "client_slo"),
    ]:
        f = func(n, key)

        def ts(t):
            return (
                t
                if n == 80
                else datetime.fromtimestamp(t, timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                )
            )

        flags = dict(integrity=True, fenced=True, **{service: True})
        for gap, out in [(900, 3600), (901, 3600), (900, 3601), (0, 0)]:
            args = (ts(1000 - gap), ts(1000), ts(1000 + out))
            assert f(*args, **flags) == (gap, out, gap <= 900 and out <= 3600)
            for k in flags:
                for v in [False, 1, "yes", None]:
                    assert f(*args, **{**flags, k: v})[2] is False
        invalid(f, ts(2), ts(1), ts(3), **flags)
        invalid(f, ts(1), ts(3), ts(2), **flags)
        invalid(f, True, ts(1), ts(2), **flags)
        for x in (
            ["2026-02-29T00:00:00Z", "2026-01-01T00:00:00", "1970-01-01T00:00:00+00:00"]
            if n == 75
            else [-1, 1.0, "1"]
        ):
            invalid(f, x, ts(1), ts(2), **flags)
    print("Capacity and both DR boundary suites passed")


def targets():
    import hashlib

    stub = """
 az(){
 case "$*" in
 "login "*|"account set "*|"aks nodepool list "*) : ;;
 "account show "*) cat account ;;
 "provider show "*) echo Registered ;;
 "aks show "*) cat aks ;;
 "aks get-credentials "*) echo generated > "$cfg71" ;;
 "aks nodepool show "*) cat pool ;;
 *) return 88 ;;
 esac
 }
 terraform(){ :; }
 helm(){ :; }
 kubelogin(){ :; }
 gcloud(){
 case "$*" in
 "auth list "*) echo observer ;;
 "config get-value "*) echo "${IMPERSONATE:-}" ;;
 *"projects describe "*) cat project ;;
 *"clusters describe "*) cat gke ;;
 *"clusters get-credentials "*) echo generated > "$KUBECONFIG" ;;
 version) : ;;
 *) return 88 ;;
 esac
 }
 kubectl(){
 case "$*" in
 "version --client") : ;;
 "config current-context") echo "$ctx" ;;
 *"config view "*) cat config ;;
 *"auth can-i list pods") echo yes ;;
 *"auth can-i "*) echo "${ANSWER:-no}"; return 1 ;;
 *"get "*) echo queried > marker ;;
 *) return 88 ;;
 esac
 }
 """
    rid = "/subscriptions/sub/resourceGroups/rg-aks-staging/providers/Microsoft.ContainerService/managedClusters/aks-staging"
    save(
        "account",
        dict(
            id="sub",
            tenantId="tenant",
            state="Enabled",
            environmentName="AzureCloud",
            user=dict(type="user", name="observer"),
        ),
    )
    save(
        "aks",
        dict(
            id=rid,
            location="west",
            provisioningState="Succeeded",
            apiServerAccessProfile=dict(enablePrivateCluster=True),
            disableLocalAccounts=True,
            aadProfile=dict(managed=True, enableAzureRbac=True),
            privateFqdn="private.test",
        ),
    )
    save("project", dict(projectId="lab", projectNumber="12", lifecycleState="ACTIVE"))
    gke = dict(
        name="gke-staging",
        location="west",
        status="RUNNING",
        workloadIdentityConfig=dict(workloadPool="lab.svc.id.goog"),
        privateClusterConfig=dict(
            enablePrivateNodes=True,
            enablePrivateEndpoint=True,
            privateEndpoint="10.0.0.1",
        ),
        masterAuth=dict(clusterCaCertificate="Y2E="),
    )
    env = dict(
        APPROVED_SUBSCRIPTION_ID="sub",
        APPROVED_TENANT_ID="tenant",
        APPROVED_OPERATOR_UPN="observer",
        APPROVED_REGION="west",
        APPROVED_CA_SHA256=hashlib.sha256(b"ca").hexdigest(),
        APPROVED_PROJECT_NUMBER="12",
        APPROVED_PROJECT_ID="lab",
        APPROVED_ACCOUNT="observer",
        PROJECT="lab",
        REGION="west",
        CLUSTER="gke-staging",
        OPERATOR="observer",
    )
    for n in (71, 76, 80):
        az = n == 71
        ctx = "aks-staging" if az else "gke_lab_west_gke-staging"
        cluster = {
            "server": "https://" + ("private.test" if az else "10.0.0.1"),
            "certificate-authority-data": "Y2E=",
        }
        cfg = {
            "current-context": ctx,
            "contexts": [dict(name=ctx, context=dict(user="u", cluster="c"))],
            "users": [
                dict(
                    name="u",
                    user=dict(
                        exec=dict(
                            command="kubelogin" if az else "gke-gcloud-auth-plugin"
                        )
                    ),
                )
            ],
            "clusters": [dict(name="c", cluster=cluster)],
        }
        script = stub + bash(n, 0) + ("" if n == 80 else bash(n, 2))
        save("gke", gke)
        save("config", cfg)
        run(script, **env)
        Path("marker").unlink(missing_ok=True)
        for key, value in [
            ("certificate-authority-data", "eA=="),
            ("certificate-authority", "/other"),
            ("server", "https://wrong"),
            ("proxy-url", "http://proxy"),
            ("tls-server-name", "wrong"),
            ("insecure-skip-tls-verify", True),
        ]:
            bad = deepcopy(cfg)
            bad["clusters"][0]["cluster"][key] = value
            save("config", bad)
            run(script, True, **env)
            assert not Path("marker").exists()
        for invalid in ("", json.dumps(cfg) * 2):
            put("config", invalid)
            run(script, True, **env)
            assert not Path("marker").exists()
        bad = deepcopy(cfg)
        bad["contexts"][0]["context"]["user"] = "other"
        save("config", bad)
        run(script, True, **env)
        save("config", cfg)
        if az:
            pool = dict(
                id=rid + "/agentPools/apps",
                name="apps",
                mode="User",
                typePropertiesType="VirtualMachineScaleSets",
                provisioningState="Succeeded",
                enableAutoScaling=True,
                minCount=2,
            )
            for mx in [6, 8, 10]:
                save("pool", dict(pool, maxCount=mx))
                out = run(script + bash(72, 0) + bash(72, 1), mx == 10, **env)
                assert ("az aks nodepool update" in out) == (mx == 6)
            put("pool", json.dumps(dict(pool, maxCount=6)) * 2)
            run(script + bash(72, 0) + bash(72, 1), True, **env)
        else:
            run(script, True, **dict(env, APPROVED_PROJECT_NUMBER="99"))
            run(script, True, **env, IMPERSONATE="other")
            save("gke", dict(gke, workloadIdentityConfig={}))
            run(script, True, **env)
            if n == 76:
                save("gke", gke)
                run(script + bash(79, 1), **env)
                run(script + bash(79, 1), True, **env, ANSWER="transport-error")
                run(stub + "k=(kubectl)\n" + bash(79, 1), True, ANSWER="yes")
    print("AKS and GKE target, pool and denial fixtures passed")


def cloud_inputs():
    def cases(script, file, obj, mutations):
        save(file, obj)
        run(script)
        for o, key, value in mutations:
            old = o[key]
            o[key] = value
            save(file, obj)
            run(script, True)
            o[key] = old
        for data in ["", json.dumps(obj) * 2]:
            put(file, data)
            run(script, True)

    snap = next(
        o
        for _, l, b in blocks(paths[73])
        if l == "yaml"
        for o in yaml.safe_load_all(b)
        if o.get("kind") == "VolumeSnapshot"
    )
    snap["metadata"]["uid"] = "uid"
    snap["status"] = dict(
        readyToUse=True, restoreSize="20Gi", boundVolumeSnapshotContentName="vsc"
    )
    content = dict(
        metadata=dict(name="vsc"),
        status=dict(readyToUse=True),
        spec=dict(
            volumeSnapshotRef=dict(
                name=name(snap), namespace="demo-staging", uid="uid"
            ),
            volumeSnapshotClassName="disk-retain-73",
            driver="disk.csi.azure.com",
            deletionPolicy="Retain",
        ),
    )
    script = """target73(){ :; }
k71(){ if [[ $2 == volumesnapshotcontent ]]; then cat content; else cat snap; fi; }
""" + bash(73, 4)
    save("snap", snap)
    cases(
        script,
        "content",
        content,
        [
            (content["spec"]["volumeSnapshotRef"], "uid", "old"),
            (content["spec"], "driver", "other"),
            (content["status"], "readyToUse", False),
            (content["spec"], "deletionPolicy", "Delete"),
        ],
    )
    save("content", content)
    cases(
        script,
        "snap",
        snap,
        [
            (snap["status"], "readyToUse", False),
            (snap["status"], "restoreSize", "21Gi"),
            (snap["spec"]["source"], "persistentVolumeClaimName", "other"),
        ],
    )
    labels = {
        "cloud.google.com/gke-nodepool": "apps",
        "topology.kubernetes.io/zone": "west-a",
    }
    node = dict(
        metadata=dict(labels=labels, deletionTimestamp=None),
        status=dict(conditions=[dict(type="Ready", status="True")]),
    )
    script = """gc=(gcloud)
k=(kubectl)
cluster=c
region=r
gcloud(){ :; }
kubectl(){ if [[ $* == *json ]]; then cat nodes; fi; }
""" + bash(77, 0)
    cases(
        script,
        "nodes",
        dict(items=[node]),
        [
            (labels, "cloud.google.com/gke-nodepool", "other"),
            (labels, "topology.kubernetes.io/zone", None),
            (node["metadata"], "deletionTimestamp", "now"),
        ],
    )
    script = """gc=(gcloud)
project=lab
APPROVED_PROJECT_NUMBER=12
APPROVED_SYNTHETIC_BUCKET=lab-test
gcloud(){ cat bucket; }
""" + bash(79, 2)
    ubla = dict(enabled=True)
    bucket = dict(
        name="lab-test",
        projectNumber="12",
        iamConfiguration=dict(uniformBucketLevelAccess=ubla),
    )
    cases(
        script,
        "bucket",
        bucket,
        [
            (bucket, "projectNumber", "99"),
            (bucket, "name", "other"),
            (ubla, "enabled", False),
        ],
    )
    save("bucket", bucket)
    assert (
        "projects/12/locations/global/workloadIdentityPools/lab.svc.id.goog/subject/ns/demo-staging/sa/reader-direct-79"
        in run(script)
    )
    script = """sub=sub
rg=rg
rid=rid
cluster=cluster
tenant=tenant
APPROVED_CLIENT_ID=client
APPROVED_ISSUER=https://issuer/
target74(){ :; }
k71(){ :; }
az(){ case "$*" in "aks show "*) cat issuer ;; "identity show "*) cat identity ;; "identity list "*) : ;; *) return 88 ;; esac; }
""" + bash(74, 2) + bash(74, 3)
    oidc = dict(enabled=True, issuerUrl="https://issuer/")
    issuer = dict(
        id="rid",
        oidcIssuerProfile=oidc,
        securityProfile=dict(workloadIdentity=dict(enabled=True)),
    )
    user = dict(
        id="/subscriptions/sub/resourceGroups/rg/providers/Microsoft.ManagedIdentity/userAssignedIdentities/uami-demo-reader",
        tenantId="tenant",
        clientId="client",
        principalId="principal",
    )
    save("issuer", issuer)
    cases(
        script,
        "identity",
        user,
        [
            (user, "tenantId", "other"),
            (user, "clientId", "other"),
            (user, "principalId", ""),
        ],
    )
    save("identity", user)
    cases(
        script,
        "issuer",
        issuer,
        [
            (oidc, "enabled", False),
            (oidc, "issuerUrl", "https://issuer"),
            (issuer["securityProfile"]["workloadIdentity"], "enabled", False),
        ],
    )
    print(
        "Snapshot binding, GKE placement, bucket principal and Azure federation passed"
    )


def routes():
    script = """
 k=(kubectl)
 ctx=lab
 APPROVED_PRIVATE_VIP=10.1.1.1
 kubectl(){
 case "$*" in
 *"get gatewayclass "*) echo '{"spec":{"controllerName":"lab"}}' ;;
 *"get gateway "*) cat gateway ;;
 *"get httproute "*) cat route ;;
 *"get healthcheckpolicy "*) cat policy ;;
 *) return 88 ;;
 esac
 }
 """ + bash(78, 3)

    def conditions(k):
        return [
            dict(type=t, status="True", observedGeneration=2) for t in ("Accepted", k)
        ]

    gw = docs(78, 5)[0]
    rt = docs(78, 7)[0]
    for o in [gw, rt]:
        o["metadata"]["generation"] = 2
    listener = dict(name="https", conditions=conditions("ResolvedRefs"))
    gw["status"] = dict(
        conditions=conditions("Programmed"),
        listeners=[listener],
        addresses=[dict(value="10.1.1.1")],
    )
    parent = dict(
        parentRef=rt["spec"]["parentRefs"][0].copy(),
        controllerName="lab",
        conditions=conditions("ResolvedRefs"),
    )
    rt["status"] = dict(parents=[parent])

    hp = docs(78, 6)[1]

    def test(fail):
        save("policy", hp)
        save("gateway", gw)
        save("route", rt)
        run(script, fail)

    test(False)
    for o, k, v in [
        (hp["spec"]["targetRef"], "name", "other"),
        (hp["spec"]["default"]["config"]["httpHealthCheck"], "port", 80),
        (hp["spec"]["default"]["config"]["httpHealthCheck"], "requestPath", "/"),
        (gw["spec"]["listeners"][0], "protocol", "HTTP"),
        (gw["spec"]["listeners"][0], "port", 8443),
        (rt["spec"]["rules"][0]["backendRefs"][0], "name", "other"),
        (rt["spec"]["rules"][0]["backendRefs"][0], "port", 81),
        (rt["spec"], "hostnames", ["wrong"]),
        (parent, "conditions", parent["conditions"] * 2),
        (parent, "controllerName", "wrong"),
        (parent["parentRef"], "namespace", "other"),
        (parent["parentRef"], "sectionName", "other"),
        (parent["conditions"][1], "status", "False"),
        (rt["metadata"], "generation", 3),
        (gw["metadata"], "generation", 3),
        (listener, "conditions", []),
        (gw["status"], "addresses", []),
    ]:
        old = o[k]
        o[k] = v
        test(True)
        o[k] = old
    print("Gateway and parent conditions passed")


def plans():
    root = Path.cwd()
    run(
        "git init -q repo; git init -q other; mkdir -p private repo/nested; ln -s repo/nested link; ln -s private alias"
    )
    stub = """cd repo
 terraform(){ echo "$*" >> ../calls; }
 """
    for n in (71, 75, 80):
        for path in (
            "private",
            root / "repo",
            root / "link",
            root / "alias",
            root / "other",
            root / "private",
        ):
            for e in (
                ["staging", "recovery", "production"] if n == 75 else ["staging"]
            ):
                ok = path == root / "private" and e != "production"
                calls = Path("calls")
                calls.unlink(missing_ok=True)
                run(
                    stub + bash(n, 1),
                    not ok,
                    PRIVATE_PLAN_ROOT=str(path),
                    APPROVED_ENVIRONMENT=e,
                )
                assert calls.exists() == ok
                if ok:
                    s = calls.read_text()
                    assert (
                        f"-backend-config=environments/{e}.backend.hcl" in s
                        and f"-var-file=environments/{e}.tfvars" in s
                    )
                    assert (
                        "-out=" + str(path) + "/" in s
                        and s.split("-out=")[1].splitlines()[0] == s.split()[-1]
                    )
    print("Plan locations and backend inputs passed")


def promotion():
    for n, i, verify in [
        (75, 0, "verify-image-signature"),
        (80, 1, "verify-signatures"),
    ]:
        jobs = docs(n, i)[0]
        for job, dep, artifact in [
            ("verify", "build", "image.ref"),
            ("promote", "verify", "verified.ref"),
        ]:
            assert jobs[job]["needs"] in [[dep], [dict(job=dep, artifacts=True)]]
            assert jobs[dep]["artifacts"]["paths"] == [artifact]
        for file in ["scan-and-sign", "check-aks-policy", "check-policy"]:
            put("ci/" + file + ".sh", "#!/bin/sh\nexit 0\n").chmod(0o700)
        put(
            "ci/" + verify + ".sh", '#!/bin/sh\ncat "$1"\nprintf "%s" "${EXTRA:-}"\n'
        ).chmod(0o700)
        put("ci/propose-protected-gitops-mr.sh", '#!/bin/sh\ncat "$1"\n').chmod(0o700)
        ref = "example.test/demo@sha256:" + "a" * 64 + "\n"
        put("image.ref", ref)
        s = "\n".join(jobs["verify"]["script"] + jobs["promote"]["script"])
        env = dict(APPROVED_REPOSITORY="example.test/demo")
        assert run(s, **env) == ref
        run(s, True, EXTRA="changed", **env)
        for bad in [
            ref * 2,
            ref.rstrip(),
            ref.replace("demo", "other"),
            ref.upper(),
            ref[:-2] + "\n",
            ref + "x",
            "example.test/demo:latest\n",
        ]:
            put("image.ref", bad)
            run(s, True, **env)
            put("verified.ref", bad)
            run("\n".join(jobs["promote"]["script"]), True, **env)
        put("image.ref", "")
        run(s, True, **env)
    print("Simulated digest handoffs passed")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    folder = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        path = os.environ["PATH"]
        os.environ.clear()
        os.environ.update(
            PATH=path,
            HOME=tmp,
            TMPDIR=tmp,
            KUBECONFIG="/dev/null",
            GIT_CONFIG_NOSYSTEM="1",
        )
        contracts()
        calculations()
        plans()
        cloud_inputs()
        routes()
        promotion()
        targets()
        static(folder)
