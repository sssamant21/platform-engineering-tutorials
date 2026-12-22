# Lab 010 — Read-only RBAC, SCC and ServiceAccount Audit

**Duration:** 20–25 minutes | **Environment:** authorized non-production namespace | **Mutation:** none | **Status:** draft, not executed.

## Preconditions
Obtain approved read access; identify a non-sensitive sample deployment and namespace. Confirm the lab cluster is isolated non-production; production diagnostics require separate incident authorization. Do not run `oc login --token` in shared terminals, do not print tokens, Secrets or kubeconfig, and do not attempt impersonation without explicit rights.

Before any API-bearing query, complete the [local context, endpoint and identity gate](016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure.

## Selected-field evidence pairs

Run these **individually**, not as a paste-and-run script. Use known, approved names (replace all sample names, including the actual pod and service account). Run each read only after its own check returns exit 0 and exact `yes`. The namespace object is cluster-scoped; the other named objects are namespace-scoped. Optional RoleBinding inventory requires a separate list grant and does not establish effective subject permissions. No impersonation, token extraction, Secret access or mutation is authorized. Filtered output is not field-level authorization.

### Linux/macOS (Bash)

```bash
NS=training-project
DEPLOY=sample-app
POD=approved-pod-name
SA=approved-sa-name

oc auth can-i get "deployments.apps/$DEPLOY" -n "$NS"
oc get deployment "$DEPLOY" -n "$NS" -o 'custom-columns=NAME:.metadata.name,SA:.spec.template.spec.serviceAccountName,AUTOMOUNT:.spec.template.spec.automountServiceAccountToken,REQUIRED_SCC:.spec.template.metadata.annotations.openshift\.io/required-scc,HOST_USERS:.spec.template.spec.hostUsers'

oc auth can-i get "pods/$POD" -n "$NS"
oc get pod "$POD" -n "$NS" -o 'custom-columns=NAME:.metadata.name,SA:.spec.serviceAccountName,AUTOMOUNT:.spec.automountServiceAccountToken,SCC:.metadata.annotations.openshift\.io/scc,REQUIRED_SCC:.metadata.annotations.openshift\.io/required-scc,HOST_USERS:.spec.hostUsers,PROJECTED_AUDIENCE:.spec.volumes[*].projected.sources[*].serviceAccountToken.audience'

oc auth can-i get "serviceaccounts/$SA" -n "$NS"
oc get serviceaccount "$SA" -n "$NS" -o 'custom-columns=NAME:.metadata.name,AUTOMOUNT:.automountServiceAccountToken'

oc auth can-i get "namespaces/$NS"
oc get namespace "$NS" -o 'custom-columns=NAME:.metadata.name,ENFORCE:.metadata.labels.pod-security\.kubernetes\.io/enforce,ENFORCE_VERSION:.metadata.labels.pod-security\.kubernetes\.io/enforce-version,WARN:.metadata.labels.pod-security\.kubernetes\.io/warn,AUDIT:.metadata.labels.pod-security\.kubernetes\.io/audit,SYNC:.metadata.labels.security\.openshift\.io/scc\.podSecurityLabelSync'

oc auth can-i list rolebindings.rbac.authorization.k8s.io -n "$NS"
oc get rolebindings.rbac.authorization.k8s.io -n "$NS" -o 'custom-columns=NAME:.metadata.name,ROLE_KIND:.roleRef.kind,ROLE:.roleRef.name'
```

### Windows PowerShell

```powershell
$Namespace = 'training-project'
$Deployment = 'sample-app'
$Pod = 'approved-pod-name'
$ServiceAccount = 'approved-sa-name'

oc auth can-i get "deployments.apps/$Deployment" -n $Namespace
oc get deployment $Deployment -n $Namespace -o 'custom-columns=NAME:.metadata.name,SA:.spec.template.spec.serviceAccountName,AUTOMOUNT:.spec.template.spec.automountServiceAccountToken,REQUIRED_SCC:.spec.template.metadata.annotations.openshift\.io/required-scc,HOST_USERS:.spec.template.spec.hostUsers'

oc auth can-i get "pods/$Pod" -n $Namespace
oc get pod $Pod -n $Namespace -o 'custom-columns=NAME:.metadata.name,SA:.spec.serviceAccountName,AUTOMOUNT:.spec.automountServiceAccountToken,SCC:.metadata.annotations.openshift\.io/scc,REQUIRED_SCC:.metadata.annotations.openshift\.io/required-scc,HOST_USERS:.spec.hostUsers,PROJECTED_AUDIENCE:.spec.volumes[*].projected.sources[*].serviceAccountToken.audience'

oc auth can-i get "serviceaccounts/$ServiceAccount" -n $Namespace
oc get serviceaccount $ServiceAccount -n $Namespace -o 'custom-columns=NAME:.metadata.name,AUTOMOUNT:.automountServiceAccountToken'

oc auth can-i get "namespaces/$Namespace"
oc get namespace $Namespace -o 'custom-columns=NAME:.metadata.name,ENFORCE:.metadata.labels.pod-security\.kubernetes\.io/enforce,ENFORCE_VERSION:.metadata.labels.pod-security\.kubernetes\.io/enforce-version,WARN:.metadata.labels.pod-security\.kubernetes\.io/warn,AUDIT:.metadata.labels.pod-security\.kubernetes\.io/audit,SYNC:.metadata.labels.security\.openshift\.io/scc\.podSecurityLabelSync'

oc auth can-i list rolebindings.rbac.authorization.k8s.io -n $Namespace
oc get rolebindings.rbac.authorization.k8s.io -n $Namespace -o 'custom-columns=NAME:.metadata.name,ROLE_KIND:.roleRef.kind,ROLE:.roleRef.name'
```

## Expected interpretation (illustrative, not actual output)

- A Deployment template with omitted serviceAccountName normally yields pods using `default`; inspect the actual pod, not just the template. Pod automount=false overrides service account automount=true. An omitted field is not false; a projected audience column is configuration metadata only, not evidence of token availability, actual claims or successful mounting. Do not read a token to prove this.
- A template may request an SCC while the admitted pod reports its actual SCC. For example, `REQUIRED_SCC=restricted-v3`, `SCC=restricted-v3`, `HOST_USERS=false` is consistent with its user-namespace requirement. A rejected pod may never be created: collect sanitized admission evidence via the approved owner, not a fabricated pod observation.
- A namespace may show `WARN=privileged`, `AUDIT=privileged`, `ENFORCE=restricted`; warn/audit labels do not override enforce or the SCC. Absent labels require checking cluster defaults and synchronization applicability, not assuming permissive policy.
- An authorization check can return no, fail or be inconclusive. Skip that read and record the verb/resource/scope. A successful check does not guarantee the named object exists; `NotFound` or `Forbidden` on the read is not a successful audit. No self-elevation, broad grant or token creation is permitted.
- A RoleBinding to a ClusterRole applies its grant in the binding namespace. The displayed role reference is inventory only; the security owner must verify intended subjects, role rules and other group/binding grants separately.

## Review questions
1. Why does a namespace RoleBinding to a ClusterRole not necessarily grant cluster-wide access?
2. Why can `can-i use scc` omit directly listed SCC users/groups?
3. Why should a database image be adapted to an allocated UID rather than immediately granting `anyuid`?
4. How do pod and service account automount settings interact? Why can an explicit token projection still exist?
5. Why can an SCC-admitted pod still fail PSA, and why is a deployer's SCC access insufficient for controller-created pods?

## Evidence worksheet
| Field | Actual evidence (fill only after execution) |
| --- | --- |
| Date/time (UTC) | Not run |
| Cluster/version (sanitized) | Not run |
| Namespace / workload | Not run |
| Identity role (no token) | Not run |
| RBAC result | Not run |
| Actual ServiceAccount, automount and token projection metadata | Not run |
| Required/admitted SCC and hostUsers | Not run |
| Namespace PSA labels and applicable policy | Not run |
| Denials / escalation | Not run |
| Reviewer / sign-off | Pending |

**Completion gate:** independent reviewer confirms least-privilege interpretation and evidence redaction. This document does not constitute a successful lab execution.
