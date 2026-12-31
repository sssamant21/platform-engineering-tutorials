# Chapter 096 — IaC Cost Observability, Cloud Billing Data, Tagging and FinOps Fundamentals

[← 095](095-enterprise-iac-observability-drift-slo-incident-response-reliability-acceptance-capstone.md) · [Part 20](../README.md#part-20) · [Contents](../README.md) · [Lab 096](../labs/chapter-096/) · [097 →](097-iac-cost-allocation-showback-chargeback-shared-platform-cost-models.md)

**Part 20 — FinOps · Chapter 096/120 · Enterprise SRE/DBRE**

## 1. Learning outcomes

A cost dashboard shows USD 15.90 for platform services and USD 4.10 for data services. The following day, the data team appears to spend nothing. Did a change save money, did the Azure export arrive late, or did the cost-center tag disappear?

In this [offline lab](../labs/chapter-096/README.md), trace the three provider records back to their source, explain missing ownership, allocate shared cents, reconcile a separate synthetic invoice and decide whether a proposed infrastructure change merits review. The figures are teaching examples.

## 2. Enterprise reference architecture

| Stage | Evidence | Release condition |
|---|---|---|
| Cloud export | Payer or billing scope, usage interval, export version, files and arrival times | All expected scopes and parts accounted for |
| Restricted landing area | Original bytes, manifest, source identity and access log | Verify provenance and prohibit silent replacement |
| Normalization | Provider adapter version, original fields, currency, cost basis, charge type and tags | Quarantine malformed rows and retain valid unmapped costs |
| Allocation | Effective-dated owner map, direct spend, shared pools and residuals | Totals agree before and after allocation |
| Finance review | Period, invoice ID, signed adjustments and recorded variance | Finance accepts each unexplained difference only through a documented exception |
| Engineering review | Unit cost, demand, change ID, performance and recovery evidence | Service owner and DBRE approve a reversible test |

Keep export configuration separate from read-only analysis. Limit raw billing access because resource names, negotiated rates and account identifiers can be sensitive. Never put credentials, patient details or other regulated identifiers in tags. Preserve a corrected export as a new version and record which earlier snapshot it supersedes. Replaying a snapshot must not append a second copy of its charges.

## 3. Cloud billing semantics

| Provider | What to inspect | Common failure |
|---|---|---|
| AWS | Data Exports CUR 2.0, payer and usage accounts, usage interval, service, region and charge type | Without resource-level configuration, rows can be aggregated. Check INCLUDE_RESOURCES and whether the service supplies an ID |
| Azure | Cost Management export scope, subscription, resource group, meter, currency and actual or amortized dataset | Adding actual and amortized views duplicates economic activity. Identify the dataset before summing |
| Google Cloud | Billing account, project, SKU, usage time, invoice month, currency and repeated credits | Expanding multiple credits into rows can duplicate the base charge. Sum credits within each source row first |

**AWS tags.** Confirm that a user-defined tag key is activated for cost allocation. Eligible management or standalone accounts can request backfill starting in the current month or one of the previous 12 months. This changes historical activation status. It cannot invent a tag for usage before the resource had that tag.

**Azure inheritance.** Parent tags do not automatically become resource tags. Cost Management tag inheritance, where supported and enabled, can attach parent tags to child usage records. Check actual resource metadata independently before declaring IaC compliant.

**Google Cloud credits.** For the standard credit convention, add the signed credit sum to cost. In BigQuery, a row-level expression is `cost + IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) AS c), 0)`. For accounting, use exact numeric conversions at the agreed precision before aggregation. Keep invoice month separate from the usage date and retain adjustment records.

**Choosing a view.** Use billed amounts for an invoice comparison and a documented effective or amortized view for consumption analysis. A commitment purchase and the allocated benefit can appear on different schedules. Never add both views together. If adopting FOCUS, pin the schema version and map BilledCost and EffectiveCost explicitly. The example files use a custom normalized schema.

## 4. FinOps data contract and ownership

The lab models 18 October 2026 UTC with a single consolidated export. Its fixed account, global line IDs and one expected row per provider are exercise constraints. In production, define the line identity and correction rules per source. Preserve the billing account, export revision, time boundaries, original unit and quantity, pricing model, invoice reference, currency, original tags and resource scope. Valid fees or taxes may have no resource ID.

Five normalized fields identify ownership in this exercise. The service team maintains owner and application, the platform team enforces environment and managed_by, and Finance maintains the cost_center register. Restrict normalized values to a controlled vocabulary. Preserve raw spelling and apply the mapping version that was valid on the usage date.

Distinguish **missing data** from **unallocated spend**. If a required provider file is missing, the total is unknown. If a valid USD 4.10 charge lacks an owner, the total still includes USD 4.10. Put that amount in the unallocated bucket and create an ownership task. The strict exercise has zero tolerance for unknown ownership. Its diagnostic view exposes the amount without permitting chargeback.

## 5. Cost, allocation and forecasting math

| Measure | Calculation | Guardrail |
|---|---|---|
| Coverage | Allocated eligible spend divided by total eligible spend | Report unknown for a zero denominator and disclose excluded amounts |
| Shared cost | Pool multiplied by each workload weight divided by the sum of weights | Allocate a pool once. Keep idle or unsupported portions visible |
| Unit cost | Comparable service spend divided by completed business units | Count successful outcomes consistently and include the same shared costs |
| Month forecast | Actual spend to date plus expected spend for remaining days | Model incomplete days, seasonality and scheduled changes separately |
| Realized savings | Expected cost at actual demand without the change minus comparable observed cost | Separate rate, usage, credits and migration effects |

For an Elasticsearch cluster, suppose comparable monthly cost rises from USD 6,000 to USD 6,600 while successful queries rise from 30 million to 40 million. Cost per million queries falls from USD 200 to USD 165, a 17.5% improvement despite a 10% increase in spend. Check query mix, shard fan-out, p99 latency, disk headroom and recovery load before deciding whether capacity can be reduced.

For Kubernetes, reconcile node charges to allocated workload cost plus idle capacity and separately tracked overhead. Treat the namespace breakdown as a distribution of the node total. Adding it again to the cloud bill double-counts compute. Record how shared monitoring, NAT, storage and licensing enter the model.

## 6. IaC and policy patterns

The [Terraform and OpenTofu module](../labs/chapter-096/native/main.tf) checks required strings and allowed cost centers. It normalizes the required values, then uses `merge(var.optional_tags, local.required)` so a colliding optional key cannot override a required one. This rule covers exact key matches. Normalize aliases and case under an explicit provider-specific policy before mapping real metadata.

The module only computes an output. It exercises input validation and precedence locally. Check actual provider resources, supported tag propagation and eventual billing visibility independently. In CI, report missing ownership before deployment and continue checking inventory because console changes and untaggable charges can bypass module checks.

## 7. Hands-on labs

### Lab A — Verify the export

Use Python 3.10+ with SQLite and Bash. Start at the repository root and keep the same shell.

~~~bash
cd infrastructure-as-code/labs/chapter-096
bash run-preflight.sh
~~~

Expect a synthetic pass, explicit rejection of the unsafe export, 111 passing tests and the separate billed reconciliation. Exit 1 is a rejected submission. Exit 2 signals invalid invocation or unreadable primary input and fails the negative test.

The gate checks the source bytes against a fixed SHA-256 digest and compares every submitted row with the original export. The simulated clock reads 04:00 UTC on 19 October and the export was produced at 02:00. The lab permits up to 48 hours. The clock and digest live with the verifier, so production needs independently trusted time, manifests and source identity.

### Lab B — Trace unallocated spend

~~~bash
python3 - <<'LAB'
from billing_gate import ROOT, POLICY, read
from allocate import allocate
doc = read(ROOT / 'safe.json')
errors, ledger = allocate(doc, POLICY)
assert not errors and ledger['total_usd'] == '20.00'
print(ledger['by_cost_center'])
doc['records'][1]['tags'].pop('cost_center')
assert allocate(doc, POLICY)[0]
errors, report = allocate(doc, POLICY, diagnostic=True)
assert not errors and report['unallocated_usd'] == '4.10'
print(report)
LAB
~~~

The original AWS and Google charges sum to USD 15.90. Azure contributes USD 4.10. Removing the Azure mapping leaves total spend at USD 20.00 and allocation coverage at 79.5%. Diagnostic mode skips source reconciliation and allows invalid tags into the residual bucket. It still rejects duplicate lines, partial scope, mixed bases and unsupported currencies.

### Lab C — Reconcile cents and shared costs

~~~bash
python3 - <<'LAB'
from allocate import split_shared
parts = split_shared(1001, {'platform':2, 'data':1})
assert parts == {'platform':667, 'data':334}
print(parts)
LAB
python3 -m unittest test_integration.BillingTests.test_half_cent test_integration.BillingTests.test_rounding_matrix
~~~

The separate USD 10.01 pool is split 2 to 1. Floor each exact cent share, then give leftover cents to the largest fractional remainders. Ties use ascending center name. For ordinary lines the ledger stores integer microdollars, rounds the grand total to cents using half-even rounding and reconciles center amounts to that total. Inspect unallocated microdollars even if the displayed residual rounds to zero. The exercise rejects precision beyond six decimal places. Preserve full source precision before adapting real exports.

### Lab D — Explain the invoice

~~~bash
python3 bridge.py
python3 -m unittest test_integration.BillingTests.test_duplicate_refund test_integration.BillingTests.test_invoice_variance
~~~

The [separate billed example](../labs/chapter-096/fixtures/invoice.json) uses positive magnitudes and assigns signs by charge type. USD 100 usage plus USD 5 fees and USD 5 tax, less a USD 10 credit and USD 2.50 refund, yields USD 97.50 or 97,500,000 microdollars. SQLite aggregates by type. Negative input magnitudes and repeated IDs fail. A provider adapter must translate already signed adjustments exactly once. This invoice belongs to a different account and period from the daily usage exercise.

### Lab E — Review an anomaly and a capacity proposal

~~~bash
python3 - <<'LAB'
from billing_gate import ROOT, read
from anomaly import classify
from optimization import decide
assert classify(15, 10) == 'REVIEW'
assert classify(15, 10, complete=False) == 'UNKNOWN'
change = read(ROOT / 'change-safe.json')
assert decide(change) == 'REVIEW_ONLY'
assert decide(dict(change, environment='production')) == 'HOLD'
assert decide(dict(change, database=True)) == 'QUARANTINE'
print('Review required. No infrastructure changed.')
LAB
~~~

The example threshold is at least USD 10 of current spend and at least 1.5 times a positive baseline. Compare equivalent service, scope, currency, basis and elapsed time. Use a separate new-spend check when the baseline is zero. The optimization helper returns advice only. Require measured N-1 capacity, service latency, tested rollback, recovery point and recovery time evidence before any production decision.

### Lab F — Test the IaC contract

With Terraform and OpenTofu on PATH, run the disposable plans. The tested versions were Terraform 1.11.4 and OpenTofu 1.9.1.

~~~bash
bash run-tags.sh terraform
bash run-tags.sh tofu
~~~

Each engine checks precedence and rejects blank, null, unknown-center and missing-key inputs. The lab uses no external provider, remote backend or apply.

### Lab G — Staging acceptance still required

Use approved read-only access to existing provider exports. Verify scope, delivery times, version, currency and charge types. Reconcile a closed billing period with provider controls and Finance. Sample tagged resources against live inventory and compare the billing records after the documented delay. For an authorized change, record comparable pre-change and post-change utilization, service performance, recovery readiness and subsequent billed results. Track unexplained variances and obtain independent review in the [assessment](../labs/chapter-096/acceptance.md).

## 8. Production SRE/DBRE incident simulations

| # | Scenario | Investigation priority |
|---|---|---|
| 1 | AWS CUR export missing a billing day | Compare expected objects and delivery versions before publishing the daily total. |
| 2 | AWS cost allocation tag not activated | Check key activation, eligibility for historical backfill and tagging dates. |
| 3 | Azure Cost Management export delivery stops | Inspect export run history, storage permissions and the last complete manifest. |
| 4 | GCP Billing export BigQuery partition missing | Check export location, actual table layout and latest usage timestamps. |
| 5 | AWS account misattributed to wrong business unit | Reconcile linked account ownership against the effective-dated business register. |
| 6 | Azure subscription ownership unknown | Keep charges unallocated until the subscription owner confirms responsibility. |
| 7 | GCP project labels fail policy | Check label constraints and the policy version on affected projects. |
| 8 | Terraform resource tags omitted | Trace missing keys through module inputs, planned values and deployed inventory. |
| 9 | OpenTofu module overwrites required tags | Review map merge order and test collisions with protected values. |
| 10 | Pulumi stack lacks cost-center metadata | Verify that stack metadata reaches provider resource inputs. |
| 11 | CloudFormation stack tags do not propagate | Check resource-specific propagation and inspect child resources directly. |
| 12 | Bicep resource group tags diverge from child resources | Compare resource metadata and billing inheritance settings independently. |
| 13 | Ansible-created EC2 resource is untracked | Trace the provisioning job through audit events and verify actual instance tags. |
| 14 | Kubernetes namespace has no cost owner | Identify the workload team before assigning namespace spend. |
| 15 | EKS cluster shared costs double-counted | Remove overlapping node totals from the workload breakdown. |
| 16 | AKS node pool cost not allocated to namespace | Map pod placement to node pools and reconcile idle and system costs. |
| 17 | GKE idle node costs omitted | Report unused node capacity separately and reconcile to the node total. |
| 18 | Kubernetes pod requests exceed actual usage | Compare requests with peak demand and throttling before lowering limits. |
| 19 | GPU reservation causes runaway cost | Split idle reserved capacity from active GPU hours and verify scheduling constraints. |
| 20 | Cloud NAT data processing spikes | Attribute processed bytes by traffic path and source workload. |
| 21 | Cross-AZ traffic spikes after topology change | Compare zone placement and metered transfer against the previous topology. |
| 22 | Inter-region egress grows after DR test | Identify test replication flows and verify the intended steady-state routing. |
| 23 | RDS provisioned IOPS exceeds workload needs | Review sustained IOPS, queue depth and failover headroom before proposing a reduction. |
| 24 | Aurora storage growth exceeds forecast | Separate ingestion, index growth and retention effects in the forecast. |
| 25 | PostgreSQL replica unused but billed | Confirm HA and recovery obligations even if read traffic is zero. |
| 26 | MongoDB disk volume orphaned after restore | Verify volume ownership, restore dependencies and retention before cleanup. |
| 27 | MongoDB backup retention doubles storage | Review policy history and recovery requirements with the data owner. |
| 28 | Redis cache oversized for working set | Include fragmentation, replication and failover memory in the working-set estimate. |
| 29 | Redis Enterprise license costs misallocated | Match entitlement scope and measured consumption to the license agreement. |
| 30 | MSK broker class oversized | Model throughput during broker failure and partition movement. |
| 31 | Kafka retention expands storage bills | Trace retained bytes to topic settings and approved replay requirements. |
| 32 | Elasticsearch hot tier overprovisioned | Compare shard density, search fan-out and recovery load under node loss. |
| 33 | OpenSearch snapshot retention creates excess charges | Verify restore points and policy requirements before changing retention. |
| 34 | Snowflake warehouse auto-suspend disabled | Check active sessions, workload gaps and warehouse activity history. |
| 35 | Snowflake spill coincides with higher credits | Correlate spill and execution time with warehouse credits and query mix. |
| 36 | Snowflake storage retention costs grow | Separate active, historical and retained storage before proposing policy changes. |
| 37 | Object storage lifecycle rule missing | Check versioning and legal holds before applying any lifecycle rule. |
| 38 | EBS volume orphaned after node replacement | Match attachment history and persistent volume ownership to the lease. |
| 39 | Public IPv4 charges not allocated | Trace the address to an account, service and usage interval. |
| 40 | Load balancer remains after app deletion | Review listeners, DNS references and active connections before retiring the resource. |
| 41 | Kubernetes PersistentVolume remains after namespace deletion | Inspect claim history, reclaim policy and data ownership. |
| 42 | Terraform destroy leaves cloud resource orphan | Reconcile the destroy log with a fresh provider inventory and dependent resources. |
| 43 | Provider upgrade changes selected SKU | Compare planned configuration, effective SKU and actual rate history. |
| 44 | Spot interruption leads to expensive fallback | Separate fallback hours from normal demand and review reliability constraints. |
| 45 | Savings Plan commitment underutilized | Compare purchased hourly commitment with eligible consumption over time. |
| 46 | Reserved Instance coverage misreported | Recompute eligible covered usage independently of purchased capacity utilization. |
| 47 | Azure reservation utilization drops | Verify scope, instance matching and demand shifts across subscriptions. |
| 48 | GCP committed-use discount applied to wrong project | Check benefit sharing and attribution rules against billing account records. |
| 49 | Currency conversion mixes USD and EUR | Separate currency ledgers until Finance supplies a dated exchange policy. |
| 50 | Credit adjustments counted as resource savings | Report one-time credits independently of demand-normalized savings. |
| 51 | Refund counted twice in cost report | Check adjustment IDs and export revisions before reversing a duplicate. |
| 52 | Amortized and unblended costs mixed | Rebuild the comparison with one declared cost basis per view. |
| 53 | Forecast ignores seasonal ingestion | Backtest comparable ingestion periods and include upcoming campaigns. |
| 54 | Cost anomaly alert routed to wrong owner | Verify the effective owner mapping and send an authorized test notification. |
| 55 | Budget threshold alert delivered late | Compare usage time, export arrival, evaluation and notification delivery. |
| 56 | Tag normalization changes historical grouping | Retain original tags and rerun affected history under a versioned mapping. |
| 57 | Shared observability cost hidden from product teams | Publish the observability pool and its usage driver before distributing costs. |
| 58 | Cost reduction harms DBRE RPO/RTO | Stop expansion and verify recovery against the previously accepted baseline. |
| 59 | Cost reduction violates service latency SLO | Halt the rollout and compare affected requests with the control cohort. |
| 60 | Finance reconciliation differs from provider invoice | Bridge the difference by period, currency, discounts, fees, credits and tax. |

## 9. Twelve production runbooks

**R1 — Export gap**

Mark the period incomplete. Compare expected partitions and revisions, replay missing files and confirm totals before release.

**R2 — Duplicate charge**

Preserve both source rows. Resolve identity and supersession with the producer and verify replay stability.

**R3 — Ownership gap**

Retain the amount in the unallocated bucket. Ask the accountable team to confirm the effective mapping and check the next export.

**R4 — Basis mismatch**

Separate billed and amortized views. Recompute using one scope and reconcile commitment timing explicitly.

**R5 — Currency discrepancy**

Preserve original currency and amount. Apply only an approved rate and date and report conversion differences separately.

**R6 — Shared infrastructure**

Identify direct costs, idle capacity and the shared pool. Check weight coverage and prove that distributions conserve the pool.

**R7 — Spend anomaly**

Validate freshness and compare quantity and rate separately. Route confirmed changes to the service owner and verify receipt.

**R8 — Orphan candidate**

Confirm resource identity, owner and dependencies. Require authorization and recovery evidence before retirement.

**R9 — Commitment review**

Compare utilization and coverage over a representative period. Model downside demand before asking Finance to approve additional commitments.

**R10 — DBRE rightsizing**

Measure peak throughput and N-1 headroom. Stop on latency, durability or recovery regression and verify rollback readiness.

**R11 — Invoice close**

Reconcile provider totals and adjustments in the same billing period. Retain the variance explanation and independent Finance decision.

**R12 — Savings verification**

Compare realized spend with a demand-adjusted baseline. Record service impact, accountable owner and next review date.

## 10. Troubleshooting

| Symptom | Cause to test | Correct response |
|---|---|---|
| Daily spend appears zero | missing export or delayed billing | UNKNOWN. Never assume free usage |
| Double-counted cost | duplicate line IDs or overlapping export windows | deduplicate with provider key |
| Unallocated spend rises | tags absent, propagation or unsupported resource | preserve unallocated bucket |
| Cost dashboard differs from invoice | credits, basis, taxes, timing | reconcile like-for-like |
| Forecast spikes | seasonal workload or incomplete baseline | disclose uncertainty |
| Savings appears high | excluded shared costs or degraded SLO | validate real bill and service |
| Budget alert absent | stale feed or wrong owner route | verify end-to-end notification |
| Tag policy passes CI, fails cloud | propagation or manual drift | compare actual inventory |

## 11. 100-point assessment

| Domain | Points |
|---|---:|
| Billing architecture, IAM and data provenance | 15 |
| Provider exports, currency/basis and reconciliation | 20 |
| Tag governance, ownership and shared allocation | 20 |
| Offline labs, negative tests and cost anomaly logic | 20 |
| Reliability-aware optimization and DBRE validation | 15 |
| Runbooks, audit and independent acceptance | 10 |
| **Total** | **100** |

Pass >=85 and zero critical failures. Critical: wrong billing scope, double-counting, unverified currency conversion, destructive optimization, degraded customer SLO or DBRE RPO/RTO, or fabricated invoice evidence. **Offline lab success is not native billing or production acceptance.**

> **Operational check.** Activate AWS cost allocation tags before relying on them for cost reporting. Allow for processing delay. [AWS cost allocation tags](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/cost-alloc-tags.html).

## 12. Handoff and official references

- [FinOps allocation](https://www.finops.org/framework/capabilities/allocation/)
- [FinOps data ingestion](https://www.finops.org/framework/capabilities/data-ingestion/)
- [FOCUS specification](https://focus.finops.org/focus-specification/)
- [AWS CUR 2.0 configuration](https://docs.aws.amazon.com/cur/latest/userguide/table-dictionary-cur2.html)
- [AWS cost allocation tags](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/cost-alloc-tags.html)
- [AWS tag backfill](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/cost-allocation-backfill.html)
- [AWS Cost Explorer API](https://docs.aws.amazon.com/aws-cost-management/latest/APIReference/API_GetCostAndUsage.html)
- [Azure Cost Management exports](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/tutorial-improved-exports)
- [Azure billing tag inheritance](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/enable-tag-inheritance)
- [Azure resource tags](https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/tag-resources)
- [Google detailed billing export](https://docs.cloud.google.com/billing/docs/how-to/export-data-bigquery-tables/detailed-usage)
- [Google billing SQL examples](https://docs.cloud.google.com/billing/docs/how-to/bq-examples)
- [OpenCost specification](https://opencost.io/docs/specification/)
- [Terraform merge precedence](https://developer.hashicorp.com/terraform/language/functions/merge)

[← 095](095-enterprise-iac-observability-drift-slo-incident-response-reliability-acceptance-capstone.md) · [Part 20](../README.md#part-20) · [Contents](../README.md) · [Lab 096](../labs/chapter-096/) · [097 →](097-iac-cost-allocation-showback-chargeback-shared-platform-cost-models.md)
