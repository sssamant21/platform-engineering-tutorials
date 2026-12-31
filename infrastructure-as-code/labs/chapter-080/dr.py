"""Assess evidence from a completed exercise. Never initiate failover."""

from math import isfinite

FLAGS = (
    "backup_integrity",
    "restore_drill_passed",
    "fencing_verified",
    "quorum_healthy",
    "dbre_approved",
    "encryption_key_available",
    "consistency_verified",
    "service_probes_passed",
)
TIMES = (
    "last_verified_minute",
    "outage_minute",
    "service_restored_minute",
    "replica_lag_minutes",
    "restore_duration_minutes",
    "rpo_minutes",
    "rto_minutes",
)
RPO = 15
RTO = 60
LAG_LIMIT = 5


def assess(e):
    if not isinstance(e, dict) or set(e) != set(FLAGS + TIMES):
        return ["DR fields invalid"]
    errors = [k + " not verified" for k in FLAGS if e[k] is not True]
    for key in TIMES:
        v = e[key]
        if (
            type(v) not in (int, float)
            or v < 0
            or (type(v) is float and not isfinite(v))
        ):
            errors.append(key + " invalid")
    if errors:
        return errors
    if (e["rpo_minutes"], e["rto_minutes"]) != (RPO, RTO):
        errors.append("unapproved objectives")
    point, outage, restored = (e[k] for k in TIMES[:3])
    if not point <= outage <= restored:
        return errors + ["inconsistent timeline"]
    if outage - point > RPO:
        errors.append("RPO exceeded")
    if restored - outage > RTO:
        errors.append("RTO exceeded")
    if e["restore_duration_minutes"] > restored - outage:
        errors.append("restore outside outage interval")
    if e["replica_lag_minutes"] > LAG_LIMIT:
        errors.append("lag limit exceeded")
    return errors
