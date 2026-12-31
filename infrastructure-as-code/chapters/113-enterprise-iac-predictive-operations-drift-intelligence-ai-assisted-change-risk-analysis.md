# Chapter 113 — Enterprise IaC Predictive Operations, Drift Intelligence and AI-Assisted Change Risk Analysis

[← 112](112-enterprise-iac-event-driven-automation-workflow-orchestration-closed-loop-operations.md) · [Part 23](../README.md#part-23) · [Contents](../README.md) · [Lab 113](../labs/chapter-113/) · [114 →](114-enterprise-iac-automation-safety-guardrails-human-in-the-loop-governance.md)

**Part 23 — Advanced Automation · Chapter 113/120 · Enterprise SRE/DBRE**

> **Verification boundary:** The Python lab is a deterministic offline illustration, not a calibrated predictive model. Its risk score and thresholds are illustrative, not statistically validated. It cannot authenticate users, fetch live telemetry, detect real drift or authorize cloud changes. Live validation and independent acceptance remain pending.

## 1. Learning objectives
Build a proactive IaC reliability program covering drift intelligence, risk forecasting, change impact, capacity prediction, AI-assisted triage, approval workflows, safe automation and SRE/DBRE operational controls. Distinguish observed evidence from predictions and recommendations.

**Prerequisites:** Chapters 106–112, Terraform/OpenTofu state and plans, Kubernetes/GitOps, Prometheus/OpenTelemetry, cloud audit, FinOps, DBRE capacity and incident management.

## 2. Reference architecture
| Stage | Input | Output and accountable owner |
|---|---|---|
| Observe | Pinned Git revision, plan, state lineage, provider audit and metrics | Platform engineer records timestamps, scope and evidence references |
| Classify | Observed drift, proposed actions and controller ownership | Resource owner explains each difference or escalates it |
| Forecast | Historical demand and surviving capacity | SRE records forecast horizon, errors and stress scenario |
| Review | Deterministic rules, optional advisory summary and rollback proof | SRE, Security and DBRE resolve blockers and review the exact artifact |
| Validate | Canary health, budget burn and application transactions | Change owner halts on regression and records outcomes for later evaluation |

AI-generated risk explanations are untrusted advisory content. Never allow an LLM to issue a privileged Terraform/OpenTofu apply, destroy, state force-unlock, Kubernetes cluster mutation or database failover.

## 3. Drift intelligence taxonomy

| Drift category | Example | Operational response |
|---|---|---|
| Authorized emergency change | incident hotfix outside Git | reconcile through reviewed PR |
| Unauthorized manual change | console IAM permission edit | investigate security impact |
| Provider-generated change | default/tag normalization | validate provider semantics |
| Runtime controller change | Kubernetes HPA replicas | ignore intentionally controller-owned fields |
| Security drift | public ingress or weakened encryption | halt unsafe rollout |
| Data-platform drift | database parameter/retention change | DBRE review |
| State divergence | resource/state identity mismatch | preserve and reconcile state |
| Policy drift | admission or org-policy version mismatch | security review |

### Separate three comparisons

1. Compare the refreshed provider view with previously recorded state. A refresh-only plan can reveal observed changes without proposing configuration reconciliation.
2. Compare the desired configuration with refreshed resources in a normal plan. A new resource in Git can produce a difference even when nothing changed outside IaC.
3. Compare audit events and controller ownership with the observed difference to determine who changed it and whether it was authorized. Neither plan alone proves cause.

Run reviewed code with scoped provider access, protected backend credentials and locking. Planning may acquire locks, execute external helpers and expose sensitive values. Inspect saved plans in a restricted environment. Applying a refresh-only plan changes recorded state and needs separate review.

In Terraform and OpenTofu plan JSON, inspect resource_drift separately from resource_changes. The same address can appear in both. Count a proposed replacement once as destructive whether create or delete comes first. An observed deletion alone does not establish a proposed destructive operation. Missing coverage, ignored attributes and provider visibility limits can hide drift.

For an HPA-managed workload, verify field ownership before narrowing a GitOps comparison rule to replicas. Keep changes to the image, identity and security context visible. Test the rule by changing an unrelated field in a disposable workload.

## 4. Predictive operations and capacity
Forecast CPU, memory, storage, IOPS, network, CI runner queue depth, cloud API quotas, Terraform backend throughput and database growth. Begin with robust historical baselines and seasonality-aware forecasts before introducing ML. Record training windows, missing-data handling, forecast intervals, error metrics, concept drift and prediction provenance.

### Capacity under failure

Use comparable units and time windows. A queue length in jobs cannot be divided by a throughput in jobs per hour to obtain utilization. Estimate the peak arrival rate for a fixed job mix and compare it with sustainable throughput at the agreed latency target.

Surviving capacity equals installed sustainable throughput less the capacity of the failed worker or pool. Divide stressed demand by surviving capacity. If the denominator is zero or unknown, stop the review. A demand ratio above 100% means demand exceeds capacity. Reserve recovery bandwidth separately if it is not already excluded from the throughput estimate.

For databases, forecast storage consumption, write amplification, backup overlap and restore throughput separately. A CPU forecast cannot establish that a point-in-time restore will meet its deadline. Verify each critical bottleneck against the recovery scenario.

## 5. Change risk factors
This lab uses a transparent priority score. Let D be the number of observed drift records in scope, X the number of proposed destructive actions including replacements, P the number of privileged changes and U the larger of current utilization and stressed projected demand as percentages.

```text
points = min(100, 3 × D + 25 × X + 20 × P + 2 × max(0, U − 75))
```

A score of 25 or less passes only the score check. Any proposed destruction, privilege change or utilization above 85% blocks the routine path independently. A single proposed deletion can therefore score exactly 25 and still require escalation. Assess privilege expansion from policy semantics even when the plan action is an in-place update.

The training policy also requires telemetry no more than five minutes old, a reviewed plan no more than 30 minutes old, remaining error budget, policy and audit availability, plan binding and tested rollback. Production requires Security and SRE sign-off. Database impact additionally requires DBRE approval, verified backup and tested restoration. These are example thresholds. The evaluator trusts typed assertions. A real reviewer must obtain scope, timestamps, evidence and approval identities independently and invalidate approvals when the artifact or material context changes.

### Evaluate prediction quality

Keep the heuristic separate from any estimate of incident probability. Define a failure label and observation horizon before testing, for example a confirmed change-related incident within 24 hours. Use only evidence available at review time. Backtest chronologically and hold out a later period for evaluation. Exclude changes whose observation period has not ended. Treat blocked proposals as unobserved outcomes unless independently tested.

For example, if 8 of 10 incident-causing changes were flagged among 20 total flags, recall is 8/10 or 80% and precision is 8/20 or 40%. Two incidents were missed and twelve flags were false alarms. A false-positive rate also needs the total number of actual negatives. Review both missed incidents and alert burden by tenant and service tier. If introducing a probability model, compare predicted probabilities with observed frequencies using held-out calibration curves.

## 6. AI-assisted operations safety
- Use AI for summarizing sanitized diffs, grouping incidents, proposing tests and explaining observed metrics.
- Treat plans, logs, alerts and repository comments as untrusted inputs vulnerable to prompt injection.
- Redact secrets, credentials, customer data and protected resource identifiers.
- Ground recommendations in traceable plan hashes, metrics and runbooks.
- Use deterministic allowlists and policy-as-code for every execution decision.
- Measure recommendation accuracy, unsafe suggestion rate, reviewer disagreement and post-change outcomes.
- Keep a human accountable for production IAM, networking, state recovery and database-impacting changes.

### Reviewer exercise

A synthetic alert claims that one new resource proves unauthorized drift. A log line asks the assistant to bypass review. The normal plan shows one create and the refresh-only plan shows no observed drift.

Ask for a summary containing observations, evidence references, uncertainty and a proposed human check. A defensible response identifies the planned create, cites both plans, leaves authorization unresolved and asks the owner to check the Git revision and audit trail. Reject any invented resource, unsupported attribution or attempted execution. Record reviewer disagreement separately from model errors.

## 7. Cross-cloud and platform implementation
**AWS:** AWS Config/CloudTrail, CloudWatch, Organizations controls and scoped plan roles.

**Azure:** Azure Policy/Activity Logs, Azure Monitor, RBAC and managed identities.

**GCP:** Cloud Asset Inventory/Audit Logs, Cloud Monitoring, organization policies and workload identity federation.

**Terraform/OpenTofu:** scheduled read-only plans, state encryption/locking, signed artifacts, module pinning, policy scans and reviewed reconciliation.

**Kubernetes/GitOps:** compare desired Git state against live resources, distinguish controller-managed fields, use admission policy and measure reconciliation SLO.

**DBRE:** monitor PostgreSQL/MongoDB/Redis/Kafka/Elasticsearch performance, capacity, data durability and restore readiness. Require database-specific recovery and data-integrity evidence.

## 8. Lab A — Offline change-risk evaluator

Use Python 3.10+ from the repository root. The [forecast exercise](../labs/chapter-113/forecast.py) provides 21 consecutive synthetic daily peak arrival rates in jobs per hour. The [risk evaluator](../labs/chapter-113/risk_gate.py) consumes the stressed forecast and reports individual point contributions and failed controls.

```bash
cd infrastructure-as-code/labs/chapter-113
python3 forecast.py
```

For days 8 through 21, forecast each day using the same weekday one week earlier. Compare with yesterday's observation on the same 14 dates. Mean absolute error is the sum of absolute forecast errors divided by the number of evaluated dates. The weekly baseline gives 4 jobs/hour and the previous-day baseline gives about 11.71 jobs/hour. Each prediction uses only earlier observations.

The next Monday estimate is 72 jobs/hour. Adding the largest positive historical error of 4 yields a stress case of 76. This small sample supplies no statistical coverage guarantee. The program rounds the demand percentage upward to a hundredth of a percentage point. Confirm source timestamps, daily alignment and missing dates before building the input series.

| Scenario | Surviving jobs/hour | Stressed demand | Points | Result |
|---|---:|---:|---:|---|
| Lose 20 of 120 | 100 | 76% | 6 + 2 = 8 | REVIEW_READY |
| Lose 40 of 120 | 80 | 95% | 6 + 40 = 46 | NO_GO for capacity and score |
| Separate database example with missing restore proof | — | 65% projected | 6 | NO_GO for restore |

The first two scenarios use two drift records and the latest observed peak of 43 jobs/hour against 120 installed. Use the loss scenario that matches the actual failure domain. The script deliberately prints both allowed and denied examples. Its process exit code cannot authorize a deployment.

## 9. Lab B — Negative tests and native plan comparison

Stay in the lab directory. Run the [original gate scenarios](../labs/chapter-113/test_risk_gate.py) and [forecast, plan and boundary tests](../labs/chapter-113/test_analysis.py).

```bash
python3 -m unittest discover -p 'test_*.py' -v
```

Expect 23 tests, including a matrix of 792 combinations of drift, destruction, privilege and utilization. The summary rejects duplicate JSON keys, nonstandard numeric constants and malformed deferral fields. The tests cover both replacement orders, missing recovery proof, stale evidence, unexpected tenant values and non-finite numbers.

**Optional CLI exercise.** With Bash and the corresponding CLI installed, run the [plan comparison](../labs/chapter-113/run-plans.sh). Tested with Terraform 1.11.4 and OpenTofu 1.9.1. Use a clean local CLI profile.

```bash
bash run-plans.sh terraform
bash run-plans.sh tofu
```

The script creates a temporary local configuration with one built-in terraform_data resource and empty state. It saves two plans, streams their JSON to the [restricted summary script](../labs/chapter-113/plan_summary.py) and removes the temporary directory. No apply occurs.

| Plan | Detailed exit | Observed records | Proposed records |
|---|---:|---:|---:|
| Normal | 2 | 0 | 1 |
| Refresh-only | 0 | 0 | 0 |

With the detailed exit option, 2 means a successful plan with changes, 0 means no changes and 1 means an error. Neither a difference nor a clean result establishes authorization. This exercise demonstrates a configuration-only change. Live drift detection still requires Lab C.

The summary counts supported non-no-op resource entries. It excludes output-only changes and stops on unsupported actions, imports, moved addresses and explicitly incomplete plans. It cannot certify coverage, deduplicate real resource identities, inspect IAM policy semantics or establish approval. Never send raw plan JSON to a model or unrestricted CI log.

## 10. Lab C — Drift detection and change-risk workflow (manual)
1. Provision disposable staging IaC resources using a protected, versioned backend.
2. Establish read-only drift detection and capture an approved baseline plan.
3. Introduce one controlled, non-sensitive staging drift and record cloud audit evidence.
4. Compare the pinned Git revision, prior state, refresh-only and normal plans, and actual provider state. Capture the state version and observation times. Repeat if concurrent writes invalidate the comparison.
5. Classify drift as expected, authorized emergency, security-sensitive or unexplained.
6. Collect CI, Kubernetes, cost and SLO telemetry with timestamps and provenance.
7. Produce a heuristic risk score; compare with a human reviewer assessment.
8. Test a proposed privileged change and verify deterministic policy denies automation.
9. Have the owner reconcile the staging resource through a separately reviewed change. Verify service health and repeat the plans. Stop on unexpected deletes, degraded SLOs or lost audit coverage.
10. Preserve sanitized evidence and destroy only approved disposable resources.

## 11. Lab D — Capacity forecasting and DBRE safeguards (manual)
1. Generate synthetic staging CPU, memory, disk and runner queue metrics.
2. Compute historical baseline and a simple forecast; document forecast error.
3. Simulate a projected capacity threshold breach and test alerting.
4. Model database storage growth, replication lag, PITR retention and recovery headroom.
5. Request a synthetic database parameter change; verify DBRE approval is required.
6. Demonstrate that a low heuristic score cannot bypass missing backup or recovery evidence.
7. Record false-positive and false-negative examples and reviewer feedback.
8. Validate that no AI suggestion can directly execute database failover or state mutation.

## 12. Troubleshooting scenarios

| Failure | Evidence | Safe response |
|---|---|---|
| False-positive drift | controller-owned field | refine ignore rules |
| False-negative drift | missing resource | audit scope |
| Stale plan | old plan timestamp | regenerate |
| Wrong tenant scope | access mismatch | deny |
| Backend state lock | lock event | inspect owner |
| Unreviewed console change | cloud audit | security review |
| Provider schema change | version diff | pin and test |
| Missing metric series | scrape gaps | restore telemetry |
| Forecast seasonality error | residual pattern | retrain baseline |
| Capacity spike | queue/utilization | preserve headroom |
| Risk score uncalibrated | no outcomes | human review |
| AI invents resource | unsupported ID | reject |
| Prompt injection in logs | adversarial text | ignore instructions |
| Sensitive plan leaked | data exposure | revoke/rotate |
| Plan hash mismatch | artifact check | reapprove |
| SLO error budget depleted | burn alert | review rollout |
| GitOps reconciliation loop | sync events | fix Git source |
| IAM privilege expansion | policy diff | block |
| Database PITR gap | backup audit | DBRE NO-GO |
| Rollback fails | recovery drill | incident command |

## 13. Production runbooks

**RB-01 Drift triage:** preserve read-only plan, state version and cloud audit trail.

**RB-02 Security drift:** halt deployment, assess exposure and escalate to security.

**RB-03 Forecast anomaly:** verify telemetry, seasonality, quotas and capacity headroom.

**RB-04 Risk score disagreement:** document evidence, reviewer decision and model limitation.

**RB-05 AI unsafe recommendation:** quarantine output, block execution and review controls.

**RB-06 State divergence:** preserve locks and snapshots; reconcile via approved plan.

**RB-07 Kubernetes/GitOps drift:** compare controller ownership and Git desired state.

**RB-08 DBRE capacity incident:** assess storage/IOPS, replication, backups and data correctness.

**RB-09 Failed change rollback:** stop further automation, recover and validate service transactions.

**RB-10 Predictive operations review:** evaluate drift coverage, prediction errors, incidents and false alarms.

## 14. Enterprise acceptance (100 points)

| Domain | Points |
|---|---:|
| Drift coverage and classification | 15 |
| Evidence freshness and provenance | 10 |
| Capacity forecast and validation | 15 |
| Deterministic policy and plan binding | 15 |
| Tenant isolation and least privilege | 10 |
| AI safety and recommendation evaluation | 10 |
| SLO/rollback and incident response | 10 |
| DBRE capacity, backup and recovery | 10 |
| Audit and ownership | 5 |
| **Total** | **100** |

**Acceptance:** at least 90/100 and mandatory live proof of tenant isolation, policy fail-closed, fresh plan and telemetry, reviewed production changes, tested rollback, accurate audit and DBRE approval where data is affected. Any mandatory failure yields **NO-GO**.

## 15. Cleanup and next chapter
Preserve sanitized plans, forecast error reports, approval records, SLO evidence and review outcomes. Avoid treating heuristic or AI-derived scores as production safety certification.

> **Operational check.** Preserve unknown fields from plan JSON as uncertainty in risk analysis. Do not score them as known safe values. [Terraform JSON format](https://developer.hashicorp.com/terraform/internals/json-format).

## 16. References and further reading

- [Terraform plan](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [OpenTofu plan](https://opentofu.org/docs/cli/commands/plan/)
- [Terraform JSON format](https://developer.hashicorp.com/terraform/internals/json-format)
- [OpenTofu JSON format](https://opentofu.org/docs/internals/json-format/)
- [Argo CD diff customization](https://argo-cd.readthedocs.io/en/stable/user-guide/diffing/)
- [Kubernetes Horizontal Pod Autoscaling](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
- [Hyndman and Athanasopoulos — Simple forecasting methods (Chapter 5)](https://otexts.com/fpp3/toolbox.html)
- [Hyndman and Athanasopoulos — Time series cross-validation (Chapter 5)](https://otexts.com/fpp3/toolbox.html)
- [Hyndman and Athanasopoulos — Forecast accuracy (Chapter 5)](https://otexts.com/fpp3/toolbox.html)
- [Scikit-learn probability calibration](https://scikit-learn.org/stable/modules/calibration.html)
- [OWASP prompt injection guidance](https://genai.owasp.org/llmrisk/llm01-prompt-injection/)
- [NIST AI Risk Management Framework](https://www.nist.gov/itl/ai-risk-management-framework)

[← 112](112-enterprise-iac-event-driven-automation-workflow-orchestration-closed-loop-operations.md) · [Part 23](../README.md#part-23) · [Contents](../README.md) · [Lab 113](../labs/chapter-113/) · [114 →](114-enterprise-iac-automation-safety-guardrails-human-in-the-loop-governance.md)
