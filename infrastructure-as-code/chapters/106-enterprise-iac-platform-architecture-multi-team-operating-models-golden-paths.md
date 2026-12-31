# Chapter 106 — Enterprise IaC Platform Architecture, Multi-Team Operating Models and Golden Paths

[← 105](105-enterprise-iac-disaster-recovery-multi-region-resilience-operational-acceptance-capstone.md) · [Part 22](../README.md#part-22) · [Contents](../README.md) · [Lab 106](../labs/chapter-106/) · [107 →](107-enterprise-iac-self-service-portals-service-catalogs-developer-experience.md)

**Part 22 — Enterprise Platforms · Chapter 106/120 · Enterprise SRE/DBRE**

Checkout needs a payments API with PostgreSQL. Discovery needs a stateless search interface. Both teams want a repeatable way to request infrastructure. The platform must prevent one team from claiming the other's service, using its state or bypassing database review.

## 1. Learning objectives

Design a supported route from a service request to an auditable proposal. Decide which settings belong to the service team, which come from the catalog and which must be verified by the delivery system. Apply earlier work on IaC state, Kubernetes, GitOps, FinOps and disaster recovery.

A **golden path** is a maintained default for a common engineering task. It includes a documented interface, tested implementation, support owner, upgrade policy and a route for exceptions. In this chapter the path ends at review. The [local lab](../labs/chapter-106/README.md) uses fictional identities and creates no infrastructure.

## 2. Platform architecture

| Stage | Trusted input | Decision or output |
|---|---|---|
| Request | Authenticated principal and permitted service list | Resolve team and service ownership |
| Catalog | Independently maintained service record | Select region, tier, module, budget and required reviewers |
| Planning | Reviewed source revision and target environment | Produce an environment-specific plan and cost estimate |
| Review | Policy results, plan references and independent reviewers | Reject, request changes or mark ready for review |
| Deployment | Protected runner identity and authorized target | Apply the reviewed change and verify deployed resources |
| Operations | Runtime telemetry, service ownership and recovery evidence | Detect drift, respond to incidents, upgrade or retire |

The portal collects intent. The policy engine must verify it independently because users can also submit requests through Git or an API. Keep the catalog and policy release under separate review from application changes. A catalog owner label helps route work. Use authenticated membership and authorization policy to decide access.

Delivery and runtime have different responsibilities. A planning identity reads inventory and may require narrowly scoped backend lock permissions. An apply identity changes infrastructure after approval. A workload identity grants application access at runtime. A compromise of one identity should not confer all three roles.

## 3. Multi-team operating model

Start with a central platform team maintaining shared modules and baseline controls. As demand grows, delegate specialist modules to domain teams. Keep common release tests, support obligations and a named owner for each version. In a federated model, DBRE can maintain the database contract while the platform team maintains the delivery workflow.

The following example assigns responsibility (R), accountability (A), consultation (C) and notification (I). A/R means one group performs and owns the activity.

| Activity | Platform | App team | SRE | DBRE | Security | FinOps | Data owner |
|---|---|---|---|---|---|---|---|
| Shared module releases | A/R | C | C | C | C | I | I |
| Identity and network baseline | R | I | C | C | A | I | I |
| Application SLO and rollout | C | A/R | C | I | I | I | I |
| Database template and restore | R | C | C | A/R | C | I | C |
| Budget allocation | C | R | I | C | I | A | I |
| Retention and disposal decision | I | C | I | R | C | I | A |
| Incident coordination | C | R | A/R | R | C | I | I |

The data owner approves retention and disposal. DBRE implements authorized changes and verifies recovery safety. Local policy determines when compliance or change authorities must also approve. Put on-call routes, escalation contacts and supported versions in the catalog.

## 4. Two worked golden paths

| Catalog field | Payments API | Search UI |
|---|---|---|
| Service ID | payments-api | search-ui |
| Team | checkout | discovery |
| Tier | critical | standard |
| Region | us-east-1 | us-west-2 |
| Module release | 2.3.1 | 1.4.0 |
| Cost center | cc-410 | cc-510 |
| Monthly estimate / ceiling | $5,000 / $10,000 | $1,200 / $2,000 |
| Availability objective | 99.95% | 99.90% |
| Reviews | Platform, SRE, Security, DBRE | Platform, SRE |

Tier and database usage are separate dimensions. A standard service with a database still needs a DBRE review under this policy. A critical stateless service still needs Security. The table contains the two combinations implemented here. The availability numbers are illustrative. A real contract also defines the eligible requests, success criteria and observation window.

Both paths require a supported module, workload identity, external secret management, protected state, policy and plan checks, budget authorization and rollback evidence. Payments additionally requires restricted classification, a named retention owner, 14 days of point-in-time recovery (PITR) coverage, a 15-minute recovery point objective and a 60-minute recovery time objective. Fourteen days of backup history alone cannot demonstrate either recovery objective.

**Exception example.** If Checkout needs another region, reject the current request. Record the reason, data residency review, affected service, compensating controls, accountable owner and expiry. Approve a reviewed catalog change or a narrowly scoped exception. Re-run planning and invalidate the old approval. The exercise provides no bypass switch.

## 5. Modules, environments and state

| Repository area | Owner | Review focus |
|---|---|---|
| Catalog and policy | Platform and domain owners | Ownership, supported tiers, regional and financial controls |
| Versioned modules | Module maintainers | Interface, migration guidance, tests and compatibility |
| Environment roots | Service team with platform review | Target identity, backend, selected release and input changes |
| Workflows and runbooks | Platform and SRE | Promotion, drift, incident response and recovery |

Terraform and OpenTofu use the dependency lock file to record provider selections and checksums. **Remote module versions need their own controls.** Pin an exact registry module version or an immutable source revision. Verify the selected artifact and review dependency changes. A local module is supplied by its directory. The lab's version string represents an approved catalog release and the digest covers the two local HCL files, with line endings normalized.

The Payments staging proposal uses these derived values.

| Output | Value |
|---|---|
| Namespace | checkout-payments-api-stage |
| State key | stage/checkout/payments-api/us-east-1/terraform.tfstate |
| Planning identity | plan-stage-checkout-payments-api |

Different names help avoid collisions. Enforce isolation with backend permissions, encryption, recovery copies, separate environment credentials and tested access denials. State locking depends on backend support and protects operations against the same state. Two state files can still attempt to control the same cloud resource. Maintain one authoritative owner per resource.

## 6. Policy and supply-chain controls

1. Resolve the authenticated issuer, subject, team membership and environment permissions. In GitHub Actions, restrict the cloud trust policy to expected OIDC claims and use short-lived credentials.
2. Check the catalog against the request and the planned resources. A requester-provided database flag cannot determine which approvals are required.
3. Verify source revision, module release, provider selection, artifact provenance, licensing and vulnerability results. Restrict admitted images to approved repositories and digests.
4. Calculate the estimate from the intended configuration. Match currency, billing period, cost center and approved ceiling. Require cost-owner review for exceptions.
5. Inspect resource changes for public exposure, replacement, deletion, privilege expansion and changes to data protection. Route high-risk changes through a dedicated review workflow.
6. Bind independent approvals to the exact revision, policy, target, plan and estimate. Expire reviews after their authorized window. Regenerate the plan and repeat review after a material change.
7. Restrict state and plan access. Values marked sensitive may still exist in saved state or plans. Avoid passing secret values through IaC where a runtime reference is sufficient. Test restoration of encrypted state and the required keys.
8. Reconcile deployed resources with the approved change. Assign one controller to each resource. Record policy outcome, release, deployment status, drift findings and rollback verification.

For Kubernetes workloads, evaluate the available identity integration for the deployment platform, such as EKS Pod Identity or IAM roles for service accounts, Microsoft Entra Workload ID on AKS, or Workload Identity Federation for GKE. Validate the exact service account and permitted cloud actions. The example catalog uses AWS-style regions only.

## 7. Lab A — Review two service requests

Use Bash and Python 3.10+ from the repository root. Keep the same shell for all blocks.

~~~bash
cd infrastructure-as-code/labs/chapter-106
python3 review.py fixtures/payments.json
python3 review.py fixtures/search.json
~~~

Both fixtures should return REVIEW_READY with the distinct outputs and reviewer sets above. The [component gate](../labs/chapter-106/platform_gate.py) evaluates the catalog and basic controls. The [integrated reviewer](../labs/chapter-106/review.py) also compares requester ID, release, normalized proposal, database settings, service objective and reviewer records.

The lab accepts dev and stage only. Production promotion requires a separate authorized workflow and a plan generated for production. Never reuse a staging plan against production. The clock is fixed at October 19, 2026, 12:00 UTC. Reviewer IDs and supplied approval flags are synthetic. The digest demonstrates how stale approvals can be detected. It cannot authenticate the approver or prove that a provider plan was reviewed.

## 8. Lab B — Prove that unsafe requests fail

~~~bash
bash run-preflight.sh
~~~

The unsafe fixture claims Payments has no database and omits DBRE approval. Expect NO_GO with classification and dbre_approval failures. The CLI returns 0 for review readiness, 1 for denial and 2 for invocation or parsing errors. The preflight checks the specific denial.

~~~bash
python3 - <<'LAB'
from review import read, review
d = read("fixtures/payments.json")
d["request"]["team"] = "discovery"
assert "owner" in review(d)["failed_controls"]
d = read("fixtures/payments.json")
d["proposal"]["state_key"] = "prod/other/terraform.tfstate"
assert review(d)["failed_controls"] == ["proposal"]
d = read("fixtures/payments.json")
d["request"]["cost_estimate_usd"] = 5050
d["proposal"]["monthly_usd"] = 5050
assert review(d)["decision"] == "NO_GO"
LAB
~~~

The revised $5,050 estimate is still below the service ceiling, but the reviewers approved a different amount. Obtain a new review before advancing.

With both CLIs installed, run the [local module](../labs/chapter-106/native/modules/service/main.tf) through its isolated wrapper.

~~~bash
bash run-plan.sh terraform
bash run-plan.sh tofu
~~~

Each engine accepts four designs and rejects twelve. The script compares the planned output with the Python catalog projection for each successful case. The Python gate and HCL module intentionally use separate representations for this exercise. In production, publish a versioned catalog and run consistency checks whenever it changes. The module emits a proposal only. A direct module plan cannot establish authorization or create an access boundary.

## 9. Lab C — Kubernetes golden path (manual)

1. Select an authorized staging account and cluster. Create a dedicated namespace, least-privilege service account and workload identity. Verify the expected subject and deny access to another team's resources.
2. Review a Deployment and Service with readiness and liveness probes, resource requests, limits and quota. Define placement and replica requirements from the service objective.
3. Verify that the network plugin enforces NetworkPolicy. Test required DNS and application flows plus denied cross-tenant access. A namespace alone cannot isolate all workloads or cluster-scoped objects.
4. Test autoscaling against a known workload. For CPU utilization targets, verify CPU requests and metrics availability. Check a controlled voluntary eviction against the PodDisruptionBudget. A disruption budget cannot prevent involuntary node loss.
5. Review the isolated plan, rendered manifests, admission decision and GitOps ownership. Confirm the controller cannot silently revert an authorized recovery. Verify deployment, telemetry, application behavior and rollback.
6. Submit a wrong-team request. Confirm denial at both policy and runtime authorization layers. Retain redacted evidence and remove only authorized disposable resources.

## 10. Lab D — Stateful DBRE golden path (manual)

For Payments, review the PostgreSQL version, capacity, storage growth, failover topology, encryption, authorized clients and maintenance window. Confirm the data owner and retention requirements. Validate a base backup and continuous required WAL coverage for the selected restore point.

Restore into an isolated target. Compare committed payment IDs and amounts, test a new transaction and measure the recoverable gap and time to validated service. Apply Chapter 105's duplicate-event and failback checks where relevant. Withhold operational acceptance if recovery proof is missing. Use engine-specific procedures for MongoDB, Redis, Kafka and Elasticsearch.

## 11. Troubleshooting scenarios

| Failure | Signal | Safe response |
|---|---|---|
| Wrong team ownership | missing catalog owner | block request |
| Unauthorized prod request | RBAC denial | verify identity/approval |
| Module version drift | changed source revision or artifact digest | verify the approved release |
| Terraform state contention | backend lock | identify owner, retry safely |
| State backend unavailable | API errors | isolated recovery procedure |
| Excessive IAM privileges | policy scan | reduce permissions |
| Secrets in plan output | sensitive output | stop and rotate as required |
| Unsupported region | policy gate | choose approved location |
| Budget exceeded | cost estimate | revise or approve exception |
| Public storage exposure | security scan | block deployment |
| Kubernetes quota exceeded | admission failure | adjust approved quota |
| NetworkPolicy denies traffic | connection failures | review allowed paths |
| HPA never scales | metrics unavailable | restore metrics pipeline |
| PDB blocks maintenance | eviction failures | restore healthy replicas before retrying |
| GitOps drift loop | reconciliation events | fix source of truth |
| Database PITR missing | archive gap | stop acceptance |
| DBRE restore inconsistent | checksum mismatch | quarantine recovery |
| SLO absent | no telemetry | block critical promotion |
| Module rollback fails | incompatible schema | use reviewed migration |
| Service retirement incomplete | orphaned resources | owner-led cleanup |

## 12. Production runbooks

**RB-01 Service onboarding** — verify owner, service tier, catalog contract, budget and support contacts.

**RB-02 Module release** — test compatibility, pin versions, scan dependencies and stage rollout.

**RB-03 Policy rejection** — explain violated control, remediation and approved exception route.

**RB-04 State incident** — preserve locks and snapshots and restore isolated state before any reconciliation.

**RB-05 Credential incident** — revoke exposed identity, audit activity and restore workload identity.

**RB-06 Kubernetes golden path incident** — validate admission, quotas, probes, PDB/HPA, routing and GitOps sync.

**RB-07 DBRE platform incident** — verify database ownership, PITR, replication, capacity and recovery SLO.

**RB-08 Drift and reconciliation** — compare Git, state and live resources and review plan before apply.

**RB-09 Rollback** — restore approved module/application version, verify state and customer transactions.

**RB-10 Platform decommission** — obtain data owner approval, respect retention, remove access and record resource disposal.

## 13. Enterprise acceptance (100 points)

| Control | Points |
|---|---:|
| Ownership and service catalog | 10 |
| Versioned modules and golden paths | 15 |
| Least privilege and workload identity | 15 |
| Policy, supply-chain and approvals | 15 |
| Isolated IaC state and recovery | 10 |
| Kubernetes deployment and SLO | 10 |
| DBRE data durability and restore | 10 |
| FinOps tagging and budget controls | 5 |
| Incident response, rollback and audit | 10 |
| **Total** | **100** |

The [operational checklist](../labs/chapter-106/acceptance.md) requires at least 90/100 **plus** real policy enforcement, reviewed production plans, state recovery, application SLOs, DBRE restore evidence where relevant, and independent security/SRE approval. Any mandatory control failure is **NO-GO** regardless of score.

## 14. Cleanup and next chapter

Preserve sanitized plans, policy outputs, module hashes, catalog entries, test reports and approvals. Do not delete production infrastructure or data to complete the lab.

> **Operational check.** Commit provider dependency selections for reviewed root configurations. Track module source revisions separately. [Terraform dependency lock file](https://developer.hashicorp.com/terraform/language/files/dependency-lock).

## 15. References

- [CNCF Platforms White Paper](https://tag-app-delivery.cncf.io/whitepapers/platforms/)
- [Backstage catalog descriptor format](https://backstage.io/docs/features/software-catalog/descriptor-format/)
- [Terraform dependency lock file](https://developer.hashicorp.com/terraform/language/files/dependency-lock)
- [Terraform state and sensitive data](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [Terraform state locking](https://developer.hashicorp.com/terraform/language/state/locking)
- [OpenTofu dependency lock file](https://opentofu.org/docs/language/files/dependency-lock/)
- [OpenTofu state and plan encryption](https://opentofu.org/docs/language/state/encryption/)
- [Kubernetes multi-tenancy](https://kubernetes.io/docs/concepts/security/multi-tenancy/)
- [Kubernetes NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Kubernetes disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Horizontal Pod Autoscaling](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
- [GitHub Actions OIDC](https://docs.github.com/en/actions/concepts/security/openid-connect)
- [Argo CD automated sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [PostgreSQL continuous archiving and PITR](https://www.postgresql.org/docs/current/continuous-archiving.html)
- [Amazon EKS service accounts](https://docs.aws.amazon.com/eks/latest/userguide/service-accounts.html)
- [Microsoft Entra Workload ID on AKS](https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview)
- [Workload Identity Federation for GKE](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity)

[← 105](105-enterprise-iac-disaster-recovery-multi-region-resilience-operational-acceptance-capstone.md) · [Part 22](../README.md#part-22) · [Contents](../README.md) · [Lab 106](../labs/chapter-106/) · [107 →](107-enterprise-iac-self-service-portals-service-catalogs-developer-experience.md)
