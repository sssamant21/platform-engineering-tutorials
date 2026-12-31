"""Local Ansible rehearsal and Kubernetes schema checks. No API server."""

import copy, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
import yaml
import kubernetes_validate as kv

ROOT = Path(__file__).resolve().parent


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def manifest(doc, digest):
    kv.validate(doc, desired_version="1.35.0", strict=True)
    check(
        doc["kind"] == "Deployment" and doc["metadata"]["namespace"] == "iac-lab",
        "namespace",
    )
    spec = doc["spec"]
    check(doc["metadata"]["name"] == "iac-ch079-example"
          and spec.get("replicas") == 2 and spec.get("minReadySeconds") == 5
          and spec.get("progressDeadlineSeconds") == 180
          and spec["strategy"].get("type") == "RollingUpdate", "rollout contract")
    labels = spec["template"]["metadata"]["labels"]
    check(
        spec["selector"] == {"matchLabels": labels} and labels == {"app": "iac-ch079"},
        "selector",
    )
    check(
        spec["strategy"]["rollingUpdate"] == {"maxUnavailable": 0, "maxSurge": 1},
        "strategy",
    )
    pod = spec["template"]["spec"]
    check(
        pod["automountServiceAccountToken"] is False
        and pod["securityContext"]["runAsNonRoot"] is True
        and pod["securityContext"].get("runAsUser") == 65532
        and pod["securityContext"].get("seccompProfile") == {"type": "RuntimeDefault"}
        and not any(pod.get(k) for k in ("hostNetwork", "hostPID", "hostIPC", "initContainers")),
        "pod settings",
    )
    containers = pod["containers"]
    check(
        len(containers) == 1
        and containers[0]["image"] == "registry.k8s.io/pause@" + digest,
        "image",
    )
    sc = containers[0]["securityContext"]
    check(
        sc["allowPrivilegeEscalation"] is False
        and sc.get("privileged", False) is False
        and sc.get("readOnlyRootFilesystem") is True
        and sc["capabilities"] == {"drop": ["ALL"]},
        "container settings",
    )


def check_k8s():
    doc = yaml.safe_load((ROOT / "examples/deployment.yaml").read_text())
    digest = json.loads((ROOT / "fixtures/safe.json").read_text())["image_digest"]
    manifest(doc, digest)
    for keys, value, expected in [
        (("spec", "replicas"), 0, RuntimeError),
        (("spec", "template", "spec", "hostNetwork"), True, RuntimeError),
        (("spec", "template", "spec", "securityContext", "runAsUser"), 0, RuntimeError),
        (("spec", "template", "spec", "securityContext", "seccompProfile", "type"), "Unconfined", RuntimeError),
        (("spec", "template", "spec", "containers", 0, "securityContext", "privileged"), True, RuntimeError),
        (("spec", "template", "spec", "containers", 0, "securityContext", "readOnlyRootFilesystem"), False, RuntimeError),
        (("spec", "template", "spec", "containers", 0, "securityContext", "capabilities", "add"), ["SYS_ADMIN"], RuntimeError),
        (("spec", "unexpected"), 1, kv.ValidationError),
        (("metadata", "namespace"), "prod", RuntimeError),
        (("spec", "template", "metadata", "labels", "app"), "wrong", RuntimeError),
        (
            ("spec", "template", "spec", "containers", 0, "image"),
            "example:latest",
            RuntimeError,
        ),
        (("spec", "strategy", "rollingUpdate", "maxUnavailable"), 2, RuntimeError),
    ]:
        bad = copy.deepcopy(doc)
        node = bad
        for k in keys[:-1]:
            node = node[k]
        node[keys[-1]] = value
        try:
            manifest(bad, digest)
        except expected:
            continue
        raise RuntimeError("invalid manifest accepted")
    print("PASS Kubernetes 1.35 strict schema and twelve negative cases", flush=True)


def ansible(work):
    play = work / "playbook.yml"
    shutil.copyfile(ROOT / "examples/playbook.yml", play)
    marker = work / "release.txt"
    (work / "ansible.cfg").write_text("[defaults]\n")
    env = dict(
        HOME=str(work),
        CH079_WORK=str(work),
        PATH=str(Path(sys.prefix) / "bin") + ":/usr/bin:/bin",
        ANSIBLE_CONFIG=str(work / "ansible.cfg"),
        ANSIBLE_NOCOLOR="1",
        LANG="C.UTF-8",
        PYTHONDONTWRITEBYTECODE="1",
    )

    def run(*flags, target="lab", changed=None):
        cmd = [
            str(Path(sys.prefix) / "bin/ansible-playbook"),
            "-i",
            "localhost,",
            "-c",
            "local",
            "--limit",
            "localhost",
            "-e",
            "ansible_python_interpreter=" + sys.executable,
            "-e",
            "release_environment=" + target,
            *flags,
            str(play),
        ]
        result = subprocess.run(
            cmd, env=env, cwd=work, capture_output=True, text=True, timeout=60
        )
        if target != "lab":
            check(
                result.returncode == 2
                and "release_environment" in result.stdout
                and not marker.exists(),
                "wrong target rejection",
            )
            return
        check(result.returncode == 0, result.stderr[-350:] + result.stdout[-450:])
        if changed is not None:
            check(
                re.search(
                    r"localhost\s+:\s+ok=2\s+changed="
                    + str(changed)
                    + r"\s+unreachable=0\s+failed=0",
                    result.stdout,
                ),
                result.stdout[-350:],
            )

    run("--syntax-check")
    run("--check", target="prod")
    run("--check", "--diff", changed=1)
    check(not marker.exists(), "check mode wrote marker")
    run(changed=1)
    stamp = marker.stat().st_mtime_ns
    run(changed=0)
    run("--check", changed=0)
    check(
        marker.read_bytes() == b"chapter079 lab\n"
        and marker.stat().st_mode & 0o777 == 0o600
        and marker.stat().st_mtime_ns == stamp,
        "marker changed",
    )
    print("PASS local syntax, wrong environment denial, check mode, apply and repeat")


if __name__ == "__main__":
    check_k8s()
    with tempfile.TemporaryDirectory(prefix="ch079-") as tmp:
        ansible(Path(tmp).resolve())
