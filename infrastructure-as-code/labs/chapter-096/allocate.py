"""Exact microdollars, deterministic cent reconciliation and review-only diagnostics."""

from billing_gate import center, micros, validate, verify


def money(cents):
    whole, part = divmod(abs(cents), 100)
    return ("-" if cents < 0 else "") + f"{whole}.{part:02d}"


def distribute(total, weights, denominator):
    """Floor shares, then assign residual cents by remainder and stable name."""
    shares = {k: v // denominator for k, v in weights.items()}
    left = total - sum(shares.values())
    if not 0 <= left <= len(shares):
        raise ValueError("allocation mismatch")
    for key in sorted(weights, key=lambda k: (-(weights[k] % denominator), k))[:left]:
        shares[key] += 1
    return shares


def split_shared(cents, weights):
    if (
        type(cents) is not int
        or cents < 0
        or not isinstance(weights, dict)
        or not weights
        or any(
            type(k) is not str or not k.strip() or type(v) is not int or v <= 0
            for k, v in weights.items()
        )
    ):
        raise ValueError("invalid shared pool")
    return distribute(
        cents, {k: cents * v for k, v in weights.items()}, sum(weights.values())
    )


def allocate(doc, policy, *, diagnostic=False):
    errors = (
        validate(doc, policy, diagnostic=True)
        if diagnostic is True
        else verify(doc, policy)
    )
    if errors:
        return errors, None
    ledger = {}
    for row in doc["records"]:
        key = center(row.get("tags")) or "unallocated"
        ledger[key] = ledger.get(key, 0) + micros(row["cost_usd"])
    gross = sum(ledger.values())
    total, r = divmod(gross, 10000)
    total += int(r > 5000 or (r == 5000 and total % 2))
    amounts = distribute(total, ledger, 10000)
    unallocated = amounts.pop("unallocated", 0)
    return [], dict(
        diagnostic_only=diagnostic is True,
        total_usd=money(total),
        by_cost_center={k: money(v) for k, v in sorted(amounts.items())},
        unallocated_usd=money(unallocated),
        unallocated_micros=ledger.get("unallocated", 0),
        eligible_micros=gross,
    )
