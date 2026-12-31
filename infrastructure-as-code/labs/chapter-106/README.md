# Chapter 106 — Platform request review

Use Bash and Python 3.10+ with the standard library. Run `bash run-preflight.sh` from this directory. Run `bash run-plan.sh terraform` and `bash run-plan.sh tofu` for optional, provider-free plan checks. The scripts work on temporary copies. Keep the native directory limited to the two reviewed source files.

The payments and search examples are synthetic and should return REVIEW_READY. The unsafe example must fail the database classification and approval checks. The review clock is fixed at 2026-10-19 12:00 UTC. A reviewer must have approved at or before that time and the approval must expire after it.

The fixture revisions, actors and outcomes are examples. Use authenticated sources, protected catalog ownership and independently verified plans for real deployments. The lab has no apply stage. The [chapter](../../chapters/106-enterprise-iac-platform-architecture-multi-team-operating-models-golden-paths.md) explains the policy and [operational checklist](acceptance.md).
