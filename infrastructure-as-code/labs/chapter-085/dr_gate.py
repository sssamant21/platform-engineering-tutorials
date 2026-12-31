"""Synthetic exercise times in whole minutes on one clock."""

FLAGS = {
    "backup_isolated",
    "restore_succeeded",
    "kms_decrypt_verified",
    "replication_healthy",
    "consistency_verified",
    "service_probes_passed",
    "old_writer_fenced",
}
TIMES = {"rpo_minutes", "rto_minutes", "last_verified", "outage", "service_return"}


def assess(e):
    if not isinstance(e, dict) or set(e) != FLAGS | TIMES:
        return ["DR evidence invalid"]
    if any(type(e[k]) is not int or e[k] < 0 for k in TIMES):
        return ["invalid timeline"]
    errors = [k + " missing" for k in sorted(FLAGS) if e[k] is not True]
    gap = e["outage"] - e["last_verified"]
    down = e["service_return"] - e["outage"]
    if gap != e["rpo_minutes"] or down != e["rto_minutes"]:
        errors.append("timeline mismatch")
    if gap > 15:
        errors.append("RPO exceeded")
    if down > 60:
        errors.append("RTO exceeded")
    return errors
