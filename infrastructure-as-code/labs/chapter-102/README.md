# Chapter 102 — Backup automation and restore validation

Run `bash run-preflight.sh` with Bash and Python 3.10+ including sqlite3. Run `bash run-plan.sh terraform` and `bash run-plan.sh tofu` for optional local policy plans. No credentials are needed.

The [chapter](../../chapters/102-iac-backup-automation-cross-region-replication-immutable-recovery-points-recovery-validation.md) provides the full worked example. The source and destination files live in one temporary directory and are removed when the exercise ends.

- The component function in backup_gate.py now requires the destination bytes as the keyword argument `payload`. It verifies the digest and measures minimum retention from the point timestamp.
- The integrated review in drill.py adds the stricter destination-completion retention rule, fixed schedule and scope, approval record and an actual SQLite copy and restore. The lab uses whole-number policy values and explicit UTC timestamps.
- The schedule helper returns recommended actions for due slots. It does not submit or retry jobs.
- Cloud controls, point timestamps, reviewer identities, service recovery time and the supplied score are simulated. Review the [acceptance record](acceptance.md) before making any operational claim.
