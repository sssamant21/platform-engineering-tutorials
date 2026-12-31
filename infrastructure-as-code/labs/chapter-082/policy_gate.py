"""Offline policy evidence simulator; NOT OPA/Sentinel or real cloud enforcement."""

import json, hashlib, sys
from exceptions import assess
from staging import ARTIFACT, allowed
from pathlib import Path

TARGET = {
    "environment": "lab",
    "aws_account": "offline",
    "azure_subscription": "offline",
    "gcp_project": "offline",
    "kube_context": "offline-kind",
    "policy_version": "v1.0.0",
}
CONTROLS = [
    "signed_source",
    "pinned_providers",
    "artifact_verified",
    "oidc_scoped",
    "least_privilege",
    "state_encrypted",
    "state_versioned",
    "state_lock",
    "secrets_redacted",
    "policy_bundle_verified",
    "policy_enforced",
    "cloud_guardrails",
    "k8s_admission",
    "gitops_owner_verified",
    "dbre_approved",
    "backup_verified",
    "restore_rehearsed",
    "slo_healthy",
    "audit_immutable",
]


def unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError("duplicate key")
        obj[k] = v
    return obj


def reject_number(value):
    raise ValueError("non-integer number")


def read(raw):
    return json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=unique,
        parse_constant=reject_number,
        parse_float=reject_number,
    )


BASELINE = dict(
    schema_version=1,
    target=TARGET,
    required_controls=CONTROLS,
    max_destroy=0,
    max_replace=0,
    require_exact_controls=True,
)
FIELDS = set(TARGET) | {
    "schema_version",
    "ticket",
    "artifact_digest",
    "destroy_count",
    "replace_count",
    "controls",
    "exceptions",
}


def validate(e, p, *, artifact=ARTIFACT):
    if not isinstance(e, dict) or not isinstance(p, dict):
        return ["invalid documents"]
    if (
        p != BASELINE
        or p["require_exact_controls"] is not True
        or any(
            type(p[k]) is not int
            for k in ("schema_version", "max_destroy", "max_replace")
        )
    ):
        return ["policy baseline mismatch"]
    errors = []
    if (
        set(e) != FIELDS
        or type(e.get("schema_version")) is not int
        or e["schema_version"] != 1
    ):
        errors.append("schema mismatch")
    for k, v in TARGET.items():
        if e.get(k) != v:
            errors.append("target mismatch " + k)
    if e.get("ticket") != "CHG-082-LAB":
        errors.append("ticket invalid")
    try:
        raw = artifact.read_bytes()
        if not allowed(read(raw)):
            errors.append("staging preview rejected")
        if e.get("artifact_digest") != "sha256:" + hashlib.sha256(raw).hexdigest():
            errors.append("digest mismatch")
    except (ValueError, OSError, RecursionError):
        errors.append("invalid preview")
    for k in ("destroy_count", "replace_count"):
        if type(e.get(k)) is not int or e[k] != 0:
            errors.append(k + " prohibited")
    c = e.get("controls")
    if not isinstance(c, dict):
        c = {}
    if set(c) != set(CONTROLS):
        errors.append("control keys mismatch")
    for k in CONTROLS:
        if c.get(k) is not True:
            errors.append("missing control " + k)
    if e.get("exceptions"):
        errors.append("no waivers allowed")
    errors += assess(e.get("exceptions"))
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
        print("PASS: offline declared policy evidence only")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
