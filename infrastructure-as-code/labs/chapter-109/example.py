"""Illustrative 30-day report. No external inputs or deployment actions."""
from dataclasses import replace
from reliability_gate import ReliabilityEvidence, assess, runner_slots

sample = ReliabilityEvidence(
    platform="catalog", window_days=30, requests_total=100000,
    requests_successful=99980, availability_slo_percent=99.9,
    p95_provision_seconds=90, p95_target_seconds=120,
    queue_depth=12, queue_limit=100, runner_capacity_percent=55,
    runner_capacity_limit_percent=80, state_backend_healthy=True,
    state_restore_tested=True, policy_engine_healthy=True,
    gitops_reconciliation_healthy=True, audit_events_complete=True,
    incident_runbook_tested=True, sre_approved=True, dbre_approved=True,
    manages_databases=True, telemetry_complete=True,
    evidence_age_minutes=5, db_restore_verified=True,
)

if __name__ == "__main__":
    print(assess(sample))
    print(assess(replace(sample, requests_successful=99900)))
    print("Minimum installed slots:", runner_slots(120, 180, 75, 2, 4))
