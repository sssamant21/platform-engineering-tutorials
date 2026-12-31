# Chapter 097 — IaC Cost Allocation, Showback, Chargeback and Shared Platform Cost Models

[← 096](096-iac-cost-observability-cloud-billing-data-tagging-finops-fundamentals.md) · [Part 20](../README.md#part-20) · [Contents](../README.md) · [Lab 097](../labs/chapter-097/) · [098 →](098-iac-cost-forecasting-budget-governance-anomaly-detection-finops-automation.md)

**Part 20 — FinOps · Chapter 097/120 · SRE/DBRE enterprise tutorial**

## 1. Learning objectives

The September statement balances to USD 23.34. Analytics says it was overcharged by one cent. Could the team be right?

Yes. Moving a cent between recipients preserves the total. In this [offline lab](../labs/chapter-097/README.md), trace each allocation to a source line, verify the division of a shared Kubernetes pool, limit a team statement to its own charges and decide whether the result is ready for Finance review.

**Showback** reports consumption and cost to accountable teams. **Chargeback** assigns costs to budgets or accounts under an approved internal accounting policy. A showback report can support a dispute before any posting. Responsibility for a shared service does not automatically make its operator the only consumer.

## 2. Enterprise architecture

| Stage | Accountable role | Evidence and decision |
|---|---|---|
| Ingest | Billing data owner | Verify the export version, billing scope, period, currency and source completeness |
| Map | Platform team and service owners | Resolve ownership at usage time and retain unknown amounts |
| Meter | SRE and DBRE | Collect the agreed cost drivers and document missing samples |
| Allocate | FinOps | Apply a versioned policy and retain every source-to-team entry |
| Show back | Service owner | Review a scoped statement and raise disputes with source IDs |
| Close | Finance | Verify basis, retained amounts, disputes, sign-off and posting controls |

Keep source snapshots and approved weights independently versioned. Record the effective date, methodology, exclusions, currency precision and approver. Reprocessing an unchanged period should reproduce the same statement. A production posting service must separately prevent duplicate journals, for example by enforcing a unique close identifier. Correct a closed period through a linked adjustment and retain the original.

## 3. Allocation and accounting

### 3.1 Work the September example

The synthetic AWS export uses USD amortized cost. Amounts have already been normalized to cents. The platform team operates the shared Kubernetes pool. The approved usage weights are 2 for Payments and 1 for Analytics.

| Source line | Source USD | Payments | Analytics | Unallocated |
|---|---:|---:|---:|---:|
| Direct compute | 12.34 | 12.34 | 0.00 | 0.00 |
| Shared Kubernetes | 10.01 | 6.67 | 3.34 | 0.00 |
| Unknown owner | 0.99 | 0.00 | 0.00 | 0.99 |
| **Total** | **23.34** | **19.01** | **3.34** | **0.99** |

For each team, multiply the pool by its weight and divide by the sum of weights. The exact shares of 1,001 cents are 667⅓ and 333⅔. Flooring both leaves one cent. Analytics receives it because its fractional remainder is larger. Break exact ties by ascending stable team ID. Apply this procedure once per source pool. Rounding after combining pools can produce a different distribution.

**Allocation coverage is 95.76%** because 2,235 of 2,334 eligible cents have known recipients. The reconciliation difference is zero because 2,235 + 99 = 2,334. The 99 cents stay visible and require a documented disposition. If eligible spend is zero, report coverage as undefined. If a source partition is missing, report incomplete data and withhold the close.

### 3.2 Separate idle capacity from unknown ownership

Idle capacity is paid capacity that the model identifies as unused. Unallocated cost lacks a reliable attribution. Both can stay central for different reasons.

Consider a different policy for the same 1,001-cent pool. Retain 101 cents of measured idle cost centrally and split 900 active cents in the same 2-to-1 ratio. Payments receives 600 cents and Analytics 300. Replace the original shared allocation if Finance adopts this policy. Adding both distributions would double-count the pool. The example keeps its original unknown 99 cents separate from measured idle cost.

### 3.3 Select cost drivers for shared platforms

| Pool | Candidate driver | Evidence to challenge the result |
|---|---|---|
| Kubernetes nodes | CPU and memory allocation over time, with separately priced GPU hours | Check requests against use, system workloads, node churn, idle cost and overhead |
| Persistent storage | Volume size and provisioned performance over time | Check retained volumes, snapshots and deleted namespaces |
| NAT and load balancing | Metered bytes for variable fees and an agreed split for fixed charges | Compare flow attribution with billed totals and unattributed traffic |
| PostgreSQL and MongoDB | Separate compute, storage, backup and replica pools | Query counts alone miss differences in CPU, I/O and retention |
| Redis and Kafka | Reserved memory, retained byte-hours and measured network use | Include replication, headroom, failover capacity and licensing |
| Elasticsearch and OpenSearch | Tier-specific storage, indexing and search work | Compare shard fan-out, query mix, replicas and recovery load |
| Snowflake | Attributed compute credits, idle warehouse time and historical storage | Resolve service accounts, concurrent activity and background tasks |

For example, a tenant with 20% of stored bytes and 60% of search work would receive USD 120 of a USD 600 storage pool and USD 240 of a USD 400 search pool. A storage-only model would charge USD 200 instead of USD 360. Validate both drivers and the split between pools before adopting this model. Do not feed chargeback outcomes directly into rightsizing or data deletion.

### 3.4 Reconcile the selected cost basis

- **AWS.** Use Cost Categories for business grouping and evaluate split cost allocation data for supported workloads. Reconcile the workload distribution to its parent cost before choosing which view to aggregate.
- **Azure.** Cost allocation rules redistribute costs for internal analysis. Exclude those allocation entries when reconciling original subscription charges to the invoice. Billing tag inheritance can affect usage records independently of resource tags.
- **Google Cloud.** Keep project, SKU, usage period and invoice month. Aggregate repeated signed credits within each billing row before summing costs. Expanding repeated fields can duplicate base charges.

Use a documented mapping for FOCUS BilledCost and EffectiveCost where applicable. Compare each internal distribution with its source on the same basis. A separate invoice reconciliation must explain commitments, adjustments, tax, fees, timing and any currency conversion. Preserve source precision until the agreed rounding boundary. The lab handles nonnegative amortized cents only. Retain refunds and credits in a separate signed adjustment ledger and link them to the original period.

## 4. IaC policy and operational design

The [provider-free module](../labs/chapter-097/native/main.tf) requires nonblank workload tags and checks that the shared pool contains exactly two registered teams with positive integer weights. This exercise assumes the registry contains Payments and Analytics. In production, obtain authorized team IDs and effective weights from controlled records. Verify actual resource tags, tenant permissions and billing visibility after deployment.

Use separate roles for statement preparation, Finance review and posting. Authenticate the viewer before selecting a team and enforce access in the data layer. The Python exercise models this mapping with fixed identities. It does not supply authentication or database row-level security.

## 5. Executable offline labs

### Lab A — Validate the September close

Start at the repository root with Bash and Python 3.10+ linked to SQLite 3.25 or newer. Keep the same shell for all steps.

~~~bash
cd infrastructure-as-code/labs/chapter-097
bash run-preflight.sh
~~~

Expect a synthetic pass, a deliberate rejection, 118 passing tests and READY_FOR_REVIEW. The negative test requires exit 1. Malformed primary input exits 2 and stops the preflight. The example compares three normalized rows with a pinned source file and verifies an export age of three hours at 04:00 UTC on 1 October 2026. A digest stored with the verifier cannot authenticate its own source.

### Lab B — Compare active and idle allocation

~~~bash
python3 - <<'LAB'
from allocate import distribute, split_capacity
weights = {'payments': 2, 'analytics': 1}
assert distribute(1001, weights) == {'payments': 667, 'analytics': 334}
alternative = split_capacity(1001, 101, weights)
assert alternative == {'payments': 600, 'analytics': 300, '__idle__': 101}
print(alternative)
LAB
~~~

A missing driver requires investigation. Never replace unavailable usage with equal weights unless an approved fallback explicitly allows it.

### Lab C — Catch a balanced mischarge

~~~bash
python3 - <<'LAB'
from ledger_gate import ROOT, POLICY, read
from allocate import allocate
from reconcile import reconcile, audit
doc = read(ROOT / 'safe.json')
errors, result = allocate(doc, POLICY)
assert not errors and not audit(doc, POLICY, result)
for entry in (result['ledger_cents'], result['entries']['shared-k8s']):
    entry['payments'] -= 1
    entry['analytics'] += 1
assert reconcile(result) == []
assert audit(doc, POLICY, result) == ['allocation mismatch']
print('Balanced total, incorrect recipient amounts')
LAB
~~~

The arithmetic check verifies that subtotals sum to the source amount. The audit independently recomputes each split with SQLite window functions and checks the recipient entries and aggregate ledger. Both implementations share the approved source. Neither establishes that the weights are economically fair.

### Lab D — Restrict showback

~~~bash
python3 - <<'LAB'
from ledger_gate import ROOT, POLICY, read
from allocate import allocate
from showback import statement
doc = read(ROOT / 'safe.json')
errors, ledger = allocate(doc, POLICY)
assert not errors
view = statement('analytics-reader', 'analytics', doc, POLICY, ledger)
assert view['total_cents'] == 334 and len(view['lines']) == 1
print(view)
LAB
python3 -m unittest test_integration.CloseTests.test_unauthorized
~~~

Analytics sees its own 334-cent entry. Finance needs a separate, privileged cross-team view. Use only synthetic identities in this exercise.

### Lab E — Challenge the review decision

~~~bash
python3 chargeback_gate.py
python3 -m unittest test_integration.CloseTests.test_open_dispute test_integration.CloseTests.test_self_approval test_integration.CloseTests.test_omission
~~~

The [review record](../labs/chapter-097/fixtures/review.json) covers the period, source digest, allocation version, recipient totals and central retention of 99 cents. The example keeps that amount out of team charges.

| Decision | Example | Required response |
|---|---|---|
| QUARANTINE | Missing pool, incorrect recipient, wrong scope or failed isolation | Stop and reconstruct the evidence |
| HOLD | Open dispute, missing independent approval or unapproved residual treatment | Resolve the dispute or obtain a documented decision |
| READY_FOR_REVIEW | Reconciled staging example with matching approval records | Send to a reviewer only through the authorized process |

The classifier considers operational risk flags. The complete decision also checks source, allocation and review evidence. No path posts a journal, transfers money or changes infrastructure.

### Lab F — Validate the module

With Terraform and OpenTofu on PATH, run the following. The tested versions were Terraform 1.11.4 and OpenTofu 1.9.1.

~~~bash
bash run-plan.sh terraform
bash run-plan.sh tofu
~~~

Each engine checks one valid plan and seven invalid inputs, including blank and null tags, a reserved recipient, missing or unknown teams, and zero or fractional weights. The scripts use temporary local plans without applying changes.

### Lab G — Live acceptance still required

Use a closed billing period and approved read-only access. Compare native provider controls with the source snapshot, reconcile actual namespace and database usage, verify tenant access with separate identities and obtain Finance review of rates, residuals and disputes. Record independent decisions in the [assessment](../labs/chapter-097/acceptance.md). Test any proposed capacity change separately against SLOs, durability and recovery objectives.

## 6. Sixty SRE/DBRE incident simulations

| # | Incident | First safe response |
|---|---|---|
| 1 | AWS CUR shared EC2 cost assigned twice | Match split entries to the parent line and remove the overlapping representation. |
| 2 | Azure subscription charge mapped to wrong team | Check the subscription mapping in effect on the usage date. |
| 3 | GCP BigQuery export delayed by two days | Withhold the period until all expected exports and late updates arrive. |
| 4 | AWS savings plan benefit allocated inconsistently | Reconstruct eligible usage and the approved benefit-sharing policy. |
| 5 | Azure reservation amortization misapplied | Compare the purchase schedule with allocated benefit periods and unused amounts. |
| 6 | GCP CUD credits double-subtracted | Trace the signed credit once from the source to the selected cost basis. |
| 7 | Unblended and amortized costs mixed | Rebuild the distribution using one basis and document any reconciliation bridge. |
| 8 | Cross-currency allocation without FX evidence | Separate original currencies until Finance supplies dated rates and a rounding rule. |
| 9 | Invoice adjustment omitted from reconciliation | Identify the adjustment reference and record a linked correction. |
| 10 | Refund misclassified as savings | Separate one-time refunds from demand-normalized operating savings. |
| 11 | Tax incorrectly charged to workload | Confirm whether policy retains tax centrally or distributes it to eligible teams. |
| 12 | Marketplace subscription has no owner | Check procurement records and retain the fee centrally pending ownership. |
| 13 | EKS node idle cost omitted | Reconcile allocated work plus idle capacity with the underlying node cost. |
| 14 | EKS system namespace cost billed to tenant | Review system workload classifications and the platform overhead rule. |
| 15 | AKS node pool cost shared across wrong namespaces | Join pod placement to node pool and namespace identity at usage time. |
| 16 | GKE autopilot cost mixed with standard cluster | Separate billing modes before attributing compute costs. |
| 17 | Kubernetes requests used without actual usage context | Compare reserved resources and measured demand over the same interval. |
| 18 | Pod CPU request exceeds node allocatable | Check workload scheduling, effective requests and allocatable capacity on eligible nodes. |
| 19 | Namespace deleted before billing reconciliation | Recover namespace UID and the ownership snapshot from the usage period. |
| 20 | PersistentVolume cost remains after namespace deletion | Trace the claim, volume, reclaim policy and current storage bill. |
| 21 | Ingress load balancer shared by four services | Allocate fixed and variable components separately using approved service drivers. |
| 22 | NAT gateway egress cost assigned to one team | Compare flow volumes with processing charges and preserve any unmatched balance. |
| 23 | Cross-region transfer billed to wrong service | Check direction, source region and billed account before assigning transfer. |
| 24 | CloudWatch/Prometheus shared observability cost omitted | Reconcile ingestion, storage and query charges with the monitoring pool. |
| 25 | OpenTelemetry trace ingestion grows unexpectedly | Compare sampled span volume by service with ingestion meter growth. |
| 26 | Service mesh telemetry cardinality spikes | Identify high-cardinality dimensions and validate actual pricing units. |
| 27 | Shared KMS key cost cannot be attributed | Review permitted key usage metadata and retain unsupported charges centrally. |
| 28 | Platform control plane fee missing | Trace the provider management fee to an explicit overhead entry. |
| 29 | Cluster autoscaler node churn changes allocation | Integrate node lifetime and workload placement over the billed interval. |
| 30 | GPU pool idle capacity hidden from tenants | Publish reserved, used and idle accelerator capacity separately. |
| 31 | PostgreSQL shared instance billed entirely to one schema | Separate compute, storage and shared overhead before attributing schema activity. |
| 32 | Aurora shared cluster storage misallocated | Compare tenant storage over time with cluster-level charges. |
| 33 | RDS backup overage incorrectly assigned | Allocate excess backup consumption against the agreed baseline and retention rules. |
| 34 | PostgreSQL replica cost missing from allocation | Reconcile reader instances and shared availability costs with the cluster ledger. |
| 35 | MongoDB shared replica set charged by query count only | Compare read and write load, working set and storage before revising weights. |
| 36 | MongoDB snapshot cost assigned to retired tenant | Use ownership at snapshot creation and the approved retirement policy. |
| 37 | Redis shared cluster memory reservation ignored | Check reserved capacity, working set and high-availability overhead. |
| 38 | Redis Enterprise license spread without policy | Match contractual entitlements to the Finance-approved distribution rule. |
| 39 | Kafka broker shared storage attributed to one topic | Measure retained byte-hours per topic and account for replication once. |
| 40 | MSK cross-AZ traffic omitted from chargeback | Trace billed data transfer separately from broker and storage charges. |
| 41 | Kafka partition skew distorts cost allocation | Compare partition throughput and retained bytes with simple partition counts. |
| 42 | OpenSearch shared shard costs attributed by document count | Measure tier storage, indexing and query work separately. |
| 43 | Elasticsearch hot/warm storage allocation is stale | Refresh historical placement and account for time in each tier. |
| 44 | Snowflake multi-team warehouse credits misattributed | Reconcile attributed query compute and idle time against metered warehouse credits. |
| 45 | Snowflake storage billed by current rather than historical owner | Recover the ownership mapping active during the billed interval. |
| 46 | Snowflake CDC warehouse cost omitted | Identify the task execution warehouse and its service owner. |
| 47 | Chargeback rate changes without approval | Freeze the statement and retrieve the approved rate version and effective date. |
| 48 | Finance ledger rounding creates cents mismatch | Compare floor shares and remainder ordering per pool before aggregating. |
| 49 | Negative credit line breaks allocation engine | Route the signed adjustment to a linked ledger and preserve its original sign. |
| 50 | Duplicate source billing line doubles chargeback | Compare source identity, revision and delivery history before reversing a duplicate. |
| 51 | Billing feed missing provider account | Compare the expected account register with all received partitions. |
| 52 | Unallocated residual silently discarded | Rebuild the central bucket and verify reported coverage against eligible spend. |
| 53 | Team tag renamed mid-billing period | Apply an effective-dated alias mapping and retain the original value. |
| 54 | Cost center owner departed organization | Escalate to the cost-center steward and update the authorized reviewer list. |
| 55 | Showback dashboard exposes another team's financial data | Restrict access, audit exposures and rerun cross-team denial tests. |
| 56 | Chargeback export changes after invoice signoff | Preserve the approved snapshot and open a versioned adjustment request. |
| 57 | Budget alert points to wrong business owner | Verify the escalation roster and confirm delivery with a test notification. |
| 58 | Optimization reduces PostgreSQL recovery capacity | Pause the change and retest failover capacity and restore time. |
| 59 | Chargeback incentive encourages unsafe Kafka retention | Review replay and retention obligations with data owners before any change. |
| 60 | Shared platform allocation dispute has no escalation | Hold the disputed amount and assign a Finance reviewer and resolution deadline. |

## 7. Twelve enterprise production runbooks

**R1 — Incomplete source**

Stop the close. Compare expected accounts and partitions with delivered versions. Replay missing records and rerun source totals.

**R2 — Duplicate distribution**

Locate the parent line and all dependent splits. Keep exactly one representation and verify each team balance.

**R3 — Ownership gap**

Preserve unknown amounts, obtain a dated mapping from the steward and verify historical attribution before reissue.

**R4 — Idle capacity**

Quantify paid capacity and active use over the same interval. Confirm whether the approved policy retains or spreads idle cost.

**R5 — Missing driver**

Inspect meter coverage and units. Use only a documented fallback and disclose affected spend to reviewers.

**R6 — Rounding dispute**

Recompute floor shares and exact remainders from the original weights. Compare every awarded cent with the approved tie rule.

**R7 — Invoice variance**

Reconcile period, currency, prepaid benefits, fees and adjustments. Obtain Finance acceptance for any documented bridge.

**R8 — Tenant exposure**

Restrict the affected view, preserve access logs and validate isolation with separate reader identities before reopening.

**R9 — Rate change**

Verify approver, version and effective date. Preview the change against a closed period and notify affected owners.

**R10 — Database risk**

Separate cost attribution from infrastructure change. Verify capacity during failover and recovery before proposing any reduction.

**R11 — Disputed statement**

Record the source ID, disputed amount and alternative calculation. Assign a reviewer and deadline and retain the final decision.

**R12 — Close and correction**

Archive source, weights, postings and evidence. Confirm the posting identifier is unique and link subsequent corrections to the original.

## 8. Troubleshooting matrix

| Symptom | Likely failure | Required action |
|---|---|---|
| Distribution exceeds same-basis source total | duplicate line, mixed basis or rounding | quarantine, reconcile raw export |
| Shared pool has no weight | missing namespace/tenant usage | preserve residual pending an approved driver |
| Deleted namespace still billed | persistent volume or delayed billing | inspect cloud inventory and usage period |
| One team receives all NAT charges | single-owner heuristic | verify shared egress policy |
| Negative cost breaks ledger | refund or credit handling | separate adjustment ledger |
| Historical report changes | ownership mapping overwritten | effective-dated immutable policy |
| Invoice total differs from dashboard | credits, taxes, FX or late export | like-for-like accounting comparison |
| Database becomes slow after optimization | underprovisioning | rollback with DBRE and SLO evidence |
| Team can see other tenant cost | missing row-level access | revoke access and investigate |
| Cost allocation passes but no approval | showback conflated with chargeback | finance approval gate |

## 9. Final 100-point assessment

| Category | Points |
|---|---:|
| Enterprise architecture, IAM, billing provenance | 15 |
| Direct/shared/idle/unallocated model and accounting | 20 |
| Kubernetes and DBRE workload allocation | 20 |
| Offline labs, negative tests, deterministic cents | 20 |
| Finance reconciliation, showback/chargeback governance | 15 |
| Incident response, runbooks and independent acceptance | 10 |
| **Total** | **100** |

Pass >=85 with **zero critical failures**. Critical: wrong billing account, double-charging, unallocated spend hidden, false invoice reconciliation, tenant data leak, unauthorized financial settlement, destructive cost remediation or DBRE/SLO regression. Offline tests are not native billing acceptance.

> **Operational check.** Declare a shared-cost allocation method. Report unattributed amounts separately so totals can be reconciled. [FinOps cost allocation](https://www.finops.org/framework/capabilities/allocation/).

## 10. Official references and next chapter

- [FinOps cost allocation](https://www.finops.org/framework/capabilities/allocation/)
- [FinOps invoicing and chargeback](https://www.finops.org/framework/capabilities/invoicing-chargeback/)
- [FinOps data ingestion](https://www.finops.org/framework/capabilities/data-ingestion/)
- [FOCUS specification](https://focus.finops.org/focus-specification/)
- [OpenCost specification](https://opencost.io/docs/specification/)
- [AWS split cost allocation data](https://docs.aws.amazon.com/cur/latest/userguide/split-cost-allocation-data.html)
- [AWS Cost Categories](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/manage-cost-categories.html)
- [Azure cost allocation](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/allocate-costs)
- [Azure tag inheritance](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/enable-tag-inheritance)
- [Google detailed billing export](https://docs.cloud.google.com/billing/docs/how-to/export-data-bigquery-tables/detailed-usage)
- [Google billing query examples](https://docs.cloud.google.com/billing/docs/how-to/bq-examples)
- [Python decimal arithmetic](https://docs.python.org/3/library/decimal.html)

[← 096](096-iac-cost-observability-cloud-billing-data-tagging-finops-fundamentals.md) · [Part 20](../README.md#part-20) · [Contents](../README.md) · [Lab 097](../labs/chapter-097/) · [098 →](098-iac-cost-forecasting-budget-governance-anomaly-detection-finops-automation.md)
