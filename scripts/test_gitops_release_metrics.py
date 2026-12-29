"""Evaluate the actual 056–060 rollout queries against synthetic Prometheus counters."""
from pathlib import Path
import re
import subprocess
import tempfile

import yaml
from test_gitops_releases import paths, blocks


def queries():
    for chapter in (56, 57, 58, 60):
        for _, language, source in blocks(paths[chapter]):
            if language != "yaml":
                continue
            for doc in yaml.safe_load_all(source):
                if not isinstance(doc, dict) or doc.get("kind") != "AnalysisTemplate":
                    continue
                for metric in doc["spec"]["metrics"]:
                    query = metric["provider"]["prometheus"]["query"]
                    phases = ["preview", "active"] if "{{args.traffic}}" in query else ["canary"]
                    for phase in phases:
                        yield query.replace("{{args.hash}}", "abc123").replace("{{args.traffic}}", phase)


def sample(series, values):
    return {"series": series, "values": values}


def scenarios(query):
    numerator, denominator = re.findall(r"sum\(increase\(([^\n]+?)\[2m\]", query)
    latency = "duration_seconds_bucket" in numerator
    rising = "0+20x8"
    if latency:
        good = [sample(numerator, rising), sample(denominator, rising)]
        partial = good + [sample(denominator[:-1] + ',instance="new"}', "_ _ _ _ _ _ _ _ 1")]
        bad = [sample(numerator, "0+10x8"), sample(denominator, rising)]
    else:
        status = lambda code: denominator[:-1] + ',status="' + code + '"}'
        good = [sample(status("200"), rising)]
        partial = good + [sample(status("500"), "_ _ _ _ _ _ _ _ 1")]
        bad = [sample(status("200"), "0+10x8"), sample(status("500"), "0+10x8")]
        yield [sample(status("2xx"), rising)], -1
    yield good, 1
    yield bad, 0.5
    yield partial, -1
    yield [], -1
    yield [sample(row["series"], "0+1x8") for row in good], -1
    yield [sample(row["series"], "0+50x4 _ _ _ _") for row in good], -1


if __name__ == "__main__":
    tests = []
    expressions = list(queries())
    for query in expressions:
        for series, value in scenarios(query):
            tests.append(dict(interval="15s", input_series=series, promql_expr_test=[
                dict(expr=query, eval_time="2m", exp_samples=[dict(labels="{}", value=value)])]))
    if len(expressions) != 9 or len(tests) != 61:
        raise ValueError("Review the expected strategy and metric inventory")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "metrics.yaml"
        path.write_text(yaml.safe_dump(dict(evaluation_interval="15s", tests=tests)))
        subprocess.run(["promtool", "test", "rules", str(path)], check=True)
    print(len(expressions), "expressions,", len(tests), "synthetic PromQL checks passed")
