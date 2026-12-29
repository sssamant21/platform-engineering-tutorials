"""Optional offline labs for a trusted checkout. Run on an isolated, credential-free host."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import yaml
from test_gitops_security_eks import bash, blocks, paths


def alerts():
    source, = [s for _, lang, s in blocks(paths[69]) if lang == "yaml" and "EKSNodeNotReady" in s]
    signal = 'kube_node_status_condition{condition="Ready",status="true",node="worker",instance="%s"}'
    cases = [
        ("healthy", ["1+0x8"], "7m", None),
        ("transient", ["1 0 0 0 1 1 1 1"], "6m", None),
        ("pending", ["0+0x8"], "4m", None),
        ("sustained", ["0+0x8"], "5m", "EKSNodeNotReady"),
        ("conflict", ["0+0x8", "1+0x8"], "6m", "EKSNodeNotReady"),
        ("recovered", ["0+0x6 1 1"], "7m", None),
        ("absent", [], "5m", "EKSReadyMetricsMissing"),
        ("missing pending", [], "4m", None),
    ]
    tests = []
    for _, data, when, alert in cases:
        series = [dict(series=signal % i, values=value) for i, value in enumerate(data)]
        checks = []
        for name, labels in [
            ("EKSNodeNotReady", dict(node="worker", severity="warning")),
            ("EKSReadyMetricsMissing", dict(condition="Ready", status="true", severity="warning")),
        ]:
            checks.append(dict(eval_time=when, alertname=name,
                               exp_alerts=[dict(exp_labels=labels)] if name == alert else []))
        tests.append(dict(interval="1m", input_series=series, alert_rule_test=checks))
    with tempfile.TemporaryDirectory() as d:
        Path(d, "alerts.yml").write_text(source)
        Path(d, "cases.yml").write_text(yaml.safe_dump(dict(
            rule_files=["alerts.yml"], evaluation_interval="1m", tests=tests)))
        subprocess.run(["promtool", "check", "rules", "alerts.yml"], cwd=d, check=True)
        subprocess.run(["promtool", "test", "rules", "cases.yml"], cwd=d, check=True)
    print("Eight synthetic alert scenarios passed")


def secrets(root):
    # Use only the offline blocks, discarding all output including recipient identifiers.
    source = "\n".join(bash(62, i) for i in (0, 1, 2, 3, 5, 6, 7))
    if "kubectl " in source or "--fetch-cert" in source:
        raise ValueError("Unexpected live command in offline exercise")
    with tempfile.TemporaryDirectory(dir=root) as d:
        env = dict(HOME=d, PATH=os.environ["PATH"], TMPDIR=d, GIT_CONFIG_NOSYSTEM="1",
                   KUBECONFIG="/dev/null")
        subprocess.run(["bash", "-c", source], cwd=d, env=env, timeout=180,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    print("SOPS recipient changes, rotation, historical read and offline kubeseal recovery passed")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Supply a private ephemeral scratch directory outside Git")
    alerts()
    secrets(Path(sys.argv[1]).resolve(strict=True))
