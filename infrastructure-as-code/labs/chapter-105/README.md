# Chapter 105 — Payments recovery capstone

Run `bash run-preflight.sh` with Bash and Python 3.10+ including SQLite. Optional isolated design checks are `bash run-plan.sh terraform` and `bash run-plan.sh tofu`. Neither engine provisions resources.

The safe fixture should return REVIEW_READY. The unsafe record has two simulated sign-offs but lacks rollback proof. It must return NO_GO with 95 points. The local SQLite exercise uses a temporary directory, a synthetic source journal and a separate consumer ledger. It never sends a payment.

The component takes integer minutes. The integrated review accepts whole-second UTC timestamps ending in Z and uses a fixed October 19, 2026 review clock. The score verifies supplied assertions and local behavior. Independent reviewers must authenticate the actual evidence and approve the live exercise.

See the [chapter](../../chapters/105-enterprise-iac-disaster-recovery-multi-region-resilience-operational-acceptance-capstone.md) and [evidence checklist](acceptance.md).
