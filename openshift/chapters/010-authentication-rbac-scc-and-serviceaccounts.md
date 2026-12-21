# Chapter 010 — Authentication, RBAC, SCC and ServiceAccounts

**Audience:** Platform admins, SREs, DBREs | **Duration:** 60 minutes | **Reference:** OCP 4.22 | **Status:** Draft; not cluster-validated.

## Learning outcomes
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
4. **Service accounts:** each workload should use a purpose-specific namespace service account where API access is needed. A service account is `system:serviceaccount:<namespace>:<name>`. In OCP 4.22 newly created service accounts do not automatically receive long-lived API token Secrets (change introduced in 4.16); do not create long-lived credentials for labs. Avoid broad bindings to `system:serviceaccounts` or `system:authenticated`. Prefer short-lived projected tokens and disable automatic token mounting where workload API access is not required. A service account's permissions do not inherit the deploying user's RBAC.
5. **SCC visibility caveat:** `oc auth can-i use scc/<name>` and `oc adm policy who-can use scc <name>` evaluate RBAC grants, not users/groups listed directly in the SCC. `oc describe scc` shows direct SCC entries, not RBAC grants. Combine evidence; neither command alone proves the full set of users allowed to use an SCC.

## Safe inspection (no mutation)
Prerequisites: approved read access to a test namespace, `oc` compatible with cluster, confirmed identity and context. Some commands below need additional permissions; a Forbidden response is a finding, not a reason to escalate credentials.

Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

```sh
oc version
oc auth can-i list rolebindings -n <namespace>
oc auth can-i list serviceaccounts -n <namespace>
oc auth can-i get deployments.apps/<deployment> -n <namespace>
oc auth can-i list pods -n <namespace>
oc auth can-i create rolebindings -n <namespace>
# After independently verifying target and identity, execute each read only if its matching check exits 0 with exact yes.
oc get rolebindings -n <namespace>
oc get serviceaccounts -n <namespace>
oc get deployment <deployment> -n <namespace> -o jsonpath='{.spec.template.spec.serviceAccountName}{"\n"}'
oc get pods -n <namespace> -o custom-columns='NAME:.metadata.name,SA:.spec.serviceAccountName,SCC:.metadata.annotations.openshift\.io/scc'
```

For an authorized security administrator only (each read requires its own permission check):
```sh
oc auth can-i list clusterrolebindings
oc auth can-i list securitycontextconstraints.security.openshift.io
oc auth can-i get securitycontextconstraints.security.openshift.io/restricted-v2
oc auth can-i get securitycontextconstraints.security.openshift.io/restricted-v3
# Run only the individually authorized reads:
oc get clusterrolebindings
oc get scc
oc describe scc restricted-v2
# If present and individually authorized:
oc describe scc restricted-v3
# who-can may require additional RBAC inspection rights; if denied, stop and escalate.
oc adm policy who-can use scc restricted-v2
```
Require exact `yes` and exit 0 from each corresponding authorization check. A `no` response or `Forbidden` error means skip that read, record the denied verb/resource/scope and request authorized review; never elevate permissions simply to complete the lab. The Deployment preflight is scoped to the named object using the `resource/name` operand; a broad resource-level check is not a substitute for this named-object authorization check. `get` of a named Deployment or SCC does not authorize `list` of a collection. The `create rolebindings` check is an authorization assessment only and does not create anything.
Do not collect full service-account YAML or pod environment variables into shared evidence; these can expose sensitive references or values.

**Windows PowerShell:** commands above work in PowerShell; replace angle-bracket placeholders with real names *without* typing the brackets. For a clean pod report, use `oc get pods -n $Namespace -o custom-columns='NAME:.metadata.name,SA:.spec.serviceAccountName,SCC:.metadata.annotations.openshift\.io/scc'`. Quote JSONPath arguments as shown.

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

Replace the subject namespace with the separately approved namespace and submit both objects there; validate that RoleBinding and Role live in that same namespace. A RoleBinding may technically reference a service account from another namespace, so verify that the intended subject is exactly the approved one. Prefer a separately approved create-only workflow with an exclusive namespace, exact object checks and UID evidence as in Lab 006; do not apply over existing objects. Kubernetes restricts creating roles with privileges the caller does not hold and binding roles the caller cannot grant (unless explicitly authorized for escalate/bind). A dry run verifies admission, not effective access for the service account. A designated reviewer must verify intended permissions and negative cases using approved impersonation or controlled workload identity, never long-lived token extraction. Rollback must remove only bindings and roles demonstrably created by the change, not shared policy. No RBAC or SCC mutation is authorized by this lab.

## Production scenario: database pod rejected by SCC
A PostgreSQL pod requests a fixed UID, hostPath or elevated capabilities and admission fails. First check the sanitized admission event, workload service account, namespace UID allocation and SCC constraints. Prefer adjusting the image/pod to run within allowed security boundaries. Where restricted-v3 applies, include hostUsers: false in the reviewed pod spec and validate runtime/storage compatibility; do not assume a restricted-v2-compatible manifest automatically satisfies user namespace admission. A privileged SCC grant may bypass controls and introduce host compromise risk. DBRE owns database runtime requirements; application team owns manifest/image changes; platform/security own SCC policy and approvals. For details use [Security admission triage](../runbooks/rbac-scc-serviceaccount-access-triage.md).

## Acceptance and evidence
Pass documentation review only after command syntax, OCP minor-version behavior, scope and RBAC caveats are checked. Lab evidence requires timestamp, sanitized cluster version, namespace, actor role, expected/actual result and reviewer; no tokens or Secrets. No live test or independent production approval has been performed.

## Authoritative references
- [OCP 4.22 authentication overview](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/authentication_and_authorization/understanding-authentication)
- [OCP 4.22 seccomp profiles](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/security_and_compliance/seccomp-profiles)
- [OCP 4.22 RBAC](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/authentication_and_authorization/using-rbac)
- [Kubernetes administration prerequisite](../../kubernetes/README.md)

- [OCP 4.22 SCC definitions and selection](https://docs.redhat.com/it/documentation/openshift_container_platform/4.22/html/authentication_and_authorization/managing-pod-security-policies)
