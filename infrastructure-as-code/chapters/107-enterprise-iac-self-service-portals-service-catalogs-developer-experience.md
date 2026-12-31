# Chapter 107 — Enterprise IaC Self-Service Portals, Service Catalogs and Developer Experience

[← 106](106-enterprise-iac-platform-architecture-multi-team-operating-models-golden-paths.md) · [Part 22](../README.md#part-22) · [Contents](../README.md) · [Lab 107](../labs/chapter-107/) · [108 →](108-enterprise-iac-multi-tenancy-governance-rbac-policy-enforcement-at-scale.md)

**Part 22 — Enterprise Platforms · Chapter 107/120 · Enterprise SRE/DBRE**

A developer requests three replicas of Orders in staging. The portal times out, so the developer submits again. Meanwhile, a reviewer approves the original estimate. What happens if the second request asks for four replicas?

**Reuse an identical submission. Reject a changed submission under the same request ID.** A revised proposal needs a new request and fresh review, even when it fits the budget.

## 1. Learning objectives

Build on Chapter 106 by separating developer intent, service ownership, authorization, plan review and deployment. Generate a catalog descriptor, test concurrent submissions and give the developer a specific recovery action when a request fails.

The [offline lab](../labs/chapter-107/README.md) provides a Python command-line model, synthetic review records and a temporary SQLite request store. The optional Terraform and OpenTofu plans contain no cloud resources. Backstage integration and cloud deployment are manual exercises.

## 2. Portal architecture and lifecycle

| Stage | Responsible component | What the developer sees |
|---|---|---|
| Discover | Catalog | Service owner, support route, lifecycle and available templates |
| Submit | Portal backend | Request ID, resolved identity and input validation |
| Plan | Scoped runner | Proposed changes, cost, policy results and required reviewers |
| Review | Independent approval service | Pending roles, expiry and reasons for rejection |
| Apply | Protected deployment workflow | Authorized target, status and change record |
| Verify | Application team, SRE and DBRE | Health, successful transactions, SLO and recovery evidence |
| Operate or retire | Service and data owners | Support, upgrades, retention and closure evidence |

Authenticate the user and resolve the service before generating a change. Use a distinct environment-specific runner for execution. Never accept arbitrary Terraform code, untrusted module URLs, cloud credentials or approval decisions through the form.

A template may open a proposal pull request before the final execution plan exists. Record the reviewed revision and create the final plan for the exact target. Require independent approval of that plan before apply. Successful provisioning still requires runtime verification.

## 3. Catalog identity and team ownership

A Backstage entity reference identifies a kind, namespace and name. The example uses **component:default/orders-api**. The catalog namespace is independent of a Kubernetes namespace. Development and staging can share one logical component while using separate deployment records and state keys.

The [Orders request](../labs/chapter-107/fixtures/orders.json) generates this component descriptor.

~~~yaml
apiVersion: backstage.io/v1alpha1
kind: Component
metadata:
  name: orders-api
  namespace: default
spec:
  type: service
  lifecycle: experimental
  owner: group:default/orders-team
~~~

Resolve the owner group in the catalog. Verify the signed-in principal and its current entitlements separately. Editing the owner field must never grant access. The example's lifecycle value describes the component's maturity. A pending approval belongs to the request record.

| Role | Decision |
|---|---|
| Platform engineering | Maintains templates, catalog ingestion, runner boundaries and supported releases |
| Application owner | Owns service behavior, dependencies, support and rollout verification |
| SRE | Reviews criticality, SLOs, on-call readiness and rollback |
| DBRE | Reviews durable storage, restore tests, performance and recovery objectives |
| Security | Reviews sensitive data, workload identity and privileged changes |
| FinOps | Owns cost allocation and the approved budget process |
| Data owner | Approves retention, disposal and permitted use |

## 4. Golden-path templates

The submitted form contains exactly six fields. The backend resolves all remaining attributes from separate policy inputs.

| Form field | Orders example | Validation |
|---|---|---|
| request_id | req-101 | Prefix req- and 3–10 digits |
| service | orders-api | Known service accessible to the principal |
| environment | stage | dev or stage only |
| region | us-east-1 | Matches the selected service |
| template | v1.2.3 | Exact release in the supported catalog |
| replicas | 3 | Whole number from 2 through 6, then capacity and budget checks |

| Resolved attribute | Orders API | Search UI |
|---|---|---|
| Team | orders-team | discovery |
| Cost center | CC-100 | CC-510 |
| Region | us-east-1 | us-west-2 |
| Release | v1.2.3 | v1.4.0 |
| Tier and classification | Critical, confidential | Standard, internal |
| Approved monthly ceiling | $5,000 | $2,000 |
| Allowed replicas after policy | 3 or 4 | 2 through 5 |
| Required review | Platform, SRE, Security and DBRE | Platform |
| Database recovery contract | RPO 15 minutes, RTO 60 minutes | No database requested |

The classroom cost formula for Orders is $1,000 plus $1,000 per replica. Three replicas cost $4,000 and four reach the ceiling. Search costs $400 per replica. The cost center, budget and database classification cannot be overridden by a request. Real quotes must include storage, transfer, backups and other applicable charges.

These training records are independent of Chapter 106. A platform review represents the basic review for each service. Criticality adds SRE and Security. Confidential or restricted data requires Security. Database services require DBRE. The component evaluator also requires SRE for production, but the portal rejects production for both users.

## 5. Security, policy and execution

1. Map enterprise sign-in to a stable principal. Check group, service, environment and operation at the backend. Restrict Backstage scaffolder parameters, steps and actions using the permission framework. Hiding a field does not secure the action.
2. Reserve the request ID within the principal's scope. Store a deterministic digest and the actor. After a timeout, look up the prior result before retrying a downstream operation.
3. Generate the catalog entry and constrained IaC inputs from a reviewed release. Compare the proposed resources with the approved scope, including database usage, identity, ingress, encryption, budget and retention.
4. Run a target-specific plan with a restricted identity. Bind the review to the revision, policy, engine, target and actual saved plan digest. Keep plan files in protected storage because they may contain sensitive values.
5. Before deployment, recheck effective permissions, review expiry and the exact artifact. A changed plan or target requires a new review. Use a protected runner with short-lived credentials and a narrowly constrained trust policy.
6. Verify runtime health and business transactions. Publish the result, incident route and remediation instructions without exposing secrets. Keep the request lifecycle separate from the catalog's component lifecycle.

**Developer experience.** For an over-budget request, give the developer the permitted alternatives and a FinOps contact. For access failures, return a consistent message without disclosing another team's private inventory. Record diagnostic detail in the restricted audit log.

Track median and p95 time from submission to verified service, time spent waiting for review, first-pass success and duplicate work. Count unique requests in a defined cohort, report pending work separately and inspect failures by template version. For example, if 18 of 20 unique requests pass on the first attempt, first-pass success is 90%. Retrying a timed-out request must not inflate that denominator.

## 6. Lab A — Generate and review a proposal

Use Bash and Python 3.10+ with SQLite support. Start at the repository root and keep one shell for all four blocks.

~~~bash
cd infrastructure-as-code/labs/chapter-107
python3 portal.py fixtures/orders.json dev-11
python3 portal.py fixtures/orders.json dev-11 fixtures/orders-review.json
python3 portal.py fixtures/search.json dev-22 fixtures/search-review.json
~~~

The first invocation returns AWAITING_REVIEW. Inspect the owner reference, reviewer list, estimated cost and proposed state key. The next two return REVIEW_READY. The [portal model](../labs/chapter-107/portal.py) uses a fixed clock at 12:00 UTC on October 19, 2026. A review is invalid at its expiration time.

The command-line principal is a fixture supplied by the learner. A live portal must derive it from authenticated context. The [resolved request evaluator](../labs/chapter-107/catalog_gate.py) checks trusted attributes and must never be exposed directly as the user form.

~~~bash
python3 retry_demo.py
bash run-preflight.sh
~~~

The [retry demonstration](../labs/chapter-107/retry_demo.py) opens a temporary database, submits the request, reconnects and retries. It then changes the replica count under the same ID. Expect one row, a reused retry and a conflict for the change. A separate test races eight SQLite clients. The command-line planning calls themselves are stateless.

The SQLite table reserves a request and digest. It does not create a pull request or guarantee exactly-once execution in another system. A live worker needs durable status, a downstream operation ID and reconciliation for failures between an external action and local acknowledgement.

## 7. Lab B — Test denials and changed plans

~~~bash
python3 - <<'LAB'
from portal import plan, read, review
f = read("fixtures/orders.json")
proof = read("fixtures/orders-review.json")
assert plan(f, "dev-22")["code"] == "access"
assert plan(dict(f, dbre_approved=True), "dev-11")["code"] == "schema"
assert plan(dict(f, replicas=5), "dev-11")["code"] == "budget"
changed = dict(f, request_id="req-201", replicas=4)
assert plan(changed, "dev-11")["decision"] == "AWAITING_REVIEW"
assert review(changed, "dev-11", proof)["code"] == "changed"
print(plan(dict(f, replicas=5), "dev-11")["message"])
LAB
~~~

The CLI returns 0 for a valid proposal or reviewed proposal, 1 for policy denial and 2 for parsing or invocation errors. Inspect the decision field because exit 0 alone cannot distinguish pending review from completed review.

With Terraform and OpenTofu installed, run the [provider-free plan checks](../labs/chapter-107/native/main.tf).

~~~bash
bash run-plan.sh terraform
bash run-plan.sh tofu
~~~

Each engine accepts four proposals and rejects twelve. The wrapper compares planned output with the Python projection. For each accepted plan it records the temporary plan digest, checks the unchanged file and rejects a modified copy. It never applies a plan.

The fixture review binds the proposed inputs and catalog record. The separate local receipt demonstrates artifact comparison. Both are synthetic and can be edited by a local user. Independent approval of actual saved plans remains a live requirement.

## 8. Lab C — Portal and catalog integration (manual)

1. Deploy an approved portal in isolated staging. Configure test sign-in, identity resolution and group entities. Verify owner references and access using two teams.
2. Publish a reviewed template with a constrained schema. Resolve the repository and module release on the server. Verify permission checks through both the UI and direct API.
3. Generate a pull request and inspect the catalog descriptor and IaC diff. Deny unauthorized repositories, unrelated state locations, public data stores and unsupported inputs.
4. Connect scoped CI planning, policy checks and cost estimation. Verify saved-plan binding and stale-approval rejection. Confirm the portal has no direct cloud deployment credential.
5. Retry a timed-out request. Confirm the workflow finds the existing pull request and avoids a second deployment. Verify status messages, keyboard navigation, field errors and support links.
6. Deploy only the approved staging change. Verify namespace isolation, service identity, health, observability, cost attribution and rollback. Record operational evidence before marking the service verified.

## 9. Lab D — Stateful self-service (manual)

For Orders, require private networking, TLS, restricted credentials, encryption, storage alerts, an approved maintenance window and DBRE review. Verify a PostgreSQL base backup and continuous required WAL coverage. Restore into an isolated database, compare committed records and run a new transaction. Measure the actual recovery gap and service restoration time against the 15-minute RPO and 60-minute RTO.

Before retirement, resolve dependencies and obtain the data owner's decision on retention. Revoke access, remove only approved disposable resources, verify remaining backups and billing, and update the catalog. Removing an entity from the catalog does not delete the infrastructure.

## 10. Troubleshooting scenarios

| Failure | Signal | Safe resolution |
|---|---|---|
| Missing service owner | catalog validation | reject request |
| Duplicate service ID | uniqueness check | reconcile catalog |
| Unauthorized environment | RBAC denial | block and review |
| Expired SSO token | authentication error | reauthenticate |
| Wrong team group | entitlement mismatch | correct IAM |
| Unsupported template | catalog release mismatch | select an approved release |
| Malicious template input | unsafe generated diff | reject before generation |
| Secrets in PR | scanning alert | revoke and remove |
| Terraform state conflict | lock contention | identify owner |
| Plan changed after approval | hash mismatch | require new review |
| Policy engine unavailable | missing result | fail closed |
| Unsupported region | residency policy | select approved region |
| Budget exceeded | cost gate | seek exception |
| CI identity overprivileged | IAM audit | restrict role |
| GitOps drift loop | reconciliation events | fix desired state |
| Kubernetes quota exceeded | admission failure | review quota |
| Database backup missing | restore check | block acceptance |
| RPO/RTO unspecified | catalog contract | reject DB request |
| Service has no SLO | observability audit | add telemetry |
| Decommission leaves data | retention mismatch | data-owner review |

## 11. Production runbooks

**RB-01 Portal outage** — preserve queued requests and verify SSO, catalog, CI and Git integrations before resuming.

**RB-02 Catalog ownership** — identify orphaned services and route to accountable owners.

**RB-03 Authorization failure** — check entitlement mapping and record the denial before retrying.

**RB-04 Template rollback** — pin prior approved release and validate generated diffs.

**RB-05 Plan approval mismatch** — halt apply, regenerate plan and obtain new approval.

**RB-06 State lock incident** — verify lock ownership and backend health before any unlock.

**RB-07 Policy engine outage** — fail closed, preserve request and escalate.

**RB-08 DBRE provisioning failure** — validate backup/PITR, access, capacity, SLO and recovery ownership.

**RB-09 Service SLO regression** — correlate portal provisioned changes with traces, metrics, logs and rollbacks.

**RB-10 Service retirement** — confirm retention, owner approval, secrets revocation, resource cleanup and audit record.

## 12. Enterprise acceptance (100 points)

| Domain | Points |
|---|---:|
| Catalog ownership and lifecycle | 15 |
| Authentication, authorization and tenant isolation | 15 |
| Versioned templates and developer experience | 10 |
| Plan/policy/cost controls | 15 |
| Short-lived execution identity and state safety | 10 |
| Kubernetes and application SLO verification | 10 |
| DBRE backup, PITR and data recovery | 10 |
| Audit, rollback and incident response | 10 |
| Documentation and onboarding | 5 |
| **Total** | **100** |

The [acceptance checklist](../labs/chapter-107/acceptance.md) requires at least 90/100 plus mandatory live identity authorization, policy enforcement, approved plan hash, state protection, workload SLO, database restore evidence where applicable and independent security/SRE/DBRE review. Any mandatory failure means **NO-GO**.

## 13. Cleanup and next chapter

Remove only disposable staging resources after service/data-owner approval. Preserve sanitized requests, generated PRs, plans, policy results, cost estimates, approval records, restore evidence and lifecycle events.

> **Operational check.** A Backstage entity reference includes kind, namespace and name. Use the full reference across tenant boundaries. [Backstage entity references](https://backstage.io/docs/features/software-catalog/references/).

## 14. Official references

- [Backstage catalog descriptors](https://backstage.io/docs/features/software-catalog/descriptor-format/)
- [Backstage entity references](https://backstage.io/docs/features/software-catalog/references/)
- [Writing Backstage software templates](https://backstage.io/docs/features/software-templates/writing-templates/)
- [Authorizing scaffolder parameters, steps and actions](https://backstage.io/docs/features/software-templates/authorizing-scaffolder-template-details/)
- [Backstage permissions](https://backstage.io/docs/permissions/overview/)
- [Backstage sign-in identities and resolvers](https://backstage.io/docs/auth/identity-resolver/)
- [Terraform plan](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Terraform apply](https://developer.hashicorp.com/terraform/cli/commands/apply)
- [OpenTofu plan](https://opentofu.org/docs/cli/commands/plan/)
- [OpenTofu apply](https://opentofu.org/docs/cli/commands/apply/)
- [GitHub Actions OIDC](https://docs.github.com/en/actions/concepts/security/openid-connect)
- [Kubernetes multi-tenancy](https://kubernetes.io/docs/concepts/security/multi-tenancy/)
- [PostgreSQL continuous archiving and PITR](https://www.postgresql.org/docs/current/continuous-archiving.html)
- [SQLite transactions](https://www.sqlite.org/lang_transaction.html)
- [Backstage catalog graph](https://backstage.io/docs/features/software-catalog/creating-the-catalog-graph/)

[← 106](106-enterprise-iac-platform-architecture-multi-team-operating-models-golden-paths.md) · [Part 22](../README.md#part-22) · [Contents](../README.md) · [Lab 107](../labs/chapter-107/) · [108 →](108-enterprise-iac-multi-tenancy-governance-rbac-policy-enforcement-at-scale.md)
