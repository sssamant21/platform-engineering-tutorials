"""Local decision comparison. Only synthetic, nonsecret fixtures go to the CLIs."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json, subprocess
from staging import decision, ARTIFACT, allowed

ROOT = Path(__file__).resolve().parent


def cases():
    base = json.loads(ARTIFACT.read_bytes())
    yield "baseline", base, True
    yield "read and no-op", dict(base, actions=[["read"], ["no-op"]]), True
    for k in base:
        yield "missing " + k, {a: b for a, b in base.items() if a != k}, False
    for k in ("source_signed", "plan_digest_verified", "state_encrypted"):
        for v in (False, 1, "true"):
            yield f"{k}={v}", dict(base, **{k: v}), False
    for n in (1, -1, False, "0"):
        yield "count " + str(n), dict(base, destructive_changes=n), False
    for actions in (
        [],
        {},
        "update",
        [["delete"]],
        [["create", "delete"]],
        [["delete", "create"]],
        [["update"], ["forget"]],
        [[]],
        [["unknown"]],
    ):
        yield str(actions), dict(base, actions=actions), False
    yield "extra", dict(base, bypass=True), False
    yield "target", dict(base, environment="production"), False
    yield "wrong root", [], False


def check(case):
    name, x, want = case
    raw = json.dumps(x)

    def run(args):
        return subprocess.run(
            args, input=raw, text=True, capture_output=True, cwd=ROOT, timeout=30
        )

    opa = run(
        [
            "opa",
            "eval",
            "--fail",
            "--format=json",
            "--stdin-input",
            "-d",
            "examples/guardrails.rego",
            "data.iac.security.allow",
        ]
    )
    sen = run(
        [
            "sentinel",
            "apply",
            "-timeout=5s",
            "-param",
            "candidate=" + raw,
            "examples/staging.sentinel",
        ]
    )
    if (
        allowed(x) is not want
        or opa.returncode != 0
        or decision(opa.stdout) is not want
        or sen.returncode != int(not want)
    ):
        raise RuntimeError(
            (
                name,
                want,
                allowed(x),
                opa.returncode,
                opa.stdout,
                opa.stderr,
                sen.returncode,
                sen.stdout,
                sen.stderr,
            )
        )


if __name__ == "__main__":
    tests = list(cases())
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(check, tests))
    print(
        f"{len(tests)} decisions matched expected results in Python, OPA and Sentinel"
    )
