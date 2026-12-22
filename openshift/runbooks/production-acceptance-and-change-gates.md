# Runbook — Production Acceptance and Change Gates

**Status:** Draft; requires independent review and environment-specific approval. **Baseline:** OCP 4.22 (verify exact installed version). **Scope:** Decision and evidence handoff only; no production changes from the learning path.

## 1. Trigger and authority

Use for new environment/service acceptance, material configuration change, update, authorized recovery rehearsal or unresolved ownership. Record ticket, target/environment classification, service/customer impact, versions/topology, incident/change authority, platform lead, application owner, DBRE/data owner, Security and named independent reviewer. The IC coordinates urgent response, the change authority approves a specific modification, platform executes approved platform changes, and app/DBRE owners validate service/data recovery. Security approves policy/access/data-risk decisions. Follow the environment's communication, escalation and exception policy. Name accountable owners, separate implementer from independent reviewer and required change approver, and record authorized delegates. Business/data governance owns retention and approved business risk with compliance; DBRE/platform may stop unsafe actions. No emergency process waives support or safety requirements.

## 2. Scope and evidence safely

Use the [Lab 018](../labs/018-governance-production-acceptance-read-only-audit.md) canonical manual target and exact permission/read pairs. Its live exercise is isolated non-production only; an actual audit requires independently approved target, role, scope and procedure. Local context and approved HTTPS endpoint must be checked before any API request, then principal/version confirmed. Every exact check must return yes and exit 0 before its matching query. Never broaden scope on denial. Request a protected evidence handoff if cluster-scoped views are unavailable.

Record exact target and procedure revision, approved scope, evidence time window and freshness limit, accountable owner, and protected artifact identifiers. Collect sanitized versioned facts and links to the approved evidence system: platform availability/rollout/CVO and Operator state, node/MCP where applicable, storage/network and failure-domain headroom; app SLI targets, time window, sample volume and freshness; DBRE role/quorum, replication, backup, RPO/RTO and integrity; Security identity/access/SCC, effective audit policy (including group-rule precedence), API server rollout, actual audit delivery/freshness, data boundaries and accepted exceptions. Read-only desired audit configuration alone does not establish realized audit coverage; a missing rule mapping, audit delivery proof, or unexpected disabled audit is a safety/evidence gap. Use Lab 018 selected-field audit pairs or authorized evidence handoff, not raw audit logs. Distinguish observed results from expected examples. Keep sensitive data, credentials, raw manifests and support archives out of public artifacts.

## 3. Classify every gate and decide

Agree mandatory versus optional applicability and review basis before collecting evidence; do not reclassify a failed mandatory gate to avoid a hold.

| Status | Meaning / action |
| --- | --- |
| BLOCK / NO-GO | Failed or unavailable safety-critical evidence, unsupported path, unapproved target/change, unresolved incident or fencing risk, absent required review/owner, or service/data criteria not met. Stop; assign owner and due time; escalate. |
| NOT VERIFIED | Evidence missing, stale, skipped, ambiguous or failed collection. For a required gate this prevents a pass. |
| OUTSIDE APPROVED SCOPE | Genuinely inapplicable control, with topology/procedure-specific reason, evidence, named approving owner and documented decision. This is not a pass and cannot waive an applicable mandatory control. |
| CONDITIONAL | Only an optional noncritical gap for which policy allows a bounded exception: documented impact, compensating control, named owner, deadline/expiry, independent risk acceptance, recheck and revocation plan. This is a recommendation, not authority to implement. |
| PASS | Required gate has current, reviewable evidence meeting approved environment criteria and sign-offs within the exact scope. |

Each gate must record owner, scope, applicable threshold/window/minimum samples, evidence link and current status, plus reviewer and disposition; refresh on expiry or material change. All mandatory gates must pass for a proceed recommendation; no averaging scores or green-cluster override. An accepted optional exception does not override a failed mandatory gate. Obtain separate formal authorization for a live change even after a proceed recommendation. Documentation release may state checked/static coverage and outstanding gates, never claim production certification based on it. Follow the readiness requirements of [Chapter 018](../chapters/018-enterprise-governance-and-production-acceptance.md).

## 4. Change go/no-go and escalation

Before any mutation require supported version-specific procedure, approved ticket/window, ownership and communications, affected failure domains, dependency and data impact, tested or verified recovery options, baseline and step-specific acceptance/stop conditions. Predefine per-environment SLO, eligible sample volume, observation window, metrics freshness, error/latency, quorum/replication and recovery limits with their evaluation owner and stop action; validate them during the approved change. Stop additional changes on unexpected target/role, missed sign-off, stale evidence, lost quorum, storage/fencing uncertainty, unexpected impact or guardrail breach, and escalate to the IC and responsible domain owner.

- Platform/CVO/MCP/API → platform on-call and Red Hat Support for unclear update/recovery. Rolling back an OCP version is unsupported; work through update blockers with supported recovery, not a downgrade. See [Chapter 014](../chapters/014-upgrade-planning-gates-and-post-checks.md).
- CSI/volume/network → storage/network and DBRE/application where affected; no forced detach or deletion.
- Access/SCC/secret or security incident → Security + platform; no broad privileges or disabled policy to bypass a blocker.
- Database/client failures, consistency and data loss → DBRE + app/data owner; validate native service and replication before promotion/failover. See [Chapter 017](../chapters/017-stateful-services-ha-and-data-safety.md).
- Etcd disaster recovery → platform + Red Hat Support as appropriate; exact release/topology and matched backup artifacts, separate authorization. Control-plane backup does not protect application/database contents; require separate product-appropriate tested recovery with approved RPO/RTO. See [Chapter 015](../chapters/015-etcd-backup-platform-and-application-recovery.md).

Red Hat support collection such as `oc adm must-gather` can create diagnostic resources, consume capacity and collect sensitive information; authorize scope, access, capacity and secure transfer/retention separately. Do not use it as an ordinary read-only audit command.

## 5. Closure and post-change acceptance

| Required sign-off | Evidence |
| --- | --- |
| Platform/storage | Verified cluster/resource, network and storage state, expected release and capacity; documented residual exceptions. |
| App | Approved service SLO, correctness and functional evidence over agreed duration/minimum sample and fresh telemetry. |
| DBRE/data owner | Actual replication, quorum/fencing and integrity, measured recovery point/time if applicable, separate restore evidence. |
| Security | Policy/identity/access boundaries retained; applicable effective audit evidence current and delivered, exceptions reviewed, emergency access revoked and evidence protected. |
| Change authority / IC | Recorded result and impacts, independent approvals, incident/recovery decisions and follow-up owners/expiry. |

If post-change acceptance fails, stop further change and invoke the authorized incident/recovery process; do not automatically reverse an unsupported or irreversible action. Retain UTC before/after and accountable sign-offs. Mark incomplete requirements not verified; distinguish service restoration, incident closure and production acceptance. No publication or claim of certification until the applicable independent review, isolated tests and production approval gates have been satisfied.

## References

- [OCP 4.22 audit policy configuration](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/security_and_compliance/audit-log-policy-config)
- [OCP 4.22 support collection](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/support/gathering-cluster-data)
- [OCP 4.22 preparing updates](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/updating_clusters/preparing-to-update-a-cluster)
- [OCP 4.22 control-plane DR](https://docs.redhat.com/de/documentation/openshift_container_platform/4.22/html/backup_and_restore/control-plane-backup-and-restore)
- [OCP 4.22 RBAC](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/authentication_and_authorization/using-rbac), [OCP 4.22 SCC](https://docs.redhat.com/it/documentation/openshift_container_platform/4.22/html/authentication_and_authorization/managing-pod-security-policies)
