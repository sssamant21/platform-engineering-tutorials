"""Offline hypothesis ranking. Scores are neither probabilities nor causal evidence."""

from datetime import datetime
import re


def parse(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:Z|\+00:00)", value
    ):
        raise ValueError("UTC seconds required")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def label(v):
    return isinstance(v, str) and bool(v) and v == v.strip()


def scoped(row):
    return (
        isinstance(row, dict)
        and all(label(row.get(k)) for k in ("environment", "service"))
        and ("dependency" not in row or label(row["dependency"]))
    )


def rank(incident, changes, window_minutes=60):
    if (
        not scoped(incident)
        or not isinstance(changes, list)
        or type(window_minutes) not in (int, float)
        or not 0 < window_minutes <= 1440
    ):
        return ["invalid input"], None
    try:
        onset = parse(incident.get("onset"))
    except ValueError:
        return ["invalid onset"], None
    out = []
    seen = set()
    for c in changes:
        if (
            not scoped(c)
            or not label(c.get("change_id"))
            or c["change_id"] in seen
            or type(c.get("evidence_complete")) is not bool
        ):
            return ["invalid or duplicate change"], None
        seen.add(c["change_id"])
        try:
            timestamp = parse(c.get("timestamp"))
        except ValueError:
            return ["invalid timestamp"], None
        delta = (onset - timestamp).total_seconds() / 60
        if (
            c["environment"] != incident["environment"]
            or not 0 <= delta <= window_minutes
        ):
            continue
        service = c["service"] == incident["service"]
        dependency = "dependency" in c and c["dependency"] == incident.get("dependency")
        if not (service or dependency):
            continue
        score = 3 + 3 * service + 2 * dependency + int(c["evidence_complete"])
        out.append(
            dict(
                change_id=c["change_id"],
                score=score,
                minutes_before_onset=delta,
                service_match=service,
                dependency_match=dependency,
                evidence_complete=c["evidence_complete"],
                causal_proof=False,
            )
        )
    out.sort(key=lambda x: (-x["score"], x["minutes_before_onset"], x["change_id"]))
    return [], out
