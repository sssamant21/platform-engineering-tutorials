# Chapter 095 — Enterprise IaC Observability, Drift, SLO and Incident Response Reliability Acceptance Capstone

Requires Python 3.10+ and Bash. Run `bash run-preflight.sh`.

**158 Python tests passed locally. The independent native checks use `bash run-rules.sh` and `python3 delivery_lab.py`. Run `python3 restore_lab.py` for the SQLite drill.**

- `acceptance_gate.py`: synthetic target, 36 declared controls, inventory/telemetry freshness, no destructive actions, RPO/RTO and SLO claims
- `drift_assess.py`: synthetic desired/managed/actual inventory differences
- `slo_assess.py`: request SLO, error-budget and burn-rate mathematics
- `incident_assess.py`: UTC timeline validation and candidate incident correlation; **not causal proof**
- `remediation_assess.py`: advice-only QUARANTINE/HOLD/PROPOSAL_ONLY safety breaker
- `fixtures/`: safe/unsafe synthetic acceptance, drift, incident and change examples

The webhook uses local Alertmanager with temporary receivers. The checked-in routing example sends nothing. Live infrastructure, telemetry, on-call delivery and managed recovery remain pending.
