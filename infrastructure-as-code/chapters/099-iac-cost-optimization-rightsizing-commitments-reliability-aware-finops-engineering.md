# Chapter 099 — IaC Cost Optimization, Rightsizing, Commitments and Reliability-Aware FinOps Engineering

[← 098](098-iac-cost-forecasting-budget-governance-anomaly-detection-finops-automation.md) · [Part 20](../README.md#part-20) · [Contents](../README.md) · [Lab 099](../labs/chapter-099/) · [100 →](100-enterprise-iac-finops-reliability-acceptance-capstone.md)

**Part 20 — FinOps · Chapter 099/120 · Enterprise SRE/DBRE**

## 1. Decide whether to recommend a change

A staging service currently runs on ten identical nodes. Its owner proposes nine nodes and a revised monthly price of $750 instead of $1,000. A second proposal removes another node. Which proposal survives a node failure with 20% spare capacity? Would an hourly discount still pay off if the workload became bursty?

The [lab](../labs/chapter-099/README.md) uses synthetic data. Python evaluates a recommendation. Terraform and OpenTofu independently validate a proposed configuration. These exercises have no provider resources, purchasing step or deployment permission.

## 2. Establish a comparable baseline

| Stage | Evidence to keep | Stop when |
|---|---|---|
| Inventory | Account, resource, owner, IaC revision and environment | The proposed resource differs from the observed one |
| Costs | Original export, usage interval, price basis, currency and adjustments | Scope or allocation changed without a reconciliation |
| Demand | Request volume, concurrency, peaks, growth and failover load | The sample omits busy periods or planned growth |
| Reliability | Latency, error budget, saturation, tested recovery and rollback | Recovery objectives or service limits would be missed |
| Financial review | Effective prices, existing commitments, migration costs and terms | Discounts overlap or the forecast assumes unverified savings |

Use Chapter 097 allocation rules and Chapter 098 forecasts. Start with a complete comparable cycle and include seasonal peaks and batch jobs. Separate credits, tax, support and refunds. Keep sensitive exports outside Git. Use read-only collection identities and a protected review process with independent service and Finance approval.

## 3. Work the numbers

### 3.1 Projected, realized and avoided spend

The monthly estimate is $1,000 − $750 = **$250**, or 25% of baseline. The two prices are independent quote inputs. Removing one of ten equal-price nodes alone saves 10% of node cost. Require an explanation of the remaining price difference before accepting the quote. If the change also incurs $300 in migration expense, first-month net benefit is **−$50**.

For an illustrative variable-cost service, $1,000 for 100 million requests implies $10 per million. At 120 million requests, unchanged unit cost implies $1,200. A comparable post-change charge of $960 means the bill fell $40 and the estimated benefit against normalized demand is $240. Report those figures separately. Adding them would count part of the benefit twice. Validate linearity, traffic mix, fixed charges, service health and finalized invoices before claiming a result. A forecast of avoided future expansion belongs in a separate column.

### 3.2 Test the surviving fleet

The synthetic fleet uses 55% CPU and 60% memory at the 99th percentile. Assume identical nodes, unchanged per-node capacity, evenly distributable demand and one failed node. For each resource multiply observed utilization by current nodes and divide by surviving nodes. Spare capacity is 100% minus the larger projected utilization.

| Target | Survivors | CPU | Memory | Spare | Capacity check |
|---|---:|---:|---:|---:|---|
| 10 | 9 | 61.11% | 66.67% | 33.33% | Pass |
| 9 | 8 | 68.75% | 75.00% | 25.00% | Pass |
| 8 | 7 | 78.57% | 85.71% | 14.29% | Fail |

With 10% demand growth, nine nodes would reach 82.5% memory after a failure and miss the policy. The 20% floor is local to this exercise. Percentiles cannot establish simultaneous peaks, disk throughput, network limits or placement feasibility. Replay peak load, zone failure, warm-up and maintenance before making a production decision.

### 3.3 Separate commitment coverage from utilization

First rightsize the workload. Then price the remaining eligible demand after existing discounts. Assume one homogeneous resource with a $70 hourly fee covering up to $100 of on-demand equivalent usage each hour. Unused entitlement expires each hour. Excess usage pays the on-demand rate.

| Hourly demand in USD | Covered | Utilization | Coverage | Fees plus overage | Net benefit |
|---|---:|---:|---:|---:|---:|
| 100, 100 | $200 | 100% | 100% | $140 | +$60 |
| 0, 200 | $100 | 50% | 50% | $240 | −$40 |
| 50, 100 | $150 | 75% | 100% | $140 | +$10 |

For each hour, covered value equals the smaller of demand and entitlement. Utilization divides total covered value by total entitlement. Coverage divides it by eligible demand and is undefined for zero demand. Break-even utilization is 70 ÷ 100 = 70%. The first two rows have identical aggregate demand but opposite financial outcomes.

This simplified model uses a constant rate. For AWS Savings Plans, use the commitment and actual plan rates to reconstruct consumption, then check the utilization report. For Azure, distinguish an hourly spending commitment from a reservation for a specified product or configuration. For Google Cloud, identify whether the discount is resource-based or spend-based. Verify applicable products, region, sharing, duration, upfront payments, exclusions and exit terms against the actual agreement. A discount alone cannot demonstrate replacement capacity. Obtain separate purchasing authorization.

### 3.4 Protect the service

Kubernetes scheduling uses resource requests. Changing CPU requests may change utilization-based autoscaling behavior. Check limits, throttling, eviction risk, topology, volume locality and node overhead. A disruption budget constrains qualifying voluntary evictions and cannot ensure survival of an outage.

For stateful services, test replication lag, recovery point objective (maximum acceptable data loss), recovery time objective (maximum acceptable recovery time), restore throughput and integrity. Never shorten retention, remove replicas or discard backups solely to hit a spending target. Obtain data-owner and compliance review for lifecycle changes.

## 4. Review the IaC proposal

Inspect [native/main.tf](../labs/chapter-099/native/main.tf). The output precondition compares 600 units of demand with 80 units per surviving node. The input validation also checks whole node counts and required nonblank tags. This separate plan tests policy logic only. It does not bind a deployed resource to an invoice.

For a real change, save the plan digest, resource identity, load profile, review identities, previous configuration, rollback capacity and acceptance criteria. Start with a reversible staging canary. For example, stop expansion if p99 exceeds the service objective in two consecutive five-minute windows. Immediately escalate data loss or recovery violations. Restore the approved capacity when safe, then verify latency, errors, replication and data integrity. Storage migrations and contractual purchases may require separate recovery procedures.

## 5. Run the offline exercises

Use Bash and Python 3.10+ from the repository root. Keep the same shell for all blocks.

~~~bash
cd infrastructure-as-code/labs/chapter-099
bash run-preflight.sh
python3 review.py
~~~

The expected result is REVIEW_ONLY with 25% spare capacity and $250 projected monthly savings. The lab pins a canonical fixture digest and checks a two-hour-old export against a frozen October 8, 2026 clock at 04:00 UTC. A digest detects changes relative to this trusted example. Production needs authenticated source records and a live clock. A missing or malformed file must fail preflight.

The change gate quarantines destructive, database, high-risk or incomplete recovery cases. It holds production, missing approvals, medium risk or degraded service health. The integrated review also quarantines a mismatch with the pinned staging scope. No outcome authorizes a deployment.

~~~bash
python3 - <<'LAB'
from evidence_gate import headroom
from commitments import model, replay
from reconcile import classify
assert headroom(10, 9, 55, 60) == 25
assert headroom(10, 8, 55, 60) < 20
assert model(100, 70, 70)["break_even"]
assert replay([0, 200], 100, 70)["net_usd"] == "-40.00"
assert classify(250, 240) == "RECONCILED"
assert classify(5, -4) == "REVIEW"
assert classify(250, 240, complete=False) == "UNKNOWN"
LAB
~~~

Use integers or plain decimal strings with up to six fractional digits. Compare unrounded amounts. Reconciliation requires comparable signed savings and accepts a difference of at most $10 by default. Supply complete=True only after checking invoice scope, demand normalization and service results. The helper cannot verify that evidence itself.

With Terraform and OpenTofu available, run both isolated plans. Each should accept nine and ten nodes and reject six invalid proposals. The scripts remove temporary plans after validation.

~~~bash
bash run-plan.sh terraform
bash run-plan.sh tofu
~~~

Submit the surviving-node calculation, hourly replay, quote assumptions and a rollback trigger. Record live verification separately in the [acceptance rubric](../labs/chapter-099/acceptance.md).

## 6. Sixty production SRE/DBRE incident scenarios

| # | Incident | Immediate safe action |
|---|---|---|
| 1 | EC2 latency rises after downsizing | Stop rollout and compare p99, CPU credits and queue depth against the control group. |
| 2 | EKS recovery point missed | Check the newest restorable volume snapshot and replay lag before further migration. |
| 3 | RDS restore exceeds target time | Measure provisioning, restore and replay separately and keep the prior recovery tier. |
| 4 | Aurora memory pressure after resizing | Check free memory and connections, then restore approved capacity if service is impaired. |
| 5 | Savings Plans utilization falls | Compare hourly commitment usage with the service retirement schedule. |
| 6 | Reserved Instance benefit missing | Match usage to the purchased attributes and discount sharing scope. |
| 7 | S3 replication backlog grows | Check pending bytes, destination access and oldest unreplicated object age. |
| 8 | EBS restore fails | Preserve source snapshots and verify key access and restore errors in isolation. |
| 9 | Azure VM estimate omits transfer | Price regional and outbound paths using observed byte counts. |
| 10 | AKS nodes underused | Check scheduling constraints and surge capacity before consolidating pools. |
| 11 | Azure SQL coverage drops | Match deployed service tier and region with the benefit scope. |
| 12 | Azure reservation regional mismatch | Pause purchases and verify eligible inventory in the contracted region. |
| 13 | Azure savings plan underused overnight | Replay the lowest hourly demand after scheduled shutdowns. |
| 14 | Blob archive recovery is too slow | Time retrieval of a representative sample before moving additional objects. |
| 15 | Compute Engine quorum at risk | Stop the drain and inspect voting membership and failure domains. |
| 16 | GKE retention growth underestimated | Compare persistent volume growth with retained days and snapshot volume. |
| 17 | Cloud SQL allocation shifts | Reconcile instance totals with tenant weights before issuing chargeback. |
| 18 | Google Cloud CUD benefits decline | Check eligible products, scope and revised consumption after migration. |
| 19 | BigQuery logging gaps appear | Reinstate required audit coverage and verify ingestion before tuning queries. |
| 20 | Persistent Disk size differs from plan | Freeze deployment and compare the approved plan with observed disk identity. |
| 21 | HPA scales too late | Compare CPU requests, metrics availability and replica limits. |
| 22 | VPA recommendation risks eviction | Inspect update policy, disruption allowance and destination node capacity. |
| 23 | Karpenter replacement fails | Check provisioning events, instance constraints and zone capacity before draining. |
| 24 | PVC move blocks restart | Check volume topology, attachment events and original data availability. |
| 25 | GPU jobs wait on CPU | Measure input pipeline throttling and host CPU limits before adding GPUs. |
| 26 | PostgreSQL I/O saturates | Compare checkpoint timing and write latency with provisioned throughput. |
| 27 | MongoDB secondary lags | Compare apply rate, write rate and remaining oplog window. |
| 28 | Redis recovery fails | Keep the last good backup and validate persistence files in isolation. |
| 29 | Kafka transfer cost rises | Measure inter-zone replica and consumer traffic without reducing redundancy. |
| 30 | MSK cost stays flat after scaling | Split broker hours from storage, throughput and transfer charges. |
| 31 | Elasticsearch searches slow after consolidation | Compare shard fan-out, search queues, heap and disk latency with baseline. |
| 32 | OpenSearch reserved usage falls | Match domain instance types and regions to reservation attributes. |
| 33 | Snowflake suspension saves little | Count resume events and short runs subject to the minimum billing interval. |
| 34 | Terraform plan replaces a stateful node | Block apply and inspect replacement paths and data migration requirements. |
| 35 | OpenTofu plan drops two replicas | Check variable overrides and quorum with a node already unavailable. |
| 36 | Pulumi preview changes volume type | Compare expected throughput and replacement operations with the existing volume. |
| 37 | CloudFormation update loses ownership tags | Inspect the change set and resource-specific tag propagation. |
| 38 | Bicep deployment changes capacity tier | Check resolved parameters and what-if output against the approved SKU. |
| 39 | Ansible disables required monitoring | Stop the play and restore telemetry through the approved configuration. |
| 40 | GitLab plan artifact differs from approval | Block deployment and compare artifact digest and pipeline revision. |
| 41 | GitHub Actions receives an untrusted proposal | Keep credentials unavailable and review the proposed workflow changes. |
| 42 | Prometheus retention cuts incident history | Verify required lookback and remote storage completeness. |
| 43 | OpenTelemetry sampling hides errors | Restore error visibility and verify trace completeness against known failures. |
| 44 | Cloud NAT costs spike | Separate gateway time from processed bytes and identify new routes. |
| 45 | Cross-region egress rises | Locate new callers and preserve required disaster recovery traffic. |
| 46 | Backup retention unexpectedly shortens | Suspend expiry changes and inventory recoverable points against policy. |
| 47 | DR replication lags | Check oldest unapplied change and restore bandwidth before further savings work. |
| 48 | Multi-zone failover overloads survivors | Restore redundancy and validate capacity under a zone outage. |
| 49 | Load balancer estimate omits traffic | Reprice observed processed bytes and connection rates. |
| 50 | Observability storage grows | Rank label cardinality and ingestion by owner before changing retention. |
| 51 | Forecast double counts discounts | Reprice the remaining uncovered demand after existing benefits. |
| 52 | Billing export loses a partition | Mark savings unknown and reconcile the backfill to the manifest. |
| 53 | Tags identify no owner | Keep spend unallocated and reconcile resource identity with the service catalog. |
| 54 | Spot replacements unavailable | Invoke the approved fallback pool and check queue age. |
| 55 | Capacity reservation appears idle | Verify recovery dependencies and replacement lead time before release. |
| 56 | Coverage falls while utilization stays high | Measure uncovered peaks separately from the sustained floor. |
| 57 | Utilization falls despite full coverage | Quantify paid unused hours before renewing. |
| 58 | Cost per transaction rises | Check completed transaction counts and retry volume against total charges. |
| 59 | Error budget burns after a cut | Stop rollout and invoke service recovery before resuming analysis. |
| 60 | Approval references an older plan | Require review of the exact revised artifact before promotion. |

## 7. Twelve production runbooks

### R01 — AWS EC2/EKS rightsizing and capacity

Service SRE compares peak demand with surviving node capacity. Stop consolidation on rising queues, restore the approved pool size and repeat load and drain tests.

### R02 — AWS RDS/Aurora storage and DBRE safety

DBRE checks storage latency and restore throughput. Suspend tier changes when recovery targets fail. Retain the source and validate a restored copy before cutover. Do not assume an in-place storage decrease is available.

### R03 — AWS Savings Plans and RI utilization

FinOps pauses renewal, reconciles eligible hourly usage with benefits and models the remaining term. Finance reviews unused fees and signs off on the revised forecast.

### R04 — Azure VM/AKS reservations and savings plans

The Azure owner maps each VM and node pool to region, SKU and benefit scope. Replay a move or shutdown, then compare effective rates before selecting a commitment.

### R05 — GCP Compute/GKE committed-use discounts

The billing owner checks the discount model and project sharing. Reconstruct covered usage after GKE scaling and reconcile the benefit to the export before renewal.

### R06 — Kubernetes autoscaling, requests and limits

Platform SRE checks pending pods, CPU throttling and HPA metrics. Restore prior requests if scaling regresses. Repeat a node drain with topology constraints in place.

### R07 — GPU, Spot and capacity reservations

The batch owner measures interruption cost and checkpoint age. Redirect critical work to approved stable capacity and verify restart time and job deadlines.

### R08 — PostgreSQL/MongoDB/Redis stateful rightsizing

DBRE checks write lag, working set, eviction and memory pressure. Stop downsizing on saturation and restore capacity. Verify failover, data integrity and recovery from backup.

### R09 — Kafka/MSK/Elasticsearch/OpenSearch retention and storage

Streaming and search owners inspect in-sync replicas, shard placement and disk growth. Freeze lifecycle changes until the data owner confirms retention. Test replay and query completeness.

### R10 — Snowflake warehouse credits and query economics

Analytics engineering compares completed queries, credits, queue time and resume frequency. Include the 60-second minimum each time compute is provisioned. Reverse scheduling changes if freshness suffers.

### R11 — Network, storage, backup and observability lifecycle

Storage and security owners inventory required copies and audit windows. Suspend expiration on a gap, test retrieval and confirm that savings include transfer and recovery charges.

### R12 — FinOps change approval, rollback, audit and acceptance

The change owner binds evidence to the reviewed revision. Incident command coordinates rollback for regressions. Finance reconciles normalized outcomes after billing closes and records residual risks.

## 8. Troubleshooting

| Symptom | Probable cause | Safe response |
|---|---|---|
| Cost estimate lower, bill unchanged | discounts, delayed export, credits or demand growth | reconcile normalized invoice |
| CPU low, p99 high | memory, I/O, lock or network bottleneck | profile before rightsizing |
| Kubernetes node count cannot fall | PDB, topology, PV or daemonset overhead | inspect scheduler and disruption |
| Database restore exceeds RTO | backup tier or capacity reduction | halt optimization, restore safe design |
| Commitment utilization low | wrong scope, region or term | model eligible spend and avoid new purchase |
| Spot fallback costs spike | insufficient Spot capacity | model on-demand fallback |
| Storage cost drops unexpectedly | lifecycle/deletion misconfiguration | verify retention and restore |
| Savings claim has no baseline | incomplete billing or changed basis | mark UNKNOWN |
| CI approves but deployed size differs | drift/manual change | compare IaC and observed inventory |
| Owner dispute | shared allocation policy ambiguous | keep unallocated and escalate |

## 9. 100-point final assessment

| Domain | Points |
|---|---:|
| Enterprise architecture, billing provenance and IAM | 15 |
| Rightsizing and capacity evidence | 20 |
| Commitment economics and finance controls | 15 |
| Executable labs, negative tests and savings/reconciliation | 20 |
| DBRE/SRE reliability guardrails and rollback | 20 |
| Incident response, runbooks and independent acceptance | 10 |
| **Total** | **100** |

Pass >=85 with zero critical failures. Critical: unauthorized commitment, destructive production optimization, retention/data loss, SLO or RPO/RTO regression, fabricated savings or incorrect billing scope. Offline tests do not establish cloud/DBRE operational readiness.

> **Operational check.** Savings Plans involve a usage commitment measured in currency per hour over a term. Size the commitment against persistent eligible usage. [AWS Savings Plans](https://docs.aws.amazon.com/savingsplans/latest/userguide/what-is-savings-plans.html).

## 10. References and next chapter

- [FinOps usage optimization](https://www.finops.org/framework/capabilities/usage-optimization/)
- [FinOps rate optimization](https://www.finops.org/framework/capabilities/rate-optimization/)
- [AWS Savings Plans](https://docs.aws.amazon.com/savingsplans/latest/userguide/what-is-savings-plans.html)
- [AWS utilization report](https://docs.aws.amazon.com/savingsplans/latest/userguide/ce-sp-usingPR.html)
- [Azure savings plans and reservations](https://learn.microsoft.com/en-us/azure/cost-management-billing/savings-plan/decide-between-savings-plan-reservation)
- [Google Cloud committed use discounts](https://docs.cloud.google.com/docs/cuds)
- [Kubernetes resource requests and limits](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [Horizontal Pod Autoscaling](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
- [Kubernetes disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Snowflake warehouse considerations](https://docs.snowflake.com/en/user-guide/warehouses-considerations)
- [Amazon RDS storage capacity](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PIOPS.ModifyingExisting.html)

**Chapter 100 — Enterprise IaC FinOps Governance, Cost Optimization and Reliability Acceptance Capstone**, concluding Part 20.

[← 098](098-iac-cost-forecasting-budget-governance-anomaly-detection-finops-automation.md) · [Part 20](../README.md#part-20) · [Contents](../README.md) · [Lab 099](../labs/chapter-099/) · [100 →](100-enterprise-iac-finops-reliability-acceptance-capstone.md)
