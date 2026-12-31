"""Synthetic budget owner review. No alert delivery or cloud operations."""

from datetime import datetime, timezone
from billing_gate import ROOT, NOW, read, amount, money
from forecast import project
from automation_gate import decide
from budget_gate import level
from anomaly import compare

PLAN = dict(
    account="offline-098",
    month="2026-10",
    currency="USD",
    basis="amortized",
    owner="platform-sre",
    budget_usd="4000",
    environment="staging",
    version="budget-v1",
)


def export_id(doc):
    import hashlib, json

    data = json.dumps(doc, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def delivered(receipt, plan, signal, state, doc):
    exported = doc["exported_at"]
    expected = dict(
        export_id=export_id(doc),
        version=plan["version"],
        account=plan["account"],
        month=plan["month"],
        recipient=plan["owner"],
        signal=signal,
        state=state,
    )
    if (
        not isinstance(receipt, dict)
        or set(receipt) != set(expected) | {"sent_at", "received_at"}
        or any(receipt[k] != v for k, v in expected.items())
    ):
        return False
    try:
        start, sent, received = [
            datetime.strptime(t, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            for t in (exported, receipt["sent_at"], receipt["received_at"])
        ]
    except (ValueError, TypeError):
        return False
    if any(len(t) != 20 for t in (exported, receipt["sent_at"], receipt["received_at"])):
        return False
    return start <= sent <= received <= NOW and (received - sent).total_seconds() <= 300


def review(doc, policy, plan, change, receipt=None):
    errors, projection = project(doc, policy)
    if (
        errors
        or plan != PLAN
        or not isinstance(change, dict)
        or change.get("environment") != PLAN["environment"]
    ):
        return dict(decision="QUARANTINE", reason="invalid scope or data")
    values = [amount(x["cost_usd"]) for x in doc["days"]]
    actual = sum(values)
    projected = actual * (len(values) + projection["days_projected"]) / len(values)
    budget = amount(plan["budget_usd"])
    actual_state = level(actual, budget)
    projected_state = level(projected, budget)
    prior = sum(values[:-1]) / (len(values) - 1)
    anomaly = compare(values[-1], prior, amount("1.5"), amount("20"))
    action = decide(change)
    if actual_state == projected_state:
        signal, state = "actual", actual_state
    else:
        signal, state = "projected", projected_state
    if state in ("WATCH", "BREACH") and not delivered(
        receipt, plan, signal, state, doc
    ):
        action = "QUARANTINE"
    if anomaly == "UNKNOWN":
        action = "QUARANTINE"
    elif action != "QUARANTINE" and (
        anomaly == "REVIEW"
        or actual_state in ("WATCH", "BREACH")
        or projected_state in ("WATCH", "BREACH")
    ):
        action = "HOLD"
    return dict(
        projection=projection,
        actual=actual_state,
        projected=projected_state,
        baseline_usd=money(prior),
        anomaly=anomaly,
        decision=action,
    )


if __name__ == "__main__":
    report = review(
        read(ROOT / "safe.json"),
        read(ROOT.parent / "policy.json"),
        read(ROOT / "budget.json"),
        read(ROOT / "change-safe.json"),
        read(ROOT / "receipt.json"),
    )
    print(report)
    if report["decision"] != "HOLD":
        raise SystemExit("unexpected decision")
