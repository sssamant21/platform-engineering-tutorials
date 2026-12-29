"""Run offline Prometheus tests for the chapter rules without cloud credentials."""

from pathlib import Path
import subprocess
import tempfile

import yaml
from test_gitops_cloud import blocks, paths


def alerts(n, scenarios):
    (obj,) = [
        yaml.safe_load(s)
        for _, lang, s in blocks(paths[n])
        if lang == "yaml" and "alert:" in s and "groups:" in s
    ]
    rules = obj.get("spec", obj)
    (group,) = rules["groups"]
    cases = []
    for when, data, expected in scenarios:
        series = []
        for i, values in enumerate(data):
            if n == 74:
                metric = (
                    'kube_deployment_status_replicas_available{namespace="demo-staging",'
                    'deployment="demo-reader",instance="%s"}' % i
                )
            else:
                metric = 'demo_api_requests_total{code="%s"}' % ("200", "500")[i]
            series.append(dict(series=metric, values=values))
        checks = []
        for rule in group["rules"]:
            labels = dict(severity="warning")
            if rule["alert"] == "ReaderMetricAbsent":
                labels.update(namespace="demo-staging", deployment="demo-reader")
            checks.append(
                dict(
                    alertname=rule["alert"],
                    eval_time=when,
                    exp_alerts=(
                        [dict(exp_labels=labels)] if expected == rule["alert"] else []
                    ),
                )
            )
        cases.append(
            dict(
                interval=group["interval"], input_series=series, alert_rule_test=checks
            )
        )
    with tempfile.TemporaryDirectory() as d:
        Path(d, "rules.yml").write_text(yaml.safe_dump(rules))
        Path(d, "cases.yml").write_text(
            yaml.safe_dump(
                dict(
                    rule_files=["rules.yml"],
                    evaluation_interval=group["interval"],
                    tests=cases,
                )
            )
        )
        for args in [("check", "rules", "rules.yml"), ("test", "rules", "cases.yml")]:
            subprocess.run(["promtool", *args], cwd=d, check=True)
    print(n, len(cases), "scenarios passed")


if __name__ == "__main__":
    alerts(
        74,
        [
            ("6m", ["2+0x8"], None),
            ("4m", ["1+0x8"], None),
            ("5m", ["1+0x8"], "ReaderUnavailable"),
            ("6m", ["1+0x8", "2+0x8"], "ReaderUnavailable"),
            ("6m", ["1+0x5 2 2"], None),
            ("4m", [], None),
            ("5m", [], "ReaderMetricAbsent"),
        ],
    )
    alerts(
        79,
        [
            ("6m", ["0+99x16", "0+1x16"], None),
            ("6m", ["0+98x16", "0+2x16"], "DemoApiHighErrorRatio"),
            ("2m", ["0+98x16", "0+2x16"], None),
            ("6m", ["0+1x16", "0+1x16"], None),
            ("6m", ["0+0x16", "0+0x16"], None),
            ("6m", ["0+100x16"], None),
            ("1m30s", [], None),
            ("2m", [], "DemoApiMetricsMissing"),
            ("11m30s", ["0"], None),
            ("12m30s", ["0"], "DemoApiMetricsMissing"),
        ],
    )
