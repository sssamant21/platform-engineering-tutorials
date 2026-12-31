# Chapter 108 — Enterprise IaC Multi-Tenancy, Governance, RBAC and Policy Enforcement at Scale

[← 107](107-enterprise-iac-self-service-portals-service-catalogs-developer-experience.md) · [Part 22](../README.md#part-22) · [Contents](../README.md) · [Lab 108](../labs/chapter-108/) · [109 →](109-enterprise-iac-platform-reliability-slos-capacity-operational-excellence.md)

**Part 22 — Enterprise Platforms · Chapter 108/120 · Enterprise SRE/DBRE**

An Orders runner requests a change to the Billing database. The plan has a valid release number and every reviewer has approved it. Should the runner be allowed to proceed?

**Deny the request.** A reviewer cannot transfer a tenant's permissions to another tenant. The platform must independently resolve the caller, the resource owner and the environment before considering approvals.

## 1. Learning objectives

Build on Chapters 106–107 by defining tenant boundaries, reviewing effective permissions and testing denials at multiple layers. Learn to distinguish an authorization denial from a service outage and to decide when a shared cluster is appropriate.

The [offline exercise](../labs/chapter-108/README.md) uses synthetic identity, inventory and policy records. It creates local plans and renders Kubernetes objects. Live cloud, cluster and database exercises require separate staging authorization.

## 2. Enterprise tenancy architecture

A tenant is the unit for which the platform enforces access and operational boundaries. Here Orders and Billing represent different teams. Other platforms might isolate customers, legal entities or regulated workloads. Document the boundary and threat model before choosing the technology.

| Layer | Bind access to | Evidence to collect |
|---|---|---|
| Identity | Trusted issuer, audience, subject and current membership | Verified caller and permitted role |
| Cloud | Account, subscription or project plus resource | Effective permissions including inherited grants |
| IaC | Tenant, environment, resource kind and backend | Actual runner identity, state path and key permissions |
| GitOps | Repository, project, destination and allowed objects | Controller identity and reviewed desired state |
| Kubernetes | Namespace, service account, API verbs and network peers | Positive and negative checks under real identities |
| Data | Database role, service, rows or keys, backup and restore path | Synthetic transaction and recovery evidence |
| Operations | Audit, metrics, logs, costs and retirement ownership | Evidence that tenant-specific reports and exports are scoped |

For cooperative teams a shared cluster with scoped administration may be appropriate. For mutually untrusted tenants, separate cluster administrators or stricter regulatory boundaries, evaluate dedicated accounts, clusters, networks, encryption keys and database instances. Document which shared administrators and controllers can still cross the boundary.

## 3. Tenant identity and role-based access control

Resolve the principal from authenticated context. Look up the resource in an independently maintained inventory. A caller-supplied tenant, database flag or admin role is never sufficient evidence. Use a server-side authorization check for every request, including retries and direct API access.

| Tenant role | Read | Plan | Apply | Destroy |
|---|---|---|---|---|
| Reader | Yes | No | No | No |
| Operator | Yes | Yes | Change review | No |
| Admin | Yes | Yes | Change review | Change and retirement reviews |

All grants are scoped to one tenant and environment. These roles describe the exercise's IaC workflow. They do not map directly to Kubernetes built-in roles. Platform security reviewers have a separate oversight function. Granting review authority must not implicitly grant deployment permissions.

### Additional training rules

- Every action requires the expected workload identity and an allow decision for the current policy version. The policy result can be at most five minutes old.
- Apply and destroy require a change review. Production changes add Security. Database changes add DBRE. Destruction also requires a distinct retirement review, including in staging.
- Emergency access adds Security review and a separately authorized incident ticket. The original ticket duration must be positive and at most 60 minutes. Expiration is exclusive. A ticket cannot extend a reader's role or change the tenant boundary.
- Review records must cover the same principal, resource, action, proposal, emergency context and policy version. Missing or stale evidence results in DENY.

These time limits are local policy choices. In a live workflow, bind reviews to protected plan bytes, the authenticated actor and audit records. Re-evaluate membership and permissions immediately before execution.

## 4. Cloud governance

| Provider | Evaluate | Common mistake |
|---|---|---|
| AWS | Organization and OU placement, service control policies, IAM policies, trust policies, resource policies and key grants | Treating an SCP as a grant of access. It limits available permissions for covered principals. |
| Azure | Entra identity, role definition and assignment scope across management group, subscription, resource group and resource | Checking the resource alone while overlooking inherited assignments or separate data access roles |
| Google Cloud | Organization, folders, projects, effective IAM allow and deny policies, and service account impersonation | Assuming a narrow project policy removes an inherited allow grant |

Use the provider's evaluation tools and actual scoped test identities. Check control-plane operations and data reads separately. A permitted database inventory lookup should not imply permission to query records or restore a backup.

## 5. Terraform, OpenTofu and GitOps

The Orders staging web target resolves to the namespace orders-stage, identity orders-stage-operator, key alias orders-stage-key and state key orders/stage/web/terraform.tfstate. The PostgreSQL target uses its own state key. A distinct path or alias helps routing. Enforce isolation using the backend access policy and encryption-key permissions.

Terraform CLI workspaces share a backend configuration. Use independently authorized backends or equivalent enforceable boundaries when credentials and access must differ. State locking depends on backend support and prevents conflicting state operations within its scope. It does not prevent cross-tenant reads.

Use separate planning and apply identities. Protect plan artifacts, verify release provenance and reject unexpected replacements. For Argo CD, restrict permitted sources, destinations and resource types through projects. Scope the destination credentials and review any permission to deploy into administrative namespaces.

### Enforcing policy at scale

1. Maintain a versioned directory and inventory with one authoritative owner per resource. Quarantine unowned or ambiguously classified targets.
2. Generate tests for every tenant, environment, role and action. Add a paired test that changes only the target tenant. Include existing exceptions and revoked identities.
3. Compare proposed policy decisions with historical requests in a read-only evaluation. Investigate every new grant and unexpected denial before rollout.
4. Roll out by tenant cohort. Track decision latency, policy errors, stale evaluations, unexplained grants and exception expiry. Stop expansion on an unexpected grant. Preserve the prior reviewed policy and the decision records.
5. On offboarding, remove federation and runner access, invalidate sessions where supported and test denial again. Retain required evidence and wait for data-owner approval before deleting data.

## 6. Kubernetes controls

Kubernetes RBAC permissions are additive. A narrow RoleBinding cannot cancel a broader grant from another binding. Review service account groups and cluster-wide grants as well as namespaced roles.

The [manifest generator](../labs/chapter-108/kube.py) produces seven objects per tenant.

| Object | Intended behavior |
|---|---|
| Namespace | Apply the restricted Pod Security Admission profile pinned to v1.34 |
| ServiceAccount | Use a separate observer identity with automatic token mounting disabled on the account |
| ConfigMap | Provide a harmless named target called status |
| Role | Permit get on the named status ConfigMap only |
| RoleBinding | Bind the local observer to that Role in the same namespace |
| ResourceQuota | Cap Pod count at eight, aggregate requested CPU at two cores and requested memory at 4 GiB |
| NetworkPolicy | Select all Pods and start with no allowed ingress or egress rules in this policy |

NetworkPolicy needs an enforcing network plugin. Other applicable policies can add allowed traffic. Default-deny egress also affects ordinary DNS traffic. Add only the required DNS and service flows for an authorized connectivity drill. Quotas govern consumption, while admission and RBAC govern different decisions. The example creates no Pods, cloud identities or secret-store permissions.

## 7. DBRE isolation and data governance

| Workload | Positive check | Negative check |
|---|---|---|
| PostgreSQL | Tenant role reads its own synthetic rows | Other-tenant rows remain inaccessible. Check table ownership and BYPASSRLS separately because privileged roles can bypass row security. |
| MongoDB | Scoped role reads the assigned collection | An unrelated database and backup path remain inaccessible |
| Redis | ACL user accesses approved keys and commands | Other key patterns and administrative operations remain unavailable |
| Kafka | Producer or consumer accesses its assigned topic and group | Cross-tenant topics and groups are denied under the configured authorizer |
| Elasticsearch | Service role reads the approved index or alias | Other indices and snapshot administration remain unavailable |

Use dedicated test data. Review shared caches, logs, traces, snapshots and restore destinations alongside the primary data path. Record service identity, retention owner, deletion authorization and recovery objectives per tenant.

## 8. Lab A — Review access decisions

Start at the repository root with Bash and Python 3.10+. Keep one shell throughout. No cloud credentials are needed.

~~~bash
cd infrastructure-as-code/labs/chapter-108
bash run-preflight.sh
~~~

The [component gate](../labs/chapter-108/tenant_gate.py) evaluates resolved claims. The [integrated review](../labs/chapter-108/review.py) resolves each principal and resource separately. It uses a fixed clock of October 19, 2026 at 12:00 UTC. The following requests contain training records only.

| Fixture | Expected outcome | Reason |
|---|---|---|
| orders.json | REVIEW_READY | Orders production operator with change, Security and DBRE reviews |
| billing.json | REVIEW_READY | Billing staging reader requesting its own web metadata |
| emergency.json | REVIEW_READY | Orders staging operator planning within an active emergency window |
| retire.json | REVIEW_READY | Orders staging admin with separate change, DBRE and retirement reviews |
| unsafe.json | DENY | Orders principal requesting a Billing resource |

REVIEW_READY is an offline review outcome. No production action or destruction occurs. The digest covers the synthetic proposal. Anyone with write access to these fixtures can change them, so they cannot establish reviewer identity or a real authorization decision.

## 9. Lab B — Test policy and inspect generated resources

~~~bash
python3 - <<'LAB'
from review import read, review
from kube import render
d = read("fixtures/orders.json")
d["plan"]["resource"]["state_key"] = "billing/prod/postgres/terraform.tfstate"
assert review(d)["failed"] == ["plan_scope"]
d = read("fixtures/retire.json")
del d["reviews"]["retirement"]
assert review(d)["failed"] == ["review_set"]
d = read("fixtures/orders.json")
d["policy"]["evaluated"] = "2026-10-19T11:54:59Z"
assert review(d)["failed"] == ["policy"]
print(len(render()["items"]), "staging objects")
LAB
~~~

The unit suite checks 18 synthetic identities against two target tenants, three environments, three claimed roles and four actions. That gives 1,296 combinations. Each test assumes all necessary approvals so that failures isolate the role and tenant rules. Other tests remove approvals and change the emergency record.

~~~bash
python3 kube.py > staging-list.json
python3 -m json.tool staging-list.json > /dev/null
~~~

Inspect the generated list. With kubernetes-validate installed, run the optional schema check described in the [lab README](../labs/chapter-108/README.md). Parsing JSON verifies syntax. Schema validation checks structure. Neither evaluates effective permissions or network traffic.

With both IaC engines available, run the [staging design checks](../labs/chapter-108/native/main.tf).

~~~bash
bash run-plan.sh terraform
bash run-plan.sh tofu
~~~

Each engine accepts four tenant and resource combinations and rejects ten invalid scope or binding cases. The HCL test checks proposed names for a staging operator. It provisions no resources and cannot prove the actual caller holds the proposed identity.

## 10. Lab C — Verify Kubernetes isolation (manual)

Use an authorized disposable cluster. Review the generated objects before deployment. Confirm the namespaces are new and check cluster admission policies and network plugin support. Have an authorized operator create the reviewed objects. The following read-only checks require a context with permission to impersonate the test identity. Treat an impersonation failure as an inconclusive result.

~~~sh
kubectl config current-context
kubectl auth can-i get configmaps/status -n orders-stage --as=system:serviceaccount:orders-stage:observer
kubectl auth can-i get configmaps/status -n billing-stage --as=system:serviceaccount:orders-stage:observer
kubectl auth can-i list configmaps -n orders-stage --as=system:serviceaccount:orders-stage:observer
kubectl auth can-i get secrets -n orders-stage --as=system:serviceaccount:orders-stage:observer
kubectl auth can-i create clusterrolebindings.rbac.authorization.k8s.io --as=system:serviceaccount:orders-stage:observer
~~~

Expect yes for the first authorization query and no for the remaining four in the intended isolated configuration. An expected no can return a nonzero status. Run each separately and distinguish an explicit refusal from an API or authentication error. Repeat with the Billing identity and reverse the namespaces. Repeat under actual test credentials to include effective group memberships.

For connectivity, deploy authorized test endpoints and first establish a working allowed path. Verify DNS, service endpoints and the listening port. Then check a disallowed flow to a known healthy target using the same protocol. A timeout alone does not establish policy enforcement. Correlate network telemetry and the selected policies. Verify namespace boundaries separately for workloads, cloud identities and volume access.

## 11. Lab D — Cloud and DBRE validation (manual)

1. Create independently authorized staging tenants and an approved synthetic dataset. Confirm the Orders runner can access its own test state and key before checking the Billing boundary.
2. Verify that the same runner is denied access to the Billing state, storage and decryption operation. Record the effective subject, resource and provider decision ID. Never include raw state or secret values in the report.
3. Use a tenant database identity to run the paired checks in Section 7. Verify isolated restore access, retention and cost attribution.
4. Exercise approved emergency access against a staging resource. Verify the permitted operation during the window and explicit denial after revocation or expiry. A timer in the portal alone cannot revoke an issued credential.
5. Capture results independently at the portal, runner, cloud, cluster and data layers. Escalate any unexpected grant and retest after remediation.

## 12. Troubleshooting scenarios

| Scenario | Evidence | Safe response |
|---|---|---|
| Cross-tenant state read | access logs | revoke and rotate |
| Wrong IAM scope | role evaluation | narrow assignment |
| Privilege escalation | policy denial | block and review |
| Missing workload identity | pod auth failure | repair federation |
| OIDC claim mismatch | token audience | fix trust mapping |
| Expired credentials | STS/IdP error | renew approved identity |
| SCP/org policy blocks request | deny event | review permitted design |
| Namespace escape attempt | admission audit | quarantine workload |
| NetworkPolicy ineffective | CNI tests | enforce supported policy |
| Shared secret exposure | access log | rotate and isolate |
| Global Terraform runner role | IAM inventory | split runner identities |
| Unintended state visibility | effective backend permissions | isolate access and review exposure |
| Unreviewed plan change | hash mismatch | regenerate approval |
| GitOps project overreach | sync permissions | scope controller |
| Database admin reused | DB auth logs | create tenant roles |
| Backup cross-tenant access | vault audit | isolate keys/copies |
| Cost tags missing | billing report | enforce admission |
| Emergency access not revoked | IAM audit | revoke immediately |
| Policy engine unavailable | missing decision | fail closed |
| Tenant offboarding incomplete | inventory | retention-led cleanup |

## 13. Production runbooks

**RB-01 Cross-tenant incident** — contain access, preserve logs, revoke credentials and notify owners.

**RB-02 IAM misconfiguration** — compare intended policy with effective provider permissions and correct scope.

**RB-03 Kubernetes RBAC escalation** — inspect audit, admission, cluster roles and service accounts.

**RB-04 State isolation breach** — restrict access, preserve versions, assess exposed credentials and verify recovery before key changes.

**RB-05 OIDC failure** — validate issuer, audience, subject claims, role trust and token expiry.

**RB-06 Policy denial** — document violated control and remediation and require explicit exception review.

**RB-07 Break-glass** — authorize, time-limit, log, monitor and revoke emergency permissions.

**RB-08 DBRE tenant isolation** — validate database roles, credentials, backup access and audit evidence.

**RB-09 GitOps privilege incident** — suspend affected reconciliation and review controller scope.

**RB-10 Tenant retirement** — obtain data-owner sign-off, respect retention and remove credentials, resources and access.

## 14. Enterprise acceptance assessment (100 points)

| Domain | Points |
|---|---:|
| Tenant ownership and identity | 10 |
| Cloud IAM and organizational boundaries | 15 |
| Kubernetes RBAC, network and admission | 15 |
| Terraform/OpenTofu state and runner isolation | 15 |
| Policy-as-code and approval binding | 15 |
| DBRE credentials, backup and data boundaries | 10 |
| Audit, detection and incident response | 10 |
| Break-glass and offboarding | 5 |
| Cost attribution and exception governance | 5 |
| **Total** | **100** |

The [acceptance record](../labs/chapter-108/acceptance.md) requires at least 90 points and mandatory evidence of denied cross-tenant access, least privilege, isolated state and keys, working policy enforcement, database access isolation, audited emergency access and independent security/SRE/DBRE sign-off. Any mandatory failure is **NO-GO**.

## 15. Cleanup and next chapter

Preserve sanitized authorization traces, negative-test results, audit IDs, plan hashes and approvals. Remove only authorized staging resources. Do not use real customer data for negative-access tests.

> **Operational check.** An AWS service control policy limits available permissions. It cannot grant an identity access. [AWS Organizations service control policies](https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_scps.html).

## 16. Official references

- [Kubernetes resource quotas](https://kubernetes.io/docs/concepts/policy/resource-quotas/)
- [AWS Organizations service control policies](https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_scps.html)
- [Azure RBAC scope](https://learn.microsoft.com/en-us/azure/role-based-access-control/scope-overview)
- [Google Cloud IAM resource hierarchy](https://docs.cloud.google.com/iam/docs/resource-hierarchy-access-control)
- [Terraform CLI workspaces](https://developer.hashicorp.com/terraform/language/state/workspaces)
- [OpenTofu state locking](https://opentofu.org/docs/language/state/locking/)
- [Argo CD projects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [Kubernetes multi-tenancy](https://kubernetes.io/docs/concepts/security/multi-tenancy/)
- [Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [Kubernetes NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Pod Security Admission](https://kubernetes.io/docs/concepts/security/pod-security-admission/)
- [kubectl auth can-i](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)
- [PostgreSQL row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
- [MongoDB authorization](https://www.mongodb.com/docs/manual/core/authorization/)
- [Redis ACLs](https://redis.io/docs/latest/operate/oss_and_stack/management/security/acl/)
- [Kafka authorization and ACLs](https://kafka.apache.org/41/security/authorization-and-acls/)
- [Elasticsearch role definitions](https://www.elastic.co/docs/deploy-manage/users-roles/cluster-or-deployment-auth/defining-roles)

[← 107](107-enterprise-iac-self-service-portals-service-catalogs-developer-experience.md) · [Part 22](../README.md#part-22) · [Contents](../README.md) · [Lab 108](../labs/chapter-108/) · [109 →](109-enterprise-iac-platform-reliability-slos-capacity-operational-excellence.md)
