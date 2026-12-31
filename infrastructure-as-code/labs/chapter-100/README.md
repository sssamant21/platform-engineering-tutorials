# Chapter 100 — Offline FinOps acceptance rehearsal

From this directory, run `bash run-preflight.sh` with Bash and Python 3.10+. The Python standard library is sufficient. Run `bash run-plan.sh terraform` and `bash run-plan.sh tofu` separately for native plan validation.

- The complete decision comes from `python3 capstone.py fixtures/safe.json`. Expect STAGING_ONLY.
- The unsafe fixture must return BLOCK and exit 1. Its altered restore duration also invalidates four simulated approvals.
- The fixed report uses cents and exact fractions. The review clock is October 8, 2026 at 04:00 UTC. The latest permissible export age is 24 hours.
- The component gate alone omits billing, forecast, change-owner and scope checks. Use the integrated review.
- Distinct fictional actor IDs and matching digests demonstrate evidence linkage. They do not prove identity, authentic telemetry or authorization.
- Python preflight and the optional plans have no purchase, deployment or settlement step.

See the [chapter](../../chapters/100-enterprise-iac-finops-reliability-acceptance-capstone.md) for worked calculations and the [checklist](acceptance.md) for outstanding evidence.
