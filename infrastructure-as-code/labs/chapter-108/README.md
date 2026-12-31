# Chapter 108 — Tenant access review

Run `bash run-preflight.sh` with Bash and Python 3.10+ from this directory. Run `bash run-plan.sh terraform` and `bash run-plan.sh tofu` for optional staging design checks. The scripts use temporary directories and never apply infrastructure.

Use `python3 kube.py > staging-list.json` to inspect the training manifests. The optional `python3 schema_check.py` uses kubernetes-validate 1.37.0 with strict Kubernetes 1.34 schemas. No API server is contacted. Schema validation cannot establish effective access or connectivity.

The integrated CLI reviews synthetic records only. The simulated clock is fixed at 12:00 UTC on October 19, 2026. A passing record cannot grant access. See the [chapter](../../chapters/108-enterprise-iac-multi-tenancy-governance-rbac-policy-enforcement-at-scale.md) and [acceptance checklist](acceptance.md).
