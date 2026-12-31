"""One effective rate per homogeneous unit. No rollover between intervals."""

from amounts import amount, show


def model(eligible_ondemand_usd, commitment_cost_usd, utilization_pct):
    """First input is the full entitlement valued at on-demand prices."""
    try:
        cap, fee, u = map(
            amount, (eligible_ondemand_usd, commitment_cost_usd, utilization_pct)
        )
    except ValueError:
        return None
    if cap <= 0 or fee < 0 or not 0 <= u <= 100:
        return None
    used = cap * u / 100
    return dict(
        eligible_ondemand_usd=show(cap),
        commitment_cost_usd=show(fee),
        utilized_equivalent_usd=show(used),
        illustrative_net_usd=show(used - fee),
        break_even=used >= fee,
        break_even_pct=show(100 * fee / cap),
    )


def replay(hourly, capacity, fee):
    """Each list item is eligible on-demand value for one consecutive hour."""
    if type(hourly) is not list or not 1 <= len(hourly) <= 8784:
        return None
    try:
        cap, price = map(amount, (capacity, fee))
        demand = list(map(amount, hourly))
    except ValueError:
        return None
    if cap <= 0 or price < 0 or min(demand) < 0:
        return None
    used = sum(min(x, cap) for x in demand)
    total = sum(demand)
    available = cap * len(demand)
    charge = price * len(demand)
    return dict(
        usage_usd=show(total),
        covered_usd=show(used),
        unused_equivalent_usd=show(available - used),
        utilization_pct=show(100 * used / available),
        coverage_pct=show(100 * used / total) if total else None,
        overage_usd=show(total - used),
        total_usd=show(charge + total - used),
        net_usd=show(used - charge),
        break_even=used >= charge,
    )
