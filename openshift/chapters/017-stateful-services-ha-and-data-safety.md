# Chapter 017 — Stateful Services on OpenShift: HA and Data Safety

**Audience:** OpenShift platform administrators, SREs and DBREs  
**Duration:** Approximately 60 minutes  
**Baseline:** Red Hat OpenShift Container Platform 4.22; verify the exact deployed release, topology and support.  
**Status:** Educational release; authorized for documentation publication only. Scoped source/static review complete; real-cluster validation, independent review and production approval pending. Live cluster testing and independent review are deferred for educational publication only; not production-certified.

[Lab 017](../labs/017-stateful-ha-read-only-audit.md) · [Runbook](../runbooks/stateful-workload-ha-triage.md) · [Learning path](../README.md)

## Learning objectives and prerequisites

Understand how OpenShift scheduling, Operator reconciliation, CSI storage and security boundaries affect stateful availability; distinguish Kubernetes readiness from database consistency. Prerequisites: Chapters 005, 008, 013 and 016; approved project and cluster identity, compatible `oc`, scoped read-only access, a known deployment/Operator owner, documented database topology and RPO/RTO. See the [Kubernetes track](../../kubernetes/README.md) for generic StatefulSet concepts.

## 60-minute outline
- 0–10 min: Identify the data service, Operator, HA and backup architecture.
- 10–25 min: Audit placement, storage and disruption controls.
- 25–40 min: Interpret database-native health and security constraints.
- 40–50 min: Work through a node/zone loss and maintenance decision.
- 50–60 min: Review evidence, recovery boundaries and sign-offs.

## Architecture and responsibility

A StatefulSet provides stable pod identity and claim associations; it does not implement database replication, a safe promotion algorithm or backups. Some supported Operators use other workload controllers. Determine the deployed Operator/product/version and its compatibility with OCP 4.22 and the CSI driver before choosing procedures. Operator-managed custom resources are the intended configuration interface; direct generated StatefulSet edits may be overwritten or violate the vendor's reconciliation design.

| Layer | Responsibility |
| --- | --- |
| Platform / storage | Cluster/node/zone health and headroom, scheduling, CSI capability/attachment, storage encryption integration, supported maintenance. |
| DBRE / data service owner | Database topology, replication, durability, leader election/fencing, database-native monitoring, backup/PITR and restore validation, safe recovery. |
| Application | Request latency/errors/correctness, client reconnect and retry/idempotency behavior, dependency impact, service SLO. |
| Security | Workload identity, SCC/RBAC, secret lifecycle, network policy and TLS, data protection and approved exceptions. |
| Incident/change authority | Coordination, explicit outage/data-loss risk acceptance and authorization of controlled changes. |

For an actual OpenShift deployment, confirm the supported product/Operator subscription, version, storage compatibility, and the intended controller/Service from the platform and product owners. Stable network identity is not service discovery of the current database leader: a headless Service can resolve individual member addresses, while client routing must use the product's supported primary/replica discovery or proxy. A stable ordinal such as 0 does not inherently identify the primary.

### Database-specific availability checks

| Workload | DBRE evidence and failure implications |
| --- | --- |
| PostgreSQL | Confirm primary/standby roles, WAL receive/replay positions and lag, synchronous standby policy and commit settings, promotion/fencing manager and backup/WAL archive recoverability. Asynchronous replication can lose acknowledged commits on failover; synchronous durability can trade availability/latency for protection depending on settings. A PostgreSQL primary plus replicas is not automatically an election quorum; quorum-based synchronous commit policies are not leader elections. Validate the actual HA manager, its decision store and fencing independently. |
| Kafka | For KRaft, separately validate metadata controller majority and broker/partition leader and ISR health; inspect under-replicated/offline partitions, producer errors and the configured replication factor, `min.insync.replicas` and producer `acks`. Three replica pods do not prove three in-sync replicas per partition. With conventional ISR semantics, acks=all waits for every current ISR member, subject to the minimum ISR requirement; it does not mean exactly min.insync.replicas acknowledgments. Check deployed Kafka version, feature state (including Eligible Leader Replicas) and topic overrides. Use the deployed distribution's supported controller/broker procedure. |
| MongoDB | Check replica-set voting majority, elections, replication lag/oplog window, data-bearing replica health and configured read/write concern. An arbiter contributes a vote but holds no data copy. Majority election availability is distinct from majority write durability; weaker write concern can permit rollback. |
| Redis | Identify replication + Sentinel versus Redis Cluster or another supported product. Sentinel failure-detection quorum is distinct from majority authorization of failover; Cluster needs appropriate master/slot coverage and replica availability. Replication is normally asynchronous in Redis OSS; persistence configuration and backups matter for data-bearing workloads. Distinguish disposable caches from authoritative data stores. |

Use owner-approved read-only database monitoring or sanitized evidence; this chapter does not connect to a database, assume a universal Operator CR, or supply generic failover commands. Pin each product's own version for operational use.

## Placement, storage and disruption controls

Check the controller's desired generation against its observed generation before interpreting replica counts and revisions. Ready and available have different semantics: availability additionally considers the configured minimum ready duration. RollingUpdate can intentionally retain an older revision for part of the set via partition; OnDelete does not automatically roll each pod to the new template. Confirm the intended revisions/ordinal range and actual members. OrderedReady sequences scale operations, while Parallel may create/delete multiple pods without those readiness waits. These settings are Kubernetes behavior, not safe database membership-change or promotion policy. For an Operator-owned workload follow its supported CR and rollout workflow, not direct changes to generated controllers.

- **Failure domains:** map voting members, data-bearing replicas, controller processes, nodes, zones, underlying disks and shared networks. Required anti-affinity/spread can improve isolation but block scheduling when eligible capacity is absent; preferred constraints can permit co-location. `DoNotSchedule` enforces the defined spread rule at scheduling time; `ScheduleAnyway` is a preference, not a guarantee. Inspect actual placement after every relevant change. Calculate headroom for the loss of the largest tolerated domain, including resource requests, affinity, taints, quota and available volume topology; total free CPU alone is inadequate.
- **CSI:** `WaitForFirstConsumer` can defer dynamic provisioning/binding until the consuming pod's scheduling requirements are known. Pending before a consumer exists may be normal; persistent Pending after creation requires checking events, topology, capacity and driver health. A zonal volume does not automatically become attachable in another zone. Check actual PV topology and driver-supported cross-zone recovery, not just node labels.
- **Access and lifecycle:** RWO constrains read-write mounting to one node (not necessarily one pod); RWOP constrains a volume to a single pod when supported by CSI. Neither proves database-level fencing. The StatefulSet API has independent whenDeleted and whenScaled retention settings (both default to Retain for claims created from its volume claim templates; Delete can delete those claims). This does not govern every claim or guarantee backend protection. Confirm the realized policies, actual PV reclaim policy, Operator deletion behavior, and backend retention before scale-down/delete; a claim deletion can lead to backing storage deletion depending on the PV policy and provisioner. Retaining a PV is not a backup. Expand only if the driver, StorageClass and product support it; expansion is not generally reversible by shrinking the PVC.
- **PDB:** assess `policy/v1` selector, current/desired healthy counts, observed generation, expected pods and allowed disruptions. A PDB governs eligible voluntary eviction requests, not crashes, direct pod deletions, or the workload controller's rollout logic. A null selector matches no pods; an explicitly empty selector in policy/v1 matches all pods in the namespace. Verify actual membership, all relevant budgets, minAvailable or maxUnavailable, current generation and controller condition (including SyncFailed). A positive budget is not permission or proof of quorum. Zero allowed disruptions is a signal to postpone and investigate, not a guarantee that every pod is protected: IfHealthyBudget (default) may permit eviction of a Running but unready pod when the current healthy count is at least the required count; AlwaysAllow permits those unready Running pods to be evicted regardless of the budget criteria. Red Hat documents AlwaysAllow, but DBRE must evaluate this choice for stateful workloads. Never bypass/change a PDB simply to make maintenance succeed.

Use [Lab 017](../labs/017-stateful-ha-read-only-audit.md) for the canonical gated CLI inventory. The console's workload, pod, PVC and monitoring views are an equivalent starting point when authorized; visibility depends on role. For platform failure domain or CSI evidence unavailable to the workload role, seek a sanitized platform-owner handoff.

## Security and observability gates

Use a vendor-supported image and Operator that work with the actual SCC and assigned UID/GID/SELinux settings; distinguish admission denial from file-permission or mount failures. Do not grant `anyuid`, privileged SCC, root, broad host access or relaxed network policy to work around a database startup issue. Security must approve narrowly scoped exceptions; do not alter default SCCs. Prefer distinct service accounts and least-privilege permissions; protect DB credentials, inter-replica TLS, client access and backup/KMS keys through the approved secret-management mechanism. See [Chapter 010](010-authentication-rbac-scc-and-serviceaccounts.md) for SCC/RBAC.

Monitor both infrastructure and service signals: pod readiness/restarts, resource and filesystem saturation, CSI provisioning/attachment latency and backup failures; database-level leader transitions, quorum/ISR, replication lag, write failures, request error/latency and consistency indicators. Establish approved thresholds and durations per service class; cache miss cost, acknowledged-write durability and transaction recovery requirements are not interchangeable. Record observation window, freshness, baseline, alert responsibility and escalation path.

## Tabletop: can a planned drain proceed?

Fictional three-voter database with one voter per zone, majority of two, PDB `minAvailable: 2`, all three pods Ready initially. If one zone fails, only two voters remain; if the PDB reflects two healthy pods, allowed disruptions is zero. A second voter loss leaves one of three, below the assumed majority. **No-go** for the planned drain, even if total cluster capacity looks adequate. If three pods were Ready but one database member was not participating, a PDB might still report one allowed disruption: still no-go without database assurance. Do not apply this example to PostgreSQL streaming replication as if its replicas implement a generic majority protocol.

Kafka example (conventional ISR behavior): RF=3, minimum ISR=2 and producer acknowledgments=all. With two in-sync replicas a partition with a healthy leader may meet the configured minimum; both current ISR members must acknowledge. With three ISR members, all three must acknowledge; with one, the partition cannot accept successful writes under this policy. This is independent of controller quorum, other write failures and feature-specific behavior. Do not loosen acknowledgment or ISR policy during an incident without explicit data-durability risk approval.

## Change and recovery gates

For drain, Operator upgrade, promotion, resize or rollout, obtain the platform and DBRE/app change approvals, backup/restore evidence, topology/quorum and fencing proof, alternate zone capacity, current PDB plus database-native health, valid monitoring, exact supported procedure and per-operation rollback/recovery plan. Freeze further mutations on unexplained writer identity, missing replication evidence, SLO breach or failed approval. No drain, disablement of eviction checks, forced detach, deletion, scaling, failover, release update or restore in this teaching path.

Etcd backup/recovery protects cluster object state, not database records, Kafka logs, persistent volumes or external dependencies. Use separately verified database-native backups/PITR or product-supported application-consistent storage recovery, independent copy and restore rehearsal ([Chapter 015](015-etcd-backup-platform-and-application-recovery.md)). Do not equate a CSI snapshot with a consistent, portable database backup. Unsupported in-place OpenShift version downgrade is not a rollback strategy; resolve update blockers through supported recovery with Red Hat Support ([Chapter 014](014-upgrade-planning-gates-and-post-checks.md)). Operator/database upgrade rollback is separately product-dependent.

## Acceptance

Document topology (including largest tolerated failure domain), role/identity, controller generation and intended revision state, selector/membership and PDB status, evidence gaps, customer SLO and service-specific thresholds, DBRE-approved RPO/RTO, failing scenarios, ownership and go/no-go. Use the [stateful HA triage runbook](../runbooks/stateful-workload-ha-triage.md) for the incident/recovery handoff. No certification from source review alone.

## References

- [Red Hat OCP 4.22 documentation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22)
- [OCP 4.22 persistent storage](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/storage/understanding-persistent-storage)
- [OCP 4.22 configuring storage](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/storage/configuring-persistent-storage)
- [OCP 4.22 scheduling](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/nodes/controlling-pod-placement-onto-nodes-scheduling)
- [OCP 4.22 StatefulSet API](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/workloads_apis/statefulset-apps-v1)
- [OCP 4.22 PodDisruptionBudget API](https://docs.redhat.com/de/documentation/openshift_container_platform/4.22/html/policy_apis/poddisruptionbudget-policy-v1)
- [OCP 4.22 security constraints](https://docs.redhat.com/it/documentation/openshift_container_platform/4.22/html/authentication_and_authorization/managing-pod-security-policies)
- [Kubernetes StatefulSet claim retention](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/) and [disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/), [PDB selectors](https://kubernetes.io/docs/tasks/run-application/configure-pdb/) (confirm installed API compatibility)
- Database concepts, not an OCP support matrix: [PostgreSQL standby replication](https://www.postgresql.org/docs/current/warm-standby.html), [Kafka broker configuration (4.1 example)](https://kafka.apache.org/41/configuration/broker-configs/), [MongoDB elections](https://www.mongodb.com/docs/manual/core/replica-set-elections/) and [write concern](https://www.mongodb.com/docs/manual/core/replica-set-write-concern/), [Redis Sentinel](https://redis.io/docs/latest/operate/oss_and_stack/management/sentinel/) and [Redis Cluster](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/).
