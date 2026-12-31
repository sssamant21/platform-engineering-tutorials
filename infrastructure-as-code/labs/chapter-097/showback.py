"""Simulate an authenticated viewer. Never accept principal identity from request data."""

from reconcile import audit
from ledger_gate import TARGET

ACCESS = {"payments-reader": "payments", "analytics-reader": "analytics"}


def statement(principal, team, doc, policy, result):
    if (
        not isinstance(principal, str)
        or principal not in ACCESS
        or ACCESS[principal] != team
    ):
        raise PermissionError("statement access denied")
    if audit(doc, policy, result):
        raise ValueError("ledger invalid")
    lines = [
        {"line_id": k, "cents": v[team]}
        for k, v in sorted(result["entries"].items())
        if team in v
    ]
    return dict(
        team=team,
        period=TARGET["usage_month"],
        currency=TARGET["currency"],
        basis=TARGET["cost_basis"],
        lines=lines,
        total_cents=sum(x["cents"] for x in lines),
    )
