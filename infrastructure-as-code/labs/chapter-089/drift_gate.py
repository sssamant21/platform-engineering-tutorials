"""Offline self-declared drift assurance; no native cloud access."""

import json, hashlib, sys
import audit_chain, risk_engine
from pathlib import Path

TARGET = {
    "environment": "offline-drift-lab",
    "repository": "sssamant21/platform-engineering-tutorials",
    "cloud_account": "offline",
    "kube_context": "offline-kind",
    "source_commit": "0123456789abcdef0123456789abcdef01234567",
    "policy_version": "v1",
}
CONTROLS = [
    "source_approved",
    "protected_branch",
    "artifact_digest_verified",
    "exact_cloud_target",
    "least_privilege_readonly",
    "observation_fresh",
    "inventory_complete",
    "terraform_refresh_reviewed",
    "opentofu_plan_reviewed",
    "pulumi_drift_checked",
    "cloudformation_drift_checked",
    "bicep_whatif_checked",
    "aws_config_enabled",
    "azure_policy_enabled",
    "gcp_org_policy_enabled",
    "kubernetes_admission_enforced",
    "gitops_revision_verified",
    "opa_enforced",
    "sentinel_enforced",
    "audit_logs_enabled",
    "evidence_hash_verified",
    "exceptions_unexpired",
    "exception_approver_independent",
    "no_auto_destroy",
    "dbre_approved",
    "backup_verified",
    "restore_rehearsed",
    "rpo_accepted",
    "rto_accepted",
    "slo_healthy",
]
LIMITS = {
    "max_critical_findings": 0,
    "max_observation_age_minutes": 15,
    "max_exception_age_days": 30,
    "max_rpo_minutes": 15,
    "max_rto_minutes": 60,
}
HEAD = "a816c6d253b9b3fceaabfd8eea2cd1ac3b675f409b3ad8c89b3e2b57c11045c2"
ARTIFACT = "sha256:87be36e1ffcdac0619f2ae5abac12f58328417ff9ac0c4ff832dfe6088d8ccd6"

ROOT = Path(__file__).parent / "fixtures"
POLICY = dict(
    schema_version=1,
    target=TARGET,
    required_controls=CONTROLS,
    require_exact_controls=True,
    **LIMITS
)
FIELDS = (
    set(TARGET)
    | {"schema_version", "ticket", "artifact_digest", "controls"}
    | {k[4:] for k in LIMITS}
)


def unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError("duplicate field")
        obj[k] = v
    return obj


def reject(value):
    raise ValueError("noninteger")


def read(raw):
    return json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=unique,
        parse_float=reject,
        parse_constant=reject,
    )


def inspect(e, root, now):
    if type(now) is not int or now < 0:
        return ["invalid clock"]
    raw = (root / "desired.json").read_bytes()
    if (
        "sha256:" + hashlib.sha256(raw).hexdigest() != ARTIFACT
        or e["artifact_digest"] != ARTIFACT
    ):
        return ["baseline mismatch"]
    desired = read(raw)["database"]
    obs = read((root / "observed.json").read_bytes())
    risk = read((root / "risk-safe.json").read_bytes())
    events = read((root / "audit.json").read_bytes())
    if (
        not isinstance(obs, dict)
        or set(obs) != {"database", "complete", "minute", "account"}
        or obs["complete"] is not True
        or obs["account"] != e["cloud_account"]
    ):
        return ["inventory unknown"]
    if (
        type(obs["minute"]) is not int
        or not 0 <= now - obs["minute"] <= 15
        or now - obs["minute"] != e["observation_age_minutes"]
    ):
        return ["observation time invalid"]
    changes = risk_engine.compare(desired, obs["database"])
    if changes:
        return ["drift or unknown inventory: " + ",".join(changes)]
    errors, score = risk_engine.assess(risk)
    if (
        errors
        or score >= 70
        or risk["destructive"]
        or not risk["approved"]
        or risk["exposure"] != obs["database"]["exposure"]
    ):
        return ["risk review required"]
    if audit_chain.assess(events, expected_head=HEAD, expected_count=2):
        return ["invalid audit trail"]
    if events[0]["payload"]["artifact"] != ARTIFACT or events[1]["payload"] != dict(
        event="observed",
        observation=audit_chain.digest(obs),
        risk=audit_chain.digest(risk),
        score=score,
    ):
        return ["audit subject mismatch"]
    return []


def validate(e, p, *, root=ROOT, now=1000):
    if not isinstance(e, dict) or not isinstance(p, dict):
        return ["invalid documents"]
    if (
        p != POLICY
        or p["require_exact_controls"] is not True
        or any(type(p[k]) is not int for k in ["schema_version", *LIMITS])
    ):
        return ["policy baseline mismatch"]
    if (
        set(e) != FIELDS
        or type(e["schema_version"]) is not int
        or e["schema_version"] != 1
    ):
        return ["schema mismatch"]
    errors = []
    for k, v in TARGET.items():
        if e[k] != v:
            errors.append("target mismatch " + k)
    if e["ticket"] != "CHG-089-LAB":
        errors.append("ticket mismatch")
    try:
        errors += inspect(e, root, now)
    except (ValueError, OSError, KeyError, RecursionError):
        errors.append("missing or invalid evidence")
    for k, limit in LIMITS.items():
        key = k[4:]
        v = e.get(key)
        if type(v) is not int or not 0 <= v <= limit:
            errors.append(key + " exceeded/invalid")
    c = e.get("controls")
    if not isinstance(c, dict):
        c = {}
    if set(c) != set(CONTROLS):
        errors.append("control set mismatch")
    for k in CONTROLS:
        if c.get(k) is not True:
            errors.append("missing control " + k)
    return errors


def main():
    if len(sys.argv) != 3:
        return 2
    try:
        e, p = [read(Path(x).read_bytes()) for x in sys.argv[1:]]
    except (OSError, ValueError, RecursionError) as exc:
        print("INVALID", type(exc).__name__)
        return 2
    errors = validate(e, p)
    for err in errors:
        print("REJECT", err)
    if not errors:
        print("PASS: synthetic drift evidence only")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
