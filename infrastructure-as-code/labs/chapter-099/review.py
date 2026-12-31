"""Read-only join of one pinned snapshot and a staging proposal."""

from evidence_gate import read, ROOT, validate
from optimization_gate import decide
from savings import estimate
from commitments import replay


def review(doc, policy, change):
    if (
        validate(doc, policy)
        or not isinstance(change, dict)
        or any(
            change.get(k) != doc[v]
            for k, v in [
                ("environment", "workload"),
                ("target_nodes", "target_nodes"),
                ("resource_id", "resource_id"),
            ]
        )
    ):
        return dict(decision="QUARANTINE")
    return dict(
        decision=decide(change),
        projection=estimate(doc["baseline_monthly_usd"], doc["target_monthly_usd"]),
        headroom_pct=doc["headroom_pct"],
    )


if __name__ == "__main__":
    result = review(
        read(ROOT / "fixtures/safe.json"),
        read(ROOT / "policy.json"),
        read(ROOT / "fixtures/change-safe.json"),
    )
    print(result)
    if result["decision"] != "REVIEW_ONLY":
        raise SystemExit(1)
    for hours in ([100, 100], [0, 200]):
        print(replay(hours, 100, 70))
