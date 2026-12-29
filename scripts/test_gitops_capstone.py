"""Offline checks for trusted Chapters 091–100 in an isolated Linux checkout.
Run with a reviewed CRD folder. Executes trusted lesson code. No real credentials.
"""

from collections import Counter
from copy import deepcopy
from pathlib import Path
import ast, json, os, re, shutil, subprocess, sys, tempfile, time
import yaml, promql_parser, hcl2
from check_gitops_examples import ROOT, blocks, load_crds, kv
from test_gitops_helm import put, run

paths = {n: next(ROOT.glob(f"*/{n:03}-*.md")) for n in range(91, 101)}


def code(n, lang, i=0):
    return [s for _, l, s in blocks(paths[n]) if l == lang][i]


def docs(n, i):
    return list(yaml.safe_load_all(code(n, "yaml", i)))


def obj(n, i):
    return docs(n, i)[0]


def lesson(n, i=0):
    ns = {"__name__": "lesson"}
    exec(code(n, "python", i), ns)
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
        raw = p.read_text()
        labs = re.findall(
            r"^#{2,3} (?:\d+\. )?(?:Assessment )?Lab (\d+)", raw, re.M | re.I
        )
        assert list(map(int, labs)) == list(range(1, 19)), (n, labs)
        counts["labs"] += len(labs)
        assert list(map(int, re.findall(r"^## (\d+)\.", raw, re.M))) == list(
            range(1, 1 + len(re.findall(r"^## \d+\.", raw, re.M)))
        )
        assert sum(weights(n)) == 100, n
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
            if lang == "hcl":
                hcl2.loads(s)
            if lang != "yaml" or s.startswith("{{"):
                continue
            for o in yaml.safe_load_all(s):
                counts["documents"] += 1
                if "stages" in o:
                    policy = o["workflow"]["rules"]
                    assert 'CI_COMMIT_REF_PROTECTED == "true"' in policy[0][
                        "if"
                    ] and policy[-1] == {"when": "never"}
                    for job in o.values():
                        if not isinstance(job, dict) or "script" not in job:
                            continue
                        assert job["stage"] in o["stages"]
                        counts["CI jobs"] += 1
                        if job.get("when") == "manual":
                            assert job["allow_failure"] is False
                        for command in job["script"]:
                            subprocess.run(
                                ["bash", "-n"], input=command, text=True, check=True
                            )
                if "kind" in o and "apiVersion" in o:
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


def weights(n):
    raw = re.split(
        r"(?im)^## .*?(?:scorecard|graduation assessment).*?\n", paths[n].read_text()
    )[-1]
    return list(map(int, re.findall(r"^\|[^|]+\| *(\d+) *\|", raw, re.M)))


def helm():
    base = "applications/synthetic-api/chart/"
    digest = "sha256:" + "a" * 64
    sha = "b" * 40
    for i, file in enumerate(["Chart.yaml", "values.yaml", "templates/api.yaml"], 1):
        put(base + file, code(97, "yaml", i))
    validate = obj(97, 0)["validate"]["script"][0]
    put("scripts/verify.py", code(97, "python"))
    run("helm template capstone-lab " + base, True)
    put(
        base + "values.yaml",
        code(97, "yaml", 2).replace("sha256:REPLACE_WITH_VERIFIED_DIGEST", digest),
    )
    run(validate, APPROVED_DIGEST=digest, CI_COMMIT_SHA=sha)
    assert (
        run("\n".join(obj(97, 0)["review_release"]["script"]))
        == f"revision={sha} digest={digest}\n"
    )
    output = Path("lab-output/rendered.yaml").read_text()
    items = list(yaml.safe_load_all(output))
    for o in items:
        kv.validate(o, "1.35.0", strict=True)
    dep, svc = sorted(items, key=lambda o: o["kind"])
    assert dep == yaml.safe_load(
        code(98, "yaml", 0).replace("sha256:REPLACE_WITH_VERIFIED_DIGEST", digest)
    )
    project, app = docs(97, 4)
    app["spec"]["source"]["targetRevision"] = sha
    assert obj(96, 0)["spec"]["sourceRepos"] == project["spec"]["sourceRepos"]
    review = lesson(96)["review"]
    verify = lesson(97)["verify"]
    for p in [obj(96, 0), project]:
        review(p, app, items, sha)
    put("project.yaml", yaml.safe_dump(project))
    put("application.yaml", yaml.safe_dump(app))
    put("rendered.yaml", output)
    put("review.py", code(96, "python"))
    run("python review.py " + sha)
    reject(review, project, app, items + [dep], sha)
    reject(review, project, app, items[:1], sha)
    reject(verify, items, "sha256:" + "f" * 64)
    for k, v in [
        ("syncPolicy", {"automated": {}}),
        ("project", "default"),
        ("sources", []),
        ("destination", dict(namespace="wrong", server="other")),
    ]:
        bad = deepcopy(app)
        bad["spec"][k] = v
        reject(review, project, bad, items, sha)
    for k, v in [
        ("targetRevision", "main"),
        ("helm", {"parameters": []}),
        ("path", "other"),
    ]:
        bad = deepcopy(app)
        bad["spec"]["source"][k] = v
        reject(review, project, bad, items, sha)
    reject(review, project, dict(app, operation={"sync": {}}), items, sha)
    bad = deepcopy(app)
    bad["metadata"]["finalizers"] = ["resources-finalizer.argocd.argoproj.io"]
    reject(review, project, bad, items, sha)
    for change in ["replicas", "hook", "resources", "paused", "pod_annotation"]:
        d = deepcopy(dep)
        if change == "replicas":
            d["spec"]["replicas"] = 0
        elif change == "hook":
            d["metadata"]["annotations"] = {"argocd.argoproj.io/hook": "Skip"}
        elif change == "resources":
            d["spec"]["template"]["spec"]["containers"][0]["resources"] = {}
        elif change == "paused":
            d["spec"]["paused"] = True
        else:
            d["spec"]["template"]["metadata"]["annotations"] = {"extra": "1"}
        reject(verify, [d, svc], digest)
    for change in ["namespace", "probe", "privilege", "exposure", "init", "account"]:
        d, s = deepcopy((dep, svc))
        pod = d["spec"]["template"]["spec"]
        api = pod["containers"][0]
        if change == "namespace":
            del d["metadata"]["namespace"]
            reject(review, project, app, [d, s], sha)
        if change == "probe":
            api["readinessProbe"]["httpGet"]["path"] = "/wrong"
        if change == "privilege":
            api["securityContext"]["privileged"] = True
        if change == "account":
            pod["serviceAccountName"] = "other"
        if change == "init":
            pod["initContainers"] = [api]
        if change == "exposure":
            s["spec"]["externalIPs"] = ["192.0.2.1"]
        reject(verify, [d, s], digest)
    print(
        "Helm lint, render, 2 strict schemas, CI commands, project and negative tests passed"
    )


def check_yaml_inputs():
    for n in [96, 97]:
        loader = lesson(n)["FixtureLoader"]
        assert yaml.load("spec: {replicas: 2}", Loader=loader) == {"spec": {"replicas": 2}}
        for raw in ["spec: {replicas: 0, replicas: 2}", "spec: {}\nspec: {}",
                    "spec: {<<: {replicas: 2}}", "spec: {true: 1}"]:
            reject(yaml.load, raw, Loader=loader)
    digest = "sha256:" + "a" * 64
    dep = yaml.safe_load(code(98, "yaml").replace("sha256:REPLACE_WITH_VERIFIED_DIGEST", digest))
    service = yaml.safe_load(code(97, "yaml", 3).split("---\n")[-1].replace(
        "{{ .Release.Namespace }}", "enterprise-gitops-lab"))
    verify = lesson(97)["verify"]
    verify([dep, service], digest)
    pod = dep["spec"]["template"]["spec"]
    for owner, key in [(pod, "runAsNonRoot"), (pod["containers"][0], "allowPrivilegeEscalation"),
                       (pod["containers"][0], "readOnlyRootFilesystem")]:
        flags = owner["securityContext"]
        old = flags[key]
        flags[key] = int(old)
        reject(verify, [dep, service], digest)
        flags[key] = old


def decisions():
    check_yaml_inputs()
    from itertools import product

    screen = lesson(91)["zone_screen"]
    assert screen({"a": 2, "b": 1}, 2, 60, 100)["a"] == (1, 60, False)
    for peak, ok in [(120, True), (130, False)]:
        assert all(
            x == (2, 120, ok) for x in screen(dict(a=1, b=1, c=1), 2, 60, peak).values()
        )
    for zone in [{"a": 1, "a ": 1}, {None: 1, "a": 1}, {"a": True, "b": 1}, {"a": 1}]:
        reject(screen, zone, 2, 60, 100)
    f = lesson(92)["score_dr"]
    flags = dict(fenced=True, integrity=True, client_ok=True)
    assert f(35760, 36000, 36600, 42300, 44400, **flags) == (240, 6300, 8400, True)
    for gap, db, end in [
        (300, 7200, 9000),
        (301, 7200, 9000),
        (300, 7201, 9000),
        (300, 7200, 9001),
    ]:
        assert f(400 - gap, 400, 500, 400 + db, 400 + end, **flags)[3] == (
            gap == 300 and db == 7200 and end == 9000
        )
    for k in flags:
        assert not f(0, 1, 2, 3, 4, **{**flags, k: 1})[3]
    reject(f, 10, 1, 2, 3, 4, **flags)
    suffix = lesson(93)["missing_suffix"]
    assert suffix(["a", "b", "c"], ["a"]) == ["b", "c"]
    for bad in [[], ["a", "a"], ["a", "c"], ["b", "a"], ["a", "b", "x"], [""]]:
        reject(suffix, ["a", "b", "c"], bad)
    e = lesson(94)
    assert not e["eligible"](dict(e["good"], extra=True), 0, 1)
    assert not e["eligible"](e["good"], False, 1)
    c = lesson(96, 1)["capacity"]
    assert c(1200, 100, 75, 3) == (8, 24) and c(1201, 100, 75, 3) == (9, 27)
    for x in [0, 1, True]:
        reject(c, 100, 100, 75, x)
    incident = lesson(99)
    fn, events, proof = [incident[k] for k in ["assess", "events", "proof"]]
    assert fn(events, proof) == (1140, 120, True)
    for change in [
        dict(fence=events["promotion"]),
        dict(impact="2026-1-1T12:00:00Z"),
        dict(checkpoint=events["first_ok"]),
        dict(extra=""),
    ]:
        reject(fn, dict(events, **change), proof)
    for k in proof:
        assert not fn(events, dict(proof, **{k: 1}))[2]
    assert not fn(events, proof, stability=301)[2]
    assert not fn(events, proof, uncertainty=1)[2]
    later = dict(events, stable="2026-12-28T12:19:01Z")
    assert fn(later, proof, uncertainty=1)[2]
    assert not fn(later, proof, rpo=120, uncertainty=1)[2]
    assert not fn(later, proof, rto=1141, uncertainty=1)[2]
    for field, near in [("impact", "fence"), ("checkpoint", "fence"),
                        ("first_ok", "promotion")]:
        tied = dict(later, **{field: events[near]})
        assert fn(tied, proof)[2]
        assert not fn(tied, proof, uncertainty=1)[2]
    reject(fn, events, proof, uncertainty=-1)
    reject(fn, events, proof, uncertainty=True)
    assert fn(events, proof, rto=1140, rpo=120)[2]
    assert not fn(events, proof, rto=1139)[2] and not fn(events, proof, rpo=119)[2]
    for n in [95, 100]:
        ns = lesson(n)
        assess, gates = ns["assess"], ns["gates"]
        for row in product([True, False], repeat=9):
            score = sum(w for w, flag in zip(weights(n), row, strict=True) if flag)
            if n == 95:
                assert assess(list(row), gates, 1140, 120, 1200, 300) == (
                    score,
                    score >= 90,
                )
            else:
                assert assess(list(row), gates, 0, True) == (
                    score,
                    "PASS" if score >= 90 else "RETEST" if score >= 80 else "REASSESS",
                )
        for k in gates:
            for invalid in [False, 1, None, "yes"]:
                bad = {**gates, k: invalid}
                if n == 95:
                    assert not assess([True] * 9, bad, 1140, 120, 1200, 300)[1]
                else:
                    assert assess([True] * 9, bad, 0, True) == (100, "BLOCKED")
    print(
        "Capacity, ledger, clocks, mandatory gates and 1024 score combinations passed"
    )


def release():
    row = json.loads(code(98, "json"))
    decide = lesson(98)["decide"]

    def result(now=1400, ready_at=995, **kw):
        return decide(dict(row, **kw), row["revision"], row["digest"], now,
                      row["stable_digest"], ready_at)

    assert result(ready_at=1000) == "REVIEW"
    assert result(ready_at=1001) == result(ready_at=True) == "STOP"
    assert result(stable_digest="sha256:" + "d" * 64) == "STOP"
    assert decide(dict(row, stable_digest=row["digest"]), row["revision"],
                  row["digest"], 1400, row["digest"], 995) == "STOP"

    assert result() == "REVIEW" and result(1420) == "REVIEW"
    assert result(1421) == result(1299) == "STOP"
    for k, v in [
        ("transaction", 1),
        ("telemetry", False),
        ("revision", "other"),
        ("digest", "bad"),
        ("start", 1001),
        ("end", True),
    ]:
        assert result(**{k: v}) == "STOP"
    for total, bad, ms, expected in [
        (999, 0, 240, "HOLD"),
        (999, 1, 240, "STOP"),
        (0, 0, 0, "STOP"),
        (1000, 1, 240, "REVIEW"),
        (2000, 3, 240, "STOP"),
        (2000, 2, 241, "STOP"),
        (2000, 2, 0, "STOP"),
    ]:
        assert result(candidate=dict(total=total, bad=bad, p95_ms=ms)) == expected
    put("scripts/canary.py", code(98, "python"))
    now = int(time.time())
    data = json.dumps(dict(row, start=now - 300, end=now))
    for raw in [data, '{"end":1,' + data[1:], code(98, "json")]:
        put("window.json", raw)
        run(
            obj(98, 3)["observe"]["script"][0],
            raw != data,
            CI_COMMIT_SHA=row["revision"],
            APPROVED_DIGEST=row["digest"],
            APPROVED_STABLE_DIGEST=row["stable_digest"],
            ROLLOUT_READY_AT=str(now - 300),
            WINDOW_FILE="window.json",
        )
    rules = obj(98, 2)["groups"][0]["rules"]
    for r in rules[:2]:
        assert 'outcome=~"good|bad"' in r["expr"]
    assert rules[2]["expr"].count("> 0.0144") == 2 and "and on" in rules[2]["expr"]
    if shutil.which("promtool"):
        put("rules.yaml", code(98, "yaml", 2))
        run("promtool check rules rules.yaml")
        burn_cases()
    print("Canary boundaries, freshness, duplicate fields and CLI passed")


def burn_cases():
    # 120 half-minute steps. The last two fixtures breach only one window.
    cases = []
    for bad, good, fires in [
        (0, 100, False), (2, 98, True), (1, 99, False),
        (0, 0, False), (None, 100, False),
        ("0+0x110 2+2x9", 98, False), ("0+2x110 220+0x9", 98, False),
    ]:
        series = []
        for outcome, step in [("good", good), ("bad", bad)]:
            if step is None:
                continue
            series.append({
                "series": 'eligible_requests_total{service="synthetic-api",'
                          'environment="staging",outcome="' + outcome + '"}',
                "values": step if isinstance(step, str) else f"0+{step}x120",
            })
        alert = {
            "exp_labels": dict(service="synthetic-api", environment="staging", severity="page"),
            "exp_annotations": {"summary": "Staging synthetic API is consuming its error budget rapidly"},
        }
        cases.append({
            "interval": "30s", "input_series": series,
            "alert_rule_test": [{"eval_time": "60m", "alertname": "StagingFastBurn",
                                 "exp_alerts": [alert] if fires else []}],
        })
    put("burn-tests.yml", yaml.safe_dump({
        "rule_files": ["rules.yaml"], "evaluation_interval": "30s", "tests": cases,
    }))
    run("promtool test rules burn-tests.yml")
    print("Seven burn alert scenarios passed")



def mirror():
    run("""
 git init -q -b main source
 ssh-keygen -q -t ed25519 -N '' -f release_key
 echo "reviewer $(cat release_key.pub)" > signers
 git -C source -c user.name=Reviewer -c user.email=reviewer@example.invalid -c gpg.format=ssh -c user.signingkey="$PWD/release_key" commit --allow-empty -q -S -m fixture
 """)
    root = Path.cwd()
    tip = run("git -C source rev-parse HEAD").strip()
    env = dict(
        APPROVED_COMMIT=tip,
        LAB_REPO_URL=str(root / "source"),
        MIRROR_DIR=str(root / "mirror"),
    )
    run(code(92, "bash", 2), **env)
    run(code(92, "bash", 2), True, **env)
    fp = run("ssh-keygen -lf release_key.pub").split()[1]
    cmd = "cd mirror\n" + code(95, "bash")
    env = dict(APPROVED_COMMIT=tip, SIGNERS=str(root / "signers"), KEY_FP=fp)
    run(cmd, **env)
    for key, v in [("APPROVED_COMMIT", "f" * 40), ("KEY_FP", "SHA256:other")]:
        run(cmd, True, **{**env, key: v})
    put("signers", "untrusted\n")
    run(cmd, True, **env)
    print(
        "Local mirror, SSH-signed commit, incorrect tip, fingerprint and untrusted signer passed"
    )


def plan():
    root = Path.cwd()
    run("git init -q checkout; mkdir private; ln -s checkout alias")
    stub = """cd checkout
 terraform(){
  echo "$*" >> ../calls
  if [[ "$*" == *"workspace show"* ]];then echo "$SITE";fi
 }
 """
    for path, site in [
        ("private", "lab"),
        (root / "checkout", "lab"),
        (root / "alias", "lab"),
        (root / "private", "prod"),
        (root / "private", "lab"),
    ]:
        ok = path == root / "private" and site == "lab"
        put("calls", "")
        run(stub + code(97, "bash", 2), not ok, PRIVATE_PLAN_DIR=str(path), SITE=site)
        assert (" plan " in Path("calls").read_text()) == ok
    print("Private Terraform directory and workspace fixtures passed")


def contexts():
    # Test the client gates with synthetic output. The fixed inventory path
    # is redirected to a temporary file and no real kubectl command runs.
    put("incident-context.sh", code(88, "bash"))
    put("dr-context.sh", code(92, "bash"))
    put("game-context.sh", code(93, "bash"))
    stub = """
 kubectl(){
  local ctx="$4"
  if [[ "$2" == --context=* ]];then ctx="${2#--context=}";fi
  case "$*" in
  *"config view "*)
   if [[ ${MULTIPLE:-no} == yes ]]; then echo '{}'; fi
   jq -n --arg user "${BOUND_USER:-tester}" --arg ctx "$ctx" --arg host "${HOST:-$ctx}" --arg tls "${BAD_TLS:-false}" '{
    "current-context":$ctx,contexts:[{name:$ctx,context:{cluster:$ctx,user:$user}}],users:[{name:"tester"}],
    clusters:[{name:$ctx,cluster:{server:("https://"+$host),"insecure-skip-tls-verify":($tls=="true")}}]}' ;;
  *"get namespace kube-system "*) echo "$ctx-system" ;;
  *"get namespace "*) echo "${UID_RESULT:-$ctx-ns}" ;;
  *"get configmaps -l "*) echo configmap/dr-marker ;;
  *"get backups.velero.io lab092 "*|*"get restores.velero.io lab092-restore "*)
   jq -n --arg phase "${PHASE:-Completed}" --argjson warns "${WARN:-0}" '{metadata:{uid:"record"},spec:{storageLocation:"default",backupName:"lab092"},status:{phase:$phase,warnings:$warns}}' ;;
  *"get configmap dr-marker --ignore"*) printf '%s' "${PRIOR:-}" ;;
  *"get configmap dr-marker "*) echo "${VALUE:-lab092-v1}" ;;
  *"auth can-i "*) [[ "${DENY:-no}" == no ]] ;;
  *" apply "*) [[ "$*" == *"--dry-run=server"* ]] && echo preview >> audit ;;
  *" create "*) echo create >> audit ;;
  *" get "*|*" top "*) [[ "${FAIL_LIST:-no}" == no ]] ;;
  *) echo "unexpected $*" >&2;return 88 ;;
  esac
 }
 """
    env = dict(
        LAB_CONFIG="fake",
        LAB_CONTEXT="workload",
        LAB_UID="workload-system",
        LAB_NS_UID="workload-ns",
        LAB_SERVER="https://workload",
        WORKLOAD_CONTEXT="workload",
        WORKLOAD_SERVER="https://workload",
        WORKLOAD_UID="workload-system",
        MGMT_CONTEXT="management",
        MGMT_SERVER="https://management",
        MGMT_UID="management-system",
        EXPECTED_SERVER="https://workload",
        EXPECTED_SYSTEM_UID="workload-system",
        EXPECTED_SOURCE_UID="workload-ns",
        EXPECTED_RESTORE_UID="workload-ns",
        EXPECTED_VELERO_UID="workload-ns",
        EXPECTED_BACKUP_UID="record",
        EXPECTED_RESTORE_OBJECT_UID="record",
        PRIMARY_CONFIG="/fake/a",
        DR_CONFIG="/fake/b",
        PRIMARY_SERVER="https://capstone-primary",
        DR_SERVER="https://capstone-secondary",
        PRIMARY_UID="capstone-primary-system",
        DR_UID="capstone-secondary-system",
        PRIMARY_NS_UID="capstone-primary-ns",
        DR_NS_UID="capstone-secondary-ns",
    )
    for n, ids in [
        (91, [0]),
        (92, [1, 3, 4, 5, 6, 8, 9, 10]),
        (93, [i for i in range(1, 15) if i != 3]),
        (99, [0]),
    ]:
        for i in ids:
            run(stub + code(n, "bash", i), **env)
        for bad in [dict(BOUND_USER="wrong"), dict(MULTIPLE="yes")]:
            run(stub + code(n, "bash", ids[0]), True, **env, **bad)
        run(stub + code(n, "bash", ids[0]), True, **env, HOST="other")
        run(stub + code(n, "bash", ids[0]), True, **env, BAD_TLS="true")
    run(stub + """
source ./game-context.sh
game_context management
if BOUND_USER=other game_context workload; then exit 1; fi
if declare -p k 2>/dev/null; then exit 1; fi
""", **env)
    for n, i, ctx in [(94, 1, "dr-staging"), (97, 4, "capstone-lab")]:
        cmd = stub + code(n, "bash", i)
        dry = dict(EXPECTED_SERVER="https://" + ctx, EXPECTED_NS_UID=ctx + "-ns")
        run(cmd, **dry)
        run(cmd, True, **dry, UID_RESULT="other")
        run(cmd, True, **dry, BOUND_USER="wrong")
        run(cmd, True, **dry, MULTIPLE="yes")
        run(cmd, True, **dry, HOST="other")
    for i in [8, 9]:
        for change in [
            dict(PHASE="PartiallyFailed"),
            dict(WARN="1"),
            dict(WARN="false"),
            dict(WARN="null"),
            dict(WARN='"0"'),
            dict(EXPECTED_BACKUP_UID="other", EXPECTED_RESTORE_OBJECT_UID="other"),
            dict(UID_RESULT="recreated"),
        ]:
            run(stub + code(92, "bash", i), True, **{**env, **change})
    run(stub + code(92, "bash", 8), True, **env, PRIOR="collision")
    run(stub + code(92, "bash", 9), True, **env, VALUE="wrong")
    assert Path("audit").read_text().splitlines() == [
        "create",
        "create",
        "preview",
        "preview",
    ]
    cmd = stub + code(94, "bash").replace("/run/dr/inventory", "inventory")
    line = "https://dr-staging dr-staging-system dr-staging-ns dr-staging-ns\n"
    e = dict(CHANGE_ID="CHG-42", RECOVERY_MODE="plan")
    for content in ["", line + line, line.replace("dr-staging-ns", "unknown")]:
        put("inventory", content)
        run(cmd, True, **e)
    put("inventory", line)
    for bad in [
        dict(BOUND_USER="wrong"),
        dict(MULTIPLE="yes"),
        dict(DENY="yes"),
        dict(FAIL_LIST="yes"),
        dict(HOST="other"),
        dict(RECOVERY_MODE="execute"),
        dict(CHANGE_ID="bad"),
    ]:
        run(cmd, True, **{**e, **bad})
    assert not Path("recovery-evidence").exists()
    run(cmd, **e)
    run(cmd, True, **e)
    assert "execution=blocked" in Path("recovery-evidence/access.txt").read_text()
    run(
        "\n".join(obj(94, 0)["dr_plan"]["script"]),
        **e,
        CI_COMMIT_SHA="a" * 40,
        CI_PIPELINE_ID="42",
    )
    assert "No execution authorized" in Path("plan-output/plan.txt").read_text()
    print("Simulated context, Velero, dry run and plan-only checks passed")


def restore():
    stub = """
 psql(){
 case "$*" in
 *"CREATE DATABASE"*) [[ "${EXISTS:-no}" == no ]] ;;
 *"dbname=lab092_source"*) echo '1:100,2:250' ;;
 *"dbname=lab092_restored"*) echo "${AFTER:-1:100,2:250}" ;;
 *) return 88 ;;
 esac
 }
 pg_dump(){ [[ "$*" == *"--format=custom"* ]]; }
 pg_restore(){
  if [[ "$1" == --list ]];then echo contents; return;fi
  [[ "$*" == *"--single-transaction"* ]] && echo restore >> dbcalls
 }
 """
    cmd = stub + code(92, "bash", 7)
    env = dict(
        PGSERVICEFILE="/fake", DR_SCRATCH=str(Path.cwd()), EXPECTED_LEDGER="1:100,2:250"
    )
    run(cmd, **env)
    run(cmd, True, **env, EXISTS="yes")
    run(cmd, True, **env, AFTER="1:100")
    run(cmd, True, **dict(env, EXPECTED_LEDGER="malformed"))
    assert Path("dbcalls").read_text().splitlines() == ["restore", "restore"]
    for n, i, reply in [(92, 11, "west"), (93, 3, "ready")]:
        cmd = 'curl(){ echo "$REPLY"; }\n' + code(n, "bash", i)
        for value in [reply + "|200", reply + "|302", "other|200"]:
            run(
                cmd,
                value != reply + "|200",
                LAB_FQDN="lab.test",
                APPROVED_LAB_HOST="lab.test",
                EXPECTED_REGION="west",
                REPLY=value,
            )
    print("Simulated logical restore, ledger mismatch and HTTPS checks passed")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    folder = Path(sys.argv[1]).resolve()
    paths[88] = next(ROOT.glob("*/088-*.md"))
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
        decisions()
        helm()
        release()
        mirror()
        plan()
        contexts()
        restore()
        del paths[88]
        static(folder)
