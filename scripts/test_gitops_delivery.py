"""Execute trusted Chapter 021–030 fixtures on disposable Linux with Python 3.12, PyYAML, Bash and jq.
Run unprivileged in isolation. Temporary directories do not sandbox lesson code.
No actual Docker, signing, scanner, registry or Kubernetes services are used.
"""

import base64
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import yaml

ROOT = Path(__file__).resolve().parents[1] / "gitops"
counts = Counter()


def examples(n, lang):
    (p,) = ROOT.glob(f"*/{n:03}-*.md")
    return re.findall(r"^```" + lang + r"\n(.*?)^```$", p.read_text(), re.M | re.S)


def run(cmd, category, rc=0, data="", **env):
    r = subprocess.run(
        ["bash", "--noprofile", "--norc", "-ec", cmd],
        input=data,
        cwd=work,
        timeout=15,
        text=True,
        capture_output=True,
        env={
            "PATH": os.environ["PATH"],
            "HOME": str(work),
            "PYTHONDONTWRITEBYTECODE": "1",
            **env,
        },
    )
    if r.returncode != rc:
        raise RuntimeError(
            (cmd[:110], rc, r.returncode, r.stdout[-240:], r.stderr[-600:])
        )
    counts[category] += 1
    return r.stdout


def write(name, body):
    p = work / name
    p.parent.mkdir(exist_ok=True, parents=True)
    p.write_text(body)
    return p


def suites(n):
    py = iter(examples(n, "python"))
    if n != 24:
        write("src/__init__.py", "")
        write("src/server.py", next(py))
        test = write("tests/test_server.py", next(py))
    if n in (24, 25):
        write("policy/__init__.py", "")
        write("policy/evaluate.py", next(py))
        test = write(
            "tests/test_policy.py" if n == 24 else "tests/test_release.py", next(py)
        )
        names = (
            ["release-approved", "release-denied"]
            if n == 24
            else ["approved", "rejected"]
        )
        for name, body in zip(
            ["policy/environments", *["evidence/" + x for x in names]],
            examples(n, "json"),
            strict=True,
        ):
            write(name + ".json", body)
    if n == 25:
        write("scripts/__init__.py", "")
        write("scripts/promotion_plan.py", next(py))
    if n == 27:
        run(
            'python -B -m unittest discover -s tests -v 2>result && grep -q "Ran 3 tests" result && grep -qx OK result',
            "local suite",
        )
        return
    pipeline = next(yaml.safe_load(s) for s in examples(n, "yaml") if "script:" in s)
    for job in pipeline.values():
        if isinstance(job, dict) and "script" in job:
            cmd = "\n".join(job["script"])
            if "kubeconform" in cmd:
                continue
            run(cmd, "script jobs")
            if "testsRun" in cmd:
                gate = cmd
    if n == 25:
        plan = json.loads((work / "promotion-plan.json").read_text())
        assert [v["namespace"] for v in plan["environments"]] == [
            "demo-dev",
            "demo-test",
            "demo-staging",
            "demo-prod",
        ]
        assert all(v["image"] == plan["image"] for v in plan["environments"])
        run("python -m scripts.promotion_plan evidence/rejected.json", "bad plan", 1)
    original = test.read_text()
    for change in ["    def removed_", "    @unittest.skip('fixture')\n    def test_"]:
        test.write_text(original.replace("    def test_", change, 1))
        run(gate, "suite rejection", 1)
    test.write_text(original)


def scan():
    write("scripts/evaluate_scan.py", examples(22, "python")[0])
    clean, bad = map(json.loads, examples(22, "json"))
    for report, code in [
        (clean, 0),
        (bad, 1),
        (dict(clean, SchemaVersion=2.0), 2),
        (dict(clean, Results=[]), 2),
        (dict(clean, ArtifactName="wrong"), 2),
        (dict(clean, Results=[dict(clean["Results"][0], Packages=[])]), 2),
    ]:
        write("r", json.dumps(report))
        run(
            "python scripts/evaluate_scan.py r demo-app:fixture", "report verdict", code
        )
    write("r", '{"SchemaVersion":2,' + json.dumps(clean)[1:])
    run("python scripts/evaluate_scan.py r demo-app:fixture", "report verdict", 2)
    cmd = yaml.safe_load(examples(22, "yaml")[0])["image_scan"]["script"][0]
    repo = "registry.example.org/team/app"
    for i, (name, ref, file) in enumerate(
        [
            (repo, repo + "@sha256:" + "a" * 64, ""),
            (repo, repo + ":latest", ""),
            ("group/project", "group/project@sha256:" + "a" * 64, ""),
            (repo, repo + "@sha256:" + "a" * 64, ".trivyignore"),
            (repo, repo + "@sha256:" + "a" * 64, "trivy.yaml"),
        ]
    ):
        (work / str(i)).mkdir()
        if file:
            write(f"{i}/{file}", "untrusted")
        run(
            f"cd {i}\ntrivy() {{ exit 77; }}\n" + cmd,
            "scanner preflight",
            [77, 1, 1, 2, 2][i],
            TARGET_IMAGE_REF=ref,
            APPROVED_REPO=name,
        )


def statements():
    repo = "registry.example.org/team/demo"
    digest = "a" * 64
    pred = json.loads(examples(23, "json")[0])
    write("training-provenance.json", json.dumps(pred))
    st = {
        "_type": "https://in-toto.io/Statement/v1",
        "predicateType": "https://example.com/training/provenance/v1",
        "predicate": pred,
        "subject": [{"name": repo, "digest": {"sha256": digest}}],
    }
    cmd = next(x for x in examples(23, "bash") if "jq -es" in x)
    cmd = cmd[cmd.index("jq -es") :]
    for i, obj in enumerate(
        [
            st,
            dict(st, predicate={}),
            dict(st, subject=[]),
            dict(st, predicateType="wrong"),
            dict(st, subject=[{"name": "wrong", "digest": {"sha256": digest}}]),
            dict(st, subject=[{"name": repo, "digest": {"sha256": "b" * 64}}]),
            st,
        ]
    ):
        envelope = {
            "payloadType": "application/vnd.in-toto+json",
            "payload": base64.b64encode(json.dumps(obj).encode()).decode(),
        }
        write(
            "verified-envelopes.json",
            (json.dumps(envelope) + "\n") * (2 if i == 6 else 1),
        )
        run(
            cmd,
            "synthetic statement",
            int(i > 0),
            IMAGE_REPO=repo,
            IMAGE_DIGEST="sha256:" + digest,
        )


def manifests(n):
    docs = [
        obj
        for s in examples(n, "yaml")
        for obj in yaml.safe_load_all(s)
        if isinstance(obj, dict) and "kind" in obj
    ]
    objects = {o["kind"]: o for o in docs}
    dep = objects["Deployment"]["spec"]
    template = dep["template"]
    pod = template["spec"]
    labels = template["metadata"]["labels"]
    service = objects["Service"]["spec"]
    c = pod["containers"][0]
    assert service["selector"] == dep["selector"]["matchLabels"] == labels
    assert (
        service["ports"][0]["port"] == 80
        and service["ports"][0]["targetPort"] == c["ports"][0]["name"]
        and c["ports"][0]["containerPort"] == 8080
    )
    assert (
        pod["automountServiceAccountToken"] is False
        and c["securityContext"]["readOnlyRootFilesystem"]
    )
    if n in (27, 30):
        assert (
            pod["serviceAccountName"] == objects["ServiceAccount"]["metadata"]["name"]
        )
        assert (
            c["envFrom"][0]["configMapRef"]["name"]
            == objects["ConfigMap"]["metadata"]["name"]
        )
    if n in (29, 30):
        assert (
            objects["HorizontalPodAutoscaler"]["spec"]["scaleTargetRef"]["name"]
            == objects["Deployment"]["metadata"]["name"]
            and c["resources"]["requests"]["cpu"]
        )
        assert objects["PodDisruptionBudget"]["spec"]["selector"] == dep["selector"]
    counts["manifest sets"] += 1
    cmd = next(x for x in examples(n, "bash") if "verify_context ||" in x)
    cmd = cmd[: cmd.index("verify_context ||")]
    stub = """
kubectl() {
  case "$*" in
    "config get-contexts") return 0 ;;
    *"config view"*) echo "$server" ;;
    *) echo invoked > marker ;;
  esac
}
"""
    for server, after, confirm, expect in [
        ("https://lab", "https://lab", "lab", True),
        ("https://lab", "https://other", "lab", False),
        ("http://lab", "http://lab", "lab", False),
        ("https://lab", "https://lab", "other", False),
    ]:
        marker = work / "marker"
        marker.unlink(missing_ok=True)
        run(
            stub + cmd + "verify_context || true\nserver=$after\nlab get pods || true",
            "context cases",
            data=f"lab\n{confirm}\n",
            server=server,
            after=after,
        )
        assert marker.exists() == expect


def rollout():
    old = "registry.example.org/team/demo@sha256:" + "a" * 64
    new = old[:-64] + "b" * 64
    valid = next(s for s in examples(29, "bash") if s.startswith("valid_ref()")).split(
        "create_lab()"
    )[0]
    change = next(s for s in examples(29, "bash") if s.startswith("change_image()"))
    stub = """
lab() {
 case "$*" in
 "get deployment demo-app -o json") echo "$live" ;;
 "patch "*)
    printf '%s' "$6" > patch.json
    if [[ "$#" == 7 ]]; then
      [[ "$7" == --dry-run=server && "$revision" != dry-denied ]] || return 8
    elif [[ "$#" == 6 ]]; then
      touch attempted
      jq -e --arg v "$revision" '.[0].value == $v' patch.json >/dev/null || return 9
      touch changed
    fi ;;
 "get deployment demo-app -o jsonpath="*) echo "$observed" ;;
 esac
}
"""
    for candidate, image, rev, observed, rc in [
        (new, old, "7", new, 0),
        (new, old, "8", new, 1),
        (new, new, "7", new, 1),
        (new, old, "dry-denied", new, 1),
        (old, old, "7", new, 1),
        (new.replace("team", "other"), old, "7", new, 1),
        (new, old, "7", old, 1),
    ]:
        state = {
            "metadata": {"resourceVersion": "7"},
            "spec": {
                "template": {
                    "spec": {"containers": [{"name": "demo-app", "image": image}]}
                }
            },
        }
        attempted = work / "attempted"
        attempted.unlink(missing_ok=True)
        marker = work / "changed"
        marker.unlink(missing_ok=True)
        run(
            valid + stub + change,
            "rollout cases",
            rc,
            candidate + "\n",
            live=json.dumps(state),
            original=old,
            revision=rev,
            observed=observed,
        )
        assert attempted.exists() == (candidate == new and image == old and rev != "dry-denied")
        assert marker.exists() == (observed == old or rc == 0)
        if not rc:
            path = "/spec/template/spec/containers/0/image"
            assert json.loads((work / "patch.json").read_text()) == [
                {"op": "test", "path": "/metadata/resourceVersion", "value": "7"},
                {"op": "test", "path": path, "value": old},
                {"op": "replace", "path": path, "value": new},
            ]


def build_flow():
    cmd = "\n".join(examples(21, "bash")[2:])
    stub = r"""
git() {
 case "$1" in
  status) echo -n "$dirty" ;;
  rev-parse) echo aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa ;;
  *) return 2 ;;
 esac
}
curl() {
  local output=
  while (( $# )); do
    case "$1" in
      --output) output=$2; shift ;;
    esac
    shift
  done
  [[ "$output" == "$work/health.json" ]] || return 2
  printf '%s' "$body" > "$output"
  printf '%s' "$http_code"
}
docker() {
 case "$*" in
  "image inspect "*Config.User*) echo 65532:65532 ;;
  "image inspect "*@*) echo "$pulled" ;;
  "image inspect "*) echo local-id ;;
  "inspect "*) echo "$config" ;;
  "run "*) echo demo ;;
  "login "*) test "$(cat)" = synthetic ;;
  "push "*) echo "digest: $receipt size: 300" ;;
  "buildx "*) echo "Digest: $remote" ;;
  "build "*|"exec "*|"logs "*|"stop "*|"tag "*|"logout "*|"pull "*) return 0 ;;
  *) return 3 ;;
 esac
}
"""
    repo = "registry.example.org:5001/group/project"
    sha = "sha256:" + "d" * 64
    good = {
        "ReadonlyRootfs": True,
        "CapDrop": ["ALL"],
        "SecurityOpt": ["no-new-privileges=true"],
    }
    env = dict(
        body='{"status":"ok"}', http_code="200",
        dirty="", config=json.dumps(good), receipt=sha, remote=sha, pulled="local-id"
    )
    for i, changes in enumerate(
        [
            {},
            dict(dirty="!! ignored"),
            dict(http_code="302"),
            dict(body='{"status":"ok","status":"ok"}'),
            dict(body='{"status":"ok"}' + " " * 4096),
            dict(target="registry.example.org:65536/group/project"),
            dict(config=json.dumps(dict(good, ReadonlyRootfs=False))),
            dict(config=json.dumps(dict(good, CapDrop=[]))),
            dict(config=json.dumps(dict(good, SecurityOpt=[]))),
            dict(receipt="invalid"),
            dict(remote="sha256:" + "e" * 64),
            dict(pulled="other"),
            dict(target="group/project"),
            dict(target="https://registry.example.org/group/project"),
        ]
    ):
        name = changes.pop("target", repo)
        out = run(
            stub + cmd,
            "mock build flow",
            int(i != 0),
            f"{name}\n{name}\nuser\nsynthetic\n",
            **(env | changes),
        )
        assert ("Verified training reference:" in out) == (i == 0)


def network(n):
    script = examples(n, "python")[0]
    if n == 30:
        write("server.py", script)
        write(
            "stop.py",
            """import socket, subprocess,sys,time
with socket.socket() as probe:
 probe.bind(("127.0.0.1",0))
 addr=probe.getsockname()
with subprocess.Popen([sys.executable,"-c",f"import server; server.main({addr!r})"]) as p:
 try:
  for i in range(100):
   try:
    conn=socket.create_connection(addr,timeout=3)
    break
   except ConnectionRefusedError: time.sleep(.02)
  else: raise RuntimeError("server unavailable")
  with conn:
   conn.sendall(b"GET /healthz HTTP/1.0\\r\\nHost: localhost\\r\\n")
   time.sleep(.3)
   p.terminate()
   time.sleep(.3)
   assert p.poll() is None
   conn.sendall(b"\\r\\n")
   data=conn.makefile("rb").read()
   assert b"200 OK" in data and b'"status": "ok"' in data
   assert p.wait(4)==0
 finally:
  if p.poll() is None: p.kill()
""",
        )
        run("python stop.py", "loopback SIGTERM")
        return
    write("observe.py", script)
    write(
        "simulate.py",
        """import os,sys,runpy
from unittest.mock import patch,MagicMock
mode=os.environ["mode"]
r=MagicMock()
r.status=503 if mode=="server" else 200
r.read.return_value={"bad":b"{}","large":b'{"status":"ok"}'+b" "*4082}.get(mode,b'{"status":"ok"}')
ip="192.0.2.2" if mode=="dns" else "192.0.2.1"
with patch("socket.getaddrinfo",return_value=[(0,0,0,"",(ip,80))]), patch("http.client.HTTPConnection") as client:
 client.return_value.getresponse.return_value=r
 runpy.run_path("observe.py",run_name="__main__")
""",
    )
    args = """ '["192.0.2.1"]' cluster.local""" if n == 28 else " 1"
    for mode in ["good", "bad", "large", "server"] + (["dns"] if n == 28 else []):
        out = run(
            "python simulate.py" + args,
            "network fixtures",
            int(mode != "good"),
            mode=mode,
        )
        if n == 29:
            result = json.loads(out)
            assert result["http_5xx"] == int(mode == "server")
            assert (result["success_p95_ms"] is None) == (mode != "good")


if __name__ == "__main__":
    if not __debug__ or os.geteuid() == 0:
        raise SystemExit("Use a non-root account and enable assertions")
    for n in range(21, 31):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            if n in (21, 24, 25, 27, 30):
                suites(n)
            if n == 21:
                build_flow()
            if n == 29:
                rollout()
            if n == 22:
                scan()
            if n == 23:
                statements()
            if n >= 26:
                manifests(n)
            if n >= 28:
                network(n)
    print(dict(counts))
