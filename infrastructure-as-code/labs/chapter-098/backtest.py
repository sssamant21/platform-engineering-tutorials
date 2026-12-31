"""Expanding month-to-date histories. Each origin precedes its holdout."""

from calendar import monthrange
from datetime import date, timedelta

from billing_gate import money, amount


def history():
    """Three synthetic months with weekday effects, trend and a one-off burst."""
    start = date(2026, 7, 1)
    return [
        (
            start + timedelta(days=i),
            100
            + (i // 14) * 4
            + (30 if (start + timedelta(days=i)).weekday() < 5 else 0)
            + (90 if i == 48 else 0),
        )
        for i in range(92)
    ]


def predict(train):
    if len(train) < 7:
        raise ValueError("insufficient training data")
    return {
        "mtd_mean": sum(train) / len(train),
        "weekday_repeat": train[-7],
        "last_day": train[-1],
    }


def score(pairs):
    if not pairs:
        raise ValueError("no holdouts")
    actual = sum(y for y, p in pairs)
    absolute = sum(abs(y - p) for y, p in pairs)
    bias = sum(p - y for y, p in pairs) / len(pairs)
    magnitude = money(abs(bias))
    return dict(
        n=len(pairs),
        mae_usd=money(absolute / len(pairs)),
        wape_percent=money(absolute * 100 / actual) if actual else None,
        bias_usd=("-" if bias < 0 and magnitude != "0.00" else "") + magnitude,
    )


def run(rows):
    if not rows or rows[0][0].day != 1:
        raise ValueError("start at month boundary")
    train = []
    daily = {}
    monthly = []
    prev = None
    for day, value in rows:
        if prev and day - prev != timedelta(days=1):
            raise ValueError("gap or duplicate")
        if day.day == 1:
            train = []
        if len(train) >= 7:
            predictions = predict(train)
            y = amount(value)
            for name, p in predictions.items():
                daily.setdefault(name, []).append((y, p))
            if day.day == 8:
                month_estimate = (
                    predictions["mtd_mean"] * monthrange(day.year, day.month)[1]
                )
        train.append(amount(value))
        if day.day == monthrange(day.year, day.month)[1]:
            monthly.append((sum(train), month_estimate))
        prev = day
    if prev.day != monthrange(prev.year, prev.month)[1]:
        raise ValueError("incomplete period")
    return {
        **{k: score(v) for k, v in daily.items()},
        "month_end_after_day_7": score(monthly),
    }


if __name__ == "__main__":
    for key, values in run(history()).items():
        print(key, values)
