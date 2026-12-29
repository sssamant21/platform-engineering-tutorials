"""Exercise the fleet alert examples with promtool and synthetic counters."""

from pathlib import Path
import subprocess
import tempfile
import yaml
from test_gitops_reliability import obj

labels = dict(cluster_id="eks-staging", environment="staging", service_name="demo-api")


def metric(name, values, **extra):
    series = (
        name
        + "{"
        + ",".join(f'{k}="{v}"' for k, v in {**labels, **extra}.items())
        + "}"
    )
    return dict(series=series, values=values)


def check(rule, when, fires):
    annotations = {
        k: v.replace("{{ $labels.cluster_id }}", "eks-staging")
        for k, v in rule["annotations"].items()
    }
    alert = dict(exp_labels={**labels, **rule["labels"]}, exp_annotations=annotations)
    return dict(
        eval_time=when, alertname=rule["alert"], exp_alerts=[alert] if fires else []
    )


def case(series, *tests):
    return dict(interval="30s", input_series=series, alert_rule_test=list(tests))


def execute(rules, tests):
    with tempfile.TemporaryDirectory() as d:
        Path(d, "rules.yml").write_text(yaml.safe_dump(rules))
        Path(d, "tests.yml").write_text(
            yaml.safe_dump(
                dict(rule_files=["rules.yml"], evaluation_interval="30s", tests=tests)
            )
        )
        subprocess.run(["promtool", "test", "rules", "tests.yml"], cwd=d, check=True)
    print(
        len(tests),
        "scenarios",
        sum(len(t["alert_rule_test"]) for t in tests),
        "assertions",
    )


def tiers():
    rules = obj(87, 1)
    tests = []
    for rule, (long, short, limit) in zip(
        rules["groups"][0]["rules"],
        [
            ("1h", "5m", 0.0144),
            ("6h", "30m", 0.006),
            ("1d", "2h", 0.003),
            ("3d", "6h", 0.001),
        ],
        strict=True,
    ):
        for a, b, cluster, fires in [
            (0.02, 0.02, "eks-staging", True),
            (limit, 0.02, "eks-staging", False),
            (0.02, limit, "eks-staging", False),
            (0.02, None, "eks-staging", False),
            (0.02, 0.02, "aks-staging", False),
        ]:
            series = [metric("demo_api:bad_fraction:rate" + long, f"{a}+0x4")]
            if b is not None:
                series.append(
                    metric(
                        "demo_api:bad_fraction:rate" + short,
                        f"{b}+0x4",
                        cluster_id=cluster,
                    )
                )
            tests.append(case(series, check(rule, "2m", fires)))
    execute(rules, tests)
    # Exercise actual recordings independently of inter-group ordering.
    merged = obj(87, 0)
    merged["groups"][0]["rules"].extend(rules["groups"][0]["rules"])
    tests = []
    for failed, passed, fires in [
        ("0+2x130", "0+98x130", True),
        ("0+0x130", "0+100x130", False),
        ("0+2x124 0+2x5", "0+98x124 0+98x5", True),
        ("0+0x130", "0+0x130", False),
    ]:
        tests.append(
            case(
                [counter("good", passed), counter("bad", failed)],
                *[check(rule, "65m", fires) for rule in rules["groups"][0]["rules"]],
            )
        )
    execute(merged, tests)


def counter(outcome, data):
    return metric("demo_requests_total", data, outcome=outcome)


def inventory(n):
    rules = obj(n, 3)
    rules = rules.get("spec", rules)
    rule = next(
        r
        for r in rules["groups"][0]["rules"]
        if r.get("alert") == "DemoApiMissingOutcomes"
    )
    expected = metric("demo_slo_expected", "1+0x32")
    good = counter("good", "0+0x32")
    bad = counter("bad", "0+0x32")
    execute(
        rules,
        [
            case(
                [expected, good], check(rule, "4m30s", False), check(rule, "5m", True)
            ),
            case([expected, good, bad], check(rule, "10m", False)),
            case([good], check(rule, "10m", False)),
            case(
                [expected, good, counter("bad", "_ _ _ _ _ _ _ _ _ _ _ _ 0+0x20")],
                check(rule, "6m", True),
                check(rule, "7m", False),
            ),
        ],
    )


def volume():
    rules = obj(86, 3)
    rule = rules["groups"][0]["rules"][1]
    cases = []
    for bad, good, fires in [
        (5, 95, False),
        (6, 94, True),
        (1, 0, False),
        (0, 0, False),
    ]:
        cases.append(
            case(
                [counter("bad", f"0+{bad}x32"), counter("good", f"0+{good}x32")],
                check(rule, "9m", False),
                check(rule, "15m", fires),
            )
        )
    execute(rules, cases)


if __name__ == "__main__":
    tiers()
    inventory(84)
    inventory(90)
    volume()
