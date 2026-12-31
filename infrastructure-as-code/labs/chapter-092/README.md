# Chapter 092 — IaC Drift Observability, State Reconciliation, Change Intelligence and Automated Detection

Requires Python 3.10+ and Bash. Run `bash run-preflight.sh`.

**134 Python tests passed locally.**

- `drift_gate.py`: exact synthetic target, 32 claimed controls, freshness, coverage, critical findings and RPO/RTO
- `snapshot_diff.py`: three-way comparison of synthetic desired, managed and actual state; unmanaged resources flagged
- `change_intel.py`: synthetic ticket, commit, actor, policy and bounded clock-skew correlation
- `remediation_gate.py`: conservative risk classifier, never performs apply/destroy
- `fixtures/`: safe/unsafe synthetic observations, snapshots and change-intelligence examples

Run `bash run-local.sh terraform` and `bash run-local.sh tofu` to exercise temporary local state with built-in resources. Both passed.

Remote Terraform/OpenTofu, Pulumi/CloudFormation/Bicep, cloud asset inventory, Kubernetes/GitOps, DBRE restore and independent audit **not executed**. Passing synthetic fixtures is not evidence of actual drift-free production infrastructure.
