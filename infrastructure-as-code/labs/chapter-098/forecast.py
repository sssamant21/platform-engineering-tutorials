"""Month-to-date mean, with display rounding after projection."""

from calendar import monthrange
from datetime import date
from billing_gate import validate, amount, money, NOW


def project(doc, policy, remaining_days=None, *, now=NOW):
    errors = validate(doc, policy, now=now)
    if errors:
        return errors, None
    last = date.fromisoformat(doc["days"][-1]["day"])
    left = monthrange(last.year, last.month)[1] - last.day
    horizon = left if remaining_days is None else remaining_days
    if type(horizon) is not int or not 0 <= horizon <= left:
        return ["horizon invalid"], None
    costs = [amount(x["cost_usd"]) for x in doc["days"]]
    actual = sum(costs)
    avg = actual / len(costs)
    return [], dict(
        observed_usd=money(actual),
        daily_average_usd=money(avg),
        remaining_forecast_usd=money(avg * horizon),
        projected_total_usd=money(actual + avg * horizon),
        days_projected=horizon,
        full_month=horizon == left,
        method="month_to_date_mean",
    )
