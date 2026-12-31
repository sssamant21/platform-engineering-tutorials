# Chapter 117 — Enterprise IaC Production Deployment, Multi-Cloud Integration and Platform Validation

[← 116](116-enterprise-iac-final-architecture-operational-readiness-reliability-capstone.md) · [Part 24](../README.md#part-24) · [Contents](../README.md) · [Lab 117](../labs/chapter-117/) · [118 →](118-enterprise-iac-failure-injection-chaos-engineering-disaster-recovery-validation.md)

**Part 24 — Final Enterprise Capstone · Chapter 117/120 · Enterprise SRE/DBRE**

> **Safety and verification:** All deployment instructions target disposable staging resources until independent production authorization. The offline gate assesses supplied evidence, not live identity, plan signatures or cloud state. A `REVIEW_READY` result is not deployment permission.

## 1. Objectives and prerequisites
Integrate Chapters 001–116 into a controlled multi-cloud delivery pipeline: AWS, Azure, GCP, Terraform/OpenTofu, CI/CD, Kubernetes/GitOps, observability, policy-as-code, SLOs and DBRE. Learn deployment ordering, immutable plans, progressive rollout, rollback and post-deployment evidence.

Prerequisites: protected Git branches, scoped OIDC identities, versioned encrypted state, Terraform/OpenTofu, GitOps, cloud networking, database backup/PITR and incident command.

## 2. Reference deployment architecture
Use a separate job, identity, state key and approval for each target. Run the following path once per target. The deployment controller waits for both the infrastructure checks and the application evidence before increasing traffic.

```mermaid
flowchart TD
  G[Reviewed Git revision] --> P[Target plan]
  B[Protected backend] --> P
  P --> A[Approval and policy]
  A --> F[Scoped foundation rollout]
  F --> K[GitOps workload]
  F --> D[Database readiness]
  K --> C[Canary]
  D --> C
  C --> V{Checks pass?}
  V -->|Yes| R[Review next wave]
  V -->|No| H[Hold and reconcile]
```

| Boundary | Verify before planning and again before execution |
|---|---|
| [AWS IAM federation](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_providers_create_oidc.html) | Expected role and account, token issuer, audience, subject and target region |
| [Microsoft Entra federation](https://learn.microsoft.com/en-us/entra/workload-id/workload-identity-federation) | Tenant, subscription, federated identity, resource scope and location |
| [Google Cloud federation](https://docs.cloud.google.com/iam/docs/workload-identity-federation) | Workload identity provider, mapped principal, project, permissions and region |

Compare the identity actually used by the provider with an independent release inventory. Restrict trust to the intended workflow, repository and environment. A CI variable that names the correct account cannot prove the active session uses it.

## 3. Deployment dependency graph

1. Bootstrap the administrative identity, policy, logging, encryption keys and protected backend through a separately managed foundation. Include any networking needed to reach that backend. Document how it can be recovered if the workload region fails.
2. Verify state access, lock contention, version recovery and cross-tenant denial before running workload jobs. Keep bootstrap state separate from the resources that depend on it.
3. Validate routing, private endpoints, DNS, quotas and spare capacity. Exercise the intended path from the runner and the application.
4. Provision compute and cluster foundations. Install admission controls, credentials and GitOps ownership rules before onboarding applications.
5. Establish database recovery evidence, schema compatibility and read/write checks before introducing the candidate version.
6. Establish baseline telemetry, alert routing, budget, rollback and incident ownership before sending canary traffic.
7. Run smoke tests, then progressively shift traffic. Hold the next wave until the candidate and stable cohorts have comparable evidence.

A successful infrastructure job can precede DNS convergence, credential propagation or application readiness. Require a named owner, a timeout and a measurable success condition for each dependency.

## 4. Release and environment promotion
- Pin provider/module versions, verify artifact provenance and capture dependency SBOM where appropriate.
- Generate a plan against the intended environment and locked state backend.
- Record the immutable plan digest, state version, resource scope, environment and tenant.
- Apply only through a separately approved executor with least-privilege short-lived identity.
- Replan and reapprove whenever inputs, state, provider or approval scope changes.
- Stage deployment waves by failure domain; use canary traffic and rollback thresholds.
- Freeze rollout if SLO burn, data integrity, policy or audit evidence fails.

**Important:** A saved Terraform/OpenTofu plan can become stale as remote state or real infrastructure changes. Verify backend state, plan freshness and approval binding immediately before execution.

### What changes between environments

Promote the reviewed source revision and immutable application image. Generate separate plans against each environment. Record the CLI and provider versions, input references, backend key, state lineage and serial, target identity, policy revision, exact saved artifact digest and approval lifetime. A digest alone cannot identify who approved a change.

Planning may read external data and acquire a lock. A planning lock does not reserve the backend throughout manual review. Recheck the actual target, state, drift, approval status and change window at dispatch. If any material fact changes, stop and review a fresh plan. Protect saved files as sensitive data. See [Terraform plan](https://developer.hashicorp.com/terraform/cli/commands/plan), [OpenTofu plan](https://opentofu.org/docs/cli/commands/plan/), [Terraform locking](https://developer.hashicorp.com/terraform/language/state/locking) and [OpenTofu locking](https://opentofu.org/docs/language/state/locking/).

## 5. Kubernetes and GitOps integration
Use immutable container digests, namespace-scoped RBAC, network policy, Pod Security admission, resource requests/limits, readiness and startup probes, PDBs and topology spread. Prefer declarative GitOps changes to imperative edits. Validate Argo CD/Flux reconciliation health and detect controllers fighting each other.

A [startup probe](https://kubernetes.io/docs/concepts/workloads/pods/probes/) delays readiness and liveness checks until startup succeeds. A ready pod can still return incorrect application results. A [PodDisruptionBudget](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/) limits certain voluntary disruptions and cannot prevent node failures. Test application transactions and the actual traffic path.

For [Argo CD sync waves](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-waves/), verify health between dependent resources. For [Flux Kustomizations](https://fluxcd.io/flux/components/kustomize/kustomizations/), declare dependencies and appropriate health checks. Confirm the desired revision and effective routing after convergence. Avoid two controllers writing the same field.

## 6. Stateful workload and DBRE controls
Require explicit data ownership, encryption, backups, PITR, retention, replication lag, quorum/fencing, read/write cutover, schema compatibility and restore testing. PostgreSQL, MongoDB, Redis, Kafka and Elasticsearch have different recovery semantics. A successful pod rollout is not proof of durable data or database availability.

For production DB changes, collect DBRE approval, RPO/RTO and recovery evidence. Never auto-failover or delete data as part of this training lab.

## 7. Lab A — Offline deployment readiness gate

Use Python 3.10 or later from the repository root. The [deployment gate](../labs/chapter-117/deployment_gate.py) checks three fixed training profiles. All account names and review records are synthetic. The production label exercises decision logic only.

| Job | Cloud and scope | State key | DBRE evidence |
|---|---|---|---|
| CHG-117 | AWS, team-a, prod, us-east-1 | orders/prod | Required |
| CHG-118 | Azure, team-b, stage, eastus | edge/stage | Excluded by inventory |
| CHG-119 | Google Cloud, team-c, stage, us-central1 | search/stage | Required |

```bash
cd infrastructure-as-code/labs/chapter-117
python3 rollout.py
```

Expect three REVIEW_READY examples. The component validates strict types, role identifiers, scope, approval lifetime and mandatory controls. The preflight also checks the selected job, approved record, artifact bytes and simulated dispatch time. The approval interval includes issuance and excludes expiration. The maximum lifetime is 30 minutes in this exercise.

The [rollout simulation](../labs/chapter-117/rollout.py) constructs its own positive approval examples. A real service must retrieve reviews from a protected store and independently verify current identities, signatures, revocation, backend version, policy, telemetry and stop status. The simulation has no live credentials or traffic controls.

### Canary decision

The example compares the Orders candidate with the concurrent stable release. Run each comparison over the same ten minutes with at least 1,000 requests per cohort and evidence no older than 60 seconds. The illustrative limits are 1% errors and 250 ms p95 latency for both cohorts. The candidate can be at most 0.5 percentage points worse on errors and 20% slower on p95. Missing coverage, failed integrity checks or depleted budget hold the rollout.

| Candidate observation | Stable reference | Expected outcome |
|---|---|---|
| 3 errors in 1,000 and p95 of 180 ms | 18 errors in 9,000 and p95 of 160 ms | REVIEW_NEXT_WAVE |
| 8 errors in 1,000 | 0.2% errors | HOLD because the increase is 0.6 percentage points |
| Report age 61 seconds | Fresh data required | HOLD for coverage |
| Transaction integrity failure | Correctness required | HOLD regardless of latency |

A pass allows another independent review. These numbers are training policy choices. They provide no statistical confidence guarantee. Check that both cohorts have comparable routes, tenant mix and load. Use longer windows or targeted probes when volume is low. Review [Google SRE guidance on canary releases](https://sre.google/workbook/canarying-releases/).

## 8. Lab B — Negative tests and saved-plan substitution

Stay in the lab directory and run the [deployment tests](../labs/chapter-117/test_deployment_gate.py) and [rollout tests](../labs/chapter-117/test_rollout.py).

```bash
python3 -m unittest discover -p 'test_*.py' -v
```

Expect 19 tests. The scorecard matrix covers three targets and every combination of 15 Boolean flags. The canary matrix varies errors, latency, freshness and integrity. Invalid inputs raise ValueError. Any exception must stop promotion.

**Optional CLI exercise.** Use Bash and a clean local CLI profile. The [plan script](../labs/chapter-117/run-plans.sh) builds two output-only saved plans in a private temporary directory and removes them afterward. Tested with Terraform 1.11.4 and OpenTofu 1.9.1. Neither CLI applies resources or contacts a cloud provider in this exercise.

```bash
bash run-plans.sh terraform
bash run-plans.sh tofu
```

For each synthetic target, the original bytes and matching review pass. Substituted bytes fail. Updating the submitted digest while retaining the original approval also fails. The second plan passes only with a matching new training approval. The exercise reuses local test artifacts across simulated profiles to isolate digest verification. Generate a distinct target-specific plan for every real deployment.

**Exercise.** Assume Azure has completed its wave when the Google Cloud job loses its state connection. Hold affected and dependent waves. Determine whether the provider accepted operations before the disconnect. Preserve successful independent releases unless their health or compatibility requires rollback. Reconcile provider operation IDs, state and application health before planning a retry.

## 9. Lab C — Multi-cloud staging integration (manual)
1. Create an architecture decision record with a disposable per-cloud staging scope and cost budget.
2. Configure cloud OIDC/federated identities with explicit deny tests for cross-tenant access.
3. Establish encrypted versioned state backends and recovery snapshots.
4. Pin provider and module versions. Generate an isolated plan per target and compare actual principal, state version and region with inventory.
5. Run policy, secret and supply-chain scans; bind independent approvals to exact plan digests.
6. Deploy only approved staging foundations in dependency order.
7. Provision a disposable Kubernetes workload via GitOps, using immutable image digests.
8. Verify admission, RBAC, network connectivity, probes, audit and observability.
9. Route a small share of synthetic traffic to the candidate. Simulate a failed health check, halt promotion and restore the approved stable route through its owning controller. Confirm client recovery and absence of subsequent controller reversions.
10. Reconcile state and cloud resources, preserve sanitized evidence and remove disposable resources.

## 10. Lab D — Database-backed release and recovery (manual)
1. Deploy a synthetic staging application backed by a disposable database.
2. Define data-integrity invariants, schema compatibility, RPO/RTO and recovery owners.
3. Before the candidate release, restore an isolated backup and verify committed transaction markers. For [PostgreSQL PITR](https://www.postgresql.org/docs/current/continuous-archiving.html), verify base backup and archived WAL coverage through the target.
4. Plan a backward-compatible schema expansion and obtain DBRE approval before execution. Verify the old and new binaries against the expanded schema. Schedule incompatible cleanup separately after the rollback window.
5. Observe replication lag, transaction integrity, latency and error-budget impact.
6. Simulate a failure and pause promotion. Restore the compatible application revision. Preserve committed writes and avoid reversing a schema change unless its data consequences have been independently reviewed.
7. Confirm no stale database writer remains active and compare post-recovery data checksums.
8. Record actual recovery times, integrity evidence and remaining exceptions.

## 11. Twenty troubleshooting scenarios

| # | Failure | Safe response |
|---|---|---|
| 1 | OIDC federation failure | stop rollout and inspect trust claims |
| 2 | Cross-tenant credentials | deny and revoke identity |
| 3 | State backend unavailable | stop plan/apply; preserve locks |
| 4 | Plan hash mismatch | invalidate approval |
| 5 | Provider checksum mismatch | quarantine dependency |
| 6 | Policy engine timeout | fail closed |
| 7 | Stale approval | request fresh review |
| 8 | Cloud quota exceeded | abort affected wave |
| 9 | Network route overlap | isolate and redesign CIDR |
| 10 | DNS propagation delay | verify before traffic shift |
| 11 | Load balancer unhealthy | halt promotion |
| 12 | Kubernetes admission deny | fix manifest and retest |
| 13 | GitOps drift loop | resolve conflicting controller |
| 14 | Secrets not mounted | check scoped secret identity |
| 15 | Image signature invalid | block workload |
| 16 | Telemetry missing | pause promotion |
| 17 | Error budget burn | stop canary and roll back |
| 18 | Terraform lock contention | inspect lock owner |
| 19 | Database replication lag | DBRE review before promotion |
| 20 | PITR restore fails | NO-GO and repair backup chain |

## 12. Ten production runbooks

**RB-01 — Preflight authorization:** verify signed plan, tenant, scope, approvals and change window.

**RB-02 — Cloud foundation rollout:** validate IAM, network, state and policy per cloud.

**RB-03 — IaC execution interruption:** reconcile provider operations and state before retry.

**RB-04 — Kubernetes promotion:** pause Argo CD/Flux wave and verify rollout probes.

**RB-05 — Security policy failure:** freeze deployment and restore enforcement.

**RB-06 — Canary SLO regression:** stop traffic shift and execute approved rollback.

**RB-07 — State corruption:** restore isolated versioned snapshot and compare actual resources.

**RB-08 — Database cutover:** check replication, fencing, data integrity and DBRE approval.

**RB-09 — Cross-region recovery:** validate DNS, routing, RPO/RTO and old-writer isolation.

**RB-10 — Release acceptance:** collect evidence, approvals, exceptions and GO/NO-GO.

## 13. Enterprise 100-point acceptance

| Domain | Points |
|---|---:|
| Identity scope | 10 |
| Tenant isolation | 10 |
| Immutable plan integrity | 15 |
| Policy validation | 10 |
| Dependency readiness | 10 |
| Human approval binding | 10 |
| Observability readiness | 10 |
| Rollback rehearsal | 10 |
| SLO health | 10 |
| Database recovery readiness | 5 |
| **Total** | **100** |

**Scoring rule.** Divide earned points by applicable points. The minimum is 90%, and every applicable domain is mandatory. Only full applicable credit can qualify, which means 100/100 for database scope or 95/95 for the stateless Edge profile. Require correct target and artifact binding, current independent approval, Security and SRE sign-off and DBRE approval when applicable. Any critical exception or failed canary blocks promotion even at full credit.

## 14. Evidence and cleanup
Archive sanitized CI logs, plan digests, state versions, cloud audit, GitOps reconciliation, SLO graphs, rollback timings, database integrity and reviewer sign-offs. Do not equate authored tests with executed tests.

> **Operational check.** Distinguish an empty Terraform plan from an execution error. Record the detailed exit code for each target. [Terraform plan](https://developer.hashicorp.com/terraform/cli/commands/plan).

[← 116](116-enterprise-iac-final-architecture-operational-readiness-reliability-capstone.md) · [Part 24](../README.md#part-24) · [Contents](../README.md) · [Lab 117](../labs/chapter-117/) · [118 →](118-enterprise-iac-failure-injection-chaos-engineering-disaster-recovery-validation.md)
