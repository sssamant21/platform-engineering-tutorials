# Chapter 080 — Enterprise IaC CI/CD Reliability, Security, Disaster Recovery and GitOps Production Capstone

[← 079](079-ansible-kubernetes-gitops-ci-cd-automation-environment-promotion-production-change-controls.md) · [Part 16](../README.md#part-16) · [Contents](../README.md) · [Lab 080](../labs/chapter-080/) · [081 →](081-infrastructure-as-code-security-foundations-threat-modeling-identity-secrets-management.md)

**Part 16 — IaC CI/CD · Chapter 080/120 · Final enterprise reliability capstone**

## Learning outcomes

A database-backed API is rolling out across AWS, Azure and Google Cloud. AWS has passed its checks. Azure has just lost its audit connection. Can you tell which environments changed and whether another promotion is safe?

Use the [offline lab](../labs/chapter-080/) to decide when to stop, account for changes already made, verify a restored ledger and prepare a recovery decision for an independent reviewer.

## 1. Reference architecture and trust boundaries

1. **Review source.** Run pull request checks on disposable runners without deployment credentials. Protect workflow and policy changes with independent review. Pin dependencies, verify provenance and retain a software bill of materials.
2. **Resolve identity.** A trusted job exchanges an OIDC token for short-lived access. Restrict issuer, audience, subject and protected environment. Query the effective principal and destination before preview and again before mutation. Compare tenant, account, subscription, project, region and cluster against an independently maintained inventory.
3. **Approve a specific change.** Record the commit, tool versions, target, preview digest, state revision, reviewer, expiry and change window. Encrypt plans and restrict log access. A changed input or stale preview requires another review.
4. **Serialize writers.** Queue by environment and shared resource. A CI queue covers only participating jobs. Use backend locking where supported and coordinate other writers separately. Never cancel a running apply simply because a newer commit arrived.
5. **Verify and record.** Probe the canary, compare with the control group and check the audit destination before promotion. Record the actual result durably after each mutation. If acknowledgement is lost, inspect live resources before retrying.

## 2. Enterprise architecture decisions

Assign one desired-state writer per managed field. In this exercise Terraform manages network A and OpenTofu manages network B in separate state. Ansible owns host configuration. Argo CD reconciles the API image and Flux reconciles the worker image. CI proposes Git revisions for these workloads. A direct Helm upgrade against the same release can conflict with reconciliation.

For an emergency change, identify the owning controller and any parent that can re-enable it. Pause only the affected reconciliation under change control, capture the live diff, commit the repair and verify convergence after resuming. Review the exact deletion set before enabling pruning. The lab permits creates and updates only.

## 3. Tool-specific execution contracts

Restore to a private candidate file first. Verify SQLite integrity and reconcile the expected ledger rows before publishing the destination. The Linux exercise uses a same-filesystem hard link so an existing destination cannot be overwritten. Reject a dangling symlink too. Preserve the source snapshot and reconcile the later commit separately.

| Tool | Decision before release |
|---|---|
| Terraform and OpenTofu | Verify backend, workspace and lock owner. With `plan -detailed-exitcode`, 0 means no changes, 1 means error and 2 means changes requiring review. Handle 2 explicitly in shell. Apply only the approved saved plan with the matching tool and inputs. |
| Pulumi | Verify organization, project, stack, backend and secrets provider. Review preview and checkpoint history. Reconcile interrupted operations against provider reality before updating. |
| CloudFormation | Inspect the change set ID, replacements and retention policies. Execute the reviewed set and monitor stack events. Creation of a change set cannot guarantee successful execution. |
| Azure Bicep | Bind what-if to the deployment scope, parameters and identity. Investigate unresolved expressions and unexpected deletions. Repeat the comparison if inputs or live resources changed. |
| Ansible | Confirm inventory and limited host list. Check mode depends on module support. Suppress sensitive diffs and rehearse a small batch with a second idempotence pass. |
| Kubernetes and Helm | Check context, namespace, admission and rendered manifests. Server dry-run cannot prove readiness. Plan upgrades of CRDs in Helm’s crds directory separately. A disruption budget constrains voluntary evictions, while Deployment rolling updates use the workload strategy. |
| Argo CD and Flux | Confirm source revision, ownership, health and prune scope. Verify the observed revision after reconciliation before sending more traffic. |

## 4. Reliability engineering and disaster recovery

The recovery point objective (RPO) limits tolerable data loss expressed in time. The recovery time objective (RTO) limits service interruption. Establish a common clock and record the last consistent commit recovered, the outage and the first verified return of service.

| Exercise observation | Calculation | Decision |
|---|---|---|
| Latest verified recovery point at minute 50, outage at 60 | 60 − 50 = 10 minutes | Within the 15-minute RPO |
| Service probes pass at minute 105 | 105 − 60 = 45 minutes | Within the 60-minute RTO |
| Restore took 35 minutes | 45 − 35 = 10 minutes for other recovery work | Include the full interruption |
| Replica lag of 3 minutes | Compare separately with 5 minutes | Passes the lag check |

Before cutover, fence the old writer, verify quorum and key access, restore into isolation and reconcile business records. Obtain DBRE approval and verify application reads and writes. If the former primary returns, keep it isolated until resynchronized. A Git revert cannot recover lost writes.

## 5. SRE/DBRE service controls

| Platform | High-risk change | Required evidence |
|---|---|---|
| PostgreSQL/RDS/Aurora | replacement, storage or parameter reboot | PITR, restore test, replica lag, DBRE sign-off |
| MongoDB | replica-set/shard reconfiguration | quorum, oplog, backup |
| Redis | persistence/failover change | durability, reconnect, p99 |
| Kafka/MSK | broker/partition change | ISR, replication, lag |
| OpenSearch/Elasticsearch | node/disk/index migration | shard size, IOPS, throughput, SLO |
| EKS/AKS/GKE | node, CSI or cluster upgrade | PDB, volumes, snapshots, rollback |
| GitOps | prune, CRD or Helm ownership change | explicit owner, preview, sync window |

## 6. Hands-on lab — offline capstone

From the repository root, use Bash and Python 3.12 with SQLite support. No cloud credentials are required.

~~~bash
cd infrastructure-as-code/labs/chapter-080
bash run-preflight.sh
~~~

The expected negative case prints DENY. The script requires exit 0 for the safe fixture and 1 for the denied fixture. An unreadable input or JSON parsing failure exits 2 and fails preflight. The suite then runs 107 tests, compiles the modules and executes two exercises.

**Inspect the evidence.** Compare fixtures/safe.json and fixtures/unsafe.json against policy.json. The gate checks typed declarations, expected release content and the SHA-256 digest of fixtures/release.json. These local files share a trust boundary. A matching digest cannot authenticate their author. The flags represent a completed exercise and cannot grant production access.

**Challenge the recovery decision.** Continue in the lab directory. Keep lag and restore duration fixed while changing the verified recovery point and service return.

~~~bash
python3 - <<'LAB'
from capstone_gate import ROOT, read
from dr import assess
e = read((ROOT / "fixtures/dr-safe.json").read_bytes())
assert assess(e) == []
result = assess(dict(e, last_verified_minute=44, service_restored_minute=121))
print(result)
assert result == ["RPO exceeded", "RTO exceeded"]
LAB
~~~

The gap is now 16 minutes and the interruption is 61 minutes. Both miss their objectives. In restore_lab.py, SQLite backs up two committed rows and a third commit arrives later. The drill verifies the snapshot digest, restores into a fresh database, checks integrity and reconciles rows. Record 3 is absent even though the restored database is internally consistent. This measures missing records only. The minute values above come from a separate synthetic timeline.

**Trace the rollout.** Read game_day.py and delivery.py. Each target must pass source, scan, preview, policy, approval, backup, canary, health, audit readiness, promotion and final audit in order. Backup and promotion require recovery evidence. Health and promotion require at least 1,000 samples, errors strictly below 1%, p99 at most 250 ms and lag at most 5 minutes. At 1,000 samples, 9 errors pass and 10 stop the rollout. For a real service define a fresh observation window and thresholds from its SLO.

| Case | Promoted targets | Operator decision |
|---|---|---|
| Healthy | AWS, Azure, GCP | Confirm final service probes and audit receipts |
| Azure lag reaches 8 minutes | AWS | Pause Azure at health and inspect canary writes |
| Azure loses fencing evidence | AWS | Block Azure promotion and verify writer ownership |
| Azure final audit fails | AWS, Azure | Hold GCP and reconstruct the Azure receipt before any retry |

The in-memory model tracks promotions. A canary may already have changed resources. A real incident requires durable per-target records, inspection of partial changes and fresh authorization for repair. The two CI examples run preflight only. Review mutable runner and image versions before adoption and keep deployment secrets out of these jobs.

## 7. Production incident simulations

For each tabletop scenario, freeze further promotion, name the incident owner and specify evidence required to resume.

| # | Incident | Immediate containment |
|---|---|---|
| 1 | Wrong AWS account | End the session and compare caller identity with the approved account. |
| 2 | Wrong Azure tenant or subscription | Verify token tenant and active subscription before reissuing access. |
| 3 | Wrong GCP project | Compare the resource project number and effective service account. |
| 4 | Wrong Terraform workspace | Inspect backend key and state lineage before replanning. |
| 5 | Wrong Pulumi stack/backend | Match stack URN and checkpoint history to the approved backend. |
| 6 | CloudFormation StackSet target mismatch | Halt further waves and list affected accounts and regions. |
| 7 | Bicep deployment scope mismatch | Compare deployment ID and scope with the approved resource group. |
| 8 | Ansible production inventory selected | Stop batches and inventory hosts already changed. |
| 9 | Kubernetes wrong context | Verify API endpoint, cluster identity and namespace. |
| 10 | OIDC trust misconfiguration | Restrict federation and review issued sessions. |
| 11 | Leaked CI credential | Revoke exposed access and trace subsequent use. |
| 12 | Compromised runner | Isolate the runner and invalidate its outputs and sessions. |
| 13 | Tampered provider plugin | Quarantine caches and verify against trusted checksums. |
| 14 | Unpinned CI action | Block the workflow and review the resolved action revision. |
| 15 | Terraform state lock contention | Identify the active writer and wait for its result. |
| 16 | Forced unlock during active apply | Prevent further writes and reconcile state versions with live resources. |
| 17 | State backend outage | Suspend applies and verify backend consistency after recovery. |
| 18 | Corrupted checkpoint | Preserve the damaged copy and inspect a known-good version in isolation. |
| 19 | Lost encryption key | Preserve ciphertext and escalate to key custodians for authorized recovery. |
| 20 | Saved plan stale or tampered | Discard the plan and regenerate from trusted inputs. |
| 21 | CloudFormation rollback failure | Inspect failed stack events and dependencies before continuing rollback. |
| 22 | Pulumi partial update | Compare pending operations with provider IDs before repair. |
| 23 | Bicep deployment stack deletion | Identify detached or deleted resources and preserve remaining backups. |
| 24 | Ansible non-idempotent rerun | Stop the batch and inspect side effects before rerunning. |
| 25 | GitOps dual resource ownership | Identify overlapping fields and suspend the conflicting writer. |
| 26 | Argo CD destructive prune | Pause sync and inventory deleted objects and persistent data. |
| 27 | Flux source unavailable | Check source authentication and last successfully reconciled revision. |
| 28 | Helm CRD upgrade failure | Verify stored versions and conversion webhook health before migration. |
| 29 | EKS PDB eviction blocked | Inspect allowed disruptions and restore spare capacity. |
| 30 | AKS node drain disrupts stateful pod | Stop drains and check volume attachment and quorum. |
| 31 | GKE CSI snapshot missing | Verify snapshot content and provider snapshot handles. |
| 32 | PostgreSQL PITR unavailable | Check base backup and WAL continuity to the requested point. |
| 33 | Aurora unintended replacement | Hold execution and inspect replacement triggers and snapshot options. |
| 34 | MongoDB election/quorum loss | Protect voting members and inspect majority availability. |
| 35 | Redis failover latency regression | Pause traffic expansion and inspect reconnects and tail latency. |
| 36 | Kafka/MSK ISR shrink | Pause broker maintenance and inspect under-replicated partitions. |
| 37 | OpenSearch disk IOPS saturation | Throttle approved background work and check disk queue depth. |
| 38 | Cross-region network partition | Keep a single authorized writer and verify fencing out of band. |
| 39 | Database replication lag exceeds RPO | Hold failover and measure the last consistent recoverable commit. |
| 40 | Canary error-budget breach | Stop traffic increases and compare canary and control errors. |
| 41 | Partial cross-cloud promotion | Inventory promoted targets and reconcile each before restart. |
| 42 | Cost budget overrun | Pause expansion and review projected spend with FinOps. |
| 43 | Audit chain incomplete | Preserve independent provider events and reconstruct missing receipts. |
| 44 | Restore drill fails checksum | Quarantine the copy and validate an independent backup. |
| 45 | Security approval bypass | Disable the bypass path and review all changes since exposure. |

## 8. Production runbooks

**R1 — Change intake** — Freeze changes until signed source, ticket, owners, blast radius and maintenance window are recorded.

**R2 — Workload identity** — Verify OIDC audience, subject, target account/subscription/project, expiry and least-privilege role.

**R3 — Supply-chain integrity** — Pin CLI/providers/modules/actions/images, inspect SBOM and quarantine tampered artifacts.

**R4 — Plan and preview** — Inspect resource creates/deletes/replacements, target binding, policy and immutable digest.

**R5 — State and locks** — Identify lock owner, preserve encrypted checkpoints and backups and never force-unlock blindly.

**R6 — Stateful DBRE** — Verify PITR, restore drill, replica quorum, lag, storage, RPO/RTO and DBRE approval.

**R7 — Progressive delivery** — Enforce concurrency limits, canary health and SLO/error-budget stop conditions.

**R8 — GitOps drift** — Compare Git desired state with Argo/Flux health and remove dual writers and unsafe prune.

**R9 — DR failover** — Establish incident command, validate consistency/fencing, restore and application cutover.

**R10 — Partial apply** — Freeze all promotions, capture checkpoints and resource reality and coordinate repair.

**R11 — Security incident** — Revoke credentials, isolate runners, preserve logs and rebuild signed provenance.

**R12 — Post-change acceptance** — Record metrics, audit evidence, restore readiness, FinOps and service-owner handover.

## 9. Troubleshooting

| Symptom | Investigate | Safe response |
|---|---|---|
| Pipeline approved wrong target | OIDC claims, target matrix, immutable artifact | abort and revoke session |
| State locked unexpectedly | operation owner, backend logs | preserve checkpoint, no blind unlock |
| CloudFormation rollback fails | stack events and dependencies | freeze, follow recovery procedure |
| Pulumi partial update | stack events, provider failures | reconcile actual resources |
| GitOps fights pipeline | resource ownership and desired Git state | remove dual writers |
| Canary p99 increases | RED/USE, traces, replica lag, IOPS | stop promotion |
| Backup appears successful but restore fails | checksums, key access, recovery chain | block acceptance |
| Cross-region failover risks split brain | fencing, write ownership, replication | incident command, no automatic cutover |

## 10. Final 100-point acceptance

| Domain | Points |
|---|---:|
| Architecture, tool boundaries and delivery lifecycle | 15 |
| Identity, supply chain, policy and approvals | 15 |
| State safety, previews and artifact integrity | 15 |
| Executable tests and negative scenarios | 15 |
| Stateful DBRE recovery and disaster readiness | 15 |
| GitOps, progressive delivery and SLO controls | 15 |
| Incident runbooks, audit, FinOps and handover | 10 |
| **Total** | **100** |

**Pass criteria** — At least 85 points, zero critical findings and signed SRE, DBRE and security acceptance. Wrong targets, unauthorized destruction, leaked credentials, unprotected state, missing restore evidence, split-brain risk, approval bypass or a failed SLO block acceptance regardless of score.

## 11. Part 16 completion

Submit the test log, reconstructed promotion history, recovery calculation and proposed restart conditions using the [acceptance checklist](../labs/chapter-080/acceptance.md) and [runbook](../labs/chapter-080/runbook.md). Live identity, provider operations, reconciliation, database recovery and production acceptance remain separate exercises.

> **Operational check.** Terraform state locking depends on the backend. Coordinate concurrent deployments across independent states separately. [Terraform state locking](https://developer.hashicorp.com/terraform/language/state/locking).

## 12. Official references and further reading

- [Terraform plan](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Terraform state locking](https://developer.hashicorp.com/terraform/language/state/locking)
- [OpenTofu plan](https://opentofu.org/docs/cli/commands/plan/)
- [Pulumi state and backends](https://www.pulumi.com/docs/iac/concepts/state-and-backends/)
- [CloudFormation change sets](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-updating-stacks-changesets.html)
- [Azure Bicep what-if](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/deploy-what-if)
- [Ansible check and diff modes](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_checkmode.html)
- [Kubernetes disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Helm CRD practices](https://helm.sh/docs/chart_best_practices/custom_resource_definitions/)
- [Argo CD automated sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Flux Kustomizations](https://fluxcd.io/flux/components/kustomize/kustomizations/)
- [AWS recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_planning_for_recovery_objective_defined_recovery.html)
- [Python SQLite backups](https://docs.python.org/3/library/sqlite3.html)
- [SQLite integrity checks](https://www.sqlite.org/pragma.html)
- [GitHub Actions secure use](https://docs.github.com/en/actions/reference/security/secure-use)
- [GitLab resource groups](https://docs.gitlab.com/ci/resource_groups/)
- [Google SRE canary releases](https://sre.google/workbook/canarying-releases/)
- [PostgreSQL failover and fencing](https://www.postgresql.org/docs/current/warm-standby-failover.html)

[← 079](079-ansible-kubernetes-gitops-ci-cd-automation-environment-promotion-production-change-controls.md) · [Part 16](../README.md#part-16) · [Contents](../README.md) · [Lab 080](../labs/chapter-080/) · [081 →](081-infrastructure-as-code-security-foundations-threat-modeling-identity-secrets-management.md)
