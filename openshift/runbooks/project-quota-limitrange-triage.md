# Runbook — OpenShift Project Quota and LimitRange Admission Triage

**Severity:** Based on workload impact · **Scope:** OCP 4.x · **Default:** Read-only · **Status:** Draft, untested

## Trigger

Deployment or pod creation fails with `exceeded quota`, `forbidden`, or a LimitRange min/max validation message. A project may be blocked even while cluster nodes have spare resources.

Run commands individually after confirming the approved API endpoint, current identity and target against inventory. For each read, require `oc auth can-i` exit 0 and exact `yes`: `list` for collections, `get resource/name` for named objects, and independent checks for extra namespaces or subresources. `describe` may attempt additional related-object/event reads. A denial, missing API or inconclusive check is an evidence gap; skip that operation. See [Chapter 001 authorization pattern](../chapters/001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

## 1. Confirm identity and impact

Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Production incident reads require separate approval. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

Use [Chapter 001 release evidence](../chapters/001-ocp-architecture-and-cluster-health.md#3-read-only-cluster-audit) if authorized. Confirm affected applications, start time, failed admissions, severity, recent policy changes and project owner. Use [Lab 016 approved-project pod/event fields](../labs/016-incident-read-only-triage.md#project-workload-and-event-follow-up) and [Lab 013 named Deployment rollout evidence](../labs/013-capacity-pressure-read-only-audit.md#2-disruption-and-workload-scaling-optional) where applicable. If admission failed before creation, obtain the sanitized API/controller rejection through the responsible app/platform/security owner; absence of a pod is not proof of successful admission.

## 2. Check admission controls

Follow the [Lab 007 selected-field permission/read pairs](../labs/007-project-quota-and-limitrange-audit.md#selected-field-evidence-pairs) only in the affected approved project. Compare quota Used/Hard, resource scopes and desired policy to effective requests and LimitRange constraints. Separately establish any applicable multi-project quota and authorized aggregate headroom through the platform owner; do not enumerate other tenants or expose per-namespace breakdowns. A denied read or unknown selector is an evidence gap; ask the accountable owner rather than elevating privilege.

## 3. Decision tree

- **Quota exhausted:** identify which resource is at Hard; review current demand, stale workloads and business priority. Ask application owner whether requests are justified and platform owner whether capacity exists.
- **LimitRange rejected:** compare requested values and injected defaults with configured min/max; ask application owner to correct the workload manifest or request an approved policy change.
- **Missing requests/limits:** quota admission may require explicit resource values; align manifest with namespace policy.
- **No quota/LimitRange issue found:** correlate selected event reasons and sanitized admission evidence for SCC, RBAC, image, storage or scheduling failures and route to the appropriate runbook.

## 4. Safe mitigation proposal (approval required)

Do not remove quotas or expand limits reflexively. Proposed changes must include scope, capacity impact, resource owner, risk to other tenants, approval, dry-run, planned execution window, validation and rollback. Prefer fixing incorrect application resource specifications before changing shared governance controls. No state-changing command is authorized by this runbook.

## 5. Validate and close

After an approved change, recheck events, quota Used/Hard, rollout status and app readiness; observe whether other tenant workloads were affected. Preserve sanitized incident evidence and policy diffs, never credentials or Secrets.

## Rollback caveat

Restoring an earlier ResourceQuota or LimitRange does not necessarily remove already admitted workloads; it can instead block future admissions. Recheck consumption and coordinate with application owners.

## References

- [OCP 4.22 documentation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22)
- [Kubernetes ResourceQuota](https://kubernetes.io/docs/concepts/policy/resource-quotas/)
- [Kubernetes LimitRange](https://kubernetes.io/docs/concepts/policy/limit-range/)
