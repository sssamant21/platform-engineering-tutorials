"""Offline checks for trusted Chapters 081–090 in an isolated Linux checkout.
Run with a reviewed CRD folder. Executes trusted lesson code. No real credentials.
"""

from collections import Counter
from copy import deepcopy
from pathlib import Path
import ast, json, os, re, shutil, subprocess, sys, tempfile, time
import yaml, promql_parser
from check_gitops_examples import ROOT, blocks, load_crds, kv
from test_gitops_helm import put, run

paths = {n: next(ROOT.glob(f"*/{n:03}-*.md")) for n in range(81, 91)}


def code(n, lang, i=0):
    return [s for _, l, s in blocks(paths[n]) if l == lang][i]


def docs(n, i):
    return list(yaml.safe_load_all(code(n, "yaml", i)))


def obj(n, i):
    return docs(n, i)[0]


def lesson(n):
    ns = {"__name__": "lesson"}
    exec(code(n, "python"), ns)
    return ns


def reject(fn, *args, **kw):
    try:
        result = fn(*args, **kw)
    except (ValueError, TypeError, KeyError):
        return
    assert result is False, (fn, args)


def static(folder):
    validators = load_crds(folder)
    counts = Counter()
    for n, p in paths.items():
        counts["sections"] += len(re.findall(r"^## \d+\.", p.read_text(), re.M))
        for _, lang, s in blocks(p):
            counts[lang] += 1
            if lang == "python":
                ast.parse(s)
            if lang == "bash":
                subprocess.run(["bash", "-n"], input=s, text=True, check=True)
            if lang == "promql":
                promql_parser.parse(s)
            if lang == "json":
                json.loads(s)
            if lang != "yaml":
                continue
            for o in yaml.safe_load_all(s):
                counts["documents"] += 1
                if "apiVersion" in o:
                    key = o["apiVersion"], o["kind"]
                    if key in validators:
                        validators[key].validate(o)
                        counts["custom"] += 1
                    else:
                        kv.validate(o, "1.35.0", strict=True)
                        counts["native"] += 1
                for group in o.get("spec", o).get("groups", []):
                    for rule in group["rules"]:
                        promql_parser.parse(rule["expr"])
                        counts["rule expressions"] += 1
    print(counts)


def placement():
    inv = obj(82, 0)["clusters"]
    assert inv == obj(85, 0)["clusters"]
    urls = {r["id"]: r["server"] for r in inv}
    assert len(set(urls.values())) == len(inv) == 3
    for n, j in [(82, 7), (85, 3)]:
        project = obj(n, j)
        assert {
            x["server"]
            for x in project["spec"]["destinations"]
            if x["namespace"] == "demo-staging"
        } == set(urls.values())
        canary, second = [obj(n, i)["spec"] for i in (1, 2)]
        selector = canary["generators"][0]["clusters"]["selector"]["matchLabels"]

        def matches(row):
            labels = {
                "platform.example.com/" + k: str(v).lower() for k, v in row.items()
            }
            labels["argocd.argoproj.io/secret-type"] = "cluster"
            return selector.items() <= labels.items()

        assert [r["id"] for r in inv if matches(r)] == ["eks-staging"]
        assert not matches(dict(inv[0], approved=False)) and not matches(
            dict(inv[0], lifecycle="inactive")
        )
        selected = second["generators"][0]["list"]["elements"]
        assert sorted((x["clusterName"], x["server"]) for x in selected) == sorted(
            (x["id"], x["server"])
            for x in inv
            if x["cohort"] == "wave-2"
            and x["approved"] is True
            and x["lifecycle"] == "active"
        )
        for i, s in enumerate((canary, second), 1):
            spec = s["template"]["spec"]
            assert (
                spec["project"] == project["metadata"]["name"]
                and spec["source"]["repoURL"] in project["spec"]["sourceRepos"]
            )
            assert (
                spec["source"]["targetRevision"] == str(i) * 40
                and "syncPolicy" not in spec
            )
            assert s["syncPolicy"] == dict(
                applicationsSync="create-update", preserveResourcesOnDeletion=True
            )
    check = lesson(81)["check_targets"]
    approved = {k: v for k, v in urls.items() if k != "gke-staging"}
    assert set(approved.values()) == {
        x["server"] for x in obj(81, 1)["spec"]["destinations"]
    }
    template = json.dumps(obj(81, 2)["spec"]["template"])
    apps = [
        dict(
            apiVersion="argoproj.io/v1alpha1",
            kind="Application",
            **json.loads(
                template.replace("{{ .nameNormalized }}", k).replace("{{ .server }}", v)
            ),
        )
        for k, v in approved.items()
    ]
    rev = apps[0]["spec"]["source"]["targetRevision"]
    check(apps, approved, rev)
    for a in [apps[:1], apps * 2, [apps[0], apps[0]]]:
        reject(check, a, approved, rev)
    for key, val in [
        ("operation", {"sync": {"prune": True}}),
        ("metadata.annotations", {"argocd.argoproj.io/refresh": "hard"}),
        ("kind", "ApplicationSet"),
        ("spec.syncPolicy", {}),
        ("spec.sources", []),
        ("spec.source.targetRevision", "main"),
        ("spec.destination.server", urls["gke-staging"]),
        ("metadata.finalizers", ["resources-finalizer.argocd.argoproj.io"]),
        ("spec.project", "default"),
    ]:
        bad = deepcopy(apps)
        target = bad[0]
        *keys, last = key.split(".")
        for k in keys:
            target = target[k]
        target[last] = val
        reject(check, bad, approved, rev)
    for endpoint in (
        "https://bad..host",
        "https://-bad",
        "https://256.1.2.3",
        "https://a:65536",
        "https://a:0",
        urls["eks-staging"] + ":443",
    ):
        changed = deepcopy(apps)
        mapping = dict(approved)
        mapping["aks-staging"] = endpoint
        for app in changed:
            if app["metadata"]["name"] == "demo-aks-staging":
                app["spec"]["destination"]["server"] = endpoint
        reject(check, changed, mapping, rev)
    ready = lesson(82)["wave_ready"]
    rev = "1" * 40
    digest = "sha256:" + "a" * 64
    expected = {"demo-" + r["id"]: r["server"] for r in inv[1:]}
    rows = [
        dict(
            name=k,
            server=v,
            revision=rev,
            digest=digest,
            sync="Synced",
            health="Healthy",
            operation="Succeeded",
            signature_ok=True,
            complete=True,
            dependencies_ok=True,
            budget_ok=True,
            synced_at=99,
            start=100,
            end=700,
            total=101,
            errors=1,
        )
        for k, v in expected.items()
    ]

    def gate(rs):
        return ready(expected, rev, digest, 760, rs)

    assert gate(rows)
    assert not gate([rows[0], None])
    assert not gate([rows[0], {k: v for k, v in rows[1].items() if k != "budget_ok"}])
    assert not gate([rows[0], dict(rows[1], status="failed")])
    for rs in [[], rows[:1], rows * 2, [rows[0]] * 2]:
        assert not gate(rs)
    for change in [
        dict(start=101, end=701),
        dict(total=100),
        dict(errors=-1),
        dict(total=True),
        dict(complete=1),
        dict(server=urls["eks-staging"]),
        dict(health="Progressing"),
        dict(digest="other"),
        dict(synced_at=101),
        dict(signature_ok=False),
    ]:
        assert not gate([rows[0], dict(rows[1], **change)])
    for now in [699, 761]:
        assert not ready(expected, rev, digest, now, rows)
    print("Inventory, target and wave checks passed")


def canary():
    src = code(87, "python")
    ready = lesson(87)["ready"]
    row = json.loads(code(87, "json"))
    args = (1700000660, "42", row["revision"], row["digest"])
    assert ready(row, *args)
    for change in [
        dict(total=100),
        dict(failed=True),
        dict(complete=1),
        dict(extra=True),
        dict(pipeline="43"),
        dict(revision="2" * 40),
        dict(digest="sha256:" + "b" * 64),
        dict(start=1700000001),
        dict(status="unknown"),
    ]:
        assert not ready(dict(row, **change), *args)
    job = obj(87, 2)["slo_gate"]
    assert not job["allow_failure"] and job["needs"] == [
        dict(job="collect_canary", artifacts=True)
    ]
    put("ci/check_canary.py", src)
    put("release/demo-api.digest", row["digest"] + "\n")
    cmd = job["script"][0]
    env = dict(CI_PIPELINE_ID="42", CI_COMMIT_SHA=row["revision"])
    now = int(time.time())
    fresh = json.dumps(dict(row, synced_at=now - 601, start=now - 600, end=now))
    for data in [fresh, code(87, "json"), '{"complete":true,' + fresh[1:], "{}", ""]:
        put("canary.json", data)
        run(cmd, data != fresh, **env)
    put("canary.json", fresh)
    for suffix in ["", " ", "\n\n", "\r\n", "\nother\n"]:
        put("release/demo-api.digest", row["digest"] + suffix)
        run(cmd, True, **env)
    put("release/demo-api.digest", row["digest"] + "\n")
    Path("canary.json").unlink()
    run(cmd, True, **env)
    print("Canary validator and isolated CLI passed")


def drills():
    raw = lesson(84)["score_dr"]

    def score(*args, **kw):
        return raw(*args, clock_error=0, **kw)

    flags = dict(
        history_complete=True,
        checksum_ok=True,
        old_writer_blocked=True,
        clients_ok=True,
    )
    assert score(35280, 36000, 37200, 38400, 39120, **flags) == (720, 3120, True)
    for gap, out in [(900, 3600), (901, 3600), (900, 3601)]:
        assert score(1000 - gap, 1000, 1100, 1200, 1000 + out, **flags) == (
            gap,
            out,
            gap <= 900 and out <= 3600,
        )
    for key in flags:
        for val in [False, 1, None]:
            assert not score(0, 1, 2, 3, 4, **{**flags, key: val})[2]
    for t in [(0, 1, 3, 2, 4), (0, 1, 2, 2, 4), (2, 1, 2, 3, 4), (False, 1, 2, 3, 4)]:
        reject(score, *t, **flags)
    assert raw(102, 1000, 1100, 1200, 4598, clock_error=1, **flags)[2]
    assert not raw(101, 1000, 1100, 1200, 4598, clock_error=1, **flags)[2]
    assert not raw(102, 1000, 1100, 1200, 4599, clock_error=1, **flags)[2]
    for skew in (1, False, None, -1, 1.5):
        reject(raw, 102, 1000, 1100, 1102, 4500, clock_error=skew, **flags)
    probe = lesson(89)["first_streak"]

    def streak(plan, samples, phase):
        return probe(plan, samples, phase, observed_until=len(samples) * 10)

    plan = obj(89, 0)["experiment"]

    def probes(xs):
        return [(i * 10, True, x) for i, x in enumerate(xs, 1)]

    for phase, hit, miss, size, limit in [
        ("detect", 501, 500, 3, 60),
        ("recover", 500, 501, 6, 120),
    ]:
        assert streak(plan, probes([hit] * size), phase) == size * 10
        seq = [miss] * (limit // 10 - size) + [hit] * size
        assert streak(plan, probes(seq), phase) == limit
        assert streak(plan, probes([miss] + seq), phase) is None
        for s in [[(10, False, hit)], [(20, True, hit)], [(10, True, -1)]]:
            reject(streak, plan, s, phase)
        reject(streak, dict(plan, probe_interval_seconds=0), probes(seq), phase)
    reject(streak, plan, probes([500] * 6 + [501]), "recover")
    for horizon in [120, 61, 50, True]:
        reject(probe, plan, probes([500] * 6), "recover", observed_until=horizon)
    reject(probe, plan, probes([501] * 31), "detect", observed_until=310)
    assert probe(plan, probes([500] * 12), "recover", observed_until=120) == 60
    print("Fencing, DR timing and incident probe checks passed")


def monitor():
    for n, i in [(84, 2), (86, 1)]:
        svc, mon = docs(n, i)
        s = mon["spec"]
        assert s["selector"]["matchLabels"].items() <= svc["metadata"]["labels"].items()
        assert svc["metadata"]["namespace"] in s["namespaceSelector"]["matchNames"]
        assert set(s["targetLabels"]) <= svc["metadata"]["labels"].keys()
        assert s["endpoints"][0]["port"] == svc["spec"]["ports"][0]["name"] == "metrics"
        assert svc["spec"]["ports"][0]["targetPort"] == 9090
    for n, i in [(84, 1), (86, 2), (90, 2)]:
        c = obj(n, i)
        if shutil.which("otelcol"):
            put("traces.yaml", code(n, "yaml", i))
            run("otelcol validate --config=traces.yaml")
        pipe = c["service"]["pipelines"]["traces"]
        assert pipe["processors"] == ["memory_limiter", "batch"]
        for k, components in pipe.items():
            assert set(components) <= c[k].keys()
        assert (
            c["receivers"]["otlp"]["protocols"]["grpc"]["endpoint"] == "127.0.0.1:4317"
        )
        exp = c["exporters"]["otlp_grpc"]
        assert (
            exp["tls"]["insecure"] is False
            and exp["sending_queue"]["enabled"]
            and exp["retry_on_failure"]["enabled"]
        )
    records = {r["record"]: r["expr"] for r in obj(87, 0)["groups"][0]["rules"]}
    rules = obj(87, 1)["groups"][0]["rules"]
    assert len(rules) == 4
    for rule, (long, short, threshold) in zip(
        rules,
        [("1h", "5m", 144), ("6h", "30m", 60), ("1d", "2h", 30), ("3d", "6h", 10)],
        strict=True,
    ):
        expr = rule["expr"]
        for w in (long, short):
            key = "demo_api:bad_fraction:rate" + w
            assert key in expr and records[key].count("[" + w + "]") == 2
        assert (
            "and on" in expr
            and re.findall(r"> ([0-9.]+)", expr) == [str(threshold / 10000)] * 2
        )
    for n in [84, 86, 90]:
        rules = obj(n, 3)
        if n == 84:
            rules = rules["spec"]
        spec = obj(n, 4)
        alerts = {r["alert"]: r for r in rules["groups"][0]["rules"] if "alert" in r}
        for t in spec["tests"]:
            for test in t["alert_rule_test"]:
                rule = alerts[test["alertname"]]
                for exp in test["exp_alerts"]:
                    labels = exp["exp_labels"]
                    assert rule["labels"].items() <= labels.items()
                    assert exp["exp_annotations"] == {
                        k: v.replace("{{ $labels.cluster_id }}", labels["cluster_id"])
                        for k, v in rule["annotations"].items()
                    }
        if shutil.which("promtool"):
            put(spec["rule_files"][0], yaml.safe_dump(rules))
            put("tests.yml", code(n, "yaml", 4))
            run(
                "promtool check rules "
                + spec["rule_files"][0]
                + " && promtool test rules tests.yml"
            )
    if shutil.which("promtool"):
        put("ratios.yml", code(87, "yaml", 0))
        put("burn.yml", code(87, "yaml", 1))
        run("promtool check rules ratios.yml burn.yml")
    else:
        print("promtool unavailable: no rule engine result")
    # The second fixture uses evenly spaced counters with no resets or gaps.
    # Compare counter deltas on the left-open range. Common rate factors cancel.
    t = obj(90, 4)["tests"][1]

    def expand(s):
        result = []
        for part in s.split():
            a, b, c = map(int, re.fullmatch(r"(\d+)\+(\d+)x(\d+)", part).groups())
            result.extend(a + b * i for i in range(c + 1))
        return result

    bad, good = [expand(s["values"]) for s in t["input_series"]]
    plan = obj(90, 5)["experiment"]
    assert len(bad) == len(good) == 141
    for j in range(1, len(bad)):
        failures = bad[j] - bad[j - 1]
        assert failures * 2 == (plan["failures_per_minute"] if 120 < j <= 130 else 0)
        assert (
            2 * (failures + good[j] - good[j - 1])
            == plan["synthetic_requests_per_minute"]
        )
    for case in t["alert_rule_test"]:
        minute, seconds = case["eval_time"].split("m")
        assert seconds in ("", "30s")
        j = 2 * int(minute) + int(bool(seconds))

        def burning(minutes):
            i = j - 2 * minutes + 1
            errors = bad[j] - bad[i]
            return errors * 10000 > 144 * (errors + good[j] - good[i])

        assert (burning(60) and burning(5)) == bool(case["exp_alerts"])
    print(
        "Collector, monitor, burn pairs, fixture labels and sampled counter checks passed"
    )


def identity():
    sa, d = docs(83, 1)
    template = d["spec"]["template"]
    assert template["metadata"]["labels"]["azure.workload.identity/use"] == "true"
    assert (
        sa["metadata"]["name"]
        == template["spec"]["serviceAccountName"]
        == obj(83, 0)["metadata"]["name"]
        == obj(83, 2)["metadata"]["name"]
    )
    role, binding = docs(83, 4)
    assert binding["roleRef"]["name"] == role["metadata"]["name"]
    assert obj(83, 7)["spec"]["egress"] == []
    stub = """
 aws(){
 case "$*" in
 "sts get-caller-identity "*) echo '{"Account":"12","Arn":"operator"}' ;;
 "eks describe-cluster "*) echo lab ;;
 "eks list-pod-identity-associations "*) cat list.json ;;
 "eks describe-pod-identity-association "*) cat association.json ;;
 *) return 92 ;;
 esac
 }
 """
    env = dict(
        AWS_REGION="west",
        EXPECTED_ACCOUNT="12",
        EXPECTED_CALLER_ARN="operator",
        EXPECTED_CLUSTER_ARN="lab",
        EXPECTED_ROLE_ARN="reader",
    )
    cmd = stub + code(83, "bash")
    association = dict(
        associationId="a-1",
        clusterName="eks-staging",
        namespace="demo-staging",
        serviceAccount="demo-reader",
        roleArn="reader",
    )
    put("list.json", json.dumps(dict(associations=[association])))
    for change in [
        {},
        dict(roleArn="wrong"),
        dict(targetRoleArn="other"),
        dict(namespace="wrong"),
        dict(serviceAccount="other"),
    ]:
        put(
            "association.json",
            json.dumps(dict(association=dict(association, **change))),
        )
        run(cmd, bool(change), **env)
    put("association.json", json.dumps(dict(association=association)))
    for k in ["EXPECTED_ACCOUNT", "EXPECTED_CALLER_ARN", "EXPECTED_CLUSTER_ARN"]:
        run(cmd, True, **{**env, k: "other"})
    for count in (0, 2):
        put("list.json", json.dumps(dict(associations=[association] * count)))
        run(cmd, True, **env)
    for key in ("namespace", "serviceAccount", "clusterName"):
        put(
            "list.json",
            json.dumps(dict(associations=[dict(association, **{key: "other"})])),
        )
        run(cmd, True, **env)
    for file, data in [
        ("list.json", dict(associations=[association])),
        ("association.json", dict(association=association)),
    ]:
        for text in ("", json.dumps(data) * 2):
            put(file, text)
            run(cmd, True, **env)
        put(file, json.dumps(data))
    print("Identity and association fixtures passed")


def contexts():
    names = ["workload", "runner", "management"]
    config = dict(
        apiVersion="v1",
        kind="Config",
        contexts=[],
        clusters=[],
        users=[dict(name="reader", user={})],
    )
    config["current-context"] = "runner"
    env = dict(
        LAB_CONFIG="lab.json",
        LAB_CONTEXT="workload",
        KUBECONFIG="lab.json",
        EXPECTED_SERVER="https://workload.test",
        EXPECTED_NS_UID="workload-id",
        PSA_VERSION="v1.35",
        SYSTEM_UID="workload-id",
        PLANE="workload",
        EXPECTED_UID="management-id",
        POD="demo",
        CONTAINER="app",
        JOB_NAMESPACE="ci",
    )
    for name, prefix in zip(names, ["WORKLOAD", "RUNNER", "MGMT"], strict=True):
        url = f"https://{name}.test"
        config["contexts"].append(
            dict(name=name, context=dict(user="reader", cluster=name))
        )
        config["clusters"].append(dict(name=name, cluster=dict(server=url)))
        env.update(
            {
                prefix + "_CONTEXT": name,
                prefix + "_SERVER": url,
                prefix + "_UID": name + "-id",
            }
        )
    # Only the local configuration view is real. No API or plugin commands.
    stub = """
 kubectl(){
  local selected="$4"
  if [[ "$*" == *" config view "* ]];then
    case "${FIXTURE:-real}" in
      empty) return 0 ;;
      double) cat view view ;;
      malformed) cat view ;;
      real) command kubectl --kubeconfig lab.json --context "$selected" config view --minify -o json ;;
    esac
  elif [[ "$*" == *" get namespace "* ]];then
    echo "$selected-${UID_SUFFIX:-id}"
  else
    if [[ "$*" == *" apply "* ]]; then cat >/dev/null; fi
    echo "$selected $*" >> operations
  fi
 }
 helm(){ echo synthetic; }
 """
    put("incident-context.sh", code(88, "bash"))
    cases = [
        (83, 1),
        (85, 0),
        (86, 0),
        *((88, i) for i in range(1, 7)),
        (89, 0),
        (90, 0),
    ]
    for n, i in cases:
        cmd = stub + code(n, "bash", i)
        target = (
            "management"
            if n == 86 or (n, i) == (88, 4)
            else "runner" if (n, i) == (88, 2) else "workload"
        )
        e = env if n != 86 else dict(env, EXPECTED_SERVER="https://management.test")
        put("lab.json", json.dumps(config))
        put("operations", "")
        run(cmd, **e)
        calls = Path("operations").read_text().splitlines()
        assert calls and {s.split()[0] for s in calls} == (
            {target, "management"} if n == 90 else {target}
        )
        for call in calls:
            if " label " in call or " apply " in call:
                assert "--dry-run=server" in call
        put("operations", "")
        run(cmd, True, **e, UID_SUFFIX="other")
        assert not Path("operations").read_text()
        if n != 90:
            cfg = json.loads(
                run(
                    f"kubectl --kubeconfig lab.json --context {target} config view --minify -o json"
                )
            )
            put("view", json.dumps(cfg))
            for bad in ["empty", "double"]:
                run(cmd, True, **e, FIXTURE=bad)
                assert not Path("operations").read_text()
            for key in ["users", "contexts"]:
                altered = deepcopy(cfg)
                altered[key] *= 2
                put("view", json.dumps(altered))
                run(cmd, True, **e, FIXTURE="malformed")
                assert not Path("operations").read_text()
        for k, v in [
            ("server", "https://wrong.test"),
            ("insecure-skip-tls-verify", True),
            ("tls-server-name", "other"),
            ("proxy-url", "http://other.test"),
        ]:
            altered = deepcopy(config)
            for c in altered["clusters"]:
                c["cluster"][k] = v
            put("lab.json", json.dumps(altered))
            run(cmd, True, **e)
            assert not Path("operations").read_text()
    put("lab.json", json.dumps(config))
    run(stub + code(88, "bash") + "select_plane unknown", True, **env)
    run(
        stub + code(88, "bash") + """
select_plane management
WORKLOAD_UID=other
if select_plane workload; then exit 1; fi
if declare -p k 2>/dev/null; then exit 1; fi
""",
        **env,
    )
    tf = 'terraform(){ echo "$*"; }\n' + code(85, "bash", 1)
    steps = run(tf).splitlines()
    assert len(steps) == 7
    for provider in ["aws", "azure", "gcp"]:
        assert any(
            "/" + provider + " init -backend=false -lockfile=readonly -input=false" in s
            for s in steps
        )
        assert any("/" + provider + " validate" in s for s in steps)
    print(
        "Local context views, UID checks, simulated incident commands and Terraform arguments passed"
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    folder = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        path = os.environ["PATH"]
        os.environ.clear()
        os.environ.update(PATH=path, HOME=tmp, TMPDIR=tmp, KUBECONFIG="/dev/null")
        placement()
        canary()
        drills()
        identity()
        monitor()
        contexts()
        static(folder)
