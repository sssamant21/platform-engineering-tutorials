"""Financial chargeback advice only. No payment or provider API calls."""


def classify(c):
    if (
        not isinstance(c, dict)
        or set(c)
        != set(
            [
                "environment",
                "risk",
                "approved",
                "finance_approved",
                "source_complete",
                "ledger_reconciled",
                "tenant_isolated",
                "slo_healthy",
                "rpo_healthy",
                "rto_healthy",
                "destructive",
                "database",
            ]
        )
        or c.get("environment") not in ("dev", "staging", "production")
        or c.get("risk") not in ("low", "medium", "high", "critical")
    ):
        return "QUARANTINE"
    for k in (
        "approved",
        "finance_approved",
        "source_complete",
        "ledger_reconciled",
        "tenant_isolated",
        "slo_healthy",
        "rpo_healthy",
        "rto_healthy",
        "destructive",
        "database",
    ):
        if type(c.get(k)) is not bool:
            return "QUARANTINE"
    if (
        c["destructive"]
        or c["database"]
        or c["risk"] in ("high", "critical")
        or not c["source_complete"]
        or not c["ledger_reconciled"]
        or not c["tenant_isolated"]
        or not c["rpo_healthy"]
        or not c["rto_healthy"]
    ):
        return "QUARANTINE"
    if (
        c["environment"] == "production"
        or c["risk"] == "medium"
        or not c["approved"]
        or not c["finance_approved"]
        or not c["slo_healthy"]
    ):
        return "HOLD"
    return "READY_FOR_REVIEW"


from ledger_gate import DIGEST, ROOT, POLICY, read
from reconcile import audit
from allocate import allocate

SUBJECT = dict(
    account="offline-097",
    month="2026-09",
    currency="USD",
    basis="amortized",
    export_id="EXPORT-097",
    source_digest=DIGEST,
    policy_version="weights-v1",
    environment="staging",
)


def decide(c, doc, policy, result, review):
    if (
        audit(doc, policy, result)
        or not isinstance(review, dict)
        or not isinstance(c, dict)
    ):
        return "QUARANTINE"
    if set(review) != set(SUBJECT) | {
        "preparer",
        "finance_reviewer",
        "dispute_open",
        "residual_action",
        "retained_cents",
        "authorized_team_cents",
    }:
        return "QUARANTINE"
    if (
        any(review[k] != v for k, v in SUBJECT.items())
        or c.get("environment") != review["environment"]
    ):
        return "QUARANTINE"
    teams = {k: v for k, v in result["ledger_cents"].items() if k != "__unallocated__"}
    if (
        review["authorized_team_cents"] != teams
        or any(type(v) is not int for v in review["authorized_team_cents"].values())
        or type(review["retained_cents"]) is not int
        or review["retained_cents"] != result["unallocated_cents"]
    ):
        return "QUARANTINE"
    advice = classify(c)
    if advice != "READY_FOR_REVIEW":
        return advice
    if (
        review["preparer"] != "platform-lab"
        or review["finance_reviewer"] != "finance-lab"
        or review["dispute_open"] is not False
        or review["residual_action"] != "retain_centrally"
    ):
        return "HOLD"
    return "READY_FOR_REVIEW"


if __name__ == "__main__":
    doc = read(ROOT / "safe.json")
    policy = read(ROOT.parent / "policy.json")
    errors, result = allocate(doc, policy)
    if errors:
        raise SystemExit("invalid source")
    outcome = decide(
        read(ROOT / "charge-safe.json"), doc, policy, result, read(ROOT / "review.json")
    )
    print(result)
    print(outcome, "No financial posting")
    if outcome != "READY_FOR_REVIEW":
        raise SystemExit(1)
