# Chapter 087 — IaC Integration Testing, Ephemeral Environments, Terratest, Molecule and Cloud Resource Validation

[← 086](086-iac-testing-strategy-static-validation-unit-tests-policy-test-automation.md) · [Part 18](../README.md#part-18) · [Contents](../README.md) · [Lab 087](../labs/chapter-087/) · [088 →](088-iac-compliance-testing-audit-evidence-control-mapping-continuous-assurance.md)

**Part 18 — Testing and Compliance | Chapter 087/120 | Enterprise SRE/DevOps/DBRE**

## 1. Learning objectives and operating contract

A test creates a resource, then the ownership assertion fails. Can the test remain failed while cleanup succeeds? This chapter records those two outcomes independently. You will exercise local Terraform and OpenTofu lifecycles, verify Ansible idempotence and review simulated cloud evidence.

The Python lab runs offline. The optional native tests use temporary local state and files. Go may download dependencies. Neither native exercise requires cloud credentials or a cluster. Run reviewed code on an isolated development worker without production credentials.

## 2. Architecture and trust boundaries

| Phase | Owner | Evidence required |
|---|---|---|
| Request | Test author | Reviewed revision, test purpose and named owner |
| Lease | Platform team | Effective test identity, region, namespace, unique run ID, deadline and budget |
| Provision | Isolated runner | Separate state, approved preview, resource IDs and ownership |
| Verify | Service team | Observed behavior, negative tests, recovery timeline and service health |
| Clean up | Runner or independent cleanup worker | Confirmed ownership, deletion receipts and complete inventory |
| Close | Reviewer | Revoked access, residual costs, preserved test outcome and signed evidence |

Keep CI pull-request testing unprivileged. Use a protected workflow with exact OIDC audience/subject for test-only accounts. Separate plan and apply identities where feasible, use account-level guardrails and constrain destructive permissions to tagged test resources. **Do not grant a test runner broad production permissions.**

## 3. Test layers and the isolation contract

Register cleanup before apply and preserve the original assertion failure alongside any teardown error. The deliberate mismatch should fail in both engines and each cleanup must leave empty local state. For cloud tests, also query the provider for remaining resources by run ID. Validate the exact submitted cost and recovery figures before comparing them with limits.

| Layer | Tools | Observable assertion | Limitation |
|---|---|---|---|
| Static | terraform/tofu fmt, validate, ansible-lint, cfn-lint, bicep build | schema and syntax | no provider behavior |
| Unit/policy | terraform test, Pulumi mocks, OPA/Rego, Sentinel | configuration intent and denies | mocks are not live cloud |
| Provisioning | Terratest + native Terraform/OpenTofu; Pulumi integration | actual resource and API outputs | costs, credentials, side effects |
| Configuration | Molecule, Ansible check/idempotence | converge, repeatability, verify | driver/inventory differences |
| Kubernetes | kubectl, Helm, Kustomize, Kyverno/Gatekeeper | admission, RBAC, network, readiness | CNI/webhook-dependent |
| DBRE | PITR, snapshots, replication, failover, reconciliation | RPO/RTO, consistency, SLO | requires real isolated data |
| Teardown | destroy, cloud inventory, cost, lease reconciliation | zero owned resources and credentials | eventual consistency |

**Isolation invariant** — each run gets a unique run ID, distinct state key, account/project/subscription or bounded namespace, dedicated secrets, TTL and owner. Never use a production kubeconfig or shared database. The test harness must fail closed when environment identity cannot be independently verified.

## 4. Terratest with Terraform/OpenTofu

The [Go test](../labs/chapter-087/native/lease_test.go) runs one subtest per engine. Each gets a random run identifier, a fresh temporary directory and its own local state. The [module](../labs/chapter-087/native/module/main.tf) uses the built-in terraform_data resource to store the identifier. A readback verifies ownership through the output.

Register cleanup after initialization and before applying. Go runs cleanup callbacks in reverse registration order, so this test destroys the resource and inspects state before the temporary directory disappears. A destroy error fails the test. A process kill or hard timeout can prevent cleanup callbacks from running.

An empty state listing proves only what that state tracks. For a cloud test, record provider IDs independently and check the provider inventory even after a successful destroy. Never point this local example at a remote backend. Cloud recovery needs durable restricted state for cleanup after a worker disappears.

## 5. Ansible Molecule and idempotence

The [scenario](../labs/chapter-087/native/molecule/default/molecule.yml) uses a local connection and no privilege escalation. The shell runner copies it into a temporary directory. Molecule runs syntax, converge, idempotence and verify. The wrapper owns directory removal. No container or VM driver is needed.

| Observation | Expected result | What a failure indicates |
|---|---|---|
| First converge | One changed task | The marker may already exist or the target may be wrong |
| Second converge | Zero changed tasks | Repeated execution still changes state |
| Verify | Exact marker content and mode 0600 | A stable configuration can still be incorrect |

Check mode depends on module support. A second real converge observes changes that a prediction can miss. Use representative isolated hosts for system services, networking or kernel behavior.

## 6. Ephemeral environment lifecycle and FinOps

The success path records request, lease, provisioning, testing, pending cleanup, destruction, verified inventory and closure. A failed stage quarantines the run. Preserve the original error while a separate worker handles cleanup.

- Stop new provisioning when the lease expires. Keep the authorized cleanup path available.
- Check the account, region, run ID, owner, recorded resource IDs and dependencies before deletion. Hold ambiguous resources for review. Tags alone are insufficient.
- Reconcile inventory after deletion with bounded retries. Treat missing permissions, incomplete pagination or unavailable regions as unknown inventory. Check disks, addresses, snapshots, load balancers and controller-created resources.
- Revoke temporary access and reconcile delayed billing. Budget alerts and TTL tags require a process that acts on them.

The lab’s 120-minute cap and USD 25 ceiling are exercise values. The lease check evaluates the synthetic decision time. A past deadline blocks acceptance even if the later cleanup succeeds.

## 7. Kubernetes, GitOps and admission integration

Test `kubectl auth can-i` using authorized impersonation. Check Pod Security Admission, Gatekeeper/Kyverno, NetworkPolicy egress and DNS, readiness/liveness, PVC binding and CSI snapshots. Use Helm template and a staging `kubectl apply --dry-run=server` for representative webhook behavior. Verify Argo CD AppProject destination/repository constraints, Flux service account impersonation and source revision. Test rollback through Git, because controllers may undo imperative hotfixes.

## 8. Multi-cloud and IaC resource assertions

**AWS** — compare account ID, VPC, security groups, S3 encryption, RDS PITR, CloudTrail and KMS access. **Azure** — confirm tenant/subscription, resource group, Azure Policy, managed identity, Key Vault and AKS admission. **GCP** — verify project, org policy, WIF, GKE Workload Identity and Cloud KMS. **Pulumi/CloudFormation/Bicep** — inspect actual preview/change-set/what-if plus resulting resources, not just deployment exit code. Require deterministic output assertions and explicit negative tests for public ingress, wildcard IAM, unencrypted storage and destructive database replacement.

## 9. SRE/DBRE integration matrix

| Platform | Test | Fault injection | Acceptance |
|---|---|---|---|
| PostgreSQL/RDS/Aurora | migrations, replica, PITR | KMS deny, failover, lock contention | measured restore RPO/RTO and query SLO |
| MongoDB | replica set, backup, TLS | primary loss, oplog window | quorum, consistent restore |
| Redis | ACL, persistence, failover | stale pool, lost master | recovery and integrity |
| Kafka/MSK | topic/group ACL, ISR | broker loss, consumer lag | no unapproved loss and lag recovery |
| Elasticsearch/OpenSearch | index, snapshot, query load | disk IOPS pressure, shard loss | restore, shard health, latency SLO |
| Snowflake | role, CDC pipeline, warehouse | stale checkpoint, role denial | reconciliation and pipeline recovery |
| EKS/AKS/GKE | admission, CNI, CSI, node drain | webhook or DNS failure | readiness, restore and SLO |

A backup object is not proof of restorability. Verify actual decryption and data consistency in an isolated target, include RPO/RTO measurements and independent DBRE sign-off.

## 10. Offline and local integration labs

### Lab A — Offline evidence gate

Start at the repository root with Python 3.10+ and Bash. Stay in the [lab directory](../labs/chapter-087/) for the remaining commands.

~~~bash
cd infrastructure-as-code/labs/chapter-087
bash run-preflight.sh
~~~

Expect an initial pass, denial for the wrong account and incomplete cleanup, then 129 passing tests. The script expects exit 1 for the unsafe fixture. Exit 2 for an invalid invocation or primary input parsing failure stops the run.

The gate checks the module digest, 32 declarations and two supporting reports. It reconciles ownership, counts, cost, lease, module and run identity. Each of the six required test layers has its own result ID under one parent run. The fictional reports do not represent the local CLI runs. These files share a trust boundary and cannot authenticate their own claims.

### Lab B — Native Terratest lifecycle and forced failure

Use Go 1.23.8, Terraform 1.11.4 and OpenTofu 1.9.1 on PATH. The Go module pins Terratest 0.48.2. The first run can take longer while Go fetches and builds dependencies.

~~~bash
(cd native && go test -mod=readonly -count=1 -timeout 3m -v .)
bash check-failure.sh
~~~

The first command disables test-result caching and runs both engines. Look for two passing subtests and one destroyed resource per engine. The second command changes the ownership comparison in a temporary copy. It expects two failed assertions, successful destroys and no state verification errors. The wrapper succeeds only when the expected failures remain visible and cleanup passes.

### Lab C — Local Molecule exercise

In an isolated Python 3.12 environment install Molecule 25.4.0 and ansible-core 2.18.6. Ensure the environment’s executables are on PATH.

~~~bash
bash run-molecule.sh
~~~

Inspect both converge recaps and the final assertions. If the intended host is skipped, the wrapper also checks that the marker exists before removing the temporary directory.

### Lab D — Lease boundaries and cleanup after failure

A lease starting at minute 100 lasts 45 minutes. Minute 144 is valid and minute 145 is expired. A reported zero count with an incomplete inventory must fail independently.

~~~bash
python3 - <<'LAB'
from integration_gate import ROOT, read
from budget_gate import assess
b = read((ROOT / "fixtures/budget-safe.json").read_bytes())
assert not assess(b, 144)
assert assess(b, 145) == ["lease invalid or expired"]
assert assess(dict(b, inventory_complete=False), 130)
LAB
~~~

~~~bash
python3 - <<'LAB'
from lifecycle import CleanupReview, Lease
lease = Lease()
for step in ("requested", "leased", "provisioned"):
    lease.advance(step, True)
try:
    lease.advance("tested", False)
except PermissionError:
    print("Test failed, separate cleanup review required")
review = CleanupReview("iac087-run-0001", "sre-lab", "offline-test-account", True, (), True)
assert review.cleared() and lease.quarantined
LAB
~~~

The cleanup review models an independent decision. It performs no deletion. Report the test as failed and cleanup as verified in this simulation. A release still needs a successful retest.

### Lab E — Staging procedure

1. Verify the target from the effective identity and compare it with an independently approved inventory. Confirm isolation, expiry, cost limits and the fallback cleanup owner.
2. Use a unique state key and restricted credentials. Register cleanup before the first mutation and record resource IDs as they appear.
3. Inspect the created resources through provider APIs. Exercise an expected denial as well as the intended operation. Measure application readiness and restore a synthetic dataset in isolation.
4. Measure data loss from the most recent consistent recovery point to the outage. Measure interruption from outage through verified service return, including provisioning. Compare with the exercise limits of 15 and 60 minutes respectively.
5. Stop reconciliation that would recreate test resources. Destroy only verified run-owned resources, independently check inventory and revoke disposable credentials. Attach redacted logs and final cost evidence to the [acceptance record](../labs/chapter-087/acceptance.md).

## 11. Production SRE/DBRE incident simulation catalog

| # | Scenario | Initial action |
|---|---|---|
| 1 | Ephemeral AWS account misidentified as production | Stop mutations and reconcile the caller account with the approved inventory. |
| 2 | Terraform apply creates a public RDS instance | Restrict ingress and check existing exposure before teardown. |
| 3 | Terratest parallel suite collides on S3 bucket | Serialize conflicting runs and identify the owner of each bucket. |
| 4 | Test cleanup fails due to finalizer | Inspect the responsible controller and dependent resources before removing blockers. |
| 5 | Cloud credentials leak through CI logs | Restrict logs, revoke affected access and trace use. |
| 6 | OIDC subject grants cross-environment role | Narrow the trust rule and review sessions issued under it. |
| 7 | Terratest destroy blocked by state lock | Find the lock holder and verify writer status before retrying. |
| 8 | Terraform state backend deleted before teardown | Preserve provider IDs and recover a known state version in isolation. |
| 9 | Provider drift triggers resource replacement | Review the replacement path against pinned provider versions. |
| 10 | Test runner killed before cleanup | Trigger independent inventory reconciliation using the recorded run ID. |
| 11 | Ephemeral cluster remains after TTL | Stop further creation and check cluster dependencies and storage. |
| 12 | Cloud budget threshold exceeded | Stop expansion and reconcile projected charges with the owner. |
| 13 | Molecule converge mutates production inventory | Stop all batches and inventory affected hosts and tasks. |
| 14 | Molecule idempotence test fails | Compare changed tasks across runs and check nondeterministic inputs. |
| 15 | Ansible become privilege escalation | Restrict escalation and review privileged task logs. |
| 16 | Molecule delegated driver cannot clean EC2 | Verify instance IDs and invoke the independently authorized cleanup path. |
| 17 | Container runtime unavailable | Fail the scenario and check worker runtime health. |
| 18 | Testcontainers reuses contaminated volume | Quarantine the volume and create fresh run-specific storage. |
| 19 | PostgreSQL migration deadlocks during test | Capture blocking transactions and rehearse safe retries. |
| 20 | PostgreSQL PITR restore missing WAL | Verify base backup and archive continuity to the target time. |
| 21 | Aurora failover exceeds RTO | Measure detection, promotion, reconnect and service recovery separately. |
| 22 | RDS snapshot encrypted under inaccessible KMS | Test decrypt access using the designated restore identity. |
| 23 | MongoDB replica set cannot elect primary | Preserve voting members and inspect connectivity and quorum. |
| 24 | MongoDB backup restore lacks index | Compare restored index definitions with the expected catalog. |
| 25 | Redis ACL rotation disconnects clients | Test fresh logins and refresh stale pools safely. |
| 26 | Redis failover loses writes | Reconcile acknowledged writes and review durability settings. |
| 27 | Kafka consumer lag exceeds threshold | Measure arrival rate and consumer capacity before raising load. |
| 28 | MSK IAM authentication denied | Verify the client principal and topic and group permissions. |
| 29 | Kafka ISR below minimum | Hold broker changes and inspect replica health. |
| 30 | OpenSearch shards remain unassigned | Inspect allocation explanations and disk thresholds. |
| 31 | Elasticsearch query latency exceeds SLO | Reduce test traffic and check shard load and storage latency. |
| 32 | Snowflake role has excessive privilege | Remove elevated grants and repeat using the intended role. |
| 33 | Snowflake CDC reconciliation mismatch | Compare checkpoint positions and reconcile affected records. |
| 34 | EKS node fails scheduling constraints | Inspect pending Pod events, capacity, taints and affinity. |
| 35 | AKS workload identity federation fails | Verify issuer, subject and audience of the workload binding. |
| 36 | GKE CSI driver lacks storage permission | Check driver identity, disk scope and volume events. |
| 37 | Kubernetes NetworkPolicy blocks DNS | Verify resolver endpoints and allow required paths narrowly. |
| 38 | Kubernetes admission webhook fails open | Review affected requests and restore webhook enforcement. |
| 39 | Argo CD sync overwrites test namespace | Restrict allowed destinations and reconcile the intended source. |
| 40 | Flux source points to wrong branch | Hold reconciliation and verify the reviewed source revision. |
| 41 | Helm chart deploys mutable image | Compare the deployed image digest with the tested digest. |
| 42 | CloudFormation stack rollback incomplete | Identify failed events and retained physical resources. |
| 43 | Bicep what-if fails to detect replacement | Review provider behavior in a disposable target before promotion. |
| 44 | Pulumi stack secrets unavailable | Preserve the checkpoint and restore access to the approved key. |
| 45 | OPA test policy is advisory | Check the caller enforces explicit denial and handles errors. |
| 46 | Kyverno test fixture bypasses admission | Test a matching request against a representative staging API. |
| 47 | Test harness assumes all checks passed | Require explicit positive results and reject missing decisions. |
| 48 | Negative test case accidentally omitted | Restore the negative fixture and require discovery in CI. |
| 49 | Artifact provenance unverified | Quarantine the artifact until identity and provenance are verified. |
| 50 | SBOM missing dependency | Reconcile resolved packages and rebuild the inventory. |
| 51 | Test result age exceeds SLA | Invalidate stale evidence and repeat the affected checks. |
| 52 | Parallel runs share database schema | Stop shared writes and allocate a distinct schema per run. |
| 53 | Synthetic data contains real PII | Restrict the dataset and invoke privacy incident procedures. |
| 54 | Restore drill never measures RPO | Record the last consistent recovered commit on the exercise clock. |
| 55 | RTO clock excludes provisioning delay | Recalculate downtime from service interruption through verified return. |
| 56 | Cleanup removes unrelated resources | Stop deletion and preserve inventory and audit events for recovery. |
| 57 | Cost tag missing from resources | Recover ownership from provider records before assigning cost. |
| 58 | Break-glass identity used by test suite | Contain the emergency session and issue a test-only identity. |
| 59 | GitOps controller leaves resources after teardown | Inspect finalizers, reconciliation and external controller ownership. |
| 60 | Cloud API throttling makes tests flaky | Bound retries and preserve the original error and request identifiers. |

## 12. Production runbooks

Use the [incident checklist](../labs/chapter-087/runbook.md) to record the failed assertion, affected run, cleanup owner, independent verification and retest decision.

**R1 — Wrong account** — halt, revoke identity, inspect cloud audit and scope.

**R2 — Terratest failure** — preserve state and provider logs, verify target, isolate cleanup.

**R3 — Molecule failure** — inspect inventory, become, driver and idempotence.

**R4 — Kubernetes outage** — admission, CNI/DNS, PVC, RBAC and readiness.

**R5 — State lock** — identify competing runs. Never force-unlock without review.

**R6 — Orphan cleanup** — verify run ID and ownership before delete, audit cost.

**R7 — Budget/TTL** — quarantine expired lease, notify owner, controlled teardown.

**R8 — PostgreSQL/RDS** — verify PITR, KMS, WAL, lag, RPO and RTO.

**R9 — MongoDB/Redis** — quorum, persistence, ACL, backup and failover.

**R10 — Kafka/OpenSearch** — ISR, lag, shard allocation and snapshot restore.

**R11 — GitOps** — resolve one writer and approved source rollback.

**R12 — Final acceptance** — attach redacted native logs, resource inventory, SLO, cost and signatures.

## 13. Troubleshooting

| Symptom | Diagnostic | Safe recovery |
|---|---|---|
| Terratest fails after apply | state, API rate limit, provider version | preserve state; controlled destroy and inventory |
| Molecule idempotence fails | role tasks, handlers, changed_when | fix in disposable driver; rerun |
| Test hits wrong account | STS/tenant/project identity | stop and revoke session; incident review |
| Namespace stuck terminating | finalizers, PVC, controllers | verify ownership before cleanup |
| Test environment cost spikes | tags, TTL, idle load balancer/storage | quarantine and approved sweep |
| Restore fails | KMS grants, backup chain, identity | DR owner investigates; no prod mutation |
| GitOps reverts test fix | source ownership, sync mode | reconcile source and controller |
| Flaky integration test | shared resources, eventual consistency | isolate, bounded retry, deterministic assertions |

## 14. 100-point acceptance

| Domain | Points |
|---|---:|
| Architecture, isolation and security boundaries | 15 |
| Terraform/OpenTofu/Terratest and multi-cloud tests | 20 |
| Molecule, Kubernetes and GitOps validation | 20 |
| Offline labs, negative tests and lifecycle evidence | 20 |
| Stateful DBRE recovery and SLO | 15 |
| Cost, teardown, audit and runbooks | 10 |
| **Total** | **100** |

Pass >=85 and zero critical failures. Critical: test targeting production, unbounded identity, leaked secret, orphaned resource, unapproved destructive action, missing restore, exceeded RPO/RTO or failed SLO. Native test outputs, verified teardown and security/SRE/DBRE sign-off are required for production acceptance. **Offline synthetic evidence cannot certify readiness.**

> **Operational check.** Go test cleanup functions execute in reverse registration order. Register dependent cleanup steps accordingly. [Go testing and cleanup](https://pkg.go.dev/testing).

## 15. Official references

- [Terratest cleanup](https://terratest.gruntwork.io/docs/testing-best-practices/cleanup/)
- [Terratest Terraform helpers](https://pkg.go.dev/github.com/gruntwork-io/terratest/modules/terraform)
- [Go testing and cleanup](https://pkg.go.dev/testing)
- [Molecule configuration](https://docs.ansible.com/projects/molecule/configuration/)
- [Molecule workflow](https://docs.ansible.com/projects/molecule/workflow/)
- [Terraform built-in resource](https://developer.hashicorp.com/terraform/language/resources/terraform-data)
- [OpenTofu built-in resource](https://opentofu.org/docs/language/resources/tf-data/)
- [Kubernetes API dry-run](https://kubernetes.io/docs/reference/using-api/api-concepts/)
- [Kubernetes RBAC](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)
- [Recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_planning_for_recovery_objective_defined_recovery.html)
- [Ansible check mode](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_checkmode.html)

[← 086](086-iac-testing-strategy-static-validation-unit-tests-policy-test-automation.md) · [Part 18](../README.md#part-18) · [Contents](../README.md) · [Lab 087](../labs/chapter-087/) · [088 →](088-iac-compliance-testing-audit-evidence-control-mapping-continuous-assurance.md)
