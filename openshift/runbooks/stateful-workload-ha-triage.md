# Runbook — Stateful Workload HA, Quorum and Storage Triage

**Status:** Draft, not production-approved. **Baseline:** OCP 4.22, subject to exact installed version and product/Operator support. No state-changing recovery in this learning path.

## 1. Trigger and first response

Trigger when approved environment-specific criteria identify database read/write failures, reduced replicas/ISR, leader churn, replica lag, backup failure, volume attachment errors, capacity exhaustion or node/zone loss. Record incident ID and UTC timeline, affected database/service/tenants, user impact and severity, approved SLO/thresholds (duration, volume and freshness), incident commander, platform/storage, DBRE/app and Security contacts. Freeze unrelated changes; correlate infrastructure, MCP, Operator and application rollout history.

## 2. Scoped evidence

Use the [Lab 017](../labs/017-stateful-ha-read-only-audit.md) target and individually authorized diagnostic pairs as the canonical CLI reference; hands-on lab execution is isolated non-production only. Production incident diagnostics require separately authorized identity, scope and procedure. Verify local context and approved HTTPS endpoint before any API call, then identity/version. Each permission check must return exact `yes` and exit 0; skip denied or ambiguous requests, do not elevate to cluster-admin. Avoid broad namespace/cluster inventories, raw Secrets/workload manifests, token-bearing logs and unapproved support collection. Collect timestamps and selected fields, not customer data.

- Platform/storage: pod readiness, node/zone, pressure, controller ownership UID, generation/observed generation, intended revision/rollout strategy and desired/ready/updated workload counts, PDB membership/selector, unhealthy-pod policy and status generation, PVC binding and actual PV topology, CSI events, available eligible capacity in surviving domains. Compare placement and volume accessibility rather than total capacity.
- DBRE/product owner: supported mode and versions, actual database roles, voting and data-bearing members/ISR, replication/replay lag, write acknowledgment configuration, fencing and backup/restore evidence. Obtain owner-approved native telemetry; no generic admin shell or database credentials.
- App: request success/latency and correctness, dependent services, reconnect/retry behavior, eligible traffic and metric freshness.
- Security: admission or access decisions, identity/SCC, encryption and evidence restrictions. Do not modify SCC, RBAC, TLS or NetworkPolicy to bypass incident symptoms.
- Record actual missing/stale/denied evidence, competing hypotheses, handoff owner and deadline. An empty result is not health proof.

## 3. Decision matrix

| Finding | Safe next decision / owner |
| --- | --- |
| PVC Pending and pod unscheduled | Storage/platform: assess whether WaitForFirstConsumer is expected, then topology, scheduler events, quota and provisioner. No claim deletion. |
| Multi-Attach after node unreachable | Storage + DBRE: inability to reach a node is not proof it stopped writing. Establish supported single-writer fencing and attachment recovery sequence before any change; no force-detach shortcut. |
| PDB allowed disruptions zero, stale, SyncFailed, ambiguous membership or no budget | Platform + DBRE/app: postpone voluntary maintenance and reconcile actual selection, conditions and database membership. Zero does not rule out unhealthy-pod eviction; a positive budget still does not authorize drain or override database-specific risk. |
| StatefulSet revision or replica mismatch | Platform + product owner: verify observed generation and intended update strategy/partition; a canary or OnDelete can intentionally retain old revisions. Do not edit a generated StatefulSet, delete pods to accelerate rollout, or change replica count until the product owner approves the member-by-member plan. |
| Database replica lag or quorum/ISR below approved target | DBRE + IC: suspend further disruptive actions; investigate version-specific topology, controller and replica health; do not weaken acknowledgments to conceal unavailability. |
| Pod Ready but database inaccessible | DBRE/app: verify actual client path, leader, protocol, authentication and dependencies. |
| Operator reconciliation or upgrade blocked | Platform + product owner: work through supported status and dependency blockers; avoid edits to generated resources. |
| Admission or data-directory permission failure | Security + app/product: separate SCC denial from filesystem/SELinux/CSI conditions; use supported image and reviewed policy, no broad SCC grants. |
| Backup missing, restore untested or suspected corruption | DBRE/data owner + IC: pause data-risk changes, protect existing recovery points and engage product support. |

## 4. Go/no-go before any change

Require explicit incident/change authorization and named platform, DBRE and app approvals; Security review for access/data risk. Record exact target and supported product procedure, blast radius including other services, actual quorum/replication/ISR, verified fencing when relevant, supported volume topology and sufficient eligible capacity, fresh SLO evidence, backup recoverability, agreed RPO/RTO, change window, step-specific acceptance criteria and abort/escalation plan. Coordinate affected product's operator reconciliation instead of bypassing it. For planned maintenance, account for simultaneous infrastructure changes and auto-remediation; never assume one drain equals one database member disruption. Count votes, data-bearing copies and dependency processes adversely affected by the largest domain, not just pods. Validate storage attachment and independent evidence that the old writer is fenced before promotion or any attachment recovery; node unreachability or a PDB does not establish this. Evaluate StatefulSet claim deletion settings, PV reclaim policy and backend/Operator behavior before any deletion or scale-down.

Stop further changes if a vote or replica is unexpectedly lost, leader/fencing status is uncertain, replication or customer SLIs cross the **approved workload-specific** guardrail, telemetry becomes stale, storage/topology conflicts arise or owner approval is missing. Escalate split-brain, uncertain writer identity or unavailable quorum to DBRE, platform/IC and the applicable vendor. No forced failover, drain, delete, detach, shrink, PDB/SCC bypass or restoration is prescribed here.

A database/Operator/storage change may not have an in-place rollback. Document vendor-supported reversal or recovery/rebuild separately. OpenShift version downgrade is unsupported (see [Chapter 014](../chapters/014-upgrade-planning-gates-and-post-checks.md)); supported update recovery is distinct. Etcd recovery does not restore application volume/database contents. Confirm database-native or product-supported application-consistent backups, separate protected copies, and proven restore/PITR with DBRE before claiming recoverability ([Chapter 015](../chapters/015-etcd-backup-platform-and-application-recovery.md)).

## 5. Recovery acceptance

Criteria must be defined for the actual environment before mitigation. No generated write probe is part of the read-only triage; any functional write test needs approval, isolation/controlled test data and ownership.

| Domain | Evidence | Accepting owner |
| --- | --- | --- |
| Platform/storage | Expected node/Operator health and intended member placement/revisions, current controller and PDB evidence, actual volume attachment/topology, absence of unexpected storage errors, viable failover capacity. | Platform/storage |
| Database | Expected primary/leader or slot/partition roles; quorum/ISR and lag within approved bounds; no unexpected conflicting writers; consistency/durability checks; observed RPO/RTO where recovery occurred. | DBRE/data owner |
| Application | Customer-facing success, latency, correctness and dependency metrics satisfy agreed window/traffic/freshness; owner-approved functional tests. | App |
| Security | No unapproved privilege, network, TLS or secret-handling changes; any incident-specific containment confirmed. | Security |
| Incident | Timeline, impact, evidence, recovery decision, residual risk, approved exceptions and RCA follow-ups retained. | IC + change authority |

Do not close solely on Ready pods, a Bound claim or green dashboard with stale metrics. Unverified criteria are not passes. The [Chapter 017](../chapters/017-stateful-services-ha-and-data-safety.md) learning materials remain draft until independent review and authorized isolated rehearsal.

References: [OCP 4.22 storage configuration](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/storage/configuring-persistent-storage), [OCP 4.22 node/disruption guidance](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/nodes/controlling-pod-placement-onto-nodes-scheduling), [OCP 4.22 RBAC](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/authentication_and_authorization/using-rbac), [OCP 4.22 SCC](https://docs.redhat.com/it/documentation/openshift_container_platform/4.22/html/authentication_and_authorization/managing-pod-security-policies).
