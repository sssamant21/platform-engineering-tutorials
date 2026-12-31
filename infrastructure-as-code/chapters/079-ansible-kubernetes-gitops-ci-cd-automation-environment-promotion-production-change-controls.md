# Chapter 079 — Ansible, Kubernetes and GitOps CI/CD Automation, Environment Promotion and Production Change Controls

[← 078](078-pulumi-cloudformation-bicep-ci-cd-policy-gates-safe-deployment-promotion.md) · [Part 16](../README.md#part-16) · [Contents](../README.md) · [Lab 079](../labs/chapter-079/) · [080 →](080-enterprise-iac-ci-cd-reliability-security-disaster-recovery-gitops-production-capstone.md)

**Part 16 — IaC CI/CD · Chapter 079/120 · SRE/DevOps/DBRE**

## Objectives and prerequisites

A release has passed staging. Ansible is updating a PostgreSQL connection pool while a GitOps controller rolls out an application image. Replica lag rises to 45 seconds. What should stop, and what changes may already be live?

This chapter teaches you to verify the execution target, promote the same image through three environments and separate a failed health check from recovery. The offline suite uses Python 3.12 and Bash. The optional local exercise requires Linux, Python 3.12 with venv and internet access for package installation. No cluster or remote inventory is needed.

## 1. Architecture and ownership

Choose one intended writer for each managed field. Record the handoff between teams before enabling deployment permissions.

| Scope | Responsible writer | What the pipeline verifies |
|---|---|---|
| Host pool configuration | Ansible | Resolved hosts, connection, privilege, batch size and reload behavior |
| Cluster infrastructure | Infrastructure provisioning workflow | Account, cluster identity, networking and access |
| Application image | Argo CD or Flux | Reviewed Git revision, destination, namespace and digest |
| Replica count under autoscaling | Horizontal Pod Autoscaler | Scaling policy and absence of conflicting fixed replica writes |
| Data recovery | DBRE recovery workflow | Restore rehearsal, recovery objectives and transaction consistency |

CI checks proposed changes on isolated workers. Protected release jobs obtain short-lived credentials and verify their effective permissions. Keep untrusted changes away from privileged runners, kubeconfigs and writable deployment caches. A successful CI job alone cannot establish that the intended revision is serving traffic.

## 2. Ansible delivery

Resolve the approved inventory and host pattern before execution. Use `--list-hosts` with the same inventory and limit as the intended run. Check connection variables, delegation, jump hosts, privilege escalation and extra variables. An empty match or an unexpected target should stop the job. Check which handlers can restart a service and serialize concurrent playbooks that touch the same fleet.

- **Check mode** predicts changes where the module supports it. Tasks marked `check_mode: false` can still execute. Lookups and custom code also require review. Diff output may expose secrets.
- **Batching** uses `serial` to constrain hosts in the current batch. It does not measure service health. Gate subsequent batches on application probes and database metrics.
- **Failure limits** apply per batch when using `serial`. With four hosts, two failures equal 50%. To stop at two failures, set `max_fail_percentage` to 49 because the threshold must be exceeded.
- **Fatal errors** with `any_errors_fatal` stop further execution after the failing task finishes across the current batch. Inspect partial changes before retrying.

For a connection pool change, calculate the maximum concurrent connections across old and new application replicas. Include surge capacity, background workers and a reserve for administration. A valid configuration file can still exhaust a database.

## 3. Kubernetes delivery and progressive rollout

A Deployment can satisfy the API schema while setting replicas to zero or enabling privileged execution. The lab checks the reviewed rollout settings and selected pod security fields separately. Confirm admission decisions, available capacity and application readiness on the target cluster before promotion.

Pin an image by digest and verify provenance separately. Resolve the cluster endpoint, effective identity, namespace, resource names and intended field ownership. A context label can point to a different cluster after a kubeconfig change.

| Check | What it establishes | Remaining question |
|---|---|---|
| Strict local schema validation | Field names and structure for a selected Kubernetes version | What do live admission policies and quotas permit? |
| Server-side dry run | API authorization, defaulting and applicable admission checks without persisting the requested change | Will scheduling, image pulls and runtime health succeed? |
| `kubectl diff` | Differences against a live target | Are the changes authorized and safe? |
| Rollout observation | Controller progress and Pod readiness | Are users seeing acceptable latency and error rates? |

For `kubectl diff`, exit 0 means no differences, 1 means differences and values above 1 indicate errors. A client-side dry run can still require API discovery. Keep cluster commands out of the offline validation job.

The sample Deployment requests two replicas with `maxUnavailable: 0` and `maxSurge: 1`. A normal update needs capacity for an extra Pod, and terminating Pods can consume resources longer. PodDisruptionBudgets constrain voluntary evictions using the eviction API. They do not impose the Deployment controller's rolling-update limits. Neither a rolling restart nor a fixed replica count guarantees a particular traffic percentage. For a traffic canary, define routing, observation windows and abort rules.

## 4. Argo CD and Flux

Argo CD tracks an Application's desired revision and live state. Automated sync with self-healing can restore a live-only change to an already-synced revision. Without self-healing, drift can persist until another sync. Check sync windows, pruning, additional sources and exclusions before drawing conclusions.

Flux Kustomizations reconcile source revisions and normally correct drift on their reconciliation interval. For HelmReleases inspect the chart, values, remediation and drift-detection settings separately. A suspended resource needs an explicit owner and resumption plan. Verify controller conditions and the applied revision after promotion.

If CI patches an image that Git still defines differently, stop the competing job. Preserve the live digest and Git revision, establish which version should run and reconcile a reviewed Git change. An emergency exception should have an owner, expiry and reconciliation procedure. Reverting Git cannot undo a database migration.

## 5. Environment promotion

| Environment | Decision | Required evidence |
|---|---|---|
| Development | Is the artifact functional? | Tests, immutable image and intended scope |
| Staging | Can the change run under representative constraints? | Inventory, admission, resource capacity, smoke tests and recovery evidence |
| Production canary | Can deployment start within a bounded scope? | Fresh target-specific approval, change window, backup and rollback path |
| Production expansion | Can more traffic move? | Fresh service and database telemetry, available audit capture and no freeze |
| Handover | Can the release close? | Actual revision, completed actions, remaining risks and ownership |

Keep the immutable image constant. Inventory, cluster, namespace, configuration and approval change by environment. Bind each review to its specific target, commit, rendered manifests, playbook, image digest, ticket and expiry. Verify the effective OpenID Connect identity and RBAC at execution time. The local simulator represents approvals with strings and cannot authenticate a reviewer.

## 6. Stateful SRE and DBRE safeguards

| Service | Check before expanding |
|---|---|
| PostgreSQL or Aurora | Point-in-time recovery (PITR), replay progress, schema compatibility and connection headroom |
| MongoDB | Voting majority, election stability and oplog coverage |
| Redis | Persistence requirements, reconnect rates, cache warm-up and upstream capacity |
| Kafka or MSK | In-sync replicas and recovery capacity before draining brokers |
| Elasticsearch or OpenSearch | Shard recovery, disk headroom, queue depth and search latency |
| EKS, AKS or GKE | Eviction budgets, volume attachment, placement and quota |

For a schema change, add compatible structures first, migrate data, verify old and new readers and remove legacy structures only after rollback dependencies expire. Rehearse data restoration independently of application rollback.

## 7. Hands-on labs

### Lab A — Verify evidence and reviewed sources

From the repository root, run the offline suite.

~~~bash
cd infrastructure-as-code/labs/chapter-079
bash run-preflight.sh
~~~

Expect 49 gate tests and 18 promotion tests. The safe fixture passes. The unsafe fixture must return 1. Malformed input returns 2. The [gate](../labs/chapter-079/delivery_gate.py) compares source hashes, the pinned image reference, the synthetic lab target and exact Boolean controls. Review changes to the gate and hashes independently. A self-declared control cannot prove that a live backup, signature or authorization exists.

### Lab B — Halt after a production canary

Stay in the lab directory. The simulation uses only labels. It makes no deployment calls.

~~~bash
python3 - <<'PY'
from delivery_gate import EXPECTED
from promotion import Promotion, ENVIRONMENTS, STAGES, healthy

release = Promotion()
try:
    for env in ENVIRONMENTS:
        for stage in STAGES:
            lag = 45 if env == "prod" else 5
            ok = healthy(1800, 3, 190, lag) if stage == "health" else True
            release.advance(env, stage, passed=ok, review=env+"-r1",
                            artifact=EXPECTED["image_digest"], freeze=False)
except PermissionError as error:
    print(error)
print("Promoted", release.promoted)
if release.promoted != ("dev", "staging") or ("prod", "canary") not in release.completed:
    raise SystemExit("Unexpected rollout")
PY
~~~

The example assumes a five-minute window with at least 1,000 requests, errors below 1%, p99 at most 250 ms and lag at most 30 seconds. Three errors in 1,800 requests is about 0.17%. Latency passes, but lag blocks expansion. These are exercise thresholds. Production checks must also establish observation freshness, traffic representativeness and the applicable service objectives.

The simulator tests denial at each of 36 environment and stage combinations. A failed final audit leaves the completed promotion recorded. A stopped run cannot resume. Reconcile the live state before approving a new run.

### Lab C — Local Ansible and Kubernetes validation

Review [the installer](../labs/chapter-079/run-native.sh), [the test runner](../labs/chapter-079/native.py) and [the playbook](../labs/chapter-079/examples/playbook.yml) before execution. Installation pins direct requirements. Production builds should also lock transitive dependencies and verify package provenance.

~~~bash
bash run-native.sh
~~~

The runner copies the playbook into a private temporary directory and uses an explicit localhost inventory, local connection, no privilege escalation and a disposable configuration. It checks syntax, rejects the prod label, predicts a change without writing a marker, creates a mode-0600 marker and verifies that the second run leaves its contents and modification time unchanged. The final check reports zero changes. The temporary directory is removed on exit.

The [Deployment](../labs/chapter-079/examples/deployment.yaml) is a schema exercise. The pause image is pinned to a registry manifest-list digest. It provides no application endpoint or meaningful readiness signal. Do not deploy it as an application. The runner checks the Kubernetes 1.35 strict schema and rejects twelve altered examples. One fails the schema check. The other eleven fail local checks for namespace, selector, image, rollout availability, replica count, host networking, user ID, seccomp, privileged execution, root filesystem access or capabilities. No image is pulled and no API server is contacted.

The [GitHub Actions](../labs/chapter-079/github-actions.yml.example) and [GitLab CI](../labs/chapter-079/gitlab-ci.yml.example) templates run the offline suite only. Their filenames keep them inactive. GitHub checkout uses a full commit and disables persisted credentials. The hosted runner label and GitLab Python image tag are mutable. Protect the execution environment independently.

### Lab D — Detect competing writers

~~~bash
python3 - <<'PY'
from promotion import ownership
for writers in [("ci", "argocd"), ("argocd",), ("flux",)]:
    print(writers, ownership(writers, "argocd", False))
PY
~~~

Only the second case passes. The third has one writer but the wrong controller for the declared target. This exercise disallows pruning. In a live incident inspect field managers, controller status and Git history before assigning ownership. The function checks declared writers and cannot discover them.

### Lab E — DBRE incident exercise

At 10:00 UTC the first Ansible batch changes pool settings. At 10:03 Argo CD begins the canary. At 10:08 replica lag reaches 45 seconds while Redis reconnects and OpenSearch disk queues rise.

1. Stop further host batches and traffic expansion. Record what each authority has already changed.
2. Compare database sessions, replay progress, application p99, Redis reconnects and search queues against the pre-change baseline. Keep competing explanations open.
3. Verify the last recoverable transaction, restore evidence and compatibility of the previous application with the current schema. Decide whether to revert pool settings, revert the image or apply a reviewed forward fix.
4. Resume only after the incident owner and DBRE verify recovery, fresh telemetry and the intended Git revision. Document unresolved risks and the next observation window.

## 8. Production incident simulations

| # | Scenario | Containment |
|---|---|---|
| 1 | Wrong Ansible inventory | Compare resolved hosts and limits with approved inventory |
| 2 | Ansible become privilege escalation | Stop execution and inspect effective user and escalation rules |
| 3 | Unpinned collection supply-chain compromise | Quarantine the collection and rebuild from approved versions |
| 4 | Ansible check mode misleading result | Inspect module support and rehearse in a disposable target |
| 5 | Non-idempotent playbook rerun | Find the repeatedly changed task and inspect its inputs |
| 6 | Concurrent playbook on same hosts | Identify the active play and serialize overlapping targets |
| 7 | Unbounded serial rollout | Limit the next batch and check remaining capacity |
| 8 | Ansible Vault secret leak | Restrict logs and rotate exposed secrets |
| 9 | Kubernetes wrong context | Verify cluster endpoint and effective identity |
| 10 | Kubernetes wrong namespace | Compare rendered namespaces with the release record |
| 11 | Cluster-admin kubeconfig in CI | Remove broad credentials and audit their use |
| 12 | ServiceAccount token exposure | Invalidate exposed access and inspect affected workloads |
| 13 | Unreviewed CRD conversion | Verify stored versions and conversion webhook readiness |
| 14 | Admission webhook outage | Restore admission health before retrying |
| 15 | PodDisruptionBudget eviction block | Inspect available replicas and eligible disruptions |
| 16 | Deployment rollout unavailable | Compare readiness failures, events and surge capacity |
| 17 | StatefulSet volume attachment conflict | Confirm previous attachment and writer fencing before recovery |
| 18 | PersistentVolume reclaim policy error | Protect existing data and inspect volume lifecycle settings |
| 19 | Argo CD dual ownership conflict | Stop the competing writer and compare Git with live fields |
| 20 | Argo CD auto-sync destructive prune | Pause expansion and inventory deleted resources and data |
| 21 | Flux reconciliation drift loop | Inspect field ownership and the applied source revision |
| 22 | GitOps secret decryption failure | Check key access and decryption configuration without printing secrets |
| 23 | Helm chart value drift | Compare rendered values and the release revision |
| 24 | Helm release rollback fails | Preserve release history and inspect failed hooks |
| 25 | Git branch promotion bypass | Stop sync of the unauthorized revision and review protections |
| 26 | Unsigned image tag mutation | Resolve the running digest and review registry provenance |
| 27 | Wrong container registry digest | Block promotion and verify the approved manifest digest |
| 28 | OIDC workload identity mismatch | Reject the identity and verify audience and subject |
| 29 | Canary SLO burn | Stop expansion and compare baseline traffic |
| 30 | PostgreSQL PITR gap | Recover archive continuity and repeat the restore drill |
| 31 | MongoDB election/quorum failure | Preserve a voting majority and check replication |
| 32 | Redis failover latency spike | Measure reconnect load and protect downstream services |
| 33 | MSK ISR shrink | Pause broker changes and check replica recovery |
| 34 | OpenSearch storage saturation | Inspect disk latency and reduce competing work |
| 35 | EKS node drain blocked | Check disruption budgets and spare placement capacity |
| 36 | AKS network policy outage | Compare allowed network paths with the intended policy |
| 37 | GKE quota exhaustion | Check quota and pending Pod events before increasing surge |
| 38 | Missing audit trail | Record actual changes and restore evidence capture |

## 9. Production runbooks

**R1 — Change preflight** — Verify signed source, branch protection, change ticket, inventory, kube-context, namespace and owner.

**R2 — Identity and secrets** — Validate OIDC claims, RBAC, Ansible become scope, Vault access and secret redaction.

**R3 — Ansible execution** — Check inventory, --check limitations, serial/batch settings, handlers and idempotency.

**R4 — Kubernetes rollout** — Inspect Deployment/StatefulSet readiness, PDBs, quotas, PVs and admission controls.

**R5 — Argo CD/Flux reconciliation** — Check desired Git revision, Application/Kustomization health, sync windows and pruning.

**R6 — Promotion gate** — Require immutable digest, staging evidence, security/SRE/DBRE approval and freeze checks.

**R7 — Database recovery** — Verify PITR, backup checksums, replica quorum, lag, RPO/RTO and restore drill.

**R8 — Partial deployment** — Freeze promotion, preserve logs, inspect actual state, and avoid blind rollback.

**R9 — Canary SLO** — Stop rollout on p99, availability, error-budget, queue lag or saturation regression.

**R10 — Handover** — Archive provenance, deployment diff, approval, monitoring, backup and incident timeline.

## 10. Troubleshooting

| Symptom | Diagnosis | Safe action |
|---|---|---|
| Ansible reports changed repeatedly | non-idempotent task | inspect module semantics, make task convergent |
| Ansible check mode succeeds but apply fails | unsupported check behavior | stage rehearsal and bounded rollout |
| Kubernetes pods Pending | quota, scheduler, storage, taints | inspect events and fix capacity or placement |
| GitOps constantly reverts CI changes | dual resource ownership | restore one source of truth |
| Argo CD sync blocked | policy, hooks, waves, CRDs | inspect app health and policy |
| Flux reconciliation suspended | suspend flag and owner | resolve source, review suspension reason |
| Canary SLO breached | p99, errors, lag, resource pressure | stop promotion, assess recovery |
| DB migration incompatible | schema/app mismatch | freeze, use expand/contract and DBRE runbook |

## 11. 100-point assessment

| Domain | Points |
|---|---:|
| Ansible architecture, inventory and safe execution | 20 |
| Kubernetes delivery and progressive rollout | 20 |
| GitOps ownership, policy and environment promotion | 20 |
| Offline labs and automated negative tests | 15 |
| SRE/DBRE incidents and recovery | 15 |
| Audit, SLO and handover | 10 |
| **Total** | **100** |

Pass with at least 85 points and zero critical findings. Wrong targets, unauthorized privileges, leaked secrets, destructive pruning, approval bypass, missing restore evidence and failed service objectives block acceptance.

**Validation scope** — The offline suite, localhost rehearsal, schema checks and local CI checks passed. Live inventory, cluster admission, reconciliation, service telemetry and restoration require separate evidence.

> **Operational check.** Pod disruption budgets constrain voluntary evictions. They do not guarantee availability during node failure. [Pod disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/).

## 12. Official references

- [Ansible check and diff modes](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_checkmode.html)
- [Ansible execution strategies](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_strategies.html)
- [Ansible error handling](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_error_handling.html)
- [Ansible inventory patterns](https://docs.ansible.com/projects/ansible/latest/inventory_guide/intro_patterns.html)
- [Kubernetes image references](https://kubernetes.io/docs/concepts/containers/images/)
- [Kubernetes Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Pod disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Kubernetes API and dry-run requests](https://kubernetes.io/docs/reference/using-api/api-concepts/)
- [kubectl diff](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_diff/)
- [Pod Security Standards](https://kubernetes.io/docs/concepts/security/pod-security-standards/)
- [Argo CD automated sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Argo CD sync windows](https://argo-cd.readthedocs.io/en/stable/user-guide/sync_windows/)
- [Flux Kustomizations](https://fluxcd.io/flux/components/kustomize/kustomizations/)
- [Flux HelmReleases](https://fluxcd.io/flux/components/helm/helmreleases/)
- [GitHub Actions secure use](https://docs.github.com/en/actions/reference/security/secure-use)
- [GitLab deployment approvals](https://docs.gitlab.com/ci/environments/deployment_approvals/)

[← 078](078-pulumi-cloudformation-bicep-ci-cd-policy-gates-safe-deployment-promotion.md) · [Part 16](../README.md#part-16) · [Contents](../README.md) · [Lab 079](../labs/chapter-079/) · [080 →](080-enterprise-iac-ci-cd-reliability-security-disaster-recovery-gitops-production-capstone.md)
