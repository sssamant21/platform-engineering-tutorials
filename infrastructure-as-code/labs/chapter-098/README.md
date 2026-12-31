# Chapter 098 — IaC Cost Forecasting, Budget Governance, Anomaly Detection and FinOps Automation

Requires Python 3.10+ and Bash. Run `bash run-preflight.sh`.

**115 Python tests passed offline.**

- `billing_gate.py`: synthetic exact account, daily coverage, owner, USD amortized basis and freshness
- `forecast.py`: Exact month-to-date mean, observed spend and remaining-period projection
- `budget_gate.py`: actual/forecast budget classification (OK/NOTICE/WATCH/BREACH/UNKNOWN)
- `anomaly.py`: spend ratio and absolute-dollar threshold with missing-data UNKNOWN
- `automation_gate.py`: fail-closed advice-only QUARANTINE/HOLD/PROPOSAL_ONLY
- `fixtures/`: safe/unsafe daily billing exports and non-destructive staging change

- `review.py` checks the scoped synthetic receipt and reports a decision.
- `backtest.py` compares daily forecasts and evaluates month-end errors separately.
- Run `bash run-plan.sh terraform` or `bash run-plan.sh tofu` for independent plan-only input checks.

No AWS/Azure/GCP billing exports, live budget notifications, IaC mutation or DBRE reliability drills were executed. The forecast is a naive baseline, not a seasonal production forecast.
