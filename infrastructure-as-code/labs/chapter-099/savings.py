from amounts import amount, show


def estimate(baseline, target):
    try:
        b, t = map(amount, (baseline, target))
    except ValueError:
        return None
    if b <= 0 or t < 0:
        return None
    return dict(
        baseline_usd=show(b),
        target_usd=show(t),
        projected_savings_usd=show(b - t),
        projected_savings_pct=show(100 * (b - t) / b),
    )
