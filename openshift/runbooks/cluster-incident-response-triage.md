# Runbook — OpenShift Cluster Incident Response and Triage

**Status:** Draft, not production-approved. **Baseline:** OCP 4.22. **Default:** scoped read-only inspection. No production execution by this learning path.

## 1. Trigger, scope and ownership

Trigger this workflow on the environment's incident criteria for API impairment, customer errors/latency, Operator non-convergence, node loss, ingress disruption or stateful service failure. Before investigation record incident ID, start UTC, affected services/tenants, zones and dependencies, approved SLO/alert window, telemetry freshness, severity and IC. Use the environment's escalation/communication deadlines, not generic thresholds. Freeze unrelated changes and correlate releases, MCP rollouts and infrastructure events.

| Owner | Responsibility |
| --- | --- |
| Incident commander | Coordinates evidence, severity, updates, escalation and recovery decision; delegates changes to authorized owners. |
| Platform / network / storage owners | Verify cluster, control-plane, node, routing and storage health; manage supported platform recovery. |
| App owner | Validates customer SLIs, readiness, dependency behavior and functional smoke tests. |
| DBRE | Verifies database replication, quorum, leader, integrity, backups, recovery point and workload RPO/RTO; approves impact to stateful services. |
| Security | Reviews identity/policy incidents, sensitive evidence handling, access exceptions and security recovery criteria. |
| Change authority | Approves specific mitigation, risk, stop conditions and recovery procedure under the environment's incident-change policy. |

## 2. Immediate safety and evidence gates

- Confirm exact approved context and HTTPS API endpoint locally **before** identity/version or any other API call; then confirm the expected principal and version. Do not print tokens, use untrusted kubeconfigs, disable TLS or change context mid-session.
- Use the [Lab 016 manual target and authorization sequence](../labs/016-incident-read-only-triage.md) as the canonical diagnostic command reference; its live exercises are isolated non-production only. For an actual incident, run diagnostics only under separately authorized incident scope, identity and procedure. No batch execution or broadening scope on denial.
- Require each exact verb, resource, name/namespace permission check to return unambiguous `yes` and exit 0 before the corresponding request. Record actual read result separately. Never elevate to cluster-admin to bypass a denied check; request a scoped evidence handoff.
- If API is inaccessible, use separately approved external API synthetic, DNS/TCP/TLS observations and cloud/control-plane monitoring. Compare independent clients without changing credentials or repeating aggressive requests. Escalate unresolved connectivity; absence of API results is not proof of etcd loss.
- Maintain a timeline, evidence IDs, source time window and time-of-collection, data freshness, authorized role, skipped checks and decisions. Preserve evidence in restricted incident storage; redact sensitive hostnames, identifiers, customer content and credentials according to policy. No raw bundles or sensitive resource dumps in public tickets, chat or this repository.
- `oc adm must-gather` is not an ordinary read-only query: its diagnostic resource creation requires platform approval and available capacity. `oc adm inspect` and logs can expose sensitive contents. Follow approved support scope, redaction, storage/encryption, access, retention and transfer controls; coordinate with Security. Confirm the requested collector image/scope, capacity and destination before any collection; resource-specific inspect may still include related logs. Record completion/errors and approved support case reference. Do not blindly repeat an incomplete or expensive collection during an outage. If API access is unavailable, ask Red Hat Support for the applicable independent collection path.

## 3. Decision points

| Evidence | Decision / handoff |
| --- | --- |
| API unavailable across authorized clients | Control-plane owner and IC; correlate external telemetry; open Red Hat Support case as warranted. No speculative etcd restore. |
| ClusterVersion update blocked or component degraded | Lifecycle/component owner; inspect conditions, messages, history, rollout and exact installed version. Stop unrelated change. Do not delete Operator resources. |
| Node Ready=False/Unknown or pressure | Compute owner; correlate named node/Lease observations, infrastructure and MCP; a stale heartbeat or NotReady is not confirmed host/fencing state. Consult DBRE before any availability change. |
| Route 503 or TLS/connection failure | Network and app owners; isolate DNS/TLS, per-router admission, all weighted Service backends and endpoint port/serving/terminating state, then app metrics; compare unaffected Routes. Use Lab 009 selected fields instead of raw routes; no broad tenant query. |
| Pod rejected, Pending or unready | App/platform owner, Security if denied by policy; distinguish admission, scheduling, startup and readiness. Do not loosen SCC/RBAC or force placement. |
| PVC/CSI or replication/quorum concern | Storage and DBRE/app owners; reconcile volume topology, mount and replication health. Do not delete/detach storage or force a failover. |

See [Chapter 016](../chapters/016-incident-response-and-cluster-failure-triage.md) for interpretation and tabletop scenario.

## 4. Remediation approval and stop conditions

Before any state change, capture the approved change/incident authorization, exact target and owner, tested recovery/rollback feasibility, customer and dependency impact, SLO/SLI guardrails, monitoring and stop criteria, and backup verification when data may be affected. Do not perform a drain, reboot, scaling operation, Operator edit, upgrade, etcd restore or failover without an approved procedure.

Stop/escalate if identity or target changes, permissions fail, evidence becomes stale, severity or blast radius grows unexpectedly, an approved guardrail is crossed, required owner approval is missing, or supported recovery is uncertain. For an interrupted OpenShift update, work through blockers and supported forward recovery with Red Hat Support; reverting the cluster version is unsupported. An etcd restore is exceptional disaster recovery subject to release-specific constraints, not an update rollback and not a PV/database backup. See [Chapter 014](../chapters/014-upgrade-planning-gates-and-post-checks.md) and [Chapter 015](../chapters/015-etcd-backup-platform-and-application-recovery.md).

## 5. Recovery acceptance and closure

Fill the environment-specific criteria **before** mitigation; do not infer recovery from a green node or Operator alone.

| Acceptance domain | Evidence required | Sign-off |
| --- | --- | --- |
| Platform | API synthetic success and expected ClusterVersion/CO/MCP/node state; justified known exceptions; independent client checks. | Platform |
| Customer service | Error/latency/correctness SLIs meet agreed target over the defined sustained observation window, with adequate sample volume and fresh telemetry. | App |
| Stateful dependencies | Expected leader/quorum, replication lag and integrity checks; RPO/RTO measured if recovery occurred; backup coverage verified separately. | DBRE + app |
| Security | Access exceptions closed or tracked, policy boundary restored, evidence protected, incident containment criteria met if applicable. | Security |
| Incident | Impact ended, residual risk accepted, owner and timeline for follow-ups/RCA, communication sent, evidence retained per policy. | IC + applicable owners |

If any criterion is unmeasured or fails, maintain incident state or separately document explicitly approved residual risk; missing telemetry is not a pass. Verify traffic returns across affected failure domains with enough fresh eligible samples (not just empty error counts); record any intentionally excluded traffic or unresolved dependencies. Distinguish service restoration from root cause confirmation and long-term remediation. Record actual timestamps and outcomes, not illustrative values.

## Official references

- [OCP 4.22 support data collection](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/support/gathering-cluster-data)
- [OCP 4.22 ingress operator](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/networking_operators/configuring-ingress)
- [OCP 4.22 cluster update preparation](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/updating_clusters/preparing-to-update-a-cluster)
- [OCP 4.22 control-plane backup and restore](https://docs.redhat.com/de/documentation/openshift_container_platform/4.22/html/backup_and_restore/control-plane-backup-and-restore)
