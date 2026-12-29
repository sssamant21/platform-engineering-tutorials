"""Offline 061–070 checks. Execute only trusted chapters in an isolated, credential-free checkout.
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

paths = {n: next(ROOT.glob(f"*/{n:03}-*.md")) for n in range(61, 71)}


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
                        if n in (62, 63, 67, 68, 69):
                            assert (
                                "merge_request_event" in o["workflow"]["rules"][0]["if"]
                            )
                            assert rules == [
                                {
                                    "when": (
                                        "always"
                                        if name == "secret_scan"
                                        else "on_success"
                                    )
                                }
                            ]
                        if "extends" in j:
                            assert all(
                                "CI_COMMIT_REF_PROTECTED" in r["if"] for r in rules
                            )
                        for dep in j.get("needs", []):
                            job = dep if isinstance(dep, str) else dep["job"]
                            assert o["stages"].index(o[job]["stage"]) < o[
                                "stages"
                            ].index(j["stage"])
                        for cmd in j["script"]:
                            subprocess.run(
                                ["bash", "-n"], input=cmd, text=True, check=True
                            )
                if "groups" in o:
                    for r in o["groups"][0]["rules"]:
                        promql_parser.parse(r["expr"])
                        c["promql"] += 1
                if "apiVersion" not in o:
                    continue
                k = o["apiVersion"], o["kind"]
                if k in validators:
                    validators[k].validate(o)
                    c["CRD"] += 1
                elif k[1] == "K8sRequiredOwner":
                    c["relationship only"] += 1
                else:
                    kv.validate(o, "1.35.0", strict=True)
                    c["native"] += 1
    print(c)


def secrets():
    stub = """
 kubectl() {
 case "$*" in
 "config current-context") echo observer ;;
 *"get secretstores."*) cat store.json ;;
 *"get externalsecrets."*) cat ext.json ;;
 *) return 2 ;;
 esac
 }
 exec <<< observer
 """
    for n in (61, 65):
        items = docs(n, 0) + (docs(n, 1) if n == 61 else [])
        sa, store, ext = items
        app, dep = docs(n, 2 if n == 61 else 1)
        pod = dep["spec"]["template"]["spec"]
        assert (
            sa["metadata"]["name"]
            != app["metadata"]["name"]
            == pod["serviceAccountName"]
        )
        assert pod["automountServiceAccountToken"] is False
        assert pod["containers"][0]["env"][0]["valueFrom"]["secretKeyRef"] == dict(
            name=ext["spec"]["target"]["name"], key="password"
        )
        for case in [
            "ok",
            "reader",
            "audience",
            "role",
            "key",
            "store",
            "extra",
            "source",
            "ready",
            "old",
            "future",
            "deleted", "version", "property", "template", "role-chain", "auth",
            "interval", "namespace", "api", "multiple", "defaults", "decode",
        ]:
            s, e = deepcopy(store), deepcopy(ext)
            age = {"old": 700, "future": -300}.get(case, 20)
            ts = datetime.now(timezone.utc) - timedelta(seconds=age)
            for obj in [s, e]:
                obj["status"] = dict(conditions=[dict(type="Ready", status="True")])
            e["status"]["refreshTime"] = ts.strftime("%Y-%m-%dT%H:%M:%SZ")
            aws = s["spec"]["provider"]["aws"]
            reader = aws["auth"]["jwt"]["serviceAccountRef"]
            if case == "reader":
                reader["name"] = "other"
            if case == "audience":
                reader["audiences"] = ["other"]
            if case == "role":
                aws["role"] = "other"
            if case == "key":
                e["spec"]["data"][0]["remoteRef"]["key"] = "other"
            if case == "store":
                e["spec"]["secretStoreRef"]["name"] = "other"
            if case == "extra":
                e["spec"]["dataFrom"] = [{}]
            if case == "source":
                e["spec"]["data"][0]["sourceRef"] = {}
            if case == "ready":
                s["status"]["conditions"] = []
            if case == "deleted":
                e["metadata"]["deletionTimestamp"] = "now"
            ref = e["spec"]["data"][0]["remoteRef"]
            if case in ("version", "property"):
                ref[case] = "other"
            if case == "template":
                e["spec"]["target"]["template"] = {"data": {"other": "example"}}
            if case == "role-chain":
                aws["additionalRoles"] = ["other"]
            if case == "auth":
                aws["auth"]["secretRef"] = {}
            if case == "interval":
                e["spec"]["refreshInterval"] = "0s"
            if case == "namespace":
                reader["namespace"] = "other"
            if case == "api":
                s["apiVersion"] = "external-secrets.io/v1beta1"
            if case == "defaults":
                ref.update(decodingStrategy="None", conversionStrategy="Default", metadataPolicy="None")
            if case == "decode":
                ref["decodingStrategy"] = "Auto"
            save("store.json", s)
            save("ext.json", e)
            if case == "multiple":
                put("ext.json", json.dumps(e) * 2)
            run(stub + bash(n, 1 if n == 61 else 2), case not in ("ok", "defaults"))
    for rc, ans, fail in [
        (1, "no", False),
        (0, "yes", True),
        (1, "error", True),
        (2, "no", True),
    ]:
        run(
            'k61(){ if [[ "$1" == get ]]; then return 0; fi; echo '
            + ans
            + "; return "
            + str(rc)
            + "; }\n"
            + bash(61, 4),
            fail,
        )
    run("first=age1placeholder\n" + bash(62, 1))
    rule = yaml.safe_load(Path(".sops.yaml").read_text())["creation_rules"][0]
    assert re.fullmatch(
        rule["path_regex"], "gitops/apps/demo-web/overlays/staging/demo-secret.yaml"
    )
    assert not re.fullmatch(
        rule["path_regex"], "gitops/apps/demo-web/overlays/prod/demo-secret.yaml"
    )
    assert [
        k
        for k in ["metadata", "data", "stringData", "database"]
        if re.fullmatch(rule["encrypted_regex"], k)
    ] == ["data", "stringData"]
    print("46 ESO scenarios, four authorization outcomes and SOPS rule selection")


def policy():
    put("compliant-deployment.yaml", code(63, "yaml", 4))
    put("generate.py", code(63, "python"))
    run("python generate.py")
    for name in ["compliant", "empty-owner", "missing-owner", "other-owner", "template-only-owner"]:
        obj = yaml.safe_load(Path(name + "-deployment.yaml").read_text())
        kv.validate(obj, "1.35.0", strict=True)
        assert bool(
            obj["metadata"].get("labels", {}).get("platform.example/owner")
        ) == (name == "compliant")
    for n, i in [(63, 0), (63, 3), (65, 2)]:
        policy, binding = docs(n, i)
        assert policy["metadata"]["name"] == binding["spec"]["policyName"]
        assert set(binding["spec"]["validationActions"]) == {"Warn", "Audit"}
        assert policy["spec"]["matchConstraints"]["resourceRules"][0]["operations"] == [
            "CREATE",
            "UPDATE",
        ]
    template, constraint = docs(63, 1)
    assert template["spec"]["crd"]["spec"]["names"]["kind"] == constraint["kind"]
    assert constraint["spec"]["enforcementAction"] == "dryrun"
    assert docs(63, 2)[0]["spec"]["rules"][0]["validate"]["failureAction"] == "Audit"
    patterns = re.findall(
        r"matches\('([^']+)'\)", docs(63, 3)[0]["spec"]["validations"][0]["expression"]
    )
    assert len(patterns) == 2
    ref = "registry.example.internal/demo/web@sha256:" + "b" * 64
    for pattern in patterns:
        assert re.fullmatch(pattern, ref)
        for wrong in [
            ref[:-1],
            ref.upper(),
            ref.replace("demo", "other"),
            "demo:latest",
        ]:
            assert not re.fullmatch(pattern, wrong)
    put("check_claims.py", code(64, "python"))
    put("test_claims.py", code(64, "python", 1))
    assert run("python test_claims.py").count("matched expectation") == 11
    for chapter in (64, 65):
        block, = [src for _, lang, src in blocks(paths[chapter])
                  if lang == "bash" and ".bomFormat" in src]
        cmd = "jq -se " + block.split("jq -se ", 1)[1].split(">/dev/null", 1)[0]
        valid = json.dumps(dict(bomFormat="CycloneDX", components=[
            dict(type="library", name="tutorial-demo", version="1.0.0")]))
        for body, reject in [(valid, False), ("{}", True), ("{}"+valid, True)]:
            put("sbom.cdx.json", body)
            run(cmd, reject)
    assert code(64, "yaml", 1) == code(65, "yaml", 3)
    d = {}
    exec(code(65, "python"), d)
    assess = d["assess"]
    controls = dict.fromkeys(
        "plaintext_protected secret_access_scoped unsigned_denied exceptions_authorized recovery_verified".split(),
        True,
    )
    labs = dict.fromkeys("ABCDEFGHIJKLMNO", True)
    full = [15, 20, 15, 20, 20, 10]
    assert assess([0] + full[1:], controls, labs) == "PASS"
    assert assess([0, 19] + full[2:], controls, labs) == "FAIL"
    for data in [controls, labs]:
        for k in list(data):
            del data[k]
            assert assess(full, controls, labs) == "BLOCKED"
            data[k] = False
            assert assess(full, controls, labs) == "FAIL"
            data[k] = True
    print(
        "Five owner fixtures, ten image regex checks, eleven signed statements, six SBOM cases and 42 rubric cases"
    )


def relationships():
    sa, app = docs(66, 0)
    proj = docs(66, 1)[0]
    argo = docs(66, 2)[0]["spec"]
    assert (
        argo["project"] == proj["metadata"]["name"]
        and argo["destination"] in proj["spec"]["destinations"]
    )
    assert argo["source"]["repoURL"] in proj["spec"]["sourceRepos"]
    nc = docs(67, 0)[0]
    pool = docs(67, 1)[0]
    assert (
        pool["spec"]["template"]["spec"]["nodeClassRef"]["name"]
        == nc["metadata"]["name"]
    )
    scale = docs(67, 2)[0]["spec"]
    pod = scale["template"]["spec"]
    assert pod["nodeSelector"]["karpenter.sh/nodepool"] == pool["metadata"]["name"]
    assert scale["replicas"] == 3 and pod["containers"][0]["resources"][
        "requests"
    ] == dict(cpu="500m", memory="512Mi")
    assert pool["spec"]["disruption"]["budgets"] == [dict(nodes="10%")]
    for n, i in [(63, 6), (65, 4)]:
        exc = docs(n, i)[0]
        assert exc["approver"] != exc["owner"] and exc["compensatingControls"]
        assert datetime.fromisoformat(exc["expiresAt"]) < datetime(
            2026, 12, 28, tzinfo=timezone.utc
        )
    dep, svc, ing = docs(68, 1)
    assert app["metadata"]["name"] != dep["metadata"]["name"]
    sel = svc["spec"]["selector"]
    assert (
        sel
        == dep["spec"]["selector"]["matchLabels"]
        == dep["spec"]["template"]["metadata"]["labels"]
    )
    assert sel != app["spec"]["template"]["metadata"]["labels"]
    backend = ing["spec"]["rules"][0]["http"]["paths"][0]["backend"]["service"]
    assert backend == dict(name=svc["metadata"]["name"], port=dict(number=80))
    assert (
        svc["spec"]["ports"][0]["targetPort"]
        == dep["spec"]["template"]["spec"]["containers"][0]["ports"][0]["name"]
    )
    sc = docs(68, 3)[0]
    claim, consumer = docs(68, 4)
    vsc, snap, restore = docs(68, 5)
    assert sc["provisioner"] == vsc["driver"] == "ebs.csi.aws.com"
    assert vsc["deletionPolicy"] == sc["reclaimPolicy"] == "Retain"
    assert (
        claim["spec"]["storageClassName"]
        == restore["spec"]["storageClassName"]
        == sc["metadata"]["name"]
    )
    assert (
        claim["metadata"]["name"]
        == snap["spec"]["source"]["persistentVolumeClaimName"]
        == consumer["spec"]["template"]["spec"]["volumes"][0]["persistentVolumeClaim"][
            "claimName"
        ]
    )
    assert snap["spec"]["volumeSnapshotClassName"] == vsc["metadata"]["name"]
    assert restore["spec"]["dataSource"]["name"] == snap["metadata"]["name"]
    role, binding = docs(69, 0)
    assert binding["roleRef"]["name"] == role["metadata"]["name"]
    assert all(
        set(rule["verbs"]) == {"list", "get", "watch"}
        and "secrets" not in rule["resources"]
        for rule in role["rules"]
    )
    trust = json.loads(code(69, "json"))["Statement"][0]
    claims = trust["Condition"]["StringEquals"]
    provider = trust["Principal"]["Federated"].split("oidc-provider/")[1]
    sa = docs(69, 1)[0]["metadata"]
    assert claims == {
        provider + ":aud": "sts.amazonaws.com",
        provider
        + ":sub": "system:serviceaccount:"
        + sa["namespace"]
        + ":"
        + sa["name"],
    }
    print("Project, Karpenter, ALB, storage, RBAC and IRSA relationships")


def kubeconfig():
    stub = """
 k66(){ cat cfg; }
 identity66(){ return 0; }
 cluster66(){ echo "$target"; }
 cfg=cfg
 target=$'https://eks.invalid\tQ0E='
 arn=arn:example
 cluster=staging
 """
    fn = bash(67, 0).split("k66 get nodes")[0]
    for case in [
        "ok",
        "alias",
        "context",
        "certificate-authority",
        "combined",
        "proxy-url",
        "tls-server-name",
        "insecure-skip-tls-verify",
        "ca",
        "endpoint",
    ]:
        cfg = {"server": "https://eks.invalid", "certificate-authority-data": "Q0E="}
        if case in ["certificate-authority", "proxy-url", "tls-server-name"]:
            cfg[case] = "other"
        if case == "insecure-skip-tls-verify":
            cfg[case] = True
        if case == "ca":
            cfg["certificate-authority-data"] = "other"
        if case == "endpoint":
            cfg["server"] = "https://other.invalid"
        save(
            "cfg",
            {
                "current-context": "staging",
                "clusters": [dict(name="arn:example", cluster=cfg)],
                "contexts": [
                    dict(
                        name="other" if case == "alias" else "staging",
                        context=dict(
                            cluster="other" if case == "context" else "arn:example"
                        ),
                    )
                ],
            },
        )
        if case == "combined":
            put("cfg", Path("cfg").read_text() * 2)
        run(stub + fn, case != "ok")
    print("Ten private endpoint and kubeconfig cases")


def vpc_lookup():
    src, = [src for _, lang, src in blocks(paths[68]) if lang == "bash" and "vpc=$(" in src]
    prefix = """
set -eu -o pipefail
arn=arn:example
cluster=staging
check67() { return 0; }
aws66() { cat response.json; }
"""
    cmd = prefix + src.split("aws66 ec2 describe-subnets")[0]
    for case in ("ok", "short", "ambiguous", "wrong", "inactive", "empty"):
        vpc = "vpc-" + "a" * (8 if case == "short" else 17)
        obj = dict(cluster=dict(arn="other" if case == "wrong" else "arn:example",
            status="CREATING" if case == "inactive" else "ACTIVE",
            resourcesVpcConfig=dict(vpcId="" if case == "empty" else vpc)))
        put("response.json", json.dumps(obj) * (2 if case == "ambiguous" else 1))
        run(cmd, case not in ("ok", "short"))
    print("Six VPC lookup cases")


def inventory():
    stub = """
 check67(){ return 0; }
 k66(){ return 0; }
 identity66(){ return 0; }
 target=cluster
 cluster66(){ echo cluster; }
 cluster=staging
 aws66(){
 case "$2" in
 describe-cluster) echo 1.34 ;;
 list-insights) return 0 ;;
 list-nodegroups) echo '{"nodegroups":["general"]}' ;;
 describe-nodegroup) cat group.json ;;
 list-addons) cat addons.json ;;
 describe-addon) cat addon.json | jq --arg name "$6" '.addon.addonName=$name' ;;
 describe-addon-versions) cat versions.json | jq --arg name "$4" '.addons[0].addonName=$name' ;;
 *) return 3 ;;
 esac
 }
 """
    for case in ["ok", "issues", "missing", "other", "degraded"]:
        obj = dict(clusterName="staging", status="ACTIVE", health=dict(issues=[]))
        if case == "issues":
            obj["health"]["issues"] = [dict(code="test")]
        if case == "missing":
            del obj["health"]
        if case == "other":
            obj["clusterName"] = "other"
        if case == "degraded":
            obj["status"] = "DEGRADED"
        save("group.json", dict(nodegroup=dict(obj, nodegroupName="general")))
        save("addon.json", dict(addon=obj))
        save("addons.json", dict(addons=[]))
        for i in [4, 5]:
            run(stub + bash(66, i), case != "ok")
    for case in [
        "ok",
        "absent",
        "partial",
        "unhealthy",
        "status",
        "wrong",
        "blank",
        "missing",
        "skip", "duplicate", "combined",
    ]:
        names = ["vpc-cni", "eks-pod-identity-agent", "coredns", "kube-proxy"]
        save(
            "addons.json",
            dict(
                addons=(
                    []
                    if case == "absent"
                    else names[:1] if case == "partial" else names
                )
            ),
        )
        if case == "duplicate":
            save("addons.json", dict(addons=names + names[:1]))
        if case == "combined":
            put("addons.json", Path("addons.json").read_text() * 2)
        addon = dict(
            clusterName="staging",
            addonVersion="lab1",
            status="ACTIVE",
            health=dict(issues=[]),
        )
        if case == "status":
            addon["status"] = "DEGRADED"
        if case == "unhealthy":
            addon["health"]["issues"] = [dict(code="test")]
        if case == "missing":
            del addon["health"]
        save("addon.json", dict(addon=addon))
        version = dict(
            addonVersion="" if case == "blank" else "lab2",
            compatibilities=[
                dict(clusterVersion="1.33" if case == "wrong" else "1.35")
            ],
        )
        save("versions.json", dict(addons=[dict(addonVersions=[version])]))
        run(
            stub + bash(69, 4),
            case != "ok",
            APPROVED_TARGET="1.36" if case == "skip" else "1.35",
        )
    print("Ten managed resource health checks and eleven upgrade inventory cases")


def plans():
    root = Path.cwd()
    for folder in ["repo", "outside", "other"]:
        Path(folder).mkdir()
    run("git -C repo init -q; git -C other init -q")
    (root / "alias").symlink_to(root / "outside")
    (root / "outside" / "link").symlink_to(root / "repo")
    os.chdir(root / "repo")
    for n in [66, 70]:
        for case, path in [
            ("ok", root / "outside"),
            ("relative", "../outside"),
            ("inside", Path.cwd()),
            ("redirect", root / "outside" / "link"),
            ("other", root / "other"),
            ("alias", root / "alias"),
        ]:
            trace = Path("calls")
            trace.unlink(missing_ok=True)
            run(
                'terraform(){ echo "$*" >> calls; }\n' + bash(n, 1),
                case != "ok",
                PRIVATE_PLAN_ROOT=str(path),
            )
            assert trace.exists() == (case == "ok")
            if trace.exists():
                lines = trace.read_text().splitlines()
                assert len(lines) == 5 and "-lockfile=readonly" in lines[0]
                assert "plan -out=" + str(root / "outside") + "/" in lines[3]
    os.chdir(root)
    print("Twelve plan path checks with a Terraform stub")


def recovery():
    d = {}
    exec(code(70, "python"), d)
    check = d["recovery_check"]
    ok = dict(integrity=True, service=True, fenced=True)

    def call(age=900, outage=3600, **kw):
        t = datetime(2026, 12, 28, 12)
        stamps = [
            (t + timedelta(seconds=i)).strftime("%Y-%m-%dT%H:%M:%SZ")
            for i in [-age, 0, outage]
        ]
        return check(*stamps, **(ok | kw))

    for a, b, want in [
        (900, 3600, True),
        (901, 3600, False),
        (900, 3601, False),
        (0, 0, True),
    ]:
        assert call(a, b) == (a, b, want)
    for key in ok:
        assert not call(**{key: False})[2]
    for bad in [
        dict(age=-1),
        dict(outage=-1),
        dict(service=1),
        dict(integrity=None),
        dict(fenced="true"),
    ]:
        try:
            call(**bad)
        except ValueError:
            pass
        else:
            raise AssertionError(bad)
    for stamp in ("2026-02-30T00:00:00Z", "2026-12-28T12:00:00", "2026-12-28T12:00:00+00:00"):
        try:
            check(stamp, "2026-12-28T12:00:00Z", "2026-12-28T13:00:00Z", **ok)
        except ValueError:
            continue
        raise AssertionError("invalid timestamp accepted")
    print("Fifteen recovery boundary, timeline and control cases")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    static(Path(sys.argv[1]).resolve(strict=True))
    with tempfile.TemporaryDirectory() as d:
        os.chdir(d)
        path = os.environ["PATH"]
        os.environ.clear()
        os.environ.update(
            HOME=d, PATH=path, TMPDIR=d, KUBECONFIG="/dev/null", GIT_CONFIG_NOSYSTEM="1"
        )
        secrets()
        policy()
        relationships()
        kubeconfig()
        vpc_lookup()
        inventory()
        plans()
        recovery()
