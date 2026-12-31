# Chapter 104 — Recovery drills

Use Bash and Python 3.10+ with SQLite. From this folder run `bash run-preflight.sh`. Optional local policy checks are `bash run-plan.sh terraform` and `bash run-plan.sh tofu`.

- The successful fixture models one 30-second delay. The unsafe fixture returns NO_GO at the first failed telemetry check.
- The local transaction probe interrupts one database transaction and checks rollback and retry behavior in a temporary directory.
- The weekly review helper classifies existing history. It has no scheduling or injection permissions.
- Inputs, timestamps, approvals and scores are synthetic. The replay does not provide an emergency stop mechanism or live monitoring.

See the [chapter](../../chapters/104-iac-disaster-recovery-automation-chaos-engineering-recovery-drills-continuous-resilience-validation.md) and [acceptance checklist](acceptance.md).
