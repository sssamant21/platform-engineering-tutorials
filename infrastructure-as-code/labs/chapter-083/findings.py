"""Synthetic finding triage, no real secrets."""

from datetime import datetime, timezone


def assess(items, now=None):
    if not isinstance(items, list):
        return ["findings must be list"]
    if now is None:
        now = datetime.now(timezone.utc)
    if not isinstance(now, datetime) or now.utcoffset() is None:
        return ["invalid clock"]
    seen = set()
    errors = []
    for i, f in enumerate(items):
        if not isinstance(f, dict):
            errors.append(f"finding {i} invalid")
            continue
        fields = {"id", "severity", "owner", "fingerprint", "status", "kind"}
        if f.get("status") == "suppressed":
            fields.update(("reason", "approver", "expires_at"))
        if set(f) != fields or f.get("kind") not in ("secret", "vulnerability"):
            return ["invalid fields"]
        if f["kind"] == "secret" and f["status"] != "resolved":
            errors.append("unresolved secret")
        if not isinstance(f["id"], str) or f["id"] in seen:
            return ["invalid or repeated identifier"]
        seen.add(f["id"])
        for k in ("id", "severity", "owner", "fingerprint", "status"):
            if not isinstance(f.get(k), str) or not f[k].strip():
                errors.append(f"finding {i} missing {k}")
        if f.get("severity") not in ("low", "medium", "high", "critical"):
            errors.append(f"finding {i} severity invalid")
        if f.get("status") not in ("resolved", "open", "suppressed"):
            errors.append(f"finding {i} status invalid")
        if f.get("severity") == "critical" and f.get("status") != "resolved":
            errors.append(f"finding {i} critical unresolved")
        if f.get("status") == "suppressed":
            if (
                not isinstance(f.get("approver"), str)
                or not f["approver"].strip()
                or f.get("approver") != "security"
                or str(f.get("owner")).strip().casefold() == "security"
                or f.get("fingerprint") != "synthetic"
                or f.get("id") != "SYN-3"
            ):
                errors.append(f"finding {i} suppression approval")
            if not isinstance(f.get("reason"), str) or not f["reason"].strip():
                errors.append(f"finding {i} suppression reason")
            try:
                expiry = datetime.strptime(
                    f["expires_at"], "%Y-%m-%dT%H:%M:%SZ"
                ).replace(tzinfo=timezone.utc)
                if expiry.tzinfo is None or expiry <= now:
                    errors.append(f"finding {i} suppression expired")
            except (KeyError, ValueError, TypeError, AttributeError):
                errors.append(f"finding {i} suppression expiry invalid")
    return errors
