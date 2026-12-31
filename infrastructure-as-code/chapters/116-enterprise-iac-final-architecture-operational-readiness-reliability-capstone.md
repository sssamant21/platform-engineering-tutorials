# Chapter 116 — Enterprise IaC Final Architecture, Operational Readiness and Reliability Capstone

[← 115](115-enterprise-iac-advanced-automation-ai-safety-operational-acceptance-capstone.md) · [Part 24](../README.md#part-24) · [Contents](../README.md) · [Lab 116](../labs/chapter-116/) · [117 →](117-enterprise-iac-production-deployment-multi-cloud-integration-platform-validation.md)

**Part 24 — Final Enterprise Capstone · Chapter 116/120 · Enterprise SRE/DBRE**

> **Publication is not production certification.** This chapter defines a reference architecture and offline readiness assessment. Cloud, cluster and database exercises require isolated staging execution, native evidence and independent review.

## 1. Learning outcomes
Integrate the entire enterprise IaC curriculum into a multi-cloud reference architecture. Validate Terraform/OpenTofu state, CI/CD, Kubernetes/GitOps, identity, policy-as-code, observability, SLOs, cost/capacity, disaster recovery and DBRE data integrity. Produce auditable GO/NO-GO decisions.

**Prerequisites:** Chapters 001–115; cloud networking/IAM, GitLab/Jenkins CI, Terraform/OpenTofu, Kubernetes, GitOps, Prometheus/OpenTelemetry, database recovery and incident management.

## 2. Enterprise reference architecture

The worked example is an Orders API with one writable PostgreSQL primary. Its active and recovery regions are inside one cloud. Other tenants can use the design on AWS, Azure or Google Cloud. Validate regional failover separately for each deployment.

```mermaid
flowchart TD
  G[Protected Git] --> P[Plan and policy]
  P --> R[Independent review]
  R --> E[Scoped runner]
  E --> S[Isolated IaC state]
  E --> I[Regional infrastructure]
  G --> C[GitOps controller]
  I --> K[Workload cluster]
  C --> K
  K --> D[Orders primary]
  D --> B[Protected recovery copies]
  B --> F[Isolated restore]
  K --> M[Service probes]
  F --> M
```

Give each resource one reconciler. IaC owns cluster infrastructure, GitOps owns application manifests and DBRE controls database promotion. Keep a recovery route to identity, keys, backups and audit records outside the primary failure domain. An inaccessible key can render an intact backup unusable.

**Trust boundaries:** separate tenant accounts/projects/subscriptions; isolate Terraform/OpenTofu state and encryption keys; use OIDC workload federation; prohibit shared long-lived admin credentials; apply organization-level guardrails and Kubernetes admission controls.

## 3. Platform topology and ownership

| Plane | Enterprise ownership | Reliability contract |
|---|---|---|
| Source and module supply chain | Platform/Security | signed, reviewed immutable artifacts |
| IaC state and execution | Platform/SRE | locking, encryption, snapshots, recoverability |
| Cloud networking and IAM | Cloud/Security | tenant isolation, least privilege, tested deny rules |
| Kubernetes and GitOps | Platform/SRE | desired-state convergence, rollout SLOs |
| Observability and incident command | SRE | traces, metrics, alert quality, burn-rate response |
| Database data plane | DBRE | consistency, backup/PITR, RPO/RTO and fencing |
| Cost and capacity | FinOps/SRE | forecast, headroom, cost and availability balance |

## 4. Architecture design decisions
Document region selection, availability zones, tenancy model, blast-radius boundaries, account/subscription/project separation, state backend layout, encryption, key ownership, secrets, network egress, provider pinning, module provenance, GitOps ownership, change windows, dependency graph, failure domains and capacity headroom.

Create architecture decision records (ADRs) for contentious tradeoffs, including shared versus per-tenant clusters, centralized versus federated state, managed versus self-managed databases, and active-active versus active-passive recovery.

### Worked decision record — Orders recovery

| Decision | Rationale | Acceptance evidence |
|---|---|---|
| One writable region | The order ledger requires a single authority for new transactions | Direct writes to the previous endpoint are denied before promotion |
| Separate recovery credentials and keys | Loss of the primary runner must leave a path to recovery | Restore using the recovery identity with the primary path unavailable |
| Separate state per tenant and environment | Operators need independent change and recovery boundaries | Same-tenant reads succeed and cross-tenant state and key use are denied |
| Reserve capacity in the surviving region | Other workloads can consume quota during an outage | Redirect peak traffic and measure latency and error rates |

Record the owner, decision date, constraints and alternatives. Revisit this choice if zero data loss is required or measured restore time exceeds the objective. Asynchronous recovery can lose recent acknowledged writes.

## 5. Reliability and DR requirements
- Define service SLOs, error budgets and change freeze rules.
- Map infrastructure dependencies to application critical paths.
- Establish capacity headroom for regional and AZ failure.
- Verify backups by restoring into an isolated environment; do not infer recovery from successful backup jobs.
- Define and measure RPO/RTO, recovery ordering, DNS propagation and database writer fencing.
- Preserve audit, plan hashes, state snapshots and change approvals.
- Ensure DBRE recovery maintains transactional integrity and does not reintroduce stale writers.

### Define the recovery clock

The example uses a recovery point objective (RPO) of 60 seconds and a recovery time objective (RTO) of 600 seconds. Obtain business approval for actual targets. Use a common clock and capture detection, decision, fencing, promotion, routing and client recovery times.

- **Recovery point.** Measure from the latest recovered, independently confirmed pre-disruption commit to disruption. Check the entire commit sequence for gaps. Sparse markers and clock uncertainty limit precision.
- **Recovery time.** Start at service disruption and stop when the application meets its recovery criteria. Include client reconnection, routing and transaction verification.
- **Writer safety.** Block writes to the previous primary independently. Prove that old credentials and existing connections cannot commit. If fencing is uncertain, halt promotion and escalate. DNS changes alone cannot fence writers.
- **Capacity.** Compare redirected peak traffic with sustainable throughput after failure at the required latency. Repeat for compute, storage, network, quota and database bottlenecks.

See [AWS recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel13-bp01.html), [Azure disaster recovery](https://learn.microsoft.com/en-us/azure/well-architected/reliability/disaster-recovery) and [Google Cloud recovery planning](https://docs.cloud.google.com/architecture/dr-scenarios-planning-guide).

## 6. Security and policy
Enforce least-privilege OIDC federation, short-lived credentials, protected state, supply-chain attestations, branch protections, policy-as-code, secret scanning and human approval of privileged production changes. Test explicit deny rules and fail-closed behavior. AI-assisted operations remain advisory; no unrestricted production executor access.

### Review the implementation boundaries

Confirm that the selected [Terraform](https://developer.hashicorp.com/terraform/language/state/locking) or [OpenTofu](https://opentofu.org/docs/language/state/locking/) backend supports locking. Verify contention with two isolated jobs and preserve the lock owner during recovery. The [Terraform dependency lock file](https://developer.hashicorp.com/terraform/language/files/dependency-lock) tracks provider selections. Pin remote module versions or immutable source revisions separately.

Check effective permissions at namespace and cluster scope. Constrain GitOps project sources, destinations and resource kinds. Use both an allowed request and a denied cross-tenant request. A timeout cannot prove authorization denial. See [Kubernetes multi-tenancy](https://kubernetes.io/docs/concepts/security/multi-tenancy/) and [Argo CD projects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/).

## 7. Lab A — Offline architecture acceptance gate

Run from the repository root with Python 3.10+ and SQLite support. The [scorecard](../labs/chapter-116/architecture_gate.py) uses two training profiles. ARCH-116 models a production design for Orders. EDGE-116 models a stateless staging service. Only the latter excludes database integrity and DBRE sign-off.

```bash
cd infrastructure-as-code/labs/chapter-116
python3 readiness.py
```

The [readiness exercise](../labs/chapter-116/readiness.py) evaluates five reports for Orders. All five start with identical positive scorecard assertions. Measurements can still block the review.

| Case | Calculation | Expected result |
|---|---|---|
| Baseline | Disruption at second 1000, recovered commit at 970, service verified at 1480 | REVIEW_READY with a 30-second marker gap and 480-second recovery |
| Reduced capacity | 800 requests/s divided by 900 requests/s ≈ 88.9% | NO_GO above the lab’s 80% ceiling |
| Late fencing | Promotion at 1300, fencing at 1310 | NO_GO even if the application recovers |
| Budget depleted | 100 bad requests out of 100,000 | NO_GO for routine changes even though the 99.9% objective is met exactly |
| Missed objectives | 61-second marker gap and 601-second recovery | NO_GO for both recovery targets |

The baseline has 99,980 good requests out of 100,000 over 30 days. Availability is 99.98% and 80 failures remain in the budget. The surviving region sustains 1,000 requests/s. At 800 requests/s the service has 20% spare capacity. These are illustrative thresholds. The evaluator also requires complete telemetry, state restoration, audit evidence and cost review. Consult [Google SRE on SLO design](https://sre.google/workbook/implementing-slos/) before choosing real indicators.

The example assumes trusted inputs and hard-coded sign-offs. A live review must independently bind each result to the tenant, environment, release digest, policy revision and observation window. A successful script exit means the demonstration ran. It cannot approve a deployment.

## 8. Lab B — Negative tests and isolated recovery

Stay in the lab directory and run the [local restore exercise](../labs/chapter-116/restore.py).

```bash
python3 restore.py
```

The exercise starts with two balances of 100. It commits a transfer of 25, takes a backup and commits a further transfer of 10 on the source. The restored database must contain only the first transfer and balances of 75 and 125. The second transfer marks the far side of the backup boundary.

Next the exercise adds one unit to the restored balance. SQLite still reports structural integrity, but the ledger comparison rejects the result. Expect two PASS messages. The temporary databases are removed on exit. PostgreSQL WAL replay, replication, fencing and regional recovery require a separate drill. See the [Python SQLite backup API](https://docs.python.org/3/library/sqlite3.html) and [SQLite integrity checks](https://www.sqlite.org/pragma.html).

```bash
python3 -m unittest discover -p 'test_*.py' -v
```

Expect 18 tests across [the scorecard](../labs/chapter-116/test_architecture_gate.py) and [readiness scenarios](../labs/chapter-116/test_readiness.py). The matrix covers both profiles and every combination of 15 Boolean inputs. Invalid types raise ValueError. Stop promotion on any exception. A perfect score cannot override a critical exception, missed target or unsafe writer sequence.

## 9. Lab C — Enterprise staging architecture deployment (manual)
1. Create an ADR and architecture diagram for a disposable staging environment.
2. Define separate cloud identities and tenant-scoped state backends with encryption, locking and versioning.
3. Pin Terraform/OpenTofu providers and modules; enable CI security and policy checks.
4. Run reviewed planning code with restricted provider access. Protect saved plans as sensitive material and bind approval to the exact artifact. Planning can read external data and acquire locks. See [Terraform plan](https://developer.hashicorp.com/terraform/cli/commands/plan) and [OpenTofu plan](https://opentofu.org/docs/cli/commands/plan/).
5. Deploy only approved disposable resources using scoped staging identities.
6. Configure Kubernetes namespaces, RBAC, admission policies and GitOps reconciliation.
7. Instrument SLOs, OpenTelemetry traces, cloud audit and cost/capacity dashboards.
8. Exercise drift detection and a reviewed correction through Git.
9. Drain a disposable worker after checking remaining capacity and disruption limits. Stop if service health deteriorates beyond the agreed limit. Restore capacity and verify alert resolution and user-facing recovery.
10. Preserve sanitized native evidence and clean up approved staging resources.

## 10. Lab D — DBRE reliability and multi-region recovery (manual)
1. Define a synthetic database-backed service with explicit data correctness criteria.
2. Establish backup retention, PITR coverage, restore credentials and RPO/RTO targets.
3. Restore into an isolated region with no production routes. For [PostgreSQL PITR](https://www.postgresql.org/docs/current/continuous-archiving.html), restore a base backup and replay archived WAL to the agreed target. Verify markers on both sides of the cutoff. Test latest recovery separately for the RPO measurement.
4. Validate data integrity, transaction ordering, application queries and read/write access.
5. In a separate staging failover rehearsal, fence the old primary before enabling the replacement. Verify rejection of stale writes. Before failback, synchronize and validate the returning node, fence the current writer and confirm single-writer authority again.
6. Confirm Kubernetes/GitOps controllers do not undo intentional recovery actions.
7. Record measured RPO/RTO, replication lag, recovery dependencies and cloud costs.
8. Obtain independent DBRE/SRE/security acceptance before any production rehearsal.

## 11. Twenty troubleshooting scenarios

| # | Failure | Safe response |
|---|---|---|
| 1 | Identity federation fails | block privileged deployment and inspect OIDC trust |
| 2 | Cross-account privilege drift | deny and review IAM boundaries |
| 3 | Tenant state exposure | isolate backend and rotate credentials |
| 4 | Terraform state lock stuck | verify owner before approved recovery |
| 5 | State backup missing | NO-GO until restore proven |
| 6 | Provider version incompatibility | pin and rehearse upgrade |
| 7 | Module supply-chain compromise | quarantine and verify provenance |
| 8 | Policy engine unavailable | fail closed |
| 9 | CI runner compromised | revoke ephemeral credentials |
| 10 | Plan digest mismatch | invalidate approval |
| 11 | GitOps reconciliation conflict | restore single source of truth |
| 12 | Kubernetes admission failure | inspect policy and rollback |
| 13 | Cluster capacity exhaustion | protect SLO and scale safely |
| 14 | Cloud quota breach | throttle and escalate |
| 15 | Telemetry blind spot | halt unobservable rollout |
| 16 | SLO error-budget burn | stop change and recover |
| 17 | Database replication lag | DBRE assess consistency and lag |
| 18 | Backup/PITR corruption | test alternate recovery chain |
| 19 | Cross-region failover ambiguity | fence old writer and verify |
| 20 | Audit retention gap | freeze sensitive changes and repair evidence |

## 12. Ten production runbooks

**RB-01 — Enterprise incident command:** establish incident commander, affected services and change freeze.

**RB-02 — Identity isolation:** revoke scoped identities and validate tenant boundaries.

**RB-03 — State recovery:** preserve locks and restore versioned encrypted state in isolation.

**RB-04 — IaC rollback:** reconcile actual resources, reviewed plan and immutable artifacts.

**RB-05 — Policy failure:** deny privileged actions until enforcement recovers.

**RB-06 — Supply-chain incident:** quarantine runner and module dependencies, verify signatures.

**RB-07 — GitOps restoration:** stop competing controllers and restore authoritative Git state.

**RB-08 — SLO incident:** track burn, abort rollout and validate user-facing recovery.

**RB-09 — DBRE disaster recovery:** verify backup, fencing, RPO/RTO and data integrity.

**RB-10 — Operational acceptance:** collect native evidence, reviewer sign-offs and final NO-GO exceptions.

## 13. Enterprise 100-point readiness assessment

| Domain | Points |
|---|---:|
| Architecture review | 10 |
| Multi-cloud trust boundaries | 10 |
| Tenant isolation | 10 |
| Identity and least privilege | 10 |
| State backup and locking | 10 |
| Policy and supply-chain integrity | 10 |
| GitOps reconciliation | 10 |
| Observability and SLOs | 10 |
| Recovery drill | 10 |
| DBRE integrity | 10 |
| **Total** | **100** |

**Acceptance rule.** Divide earned points by applicable points. The stated minimum is 90%. For this multi-cloud GitOps capstone, every applicable domain is mandatory, including architecture review, cloud trust boundaries and reconciliation. Consequently, only full applicable credit qualifies for review. Orders needs 100/100 and the stateless staging profile needs 90/90.

Require independent Security and SRE sign-off plus DBRE for database scope. A critical exception, failed measurement or missing mandatory proof blocks promotion regardless of score. Use the [operational readiness record](../labs/chapter-116/acceptance.md) for independent evidence.

## 14. Completion and next chapter
Store native evidence in a restricted repository. Share sanitized ADRs, dependency maps, runbooks and review outcomes. Keep raw plans, state, sensitive logs and database records out of public documentation.

> **Operational check.** Derive RTO and RPO from business impact. Verify the elapsed restoration time and recoverable data point independently. [AWS recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel13-bp01.html).

[← 115](115-enterprise-iac-advanced-automation-ai-safety-operational-acceptance-capstone.md) · [Part 24](../README.md#part-24) · [Contents](../README.md) · [Lab 116](../labs/chapter-116/) · [117 →](117-enterprise-iac-production-deployment-multi-cloud-integration-platform-validation.md)
