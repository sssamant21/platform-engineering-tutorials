# Chapter 010 — Authentication, RBAC, SCC and ServiceAccounts

**Audience:** OpenShift platform administrators, SREs and DBREs  
**Duration:** Approximately 60 minutes  
**Baseline:** Red Hat OpenShift Container Platform 4.22; verify the exact deployed release, topology and support.  
**Status:** Educational release; authorized for documentation publication only. Scoped source/static review complete; real-cluster validation, independent review and production approval pending. Live cluster testing and independent review are deferred for educational publication only; not production-certified.

[Lab 010](../labs/010-security-rbac-scc-read-only-audit.md) · [Runbook](../runbooks/rbac-scc-serviceaccount-access-triage.md) · [Learning path](../README.md)

## Learning objectives
Distinguish authentication from authorization and SCC admission; inventory effective namespace permissions; trace a workload's service account; recognize privilege escalation; and prepare an auditable access change.

## 60-minute agenda
- 0–10: identity provider, OAuth, users/groups and authentication boundaries
- 10–25: Roles, ClusterRoles, RoleBindings and ClusterRoleBindings
- 25–40: SCC, namespace UID ranges, Pod admission and service accounts
- 40–55: [Read-only Lab 010](../labs/010-security-rbac-scc-read-only-audit.md)
- 55–60: scenario review and escalation

## Model
1. **Authentication:** an identity provider authenticates a user; OpenShift OAuth integrates identity and access on OAuth-based installations; external OIDC authentication is also available in supported configurations, so verify the actual authentication mode. Do not expose tokens, cookies, kubeconfig or Secret contents.
2. **Authorization:** RBAC checks a subject, verb, resource and scope. A RoleBinding can reference a ClusterRole while limiting the grant to its namespace; a ClusterRoleBinding grants cluster-wide scope. A user's groups and all applicable bindings matter. `oc auth can-i` checks effective authorization for the current identity; impersonation (`--as` / `--as-group`) requires explicit permission and is not a workaround for access denial.
3. **Pod admission:** OpenShift Security Context Constraints (SCCs) govern allowed pod security settings, including UID, privilege, host access, capabilities and volumes. RBAC alone does not prove a pod will be admitted. Namespace UID-range and SELinux allocation may matter. OCP 4.22 documents `restricted-v3` as the most restrictive built-in SCC for new installations; it extends `restricted-v2` by requiring pod-level Linux user namespaces (`hostUsers: false`). The 4.22 seccomp guide describes `restricted-v2` defaults; the explicit SCC definition is authoritative for user-namespace requirements. Do not infer the effective SCC from the release number: inspect the admitted pod annotation, available SCCs and installation/upgrade history. Do not modify built-in SCCs; use a separately reviewed custom SCC only when necessary. Never set the reserved `openshift.io/run-level` namespace label to bypass admission.
4. **Service accounts:** each workload should use a purpose-specific namespace service account where API access is needed. A service account is `system:serviceaccount:<namespace>:<name>`. In OCP 4.22 newly created service accounts do not automatically receive long-lived API token Secrets (change introduced in 4.16); do not create long-lived credentials for labs. Avoid broad bindings to `system:serviceaccounts` or `system:authenticated`. Prefer audience-bound projected tokens over legacy token Secrets; disable automatic token mounting where workload API access is not required. A service account's permissions do not inherit the deploying user's RBAC.
5. **SCC visibility caveat:** RBAC use checks and the administrative who-can diagnostic evaluate RBAC grants, not direct SCC user/group entries. SCC object inspection can identify direct entries but does not resolve RBAC grants. A designated security owner must evaluate both privately; neither a current-identity authorization result nor a filtered SCC projection proves eligibility for another workload.

## Admission decisions and token boundaries

For a directly submitted Pod, SCC eligibility can include the submitting identity and the pod's service account. For pods created through a workload controller (Deployment or StatefulSet), admission uses the service account, not the human who submitted the workload. Among eligible SCCs, higher priority is tried first; equal priority is resolved by restrictiveness, then name. Admission may default fields before validating the resulting pod. Do not change built-in SCC priority or assume the most restrictive SCC always wins. A workload can pin an SCC via the `openshift.io/required-scc` annotation under its pod template metadata; the named SCC must exist, be eligible and admit the pod. An approved change belongs in the controller's template, not the live pod. Recreating database pods requires DBRE-reviewed disruption/failover planning.

**Pod Security Admission (PSA)** is an additional Kubernetes check: SCC defaults and validates the pod first, then PSA checks the resulting security context against the applicable namespace standard. PSA `enforce` rejects violations, `warn` reports them, and `audit` records them. The 4.22 documented global PSA policy enforces privileged and uses restricted for warnings/audit; namespace settings can be stricter. When synchronization is enabled, OpenShift derives warn/audit labels from the most permissive profile associated with namespace service accounts. It does not grant SCC eligibility or relax enforce. Excluded system namespaces and manually overridden labels can differ. Successful RBAC or SCC admission does not prove PSA acceptance. Never disable synchronization or relax PSA merely to clear a rejection.

**Workload credentials:** pod-level `automountServiceAccountToken` takes precedence over the service account setting; if both omit it, automatic API-token mounting normally occurs. Disabling automount does not prohibit explicitly projected tokens or other credential mounts. Projected tokens are audience-bound; applications must reload rotated tokens. OCP 4.22 documents a compatibility extension of projected token expiry to one year; requested `expirationSeconds` is not proof of the actual JWT lifetime. Do not retrieve/decode real tokens for this lab, treat rotation as revocation, or grant token-creation privileges for troubleshooting. Image pull credentials are distinct from API credentials. A service account displaying zero token Secrets can still authenticate via projection.

**Least-privilege tradeoff:** workload creation can indirectly expose namespace Secrets and other service account identities through pod configuration, subject to admission and policy. Treat workload creation, pod exec, token requests, Secret get/list/watch, and RBAC bind/escalate/impersonate as sensitive. Separate trust boundaries by namespace and grant only required verbs/resources. Investigate a specific subject rather than granting a broad SCC to all service accounts.

## Safe inspection (no mutation)
Prerequisites: approved read access to a test namespace, `oc` compatible with cluster, confirmed identity and context. Some lab queries need additional permissions; a Forbidden response is a finding, not a reason to escalate credentials.

Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

Use [Lab 010 — selected-field evidence pairs](../labs/010-security-rbac-scc-read-only-audit.md#selected-field-evidence-pairs) for an approved Deployment, admitted pod, actual service account and namespace. Start with named reads; optional RoleBinding inventory is separately gated. Use the [security triage runbook](../runbooks/rbac-scc-serviceaccount-access-triage.md#3-authorized-diagnostics) for incident response and cluster-scoped SCC inspection. An RBAC `use` check must be scoped to the workload namespace, while the SCC object itself is cluster-scoped. Use the runbook’s named security-only projection rather than exporting SCC identity lists or cluster role bindings. Neither one proves pod admission.

For Windows, use the PowerShell pairs in Lab 010. Replace all example names; native argument handling has not been verified on a real cluster. Never read full pod YAML, environment variables, token files or Secret contents for this audit.

## Approval-only change example (NOT part of lab)
An example namespace RoleBinding grants read-only access to only the Deployment collection and named Deployments (not built-in broad view). This is **an illustrative manifest pair, not a lab action**. The dedicated service account app-reader must already exist in the approved namespace.

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: training-deployment-reader
rules:
- apiGroups: ["apps"]
  resources: ["deployments"]
  verbs: ["get", "list"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: training-deployment-reader
subjects:
- kind: ServiceAccount
  name: app-reader
  namespace: training-project
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: Role
  name: training-deployment-reader
```

Replace the subject namespace with the separately approved namespace and submit both objects there; validate that RoleBinding and Role live in that same namespace. A RoleBinding may technically reference a service account from another namespace, so verify that the intended subject is exactly the approved one. Prefer a separately approved create-only workflow with an exclusive namespace, exact object checks and UID evidence as in Lab 006; do not apply over existing objects. Kubernetes restricts creating roles with privileges the caller does not hold and binding roles the caller cannot grant (unless explicitly authorized for escalate/bind). A server-side dry run of the Role/RoleBinding checks those objects against applicable validation/admission; it cannot prove effective access for the service account or admission of pods created by a controller. A designated reviewer must verify intended permissions and negative cases using approved impersonation or controlled workload identity, never long-lived token extraction. Rollback must remove only bindings and roles demonstrably created by the change, not shared policy. No RBAC or SCC mutation is authorized by this lab.

## Production scenario: database pod rejected by SCC
A PostgreSQL pod requests a fixed UID, hostPath or elevated capabilities and admission fails. First check the sanitized admission event, workload service account, namespace UID allocation and SCC constraints. Prefer adjusting the image/pod to run within allowed security boundaries. Where restricted-v3 applies, include hostUsers: false in the reviewed pod spec and validate runtime/storage compatibility; do not assume a restricted-v2-compatible manifest automatically satisfies user namespace admission. A privileged SCC grant may bypass controls and introduce host compromise risk. DBRE owns database runtime requirements; application team owns manifest/image changes; platform/security own SCC policy and approvals. For details use [Security admission triage](../runbooks/rbac-scc-serviceaccount-access-triage.md).

## Acceptance and evidence
Pass documentation review only after command syntax, OCP minor-version behavior, scope and RBAC caveats are checked. Lab evidence requires timestamp, sanitized cluster version, namespace, actor role, expected/actual result and reviewer; no tokens or Secrets. No live test or independent production approval has been performed.

## References

- [OCP 4.22 — SecurityContextConstraints API](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/security_apis/securitycontextconstraints-security-openshift-io-v1)
- [OCP 4.22 — ClusterRoleBinding API](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/rbac_apis/clusterrolebinding-rbac-authorization-k8s-io-v1)
- [OCP 4.22 — Pod Security Admission (English body, localized navigation)](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/authentication_and_authorization/understanding-and-managing-pod-security-admission)
- [OCP 4.22 — Bound service account tokens (English body, localized navigation)](https://docs.redhat.com/de/documentation/openshift_container_platform/4.22/html/authentication_and_authorization/bound-service-account-tokens)
- [OCP 4.22 — ServiceAccount API](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/security_apis/serviceaccount-v1)
- [Kubernetes — RBAC privilege escalation risks (supplementary)](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)
- [OCP 4.22 authentication overview](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/authentication_and_authorization/understanding-authentication)
- [OCP 4.22 seccomp profiles](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/security_and_compliance/seccomp-profiles)
- [OCP 4.22 RBAC](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/authentication_and_authorization/using-rbac)
- [Kubernetes administration prerequisite](../../kubernetes/README.md)

- [OCP 4.22 SCC definitions and selection](https://docs.redhat.com/it/documentation/openshift_container_platform/4.22/html/authentication_and_authorization/managing-pod-security-policies)
