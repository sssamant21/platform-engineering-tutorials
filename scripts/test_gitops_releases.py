"""Offline regression for trusted GitOps lessons 051–060. See READINESS.md.
Runs extracted code, including local Git operations. Use an isolated workspace.
"""

from collections import Counter
from copy import deepcopy
from pathlib import Path
import ast, json, os, re, sys, tempfile, subprocess
import yaml, promql_parser
from check_gitops_examples import ROOT, blocks, load_crds, kv
from test_gitops_helm import put, run

N = range(51, 61)
paths = {n: next(ROOT.glob(f"*/{n:03}-*.md")) for n in N}


def code(n, lang, i=0):
    return [s for _, l, s in blocks(paths[n]) if l == lang][i]


def module(n, i=0):
    d = {"__name__": "fixture"}
    exec(code(n, "python", i), d)
    return d


def static(folder):
    validators = load_crds(folder)
    counts = Counter()
    resources = {}
    for n in N:
        counts["sections"] += len(re.findall("^## ", paths[n].read_text(), re.M))
        for _, lang, s in blocks(paths[n]):
            counts[lang] += 1
            if lang == "bash":
                subprocess.run(["bash", "-n"], input=s, text=True, check=True)
            if lang == "python":
                ast.parse(s)
            if lang == "json":
                json.loads(s)
            if lang == "promql":
                promql_parser.parse(s)
            if lang != "yaml":
                continue
            for doc in yaml.safe_load_all(s):
                counts["documents"] += 1
                if "stages" in doc:
                    for name, job in doc.items():
                        if name == "stages" or name.startswith("."):
                            continue
                        counts["jobs"] += 1
                        assert job["stage"] in doc["stages"]
                        if "extends" in job:
                            assert job["extends"] in doc
                        rules = (
                            doc[job["extends"]]["rules"]
                            if "extends" in job
                            else job["rules"]
                        )
                        conditions = [r["if"] for r in rules]
                        if job["stage"] in {"test", "validate", "evidence"}:
                            assert any("merge_request_event" in c for c in conditions)
                        else:
                            assert all(
                                all(
                                    x in c
                                    for x in (
                                        "CI_DEFAULT_BRANCH",
                                        "CI_COMMIT_REF_PROTECTED",
                                        '"push"',
                                    )
                                )
                                for c in conditions
                            )
                        for need in job.get("needs", []):
                            assert doc["stages"].index(doc[need["job"]]["stage"]) < doc[
                                "stages"
                            ].index(job["stage"])
                        for line in job["script"]:
                            subprocess.run(
                                ["bash", "-n"], text=True, input=line, check=True
                            )
                    continue
                kind = doc.get("kind")
                if kind in (None, "Kustomization"):
                    continue
                key = doc["apiVersion"], kind
                if key in validators:
                    validators[key].validate(doc)
                    counts["custom"] += 1
                else:
                    kv.validate(doc, "1.35.0", strict=True)
                    counts["native"] += 1
                meta = doc["metadata"]
                if n < 56:
                    continue
                ident = meta["namespace"], kind, meta["name"]
                assert ident not in resources
                resources[ident] = doc["spec"]
                if kind == "AnalysisTemplate":
                    for metric in doc["spec"]["metrics"]:
                        q = metric["provider"]["prometheus"]["query"]
                        assert (
                            q.count("timestamp(") == 2
                            and ">= 100)" in q
                            and "or vector(-1)" in q
                        )
                        assert metric["failureLimit"] == 0 and metric["count"] == 5
                        assert "{{args.hash}}" in q and meta["namespace"] in q
                        for phase in (
                            ["preview", "active"]
                            if "{{args.traffic}}" in q
                            else ["canary"]
                        ):
                            promql_parser.parse(
                                q.replace("{{args.hash}}", "abc123").replace(
                                    "{{args.traffic}}", phase
                                )
                            )
                            counts["analysis queries"] += 1
    for (ns, kind, name), spec in resources.items():
        if kind != "Rollout":
            continue
        st = spec["strategy"]
        if "blueGreen" in st:
            b = st["blueGreen"]
            assert b["autoPromotionEnabled"] is False
            names = [b["activeService"], b["previewService"]]
            gates = []
            if ns != "pd56-bluegreen":
                assert "scaleDownDelaySeconds" not in b
                gates = [b["prePromotionAnalysis"], b["postPromotionAnalysis"]]
                assert [g["args"][1]["value"] for g in gates] == ["preview", "active"]
        else:
            c = st["canary"]
            if ns == "pd56-canary":
                names = ["demo-web"]
                gates = [yaml.safe_load(code(56, "yaml", 4))["steps"][1]["analysis"]]
            else:
                names = [c["stableService"], c["canaryService"]]
                vs = c["trafficRouting"]["istio"]["virtualService"]
                (route,) = resources[ns, "VirtualService", vs["name"]]["http"]
                assert vs["routes"] == [route["name"]]
                assert [
                    (r["destination"]["host"], r["weight"]) for r in route["route"]
                ] == list(zip(names, [100, 0]))
                steps = c["steps"]
                assert [s["setWeight"] for s in steps if "setWeight" in s] == [
                    5,
                    20,
                    50,
                    100,
                ]
                assert steps[-2] == {"pause": {}}
                gates = [steps[i]["analysis"] for i in (1, 3, 5)]
        for g in gates:
            t = resources[ns, "AnalysisTemplate", g["templates"][0]["templateName"]]
            assert {a["name"] for a in t["args"]} == {a["name"] for a in g["args"]}
            assert g["args"][0]["valueFrom"]["podTemplateHashValue"] == "Latest"
        for service in names:
            svc = resources[ns, "Service", service]
            assert (
                svc["selector"]
                == spec["selector"]["matchLabels"]
                == spec["template"]["metadata"]["labels"]
            )
            assert (
                svc["ports"][0]["targetPort"]
                == spec["template"]["spec"]["containers"][0]["ports"][0][
                    "containerPort"
                ]
            )
        counts["rollouts"] += 1
    print(counts)


good = "sha256:" + "b" * 64
bad = "sha256:" + "c" * 64


def checkout():
    base = "apps/demo-web/base/"
    for i, name in enumerate(["deployment", "service", "kustomization"]):
        put(base + name + ".yaml", code(51, "yaml", i))
    for env in ("dev", "test", "staging", "prod"):
        s = code(51, "yaml", 4 if env == "prod" else 3)
        if env in ("dev", "test"):
            s = s.replace("staging", env).replace("count: 2", "count: 1")
        put("apps/demo-web/overlays/" + env + "/kustomization.yaml", s)
    put("policies/check-render.py", code(51, "python"))
    assert code(51, "yaml", 3) == code(55, "yaml", 0) and code(51, "yaml", 4) == code(
        55, "yaml", 1
    )
    assert code(52, "yaml") == code(55, "yaml", 2)
    run(code(51, "bash"))
    run("python policies/check-render.py staging " + bad, True)
    dep = Path(base + "deployment.yaml")
    original = dep.read_text()
    for changed in ("automountServiceAccountToken: false", "runAsNonRoot: true"):
        put(
            dep,
            original.replace(
                changed,
                changed.split(":")[0] + (": true" if "false" in changed else ": false"),
            ),
        )
        run("python policies/check-render.py staging " + good, True)
    put(dep, original)
    for env in ("dev", "test", "staging", "prod"):
        project, app = yaml.safe_load_all(code(51, "yaml", 5).replace("staging", env))
        assert app["spec"]["project"] == project["metadata"]["name"] == "demo-" + env
        assert app["spec"]["destination"] in project["spec"]["destinations"]
        assert app["spec"]["source"]["repoURL"] in project["spec"]["sourceRepos"]
        assert app["spec"]["source"]["path"] == "apps/demo-web/overlays/" + env
    for env in ["dev", "test", "staging", "prod"]:
        for doc in yaml.safe_load_all(
            run("kubectl kustomize apps/demo-web/overlays/" + env)
        ):
            kv.validate(doc, "1.35.0", strict=True)
    print("Four overlays and eight rendered objects")


def revert():
    overlay = Path("apps/demo-web/overlays/staging/kustomization.yaml")
    run(
        "git init -q -b main; git config user.name Test; git config user.email lab@example.invalid; git add .; git commit -qm baseline; git remote add origin ."
    )
    root = run("git rev-parse HEAD").strip()
    for case in ["mode", "mixed", "later", "dirty", "ok"]:
        run("git switch -q -c trial-" + case + " " + root)
        put(overlay, overlay.read_text().replace(good, bad))
        run("git add .")
        if case == "mode":
            overlay.chmod(0o755)
            run("git add " + str(overlay))
        if case == "mixed":
            run("touch extra; git add extra")
        run("git commit -qm promotion")
        failed = run("git rev-parse HEAD").strip()
        if case == "later":
            run('echo "# newer" >> ' + str(overlay) + "; git commit -qam later")
        if case == "ok":
            run("echo peer > peer; git add peer; git commit -qm peer")
        run("git branch -f main HEAD")
        if case == "dirty":
            put("untracked", "dirty")
        run(
            "exec <<< '"
            + failed
            + "\n"
            + bad
            + "\n"
            + good
            + "'\n"
            + code(54, "bash", 1)
            + code(54, "bash", 2),
            case != "ok",
        )
        Path("untracked").unlink(missing_ok=True)
        if case == "ok":
            assert good in overlay.read_text() and Path("peer").read_text() == "peer\n"
            assert run("git diff --name-only HEAD^ HEAD").strip() == str(overlay)
        else:
            assert run("git branch --show-current").strip() == "trial-" + case
    print("Five Git recovery scenarios")


def proposals():
    record = json.loads(code(52, "json"))
    put("ci/validate-release.py", code(52, "python"))
    for patch in [
        {},
        dict(sourceCommit="0" * 40),
        dict(buildPipeline="1"),
        dict(image="other"),
        dict(digest="bad"),
        dict(extra=1),
    ]:
        put("release.json", json.dumps(record | patch))
        run(code(52, "bash"), bool(patch))
    put("release.json", code(52, "json").replace("{", '{"application":"demo-web",'))
    run(code(52, "bash"), True)
    run(code(52, "bash", 2))
    d = module(52, 1)
    base, head = "a" * 40, "b" * 40
    try:
        json.loads('{"commit":{"id":"old","id":"new"}}', object_pairs_hook=d["unique_response"])
    except SystemExit:
        pass
    else:
        raise AssertionError("ambiguous GitLab response")
    for case in ["float", "new", "existing", "closed", "wrong", "multiple", "moved", "foreign"]:
        mr = dict(
            source_project_id=1234,
            target_project_id=1234,
            source_branch="promote/staging/demo-web-123",
            target_branch="main",
            state="opened",
            sha=head,
            iid=4,
        )
        if case == "closed":
            mr["state"] = "closed"
        if case == "wrong":
            mr["sha"] = base
        if case == "float":
            mr["target_project_id"] = 1234.0
        if case == "foreign":
            mr["source_project_id"] = 1
        calls = []

        def api(method, path, payload=None):
            calls.append(method)
            if method == "POST":
                return mr
            if path.startswith("merge_requests?"):
                return [] if case == "new" else [mr] * (2 if case == "multiple" else 1)
            sha = base if path.endswith("/main") else head
            if case == "moved" and len(calls) > 3:
                sha = "d" * 40
            return dict(commit=dict(id=sha))

        d["api"] = api
        try:
            d["propose"]("123", base, head)
        except SystemExit:
            assert case not in ("new", "existing")
        else:
            assert case in ("new", "existing")
        assert calls.count("POST") == int(case == "new")
    print("Seven build records, local ordering and eight mock MR cases and duplicate response rejection")


def evidence():
    put("check_window.py", code(53, "python"))
    put("test_window.py", code(53, "python", 1))
    for n in [55, 53]:
        put("approval.json", code(n, "json"))
        run("python -m unittest test_window")
    record = json.loads(code(53, "json", 1))
    for patch in [
        dict(schemaVersion=True),
        dict(schemaVersion=2),
        dict(extra="other"),
        dict(health="Degraded"),
        dict(operation=""),
        dict(gitopsCommit="0" * 40),
        dict(startedAt="2026-10-20T22:50:00Z"),
        {},
    ]:
        put("evidence/release.json", json.dumps(record | patch))
        run(code(53, "bash"), bool(patch))
    run(code(53, "bash", 3))
    Path("trial55").mkdir()
    run("cd trial55\n" + code(55, "bash", 3))
    print("Two window suites, eight evidence records and both integrity drills")


def snapshots():
    stub = """
lab_argo(){ cat app.json; }
lab_kube(){
 case "$*" in
 *"rollout status "*|*"get endpointslices "*) return 0 ;;
 *"get deployment "*) cat dep.json ;;
 *"get pods "*) cat pods.json ;;
 *) return 3 ;;
 esac
}
"""
    sha = "c" * 40
    for n in (51, 53, 54, 55):
        env = "staging" if n in (51, 54) else "prod"
        app = "demo-" + env
        count = 2 if env == "staging" else 3
        _, obj = yaml.safe_load_all(code(51, "yaml", 5).replace("staging", env))
        obj["status"] = dict(
            sync=dict(status="Synced", revision=sha),
            health=dict(status="Healthy"),
            operationState=dict(phase="Succeeded", syncResult=dict(revision=sha)),
        )
        dep = dict(
            metadata=dict(name="demo-web", namespace=app, generation=2),
            spec=dict(
                replicas=count,
                template=dict(
                    spec=dict(
                        containers=[
                            dict(
                                name="web",
                                image="registry.example.internal/demo/web@" + good,
                            )
                        ]
                    )
                ),
            ),
            status=dict(
                replicas=count,
                availableReplicas=count,
                readyReplicas=count,
                updatedReplicas=count,
                observedGeneration=2,
            ),
        )
        pod = dict(
            metadata=dict(name="demo"),
            status=dict(
                containerStatuses=[dict(name="web", ready=True, imageID="fixture")]
            ),
        )
        pods = [deepcopy(pod) for _ in range(count)]
        for i, entry in enumerate(pods):
            entry["metadata"].update(name=f"demo-{i}", uid=f"uid-{i}", namespace=app)
        if n == 51:
            fn = code(51, "bash", 1).split("verify_gate()")[1].split("rc=0")[0]
            script = (
                "verify_gate()" + fn + code(51, "bash", 2).split("--timeout 300\n")[-1]
            )
        if n == 53:
            script = (
                "verify_target()"
                + code(53, "bash", 1).split("verify_target()")[1].split("rc=0")[0]
                + code(53, "bash", 2)
            )
        if n == 54:
            script = code(54, "bash", 4)
        if n == 55:
            script = code(55, "bash", 2)
        cases = ["ok", "stale", "missing", "unavailable", "wrong", "deleting"]
        if n != 55:
            cases += ["running", "owner", "finalizer", "revision"]
        cases += ["combined", "sidecar", "namespace"]
        if n != 55:
            cases += ["multiple-apps", "extra-setting"]
        if n == 53:
            cases += ["duplicate-uid", "duplicate-name", "missing-id", "multiple-lists"]
        for case in cases:
            live = deepcopy(pods)
            if case == "duplicate-uid":
                live[1]["metadata"]["uid"] = "uid-0"
            if case == "duplicate-name":
                live[1]["metadata"]["name"] = "demo-0"
            if case == "missing-id":
                live[2]["status"]["containerStatuses"][0]["imageID"] = ""
            put("pods.json", json.dumps(dict(items=live)) * (2 if case == "multiple-lists" else 1))
            a, b = deepcopy(obj), deepcopy(dep)
            if case == "stale":
                b["status"]["observedGeneration"] = 1
            if case == "missing":
                del b["status"]["observedGeneration"], b["metadata"]["generation"]
            if case == "unavailable":
                b["status"]["availableReplicas"] = 0
            if case == "wrong":
                b["spec"]["template"]["spec"]["containers"][0]["image"] = "other"
            if case == "deleting":
                b["metadata"]["deletionTimestamp"] = "now"
            if case == "running":
                a["status"]["operationState"]["phase"] = "Running"
            if case == "owner":
                a["metadata"]["ownerReferences"] = [dict(uid="other")]
            if case == "finalizer":
                a["metadata"]["finalizers"] = ["unexpected"]
            if case == "revision":
                a["status"]["sync"]["revision"] = "d" * 40
            if case == "extra-setting":
                a["spec"]["revisionHistoryLimit"] = 0
            if case == "sidecar":
                b["spec"]["template"]["spec"]["containers"].append(dict(name="extra"))
            if case == "namespace":
                b["metadata"]["namespace"] = "other"
            put("app.json", json.dumps(a) * (2 if case == "multiple-apps" else 1))
            put("dep.json", json.dumps(b) * (2 if case == "combined" else 1))
            run(
                stub
                + "exec <<< '"
                + (sha + "\n" if n == 54 else "")
                + good
                + "'\n"
                + script,
                case != "ok",
                env=env,
                app=app,
                count=str(count),
                rev=sha,
                digest=good,
            )
    print("58 simulated Application and Deployment snapshots")


def flags():
    put("ci/cohort.py", code(59, "python"))
    run(code(59, "bash"))
    validate = module(59, 1)["validate"]
    utc = module(53)["utc"]
    for n in [59, 60]:
        obj = json.loads(code(n, "json"))
        for patch in [
            {},
            dict(enabledBps=True),
            dict(enabledBps=10001),
            dict(defaultEnabled=True),
            dict(expiresAt="2027-1-1T0:0:0Z"),
            dict(expiresAt="2027-01-01T00:00:00Z"),
        ]:
            try:
                validate(obj | patch, utc("2026-12-28T00:00:00Z"))
            except ValueError:
                assert patch.get("expiresAt") != "2027-01-01T00:00:00Z"
            else:
                assert patch == dict(expiresAt="2027-01-01T00:00:00Z")
        instant = utc("2027-01-01T00:00:00Z")
        for now in (instant, instant.replace(tzinfo=None)):
            try:
                validate(obj | dict(expiresAt="2027-01-01T00:00:00Z"), now)
            except ValueError:
                pass
            else:
                raise AssertionError("unsafe expiry or clock")
    ratio = module(59, 2)["ratio_check"]
    assert ratio(5000, 5000) == ("NO ALERT", 1.0) and ratio(5500, 4500)[0] == "HOLD"
    assess = module(60)["assess"]
    controls = dict.fromkeys(
        "authorized verified_artifact missing_data_blocked safe_reversal recovery_demonstrated".split(),
        True,
    )
    scores = [15, 20, 15, 15, 20, 10, 5]
    assert assess([0] + scores[1:], controls) == "PASS"
    assert assess([0, 19] + scores[2:], controls) == "FAIL"
    for k in controls:
        assert assess(scores, controls | {k: False}) == "BLOCKED"
        assert assess(scores, {x: True for x in controls if x != k}) == "BLOCKED"
    print("10,000 assignments, 16 flag cases, two binomial tests and 12 scoring cases")


def preview():
    stub = """
curl(){
 [[ "$5" == --output ]] || return 2
 echo '{"version":"stable"}' > "$6"
 if [[ "${!#}" == *preview* ]]; then
  printf '%s' "$body" > "$6"
  echo "$status"
 else echo 200; fi
}
"""
    for body, status, fail in [
        ('{"version":"candidate"}', "200", False),
        ('{"version":"other"}', "200", True),
        ("{}", "503", True),
        ("{}{}", "200", True),
        ('{"version":"other","version":"candidate"}', "200", True),
        ('{"version":"candidate"}', "302", True),
    ]:
        run(
            stub + "exec <<< 'stable\ncandidate'\n" + code(58, "bash", 1),
            fail,
            body=body,
            status=status,
        )
    print("Six simulated active and preview probes")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    static(Path(sys.argv[1]).resolve(strict=True))
    with tempfile.TemporaryDirectory() as d:
        os.chdir(d)
        path = os.environ["PATH"]
        os.environ.clear()
        os.environ.update(
            HOME=d,
            PATH=path,
            KUBECONFIG="/dev/null",
            TMPDIR=d,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_ALLOW_PROTOCOL="file",
        )
        for f in (proposals, evidence, snapshots, flags, preview, checkout):
            folder = Path(d) / f.__name__
            folder.mkdir()
            os.chdir(folder)
            f()
        revert()
