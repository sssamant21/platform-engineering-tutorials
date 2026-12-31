# Chapter 098 — IaC Cost Forecasting, Budget Governance, Anomaly Detection and FinOps Automation

[← 097](097-iac-cost-allocation-showback-chargeback-shared-platform-cost-models.md) · [Part 20](../README.md#part-20) · [Contents](../README.md) · [Lab 098](../labs/chapter-098/) · [099 →](099-iac-cost-optimization-rightsizing-commitments-reliability-aware-finops-engineering.md)

**Part 20 — FinOps · Chapter 098/120 · Enterprise SRE/DBRE**

## 1. The decision

Seven days into October, a staging team has spent $910 of its $4,000 monthly budget. Should the team approve more capacity? By the end of this [offline lab](../labs/chapter-098/README.md), you will distinguish a projected overrun from a sudden change in usage, test the forecast against held-out data and explain which evidence the reviewer needs.

Use Bash and Python 3.10+ with the standard library. Terraform and OpenTofu are optional for the final exercise. All examples use synthetic records and a simulated receipt. No command contacts a budget owner or changes infrastructure.

## 2. Establish what the numbers mean

Keep the original export and manifest immutable. Record account, allocation owner, currency, cost basis, usage interval, export time and revision. Reconcile line totals with the same provider scope before allocating shared costs using Chapter 097. Keep refunds and credits in a separate signed reconciliation ledger if the model accepts only nonnegative spend. Avoid counting both shared pools and their allocations.

The exercise freezes time at 04:00 UTC on October 8, 2026. The 02:00 export contains October 1–7 for offline-098, owned by platform-sre, in amortized USD. October 8 is still open. A recent export can still omit a closed day. Reject gaps, duplicated identifiers, incomplete rows and owner mismatches. Never substitute zero for missing data.

The fixture requires a same-day export with an exact whole-hour age, stricter than the 48-hour outer limit. Its daily IDs are synthetic. A real adapter must handle many lines per day, revisions, provider-specific delays and local billing boundaries. Keep the original as-of snapshot when recalculating revised totals.

## 3. Forecast the right horizon

| Quantity | Calculation | Result |
|---|---|---:|
| Observed spend | $100 through $160 in $10 steps | $910 |
| Mean daily cost | $910 ÷ 7 | $130 |
| Remaining cost | (31 − 7) × $130 | $3,120 |
| Projected total | $910 + $3,120 | $4,030 |
| Projected variance | $4,030 − $4,000 | +$30 |

Compare the full-period projection with the budget. Adding observed spend to a full 31-day estimate would count the first week twice. Compute on unrounded amounts and round only for display. A shortened horizon is useful for a planning window but cannot stand in for month-end.

The mean assumes a stable daily rate. If a new storage tier adds $5 per day for the final 10 days, the revised scenario is $4,080. Check whether the change was already included in observed usage. For Elasticsearch, separate retained GB-days from node hours and snapshot storage. A larger index may raise storage costs well before another node is needed.

## 4. Budget and anomaly decisions

| Share of budget | State | Owner response in this exercise |
|---|---|---|
| Below 50% | OK | Monitor |
| 50% to below 80% | NOTICE | Send an informational update |
| 80% to below 100% | WATCH | Confirm delivery and inspect drivers |
| 100% or more | BREACH | Confirm delivery and review the variance with Finance |
| Invalid amount or limit | UNKNOWN | Investigate the inputs |

Actual spend is 22.75% and projected spend is 100.75%. A projected BREACH warrants review even though actual spend is OK. The latest day costs $160 versus a prior six-day mean of $125. The increase is $35 but the ratio is only 1.28. This detector requires both a $20 increase and at least 1.5 times the baseline. The anomaly result is OK. A zero baseline needs separate new-service review.

For WATCH or BREACH, the lab checks the higher severity, favoring actual on a tie. Match the receipt to the account, month, plan version, owner, signal, severity and export digest. Use fixed-width UTC timestamps (YYYY-MM-DDTHH:MM:SSZ). A correction to the export needs a new receipt even if the alert level stays the same. The digest links the simulation to one snapshot. Authenticate real delivery evidence independently. Delivery must follow export and arrive within five minutes of sending, by the review time. A missing receipt gives QUARANTINE. A valid receipt still leaves this forecast on HOLD. Only eligible low-risk changes can reach PROPOSAL_ONLY. None of these states grants permission to deploy.

## 5. Test the forecast before relying on it

At each cutoff use only observations available then. Predict the next day, advance the cutoff and repeat. Compare the month-to-date mean with yesterday and the same weekday last week. The synthetic July–September series includes weekday effects, growth and a burst. The first seven days of each month supply history.

| Model and horizon | Predictions | MAE in USD | WAPE | Bias in USD |
|---|---:|---:|---:|---:|
| Month-to-date mean, next day | 71 | 14.89 | 11.03% | −3.55 |
| Previous day, next day | 71 | 11.32 | 8.39% | −0.34 |
| Prior weekday match, next day | 71 | 4.62 | 3.42% | −2.08 |
| Month-to-date mean after day seven, month-end | 3 | 134.19 | 3.27% | −134.19 |

Error equals forecast minus actual. Bias averages signed errors and MAE averages their magnitudes. WAPE divides total absolute error by total absolute actuals, expressed as a percentage. A zero denominator returns None. Negative bias indicates underprediction. The weekday model wins on daily MAE here. Three monthly outcomes provide little evidence about future monthly accuracy. Before adoption, replay real as-of snapshots through peak seasons, score each required horizon and measure missed breaches and false alarms.

## 6. Connect IaC policy to operations

| Platform | Integration check |
|---|---|
| AWS | Match the Cost Explorer forecast metric and scope. Cost Anomaly Detection uses net unblended cost, which can differ from this amortized example. Review AWS Budgets actions separately for automatic or manual approval. |
| Azure | Check the Cost Management budget scope, actual or forecast conditions and recipients. Where supported, test the action group and verify downstream delivery. |
| Google Cloud | Check billing account and project filters. Test the Pub/Sub consumer with duplicate notifications. Distinguish alerts-only budgets from [spend cap budgets](https://docs.cloud.google.com/billing/docs/how-to/budgets-spend-caps). For an eligible service, a project spend cap can pause new usage based on estimated gross cost. Do not assume a fixed ceiling on the final invoice. |

Separate read-only ingestion from notification and deployment identities. Deduplicate events by scope, period, budget revision, signal and threshold. Record delivery attempts and an independently verified receipt. Escalate missing delivery through a second channel. Keep human acknowledgement separate from transport delivery.

Require the service owner and Finance to review planned spend. DBRE should verify spare capacity, service-level objectives (SLOs), acceptable data loss (RPO) and recovery time (RTO). Stop a proposed reduction if recovery evidence is missing. Never automatically disable backups or shrink a database on a budget alert.

## 7. Hands-on lab

Run these blocks in one shell, starting at the repository root. The preflight expects an explicit rejection of the unsafe fixture. A parsing error must fail the exercise.

~~~bash
cd infrastructure-as-code/labs/chapter-098
bash run-preflight.sh
~~~

Reproduce the HOLD and the four rows above. Inspect fixtures/budget.json and fixtures/receipt.json to trace the owner and signal.

~~~bash
python3 review.py
python3 backtest.py
~~~

Check exact boundaries and the failure path without editing the saved fixtures.

~~~bash
python3 - <<'LAB'
from anomaly import classify
from budget_gate import evaluate
from billing_gate import ROOT, POLICY, read
from review import review
assert classify(150, 100) == "REVIEW"
assert classify(149, 100) == "OK"
assert classify(150, 0) == "UNKNOWN"
assert evaluate(2000, 3200, 4000)["actual"] == "NOTICE"
assert evaluate(2000, 3200, 4000)["projected"] == "WATCH"
doc, plan, change = [read(ROOT / (name + ".json"))
                     for name in ("safe", "budget", "change-safe")]
assert review(doc, POLICY, plan, change)["decision"] == "QUARANTINE"
LAB
~~~

With both CLIs installed, run the separate input validation plans. Each engine should accept one proposal and reject seven invalid inputs. These checks cover metadata, positive whole cents and ordered thresholds. They create no provider budget.

~~~bash
bash run-plan.sh terraform
bash run-plan.sh tofu
~~~

Submit the cutoff, observed and projected totals, detector result, receipt evidence and decision. Explain why the $30 projected excess alone cannot justify removing a replica. Use the [acceptance rubric](../labs/chapter-098/acceptance.md) to record outstanding live checks.

## 8. Sixty production SRE/DBRE incident scenarios

| # | Scenario | First safe investigation |
|---|---|---|
| 1 | AWS CUR/Data Exports: missing daily export | Compare manifest and latest partition with the export schedule. Hold the forecast until backfill. |
| 2 | AWS CUR/Data Exports: budget threshold crossed | Identify the budget period and whether the trigger used actual or forecast spend. |
| 3 | Azure Cost Management: late adjustment changes baseline | Compare usage dates and posting dates across the two export revisions. |
| 4 | Azure Cost Management: critical budget page undelivered | Trace the action group delivery and contact the backup responder. |
| 5 | GCP Billing BigQuery: duplicate usage lines | Check whether the query joins repeated labels or overlapping export tables before deduplication. |
| 6 | GCP Billing BigQuery: anomaly detector false positive | Compare the flagged SKU with approved backfill traffic and the prior weekday. |
| 7 | Terraform: amortized versus actual mismatch | Align the plan estimate and export on the same commitment amortization rule. |
| 8 | Terraform: anomaly detector false negative | Replay the missed interval against the detector filters and minimum dollar increase. |
| 9 | OpenTofu: credit counted twice | Trace credit IDs across the raw ledger and allocated totals. |
| 10 | OpenTofu: forecast underestimates storage growth | Compare retained GB-days with the volume growth assumed in the plan. |
| 11 | Pulumi: wrong billing account | Compare stack provider identity with the approved payer and linked accounts. |
| 12 | Pulumi: forecast overestimates savings | Reprice the preview including minimum commitments and resources that remain active. |
| 13 | CloudFormation: unknown cost center | Resolve the stack owner through the account registry and isolate unmapped spend. |
| 14 | CloudFormation: unsafe optimization proposed | Inspect the change set for replacements and lost redundancy before approval. |
| 15 | Bicep: ownership tag drift | Compare deployed tags with module inputs and policy assignments. |
| 16 | Bicep: unapproved automation action | Pause the deployment job and verify the approval record and identity. |
| 17 | Ansible: stale forecast window | Check scheduler timestamps and the latest complete usage date. |
| 18 | Ansible: missing evidence for finance review | Recover the job revision, input manifest and redacted calculation output. |
| 19 | EKS: seasonality ignored | Compare node hours across matching weekdays and scheduled batch workloads. |
| 20 | EKS: currency basis mismatch | Check the billing currency and effective FX date for node and pod rates. |
| 21 | AKS: holiday peak overlooked | Replay the prior holiday load and check autoscaler headroom. |
| 22 | AKS: refund treated as spend | Inspect signed adjustment records before recomputing cluster spend. |
| 23 | GKE: budget threshold crossed | Separate node pool growth from persistent disks and network charges. |
| 24 | GKE: usage units changed | Compare SKU unit metadata before converting seconds to hours. |
| 25 | PostgreSQL: critical budget page undelivered | Use the alternate on-call route and check the database ownership mapping. |
| 26 | PostgreSQL: zero baseline causes division error | Inspect newly enabled storage or I/O meters before setting an absolute alert. |
| 27 | Aurora: anomaly detector false positive | Compare reader scaling and I/O with the scheduled reporting window. |
| 28 | Aurora: partial billing day mistaken for savings | Check the last complete writer and reader usage intervals. |
| 29 | RDS: anomaly detector false negative | Replay provisioned IOPS and backup charges against excluded dimensions. |
| 30 | RDS: network egress spike | Correlate transfer charges with replica placement and client regions. |
| 31 | MongoDB: forecast underestimates storage growth | Compare data, index and oplog growth with disk expansion events. |
| 32 | MongoDB: capacity reservation idle | Check eligible instance families and regions against reserved capacity. |
| 33 | Redis: forecast overestimates savings | Include minimum shard counts, replicas and failover capacity in the estimate. |
| 34 | Redis: backup cost growth | Compare snapshot frequency, retained bytes and destination region. |
| 35 | Kafka: unsafe optimization proposed | Check broker failure tolerance, replica placement and in-sync replicas before resizing. |
| 36 | Kafka: tenant allocation skew | Compare tenant ingress and replicated bytes with the allocation weights. |
| 37 | MSK: unapproved automation action | Suspend the change job and preserve the broker configuration and audit trail. |
| 38 | MSK: SLO degraded after cost change | Check consumer lag and under-replicated partitions. Invoke the approved recovery plan. |
| 39 | Elasticsearch: missing evidence for finance review | Rebuild the estimate from node hours, storage and snapshot invoices. |
| 40 | Elasticsearch: missing daily export | Compare domain inventory with the missing payer partition before inferring savings. |
| 41 | OpenSearch: currency basis mismatch | Normalize service and invoice currency using the approved rate for that period. |
| 42 | OpenSearch: late adjustment changes baseline | Trace revised instance hours to the usage date and keep both snapshots. |
| 43 | Snowflake: refund treated as spend | Check the sign of the adjustment against the contracted credit price. |
| 44 | Snowflake: duplicate usage lines | Check warehouse metering grain before joining query history. |
| 45 | Kubernetes PVC: usage units changed | Verify GiB versus GB and the duration used for volume billing. |
| 46 | Kubernetes PVC: amortized versus actual mismatch | Reconcile allocated disk charges with the effective rate and invoice schedule. |
| 47 | Cloud NAT: zero baseline causes division error | Check newly routed subnets and processed bytes using an absolute limit. |
| 48 | Cloud NAT: credit counted twice | Trace the adjustment through the gateway and tenant ledgers. |
| 49 | Cross-region egress: partial billing day mistaken for savings | Wait for both regions to finish reporting before comparing full days. |
| 50 | Cross-region egress: wrong billing account | Check the payer mapping for source and destination network accounts. |
| 51 | OpenTelemetry: network egress spike | Compare exporter destinations, retries and payload volume across regions. |
| 52 | OpenTelemetry: unknown cost center | Resolve service ownership from the catalog and isolate unattributed telemetry. |
| 53 | Prometheus: capacity reservation idle | Compare reserved capacity with scrape volume and required failover headroom. |
| 54 | Prometheus: ownership tag drift | Trace service discovery labels to the responsible namespace owner. |
| 55 | GPU platform: backup cost growth | Inspect checkpoint frequency, retained versions and storage tier. |
| 56 | GPU platform: stale forecast window | Check the last completed training job and the GPU-hour export cutoff. |
| 57 | Reserved Instances: tenant allocation skew | Reconcile covered hours and unused commitment against the sharing policy. |
| 58 | Reserved Instances: seasonality ignored | Compare coverage across peaks and troughs before recommending renewal. |
| 59 | Savings Plans: SLO degraded after cost change | Check concurrent capacity changes and restore service under the incident plan. |
| 60 | Savings Plans: holiday peak overlooked | Model peak eligible hourly spend separately from the sustained commitment floor. |

## 9. Twelve production runbooks

**R1 — Missing usage**

Data Engineering checks the export manifest, backfills missing partitions and reruns validation. Resume after daily totals reconcile.

**R2 — Duplicate charges**

FinOps isolates the affected revision and compares source keys before and after joins. Release only when allocations conserve total cost.

**R3 — Revised invoice**

Finance preserves the original forecast, posts an auditable correction and reconciles the revised balance.

**R4 — Wrong scope**

The platform owner quarantines the report, verifies account and currency against the registry and reruns for the approved scope.

**R5 — Forecast breach**

The service owner quantifies the remaining daily allowance, checks scheduled demand and records Finance’s decision. In this example $3,090 over 24 days allows $128.75 per day.

**R6 — Actual breach**

Finance confirms the posted amount and contacts the cost owner. Record the approved exception or revised spending plan and its expiry.

**R7 — New service**

The on-call engineer checks first usage against deployment records and an absolute spending limit. Establish a baseline after sufficient complete days.

**R8 — Usage spike**

SRE splits price and quantity effects by SKU, checks traffic and recent releases, then documents the confirmed driver or opens an incident.

**R9 — Missed alert**

The responder uses the alternate channel, traces the failed delivery and tests a new event. Close after confirming receipt with the intended owner.

**R10 — Repeated alert**

The notification owner inspects the deduplication key and retries. Replay a duplicate and a higher severity to verify only the duplicate is suppressed.

**R11 — Unsafe savings proposal**

DBRE blocks the change and models failover and restore capacity. Reopen after capacity tests and owner approval.

**R12 — Reliability regression**

The incident commander stops rollout and invokes the approved rollback. Confirm latency, replication health and recovery objectives before resuming optimization.

## 10. Troubleshooting guide

| Symptom | Likely cause | Response |
|---|---|---|
| Forecast drops to zero | missing export treated as zero | UNKNOWN, restore source |
| Forecast doubles | duplicate days or mixed cost basis | deduplicate and reconcile |
| Budget alarm missing | wrong route or stale feed | test receipt end-to-end |
| Frequent tiny anomalies | missing dollar floor | tune absolute and relative thresholds |
| Unexpected savings | credit/refund or late adjustment | separate financial adjustments |
| Database latency worsens | unsafe rightsizing | stop automation and restore capacity |
| Cloud total differs from forecast | tax, amortization or seasonality | compare like-for-like and document variance |
| Alert fatigue | poor owner routing and no dedupe | group by scope and incident |

## 11. 100-point final assessment

| Domain | Points |
|---|---:|
| Architecture, provenance, IAM and billing semantics | 15 |
| Forecasting, completeness and backtesting | 20 |
| Budget thresholds, ownership and alert delivery | 20 |
| Offline labs, tests and anomaly logic | 20 |
| Automation safety and SRE/DBRE reliability | 15 |
| Incident runbooks, reconciliation and independent review | 10 |
| **Total** | **100** |

Pass >=85 with no critical failure. Critical: wrong account, invented zero-spend, unsupported currency/basis, false budget receipt, destructive automated cost change, degraded SLO, or DBRE RPO/RTO breach. Native provider, alert and database acceptance remain pending.

> **Operational check.** AWS budget notifications can lag usage. Do not depend on a budget alert as an instantaneous spending limit. [AWS Budgets](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html).

## 12. Official references and next chapter

- [FinOps forecasting](https://www.finops.org/framework/capabilities/forecasting/)
- [FinOps budgeting](https://www.finops.org/framework/capabilities/budgeting/)
- [FinOps anomaly management](https://www.finops.org/framework/capabilities/anomaly-management/)
- [AWS Budgets](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html)
- [AWS budget actions](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-controls.html)
- [AWS anomaly detection](https://docs.aws.amazon.com/cost-management/latest/userguide/manage-ad.html)
- [AWS Cost Explorer forecast](https://docs.aws.amazon.com/aws-cost-management/latest/APIReference/API_GetCostForecast.html)
- [Azure budgets](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/tutorial-acm-create-budgets)
- [Azure cost analysis](https://learn.microsoft.com/en-us/azure/cost-management-billing/understand/analyze-unexpected-charges)
- [Google Cloud budgets](https://docs.cloud.google.com/billing/docs/how-to/budgets)
- [Google programmatic notifications](https://docs.cloud.google.com/billing/docs/how-to/budgets-programmatic-notifications)
- [Time series cross-validation (Chapter 5)](https://otexts.com/fpp3/toolbox.html)
- [Forecast accuracy (Chapter 5)](https://otexts.com/fpp3/toolbox.html)

**Chapter 099 — IaC Cost Optimization, Rightsizing, Commitments and Reliability-Aware FinOps Engineering.**

[← 097](097-iac-cost-allocation-showback-chargeback-shared-platform-cost-models.md) · [Part 20](../README.md#part-20) · [Contents](../README.md) · [Lab 098](../labs/chapter-098/) · [099 →](099-iac-cost-optimization-rightsizing-commitments-reliability-aware-finops-engineering.md)
