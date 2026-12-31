# Chapter 055 — Kubernetes and Helm Production Platform Engineering, Reliability and GitOps Capstone

[← 054](054-kubernetes-helm-provider-chart-lifecycle-gitops-policy-automation-terraform.md) · [Part 11](../README.md#part-11) · [Contents](../README.md) · [Lab 055](../labs/chapter-055/) · [056 →](056-opentofu-fundamentals-terraform-compatibility-migration-enterprise-adoption.md)

**Part 11 — Kubernetes and Helm | Chapter 055/120 — Part 11 final capstone**  
**Audience:** Platform engineering, SRE, DBRE, security and change-management teams.  
**Prerequisites:** Chapters 051–054, Terraform 1.12.2, Bash 4+, Python >=3.9. Optional live integration requires an approved disposable Kubernetes cluster, Helm and cloud/cluster access.

> **Evidence boundary:** The mandatory Terraform root contains only `terraform_data` contracts and creates **no cloud, Kubernetes, Helm, PVC or database resources**. The lab checks one synthetic production scenario and a fresh local dev plan. Neither proves effective controls or live recovery. Use synthetic data only. Review-only manifests are not deployable production infrastructure. Never perform a stateful Helm uninstall, namespace/PVC deletion or forced database failover without authorized DBRE approval.

## 1. Capstone mission and learning outcomes

Build a production-ready **operating model** for Kubernetes platform provisioning and application delivery: cloud cluster infrastructure, namespace and identity governance, Helm add-ons, GitOps applications, stateful services, observability, change safety, disaster recovery and FinOps. The learner must produce a threat model, dependency architecture, validated Terraform contract, negative tests, operational runbooks, game-day evidence and a 100-point final acceptance report.

The fictional workload is a patient-facing API backed by PostgreSQL and Redis. It uses an ingress controller, metrics stack and a database operator; availability and consistency are essential. Target SLO **99.9% monthly availability**, latency p95 <=300 ms, **design-target** RPO <=15 minutes and RTO <=60 minutes. These are assessment goals, not achieved measurements.

## 2. Enterprise architecture

Use separate Terraform roots and state for the cluster, tenants and shared add-ons. CI exchanges its OIDC identity for short-lived credentials scoped to each stage. Protect remote state with encryption, access controls, audit logging and locking. Approve the exact saved plan that CI will apply.

1. Provision networking and the cluster. Verify node readiness, DNS, CNI enforcement and CSI provisioning.
2. Establish tenant boundaries and test both permitted and denied access. Stage CRDs, verify discovery and controller readiness, then plan custom resources in a separate run when the provider requires their schema at plan time.
3. Install shared add-ons and telemetry. Verify PostgreSQL backup and restore before enabling client writes. Treat Redis as a rebuildable cache here. Test cold-cache database load and prevent stale entries after recovery.
4. Hand application delivery to GitOps. Verify probes, traffic, autoscaling and recovery before promotion.

**Threat model exercise** — Trace a compromised CI identity, an overprivileged chart hook and an accidental volume deletion. For each, identify the affected assets, preventive control, detection signal, containment owner and evidence that recovery worked.

## 3. Ownership and reconciliation boundaries

During a drain, inspect ready EndpointSlice backends, current disruption allowance and an application request together. A passing plan for the four local contracts cannot establish that the live selector or health probe works. Stop if healthy capacity would fall below the approved floor.

| Layer | Source of truth | Control |
|---|---|---|
| Cloud networking and managed cluster | Terraform cloud root | approved plan and drift |
| Platform tenant governance | Terraform Kubernetes root | RBAC, quotas, PSA, NetworkPolicy |
| Shared Helm infrastructure add-ons | Terraform **or** GitOps, choose one | chart pin, provenance, lifecycle |
| Application Deployments and charts | Argo CD / Flux | Git reconciliation, health |
| HPA replica counts | Kubernetes HPA | field ownership |
| Database operator and data | approved operator + DBRE | backup, quorum, restore |
| Secrets | workload identity + secret manager | rotation, no plaintext TF state |

The scenario assigns Terraform the shared add-on release and Argo CD the API manifests. Argo CD renders the API chart with Helm and controls its lifecycle. Use Git revisions and Argo CD health for that application. Reserve Helm history for Helm-managed releases. Keep HPA-owned replicas out of repeated manifest writes and verify scaling survives reconciliation.

Review CRD upgrades and stored-version migration separately. Helm skips existing definitions in the chart’s `crds/` directory during installation and does not automatically upgrade or delete them. A chart rollback cannot reverse external SQL migrations or recover lost volumes.

## 4. Security and reliability baseline

- **Identity:** short-lived CI OIDC, dedicated Kubernetes ServiceAccounts, namespace-scoped RBAC, no wildcard ClusterRoleBindings, API access only when needed.
- **Admission:** Pod Security Admission restricted where supported, signed/pinned images, reviewed chart hooks and CRDs; least privilege for controllers.
- **Network:** CNI-enforced default-deny ingress/egress, explicit DNS and database traffic, TLS/mTLS as appropriate, controlled ingress and egress.
- **Capacity:** resource requests/limits, ResourceQuota/LimitRange, PDB, topology spread, node autoscaler and HPA pool-budget calculations.
- **Storage:** CSI StorageClass, reclaim policy, zone-aware PVC placement, encryption, snapshots plus database-aware WAL/PITR, tested restore.
- **Delivery:** immutable image digests, Helm chart provenance/version, staged CRDs, progressive rollout, health checks and compatible rollback.
- **Observability:** golden signals, kube-state-metrics, audit logs, traces, storage alerts, error budgets and deployment annotations.
- **Cost:** cluster/node rightsizing, PV orphan detection, ingress egress, observability retention and namespace chargeback.

## 5. Reliability math and acceptance thresholds

**Availability and latency.** Count each UTC second of the calendar month once. Define an unavailable second as a failed end-to-end synthetic API transaction against a known record. Missing observations block acceptance. In 30 days, 99.9% allows 2,592 bad seconds (43.2 minutes). The fixture uses 1,800, leaving 792. A 60-minute recovery can meet RTO and still exhaust the monthly budget. Evaluate each target independently. For nearest-rank p95, at least 95% of eligible requests must finish within 300 ms. Count timeouts as misses. The fixture has 9,600 of 10,000 within target. Never average pod percentiles.

**Database sessions.** Start with a 300-session API allowance after reserving capacity for administration, replication, jobs and other clients. Twelve pods with 40 sessions each already need 480. Budget for rollout overlap too. With 12 HPA replicas, two surge pods, one terminating pod still holding connections, two worker processes per pod and ten sessions per process, demand is (12 + 2 + 1) × 2 × 10 = 300. This leaves no headroom. Another draining pod raises demand to 320. Reduce the pool to eight for 240 at the original overlap. Verify terminating concurrency, pool overflow and actual backend sessions under load, especially behind a proxy.

**Disruptions.** With three ready replicas and `minAvailable: 2`, expect one healthy pod eviction through the Eviction API if no disruption is pending. Check `status.disruptionsAllowed`. Direct deletes, involuntary failures and controller rollouts can still reduce availability. Check rollout limits, placement, surviving capacity and database quorum independently.

**Recovery.** Fence the old writer. Restore a consistent base backup with uninterrupted WAL through the selected target on the correct timeline. Verify checksums, business invariants and committed markers in isolation. Record UTC timestamps for the recovered point, interruption and verified client service. In the synthetic drill these are 09:50, 10:00 and 10:45 UTC. The recovery gap is 600 seconds against a 900-second RPO. The outage is 2,700 seconds against a 3,600-second RTO. Include detection and client cutover. A snapshot or backup timestamp alone cannot establish either result.

## 6. Capstone executable lab sequence

### Lab 1 — Isolated Terraform lifecycle

From the repository root, review the four local Terraform files and runner first. Use a clean shell without TF_ overrides or cloud credentials.

~~~bash
cd infrastructure-as-code/labs/chapter-055
bash run-preflight.sh
~~~

The runner checks formatting and validates a private temporary copy. It inspects the initial saved dev plan (Terraform JSON 1.2), tests a synthetic prod plan and 37 single-input failures without applying prod, applies four local contracts, requires a zero-change replan, then destroys only that temporary state’s contracts and checks for an empty inventory. The fresh-plan check allows unknown generated IDs, outputs and downstream dependency IDs. It is specific to the pinned CLI and reviewed source. Protect saved plans and JSON as sensitive artifacts.

**Negative exercise.** In a separate temporary copy of the four Terraform files and prod.tfvars, initialize Terraform and plan with `-var-file=prod.tfvars -var='restore_tested=false'`. Expect an operations precondition failure. Repeat with `-var='environment=prdo'` and expect a target failure. All environments require the declared controls. A true flag cannot prove an approval or prevent a real deletion.

### Lab 2 — Policy and adversarial fixtures

From the same lab directory, run just the synthetic checks and mocked observer tests.

~~~bash
bash run-preflight.sh --policy-only
~~~

Compare the two manifests and both plan fixtures. The safe combination passes. An unsafe manifest with the safe plan and a destructive plan with the safe manifest must each return 1. Input errors return 2. Change the safe fixture’s pool to 11 in a scratch copy and predict the result (330 sessions, denied). Identity, ownership, control booleans and the four expected fixture actions are fixed for this exercise. Numeric values are evaluated against the policy. These fixtures are independent of the dev plan. A real pipeline must bind evidence to the reviewed revision, target and plan and validate provider-specific changes separately.

### Lab 3 — Optional approved sandbox integration

1. **Change gate:** confirm approved cluster context, identity, namespace, cost budget, ticket, backup and rollback.
2. **Cluster and tenant:** validate CNI/CSI, DNS, RBAC impersonation, PSA restricted, quotas, default-deny and scoped DNS/DB connectivity. NetworkPolicies combine additively. Test new connections from allowed and denied pods, checking source egress and destination ingress. Include DNS over UDP and TCP, Redis and required telemetry.
3. **Helm add-ons:** pin provider/chart/images, render and review manifests, install non-stateful test add-on, validate release health and rollback.
4. **GitOps handoff:** deploy test API using Argo CD or Flux, prove Terraform does not reconcile its objects, then change a harmless Git-owned test annotation. Verify drift detection and, if automated self-healing is enabled, convergence. Otherwise perform an approved sync.
5. **Availability:** verify readiness/startup/liveness, PDB, topology spread, HPA and load-test p95 latency.
6. **Stateful safety:** deploy an approved **disposable** database/operator, perform database-consistent backup with WAL, restore to isolated namespace, measure RPO/RTO.
7. **Observability:** record SLO, error budget, pod restarts, saturation, database connections, PV utilization and cost.
8. **Cleanup:** delete only disposable resources after confirming no retained data, backups or shared infrastructure are affected.

### Lab 4 — Tabletop incident game day

Use simulated events only. Never corrupt a database, disable a zone or create competing controllers for this exercise. Walk through a failing Helm hook, missing CRD, bad network egress, exhausted namespace quota, unavailable zone, Pending PVC, stuck PDB drain, GitOps/Terraform ownership collision, HPA-driven DB connection exhaustion and a corrupted database requiring point-in-time restore. For each, record detection, impact, owner, hypothesis, containment, rollback/restore, validation, timestamps and preventive action.

## 7. SRE/DBRE incident response matrix

| Failure | Detection | First diagnostics | Recovery gate |
|---|---|---|---|
| API 5xx after chart upgrade | ingress error rate | Helm history, pods, probes | compatible rollback and SLO |
| CRD/operator upgrade mismatch | admission failures | CRD served/storage versions | stage compatible migration |
| GitOps/Terraform oscillation | perpetual drift | owner registry, managed fields | pause one controller |
| DNS blocked by NetworkPolicy | name resolution timeout | CNI, UDP/TCP 53 | narrow DNS egress |
| PostgreSQL connection storm | max connections | active and draining pods × processes × pools | cap fan-out, backpressure |
| StatefulSet/PVC Pending | unschedulable | CSI, zone, StorageClass | preserve PV, fix topology |
| Node drain blocked by PDB | eviction denied | quorum, ready replicas | restore health before drain |
| Leaked Secret in Terraform state | security alert | state/Helm values audit | revoke and rotate |
| Namespace/PVC delete planned | plan delete/replace | ownership, reclaim policy | deny, obtain DBRE approval |
| Regional outage | loss of service | backup/WAL, secondary readiness | isolated restore/cutover |
| Cost spike | cloud billing anomaly | idle nodes/PVs/egress | safe rightsize with SLO check |
| Telemetry gap | missing alerts/traces | agents, exporters, RBAC | restore visibility before rollout |

## 8. Scoped diagnostics

Review `examples/platform-readonly-diagnostics.sh.example` in the lab. Check its syntax offline.

~~~bash
bash -n examples/platform-readonly-diagnostics.sh.example
~~~

For an authorized sandbox only, use an immutable, independently reviewed kubeconfig and trusted credential plugins. Obtain the absolute `KUBE_FILE` path, `EXPECTED_FILE_SHA256`, `EXPECTED_KUBE_CONTEXT`, `EXPECTED_SERVER` and authenticated `EXPECTED_USER` from the approved inventory. Require TLS verification, review any referenced files and prohibit unapproved proxy overrides. The observer needs identity review, API readiness and scoped read/watch access in `capstone-sandbox`. Stop on mismatch or denial.

The observer checks the API Service and searches its [EndpointSlices](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/) for at least one address with explicit `ready=true`, `serving=true` and `terminating=false`. This strict lab check rejects missing conditions and Services that publish unready addresses. A passing result can still hide a wrong port, blocked traffic or a failing database call. Run an authorized client transaction through the normal ingress path and verify the expected synthetic record. Restrict logs, state, release details and incident evidence to approved systems. Redact sensitive data.

## 9. Production runbooks

**R1 — Preflight and maintenance:** check exact cluster context, state lock, approved plan, identity, owner, chart pins, RBAC, admission, CNI, CSI, PDB, DB backup, rollback, SLO budget, ticket and DBRE/Security approval. Deny delete/replace.

**R2 — Deployment/Helm failure:** freeze further rollouts, inspect hooks, release history, pod events and readiness, restore compatible chart/image, validate API and database compatibility.

**R3 — GitOps drift:** determine controller ownership, pause the competing reconciler under approval, reconcile Git and Terraform state, verify only one owner remains.

**R4 — Database connection exhaustion:** measure peak sessions including surge and draining workers, reduce retry amplification, cap pools, enable backpressure and validate transaction latency/success.

**R5 — CSI/PVC/StatefulSet incident:** preserve PV/PVC, inspect zone/attachment, operator quorum and backup; coordinate DBRE before detach, migration, snapshot or restore.

**R6 — Security exposure:** revoke exposed identities, audit Terraform state/Helm metadata and Kubernetes API, rotate secrets, validate effective RBAC and egress controls.

**R7 — Disaster recovery:** freeze unsafe writes, choose last consistent backup/WAL, restore isolated environment, validate data and client compatibility, cut over, measure actual RPO/RTO.

**R8 — Postmortem and readiness:** preserve sanitized evidence, error budget, audit trail, runbook changes, owner approvals and prevention actions.

## 10. 100-point final capstone assessment

| Domain | Points | Required proof |
|---|---:|---|
| Architecture, dependency staging and ownership | 15 | design, state isolation and handoff |
| Identity, RBAC, network policy and admission | 15 | effective permissions and flow tests |
| Helm, GitOps, CRDs and progressive delivery | 15 | chart audit, rollout and rollback |
| Stateful storage, database backups and DR | 20 | isolated consistent restore, RPO/RTO |
| Terraform contracts, policy and negative tests | 15 | executed CI and plan evidence |
| SRE game day, SLO and incident runbooks | 15 | timeline, telemetry and recovery |
| FinOps, change approvals and documentation | 5 | cost, ticket and sign-offs |
| **Total** | **100** | |

**Pass >=85/100 and zero critical failures.** Critical failures: wildcard cluster-admin, unapproved delete/replace, secrets in state, unreviewed privileged chart, competing Terraform/GitOps ownership, absent database restore or unproven RPO/RTO. Publication, code review and authored tests do **not** constitute live operational acceptance.

## 11. Deliverables and exit criteria

Submit: architecture diagram, source-of-truth/ownership table, reviewed Terraform plan, unit-test output, cluster RBAC/CNI/PSA evidence, Helm chart provenance and release history, GitOps handoff proof, SLO/error budget dashboard, DB restore validation with measured RPO/RTO, game-day timeline, 100-point scored acceptance and signed change ticket. Treat any missing live evidence as **pending**, not passed.

Record each target separately in the lab’s `acceptance.md`. Missing evidence or a missed mandatory target blocks sign-off regardless of points.

### Official references

- [Kubernetes disruptions and PDBs](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Deployment rollout and terminating pods](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Terraform plan JSON and unknown values](https://developer.hashicorp.com/terraform/internals/json-format)
- [Argo CD chart rendering](https://argo-cd.readthedocs.io/en/stable/user-guide/helm/)
- [PostgreSQL continuous archiving and PITR](https://www.postgresql.org/docs/current/continuous-archiving.html)
- [NetworkPolicy selection and allowed flows](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Helm CRD lifecycle](https://helm.sh/docs/chart_best_practices/custom_resource_definitions/)
- [Argo CD automatic reconciliation](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)

> **Operational check.** A disruption budget cannot prevent involuntary disruptions. Account for existing unavailable pods before requesting eviction. [Kubernetes disruptions and PDBs](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/).

[← 054](054-kubernetes-helm-provider-chart-lifecycle-gitops-policy-automation-terraform.md) · [Part 11](../README.md#part-11) · [Contents](../README.md) · [Lab 055](../labs/chapter-055/) · [056 →](056-opentofu-fundamentals-terraform-compatibility-migration-enterprise-adoption.md)
