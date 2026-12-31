# Chapter 100 — Enterprise IaC FinOps Governance, Cost Optimization and Reliability Acceptance Capstone

[← 099](099-iac-cost-optimization-rightsizing-commitments-reliability-aware-finops-engineering.md) · [Part 20](../README.md#part-20) · [Contents](../README.md) · [Lab 100](../labs/chapter-100/) · [101 →](101-iac-disaster-recovery-foundations-rpo-rto-backup-architecture-recovery-design.md)

**Part 20 · FinOps · Chapter 100 of 120**

## 1. The decision

A service owner proposes reducing a staging pool from ten nodes to nine and buying a compute discount. Finance expects a lower invoice. DBRE needs proof that a failed node and a restore will still leave the service within its objectives. Decide separately whether to rehearse the resize, purchase the discount or report realized savings.

**Worked verdict** — Allow the nine-node proposal into staging review. Decline the proposed purchase under the example demand pattern. Withhold production approval and any realized savings claim until independent live evidence is available.

The [offline lab](../labs/chapter-100/README.md) combines the methods from Chapters 096–099 in one new synthetic dataset. It runs independently of those labs. All limits, sample identities and timestamps below are training policy choices.

## 2. Evidence and ownership

| Decision | Accountable reviewer | Evidence required |
|---|---|---|
| Billing scope | Finance | Account, period, basis, original export, invoice and adjustments |
| Shared costs | Platform owner | Meter, allocation rule, rounding policy and owner totals |
| Forecast | FinOps | Closed days, historical predictions, actuals and explanations for outliers |
| Capacity | SRE | Peak demand, lost-node simulation, saturation and error budget |
| Recovery | DBRE | Restore point, elapsed recovery, data integrity, quorum and rollback evidence |
| Promotion | Change owner | Exact plan, independent approvals, canary outcome and rollback readiness |

Use separate read-only collection and deployment identities. Store invoices, plan files and sensitive telemetry in restricted storage. Retain references, revisions, timestamps and redacted summaries in the review record. A changed plan or evidence bundle requires renewed review.

## 3. Reconstruct the decision

### 3.1 Billing and allocation

The September invoice is 100,000 USD cents. The ledger uses billed cost. If a provider export uses amortized amounts, reconcile timing differences before comparing with an invoice. In this exercise the three rows already include all applicable adjustments. Real signed credits, refunds, tax and support need a documented reconciliation before entering this nonnegative ledger.

| Cost owner | Direct cost | Share of $100.01 pool | Final amount |
|---|---:|---:|---:|
| Search | $499.99 | $60.01 | $560.00 |
| Orders | $400.00 | $40.00 | $440.00 |
| Total | $899.99 | $100.01 | $1,000.00 |

Split the shared cost using weights 3 and 2. The exact shares are 6,000.6 and 4,000.4 cents. Round down, then give the remaining cent to the largest fractional remainder. Resolve ties by owner name. Remove the shared row from the final ledger. The lab verifies both owner amounts because a balanced total can conceal an incorrect allocation. Showback explains the result to owners. Chargeback requires separate authorization to post it.

### 3.2 Forecast and anomaly review

The clock is fixed at October 8, 2026, 04:00 UTC. The export arrived at 02:00. Record the export and approval times in fixed-width UTC (YYYY-MM-DDTHH:MM:SSZ). October 1–7 contain $220 of closed-day spend. The projected full month is $220 × 31 ÷ 7, or **$974.29**. The gate compares exact cents against the 80% watch threshold of a $1,250 budget. It blocks at $1,000 or higher. The forecast is below that threshold.

Compare the last day with the first six. An increase must reach both $20 and 1.5 times the prior mean to trigger review. A zero baseline blocks comparison. Four synthetic weekly forecast and actual pairs give mean absolute error of $5 and signed bias of $0. The limits are $10 and $5 respectively. Balanced positive and negative errors can hide large misses, so test both measures. The example scores supplied pairs. Use dated rolling holdouts and additional seasons before adopting a forecasting model.

### 3.3 Price the two proposals independently

The monthly quote falls from $1,000 to $800. The **$200 projection** assumes the quoted price is comparable. Removing one of ten identical nodes alone would save only 10% of node cost. Obtain the price breakdown before relying on the difference.

The trial contract charges $70 per hour for up to $100 of on-demand-equivalent usage. Demand is $0 and $200 in consecutive hours. The unused first hour cannot transfer to the second. Total cost is $140 in fees plus $100 uncovered usage, a **$40 loss** against $200 on demand. This two-hour stress case excludes the purchase from the plan. Never add the hourly loss to the monthly estimate without matching periods. Evaluate actual product eligibility, term, scope and remaining demand after resizing before any separate purchase decision.

### 3.4 Check reliability under failure

The historical CPU and memory figures are 52% and 56%. With nine proposed nodes and one failure, eight survivors carry the original load. Assuming identical nodes and even redistribution, CPU reaches 52 × 10 ÷ 8 = 65% and memory reaches 56 × 10 ÷ 8 = 70%. The binding resource leaves **30% headroom**. The eight-node proposal would leave seven survivors and only 20% headroom. Chapter 100 deliberately uses a stricter 30% minimum than Chapter 099. Neither policy is a universal sizing rule.

For a 99.9% request-success objective, the allowed error fraction is 0.001. Five failures in 10,000 requests produce a burn rate of 0.0005 ÷ 0.001 = **0.5**. The rehearsal requires burn at or below 1, observed p99 CPU at or below 70% and positive traffic. Use multiple windows and compare with a control in live operations.

The recovery point objective (RPO) allows 300 seconds of data loss. The recovery time objective (RTO) allows 1,800 seconds of interruption. The example reports 120 and 900 seconds respectively. Both pass. A successful backup alone cannot establish recoverability. Verify restoration, point-in-time recovery (PITR), data integrity and service readiness separately.

## 4. Run the offline labs

Start at the repository root with Bash and Python 3.10 or newer. Keep the same shell for each block. All fixture money values are integer cents.

~~~bash
cd infrastructure-as-code/labs/chapter-100
bash run-preflight.sh
~~~

The safe report must return STAGING_ONLY. The unsafe fixture changes recovery time to 1,801 seconds. Expect BLOCK with recovery and four stale approvals. The command exits successfully only when the expected decisions and tests pass. The CLI uses status 0 for staging eligibility, 1 for policy denial and 2 for usage or input parsing errors.

The [component checks](../labs/chapter-100/finops_gate.py) test candidate fields and ledger shape. Use [the integrated review](../labs/chapter-100/capstone.py) for the complete exercise. Each simulated role has a distinct allowed identity and references the digest of all evidence except the approvals. A digest alone cannot authenticate a reviewer. Production requires an independently protected approval record.

~~~bash
python3 - <<'LAB'
from capstone import read, review, audit, score, LIMITS, CRITICAL
d = read("fixtures/safe.json")
assert review(d)["decision"] == "STAGING_ONLY"
d["workload"]["memory"] = 57
result = review(d)
assert "failover" in result["failed"]
assert result["decision"] == "BLOCK"
proof = dict.fromkeys(CRITICAL, True)
assert score(LIMITS, dict(proof, restore=False)) == "NO_GO"
print(audit(100000, 100, 96000, 120, True))
LAB
~~~

The audit uses a separate linear variable-cost example. At 100 units for $1,000, unchanged unit cost would imply $1,200 for 120 units. A $960 bill represents a $40 invoice decrease and a $240 demand-adjusted benefit. These estimates overlap. Report them separately. Set the comparable flag only after verifying scope, price basis, demand mix and service outcomes. The function cannot inspect real invoices.

With both CLIs installed, exercise the [local plan](../labs/chapter-100/native/main.tf). The isolated output checks cover owner, staging scope, required metadata, node counts and spare capacity. The unchanged ten-node case is a safe control. The integrated fixture accepts only the reviewed nine-node plan.

~~~bash
bash run-plan.sh terraform
bash run-plan.sh tofu
~~~

Expect two accepted cases and eight rejected cases per engine. The plan has no cloud resources. The CI examples run only the Python preflight.

## 5. Collect independent live evidence

These exercises require authorized environments and are pending.

1. **Billing.** For each in-scope provider, preserve a complete closed period from AWS Data Exports, Azure Cost Management or Google Cloud Billing export to BigQuery. Record scope, basis, revision and invoice status. Reconcile each currency separately. Investigate late adjustments and duplicate joins before settlement.
2. **Forecast.** Replay historical cutoffs using data available on each date. Send a synthetic anomaly to an approved test route. Record delivery, acknowledgement, escalation and closure. Model commitment downside without placing an order.
3. **Kubernetes.** Verify the staging context and namespace. Inspect HPA, disruption budgets, requests, topology, volume placement and scheduling events. A current metrics snapshot cannot establish p99. A disruption budget limits qualifying voluntary evictions and cannot prevent a zone failure. Rehearse representative load and node or zone loss in isolation.
4. **DBRE.** Restore into an isolated target. Compare a known committed marker with the recovered point. Time recovery from interruption until service checks pass. For PostgreSQL, verify the base backup and uninterrupted required WAL sequence. Check replication, quorum and application-level correctness.
5. **Delivery.** Inspect the exact reviewed plan for replacements, deletes, drift and backend locking support. Confirm rollback capacity before an authorized staging canary. Stop on latency, error, lag or recovery regression. Use the tested recovery procedure and verify service and data integrity.
6. **Acceptance.** Gather separate Finance, SRE, DBRE and change-owner decisions. Production promotion requires a new authorized change decision. Reconcile the next comparable closed billing cycle before recording realized savings.

## 6. Production incident scenarios

| Scenario | Triage | Recovery |
|---|---|---|
| Billing export delayed | source freshness, row count | freeze forecasts and backfill |
| Duplicate cost lines | IDs and hashes | deduplicate and reconcile |
| Shared-node chargeback dispute | allocation weights | quarantine settlement |
| Savings double-counted | credits and commitment basis | rebuild cost baseline |
| Forecast false positives | seasonality and holdout errors | recalibrate |
| Commitment underutilization | eligible coverage | pause new purchases |
| K8s OOM after rightsizing | p99 memory and events | revert limits |
| PDB blocks consolidation | disruption budget | restore nodes |
| PostgreSQL checkpoint latency | IOPS and WAL | revert capacity |
| MongoDB replication lag | secondary lag/elections | restore headroom |
| Redis evictions | memory fragmentation | revert sizing |
| Kafka ISR shrink | broker disk/network | restore capacity |
| Backup lifecycle error | retention and PITR | halt deletion and restore test |
| Canary SLO regression | latency, burn rate | immediate rollback |
| Missing approval | audit/change record | block promotion |
| Unverifiable realized savings | invoices and usage | withhold acceptance |

## 7. Production runbooks

**RB-01 Billing** — freeze settlement, validate lineage and invoice, correct and obtain Finance approval.

**RB-02 Forecast** — stop automated budget decisions, backfill, backtest and document error.

**RB-03 Allocation** — reproduce deterministic cents, resolve ownership, reconcile total.

**RB-04 Commitments** — inspect utilization, eligibility and term and pause purchases pending review.

**RB-05 Kubernetes** — restore requests/nodes, inspect HPA/PDB/events, verify SLO recovery.

**RB-06 DBRE** — halt optimization, restore capacity, inspect replicas and verify restore/RPO/RTO.

**RB-07 IaC rollback** — compare approved baseline, lock state, revert via reviewed plan, verify telemetry.

**RB-08 Audit** — preserve checksums, UTC times, evidence owners, sanitized exports and decision log.

## 8. Final 100-point assessment

| Control | Points |
|---|---:|
| Billing provenance and invoice tie-out | 15 |
| Shared cost allocation and chargeback | 10 |
| Forecast backtesting and anomalies | 10 |
| Rightsizing and commitment economics | 15 |
| Kubernetes SLO and failover safety | 10 |
| DBRE backup, PITR, restore, RPO/RTO | 15 |
| IaC policy, approval, canary and rollback | 15 |
| Immutable evidence and realized savings | 10 |
| **Total** | **100** |

The rubric requires at least 90 points, each category within its maximum and all eight critical controls verified. The controls cover invoice tie-out, restoration, service objectives, rollback, independent approval, integrity, retention and authorization. A missing control gives NO_GO even at 100 points. REVIEW_ONLY indicates eligibility for independent review. The rubric never authorizes a deployment. Keep post-change financial acceptance separate from permission to rehearse.

Archive the redacted evidence and record unresolved checks in the [acceptance checklist](../labs/chapter-100/acceptance.md). Remove only disposable staging resources after checking ownership and retention. Preserve backups, evidence and contracts.

> **Operational check.** For first-time Google Cloud usage-cost exports to BigQuery, a US or EU multi-region dataset can include data from the start of the previous month. A supported single-region dataset starts at export enablement. Check coverage and backfill before reporting a zero-cost day. [Cloud Billing export coverage](https://docs.cloud.google.com/billing/docs/how-to/export-data-bigquery-tables).

## 9. Official references

- [AWS Data Exports](https://docs.aws.amazon.com/cur/latest/userguide/what-is-data-exports.html)
- [Azure Cost Management exports](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/tutorial-improved-exports)
- [Google Cloud Billing export to BigQuery](https://docs.cloud.google.com/billing/docs/how-to/export-data-bigquery)
- [FinOps allocation](https://www.finops.org/framework/capabilities/allocation/)
- [FinOps forecasting](https://www.finops.org/framework/capabilities/forecasting/)
- [FinOps rate optimization](https://www.finops.org/framework/capabilities/rate-optimization/)
- [Kubernetes disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [kubectl top](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_top/)
- [Terraform plan](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [OpenTofu plan](https://opentofu.org/docs/cli/commands/plan/)
- [PostgreSQL continuous archiving and PITR](https://www.postgresql.org/docs/current/continuous-archiving.html)
- [Google SRE error budget burn rates](https://sre.google/workbook/alerting-on-slos/)

[← 099](099-iac-cost-optimization-rightsizing-commitments-reliability-aware-finops-engineering.md) · [Part 20](../README.md#part-20) · [Contents](../README.md) · [Lab 100](../labs/chapter-100/) · [101 →](101-iac-disaster-recovery-foundations-rpo-rto-backup-architecture-recovery-design.md)
