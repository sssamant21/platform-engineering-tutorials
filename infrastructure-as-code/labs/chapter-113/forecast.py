"""Synthetic daily peak demand in whole jobs/hour. No live telemetry."""
from dataclasses import replace
from fractions import Fraction
from math import ceil
from risk_gate import ChangeEvidence, assess

# First sample is Monday. Each following observation is the next day.
DEMAND = [64, 60, 63, 66, 70, 40, 35,
          68, 64, 67, 70, 74, 44, 39,
          72, 68, 71, 74, 78, 48, 43]

SAMPLE = ChangeEvidence(
    change_id="CHG-113", tenant="team-a", authorized_tenant="team-a",
    environment="prod", drift_resources=2, destructive_changes=0,
    privileged_changes=0, estimated_capacity_utilization_pct=55,
    projected_capacity_utilization_pct=65, telemetry_fresh=True,
    drift_plan_reviewed=True, policy_passed=True, plan_hash_approved=True,
    audit_available=True, rollback_tested=True, security_approved=True,
    sre_approved=True, dbre_approved=True, database_affected=True,
    plan_age_minutes=10, telemetry_age_minutes=2, backup_verified=True,
    restore_verified=True, budget_available=True)


def forecast(series, installed, lost):
    if len(series) < 14 or any(type(x) is not int or x < 0 for x in series):
        raise ValueError("need at least 14 consecutive daily counts")
    if type(installed) is not int or type(lost) is not int or not 0 <= lost < installed:
        raise ValueError("invalid capacity")
    errors = [series[t] - series[t - 7] for t in range(7, len(series))]
    baseline = [series[t] - series[t - 1] for t in range(7, len(series))]
    point = series[-7]
    stress = point + max(0, max(errors))
    # Round up to the next basis point for policy evaluation.
    pct = ceil(Fraction(10000 * stress, installed - lost)) / 100
    return dict(days=len(errors), seasonal_mae=sum(map(abs, errors)) / len(errors),
                previous_day_mae=sum(map(abs, baseline)) / len(baseline),
                point=point, stress=stress, surviving=installed-lost, percent=pct)


if __name__ == "__main__":
    for loss in (20, 40):
        result = forecast(DEMAND, 120, loss)
        evidence = replace(SAMPLE, estimated_capacity_utilization_pct=100 * DEMAND[-1] / 120,
                           projected_capacity_utilization_pct=result["percent"])
        print(result)
        print(assess(evidence))
    print("Missing restore:", assess(replace(SAMPLE, restore_verified=False)))
