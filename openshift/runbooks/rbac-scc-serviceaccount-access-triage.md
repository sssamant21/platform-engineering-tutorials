# Runbook — RBAC, SCC and ServiceAccount Access Triage

**Severity:** security-sensitive | **Default mode:** read-only | **Audience:** platform on-call, security, application and DBRE | **Status:** draft.

## Trigger
A user receives `Forbidden`, an Operator/workload cannot access the API, or a pod is rejected for an SCC/securityContext violation.

## 1. Contain and identify
Record incident ID, time, affected namespace, sanitized error, impact and whether the failure began after a deployment or RBAC/SCC change. Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Production incident reads require separate approval. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap. Never share bearer tokens, kubeconfig, Secret data or full admission logs containing credentials.

## 2. Classify
- **401 Unauthorized:** authentication/credential/identity provider problem; engage identity platform.
- **403 Forbidden:** inspect the Status reason and message; it can reflect authorization denial (including an anonymous identity) or admission rejection. Do not assume every 403 is RBAC.
- **Pod admission denied:** inspect SCC requirements, workload service account, UID/SELinux strategy, privileged flags, capabilities, volumes and host access. A service account's API RBAC and pod SCC eligibility are different checks.
- **Running pod with API 403:** verify the pod's actual service account and namespace-specific bindings; do not assume the human deployer's permissions transfer to the pod.

## 3. Authorized diagnostics

**Prerequisites:** Use an approved, least-privileged incident identity with access to the affected namespace. Confirm the context and namespace before querying. `oc auth can-i` evaluates the current identity unless impersonation is explicitly authorized. Each collection read requires its own `list` permission; reading the named pod requires `get` on that pod. A describe can issue related event reads, so the example uses a selected-field named get instead. A denied or inconclusive check means **skip that read**, document the limitation and request the appropriate owner to collect evidence—never elevate privileges for triage.

Use the [Lab 010 selected-field evidence pairs](../labs/010-security-rbac-scc-read-only-audit.md#selected-field-evidence-pairs) as the canonical read sequence. For a fast named-pod first response, the following independent Bash and PowerShell blocks collect only four fields; run each as an isolated script (not sourced or pasted into an interactive shell); complete the local target gate first, then replace the approved namespace/pod names. The blocks report an evidence gap on failed checks or reads; no mutation or credential output is permitted.

```bash
NS="your-namespace"
POD="your-pod"
# A sentinel preserves trailing newlines instead of silently discarding extra output.
if allowed=$(oc auth can-i get "pods/$POD" -n "$NS" 2>/dev/null; rc=$?; printf '.'; exit "$rc") &&
   { [ "$allowed" = $'yes\n.' ] || [ "$allowed" = 'yes.' ]; }; then
  oc get pod "$POD" -n "$NS" -o custom-columns='NAME:.metadata.name,SA:.spec.serviceAccountName,SCC:.metadata.annotations.openshift\.io/scc,HOST_USERS:.spec.hostUsers' || { echo "INCOMPLETE named pod: read failed" >&2; exit 1; }
else
  echo "SKIP named pod: authorization denied or check failed" >&2
  exit 1
fi
```

PowerShell 7 (run as an isolated script after the gate):

```powershell
$ErrorActionPreference = 'Stop'
if (Get-Variable -Name PSNativeCommandUseErrorActionPreference -ErrorAction SilentlyContinue) { $PSNativeCommandUseErrorActionPreference = $false }
$Ns = "your-namespace"
$Pod = "your-pod"
$Allowed = oc auth can-i get "pods/$Pod" -n $Ns 2>$null
$AuthExit = $LASTEXITCODE
if ($AuthExit -ne 0 -or $Allowed -isnot [string] -or $Allowed -cne "yes") {
    Write-Warning "SKIP named pod: authorization denied or check failed"
    exit 1
}
oc get pod $Pod -n $Ns -o custom-columns='NAME:.metadata.name,SA:.spec.serviceAccountName,SCC:.metadata.annotations.openshift\.io/scc,HOST_USERS:.spec.hostUsers'
if ($LASTEXITCODE -ne 0) {
    Write-Warning "INCOMPLETE named pod: read failed"
    exit 1
}
```

A successful read is not a health verdict. If the pod was never admitted, ask the owning team for sanitized controller events and the exact denied policy without querying all cluster events. Distinguish direct pod creation from controller-created pods, required SCC from admitted SCC, and namespace PSA enforcement from warnings. Check workload token configuration and token rotation behavior without requesting a new token or reading a mounted credential. A scope-limited RoleBinding can reference a ClusterRole; it does not thereby grant cluster-wide access.

For designated security administrators **only**, obtain the approved SCC and binding names from the owner. Run each adjacent pair independently; proceed only on exact yes and exit 0. The named binding projection identifies the referenced role, not the subjects.

```sh
oc auth can-i get clusterrolebindings.rbac.authorization.k8s.io/<binding-name>
oc get clusterrolebindings.rbac.authorization.k8s.io <binding-name> -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,ROLE_KIND:.roleRef.kind,ROLE:.roleRef.name'

oc auth can-i get securitycontextconstraints.security.openshift.io/<scc-name>
oc get securitycontextconstraints.security.openshift.io <scc-name> -o 'custom-columns=NAME:.metadata.name,PRIORITY:.priority,PRIVILEGED:.allowPrivilegedContainer,HOSTNETWORK:.allowHostNetwork,HOSTPID:.allowHostPID,HOSTIPC:.allowHostIPC,HOSTDIR:.allowHostDirVolumePlugin,UID_STRATEGY:.runAsUser.type,SELINUX_STRATEGY:.seLinuxContext.type,DROP_CAPS:.requiredDropCapabilities[*],SECCOMP:.seccompProfiles[*],USERNS:.userNamespaceLevel'

oc auth can-i use securitycontextconstraints.security.openshift.io/<scc-name> -n <namespace>
```

The SCC projection is a restriction summary, not a complete policy audit. For example, userNamespaceLevel RequirePodLevel requires a pod-level user namespace; an absent value defaults to AllowHostLevel. Neither proves which SCC admitted a workload. The separate namespace-scoped use check tests the current identity's RBAC authorization, not the workload service account, and a named SCC read grants no use permission or vice versa. Security must review effective role rules, applicable bindings and direct SCC users/groups together through approved private access; omitted subject fields here are not proof that no assignments exist. A who-can audit requires separately approved identity disclosure, target namespace and verified permissions; it is not a routine triage step. Never substitute a cluster-wide binding list for an unknown binding name. Output selection is not field-level authorization; redact identifiers. Denial or missing evidence is a handoff, not justification to add privileges.

## 4. Decision and ownership
- Identity provider/OAuth problem: identity team + platform on-call.
- Namespace RoleBinding missing or mis-scoped: application owner requests change; platform/security reviews and executes under least privilege.
- SCC admission conflict: application adjusts workload security context/image first; DBRE validates database image/UID/volume constraints; platform/security approves any exceptional SCC access.
- Cluster-wide privilege request: formal security exception, change record and time-bounded access review; never emergency-grant `cluster-admin` or `privileged` SCC merely to bypass a failed lab.

## 5. Approved remediation gates
Require cluster identity, exact target, before-state export stored securely, risk/impact assessment, least-privilege alternative, change window, approval, rollback owner and post-change test. Use an isolated namespace first. Changes to OAuth configuration or SCC policy may impact many workloads; no blanket rollback command is safe. Revoking a grant does not retroactively re-admit running pods; security must evaluate existing pods and any exposed credentials. Replacing a stateful pod requires DBRE approval, quorum/replication checks, verified backup and environment-specific disruption/SLO thresholds; never treat deleting the pod as a generic rollback. For a newly created binding, rollback only that specific binding after confirming ownership and no other consumers.

## 6. Verification and closure
Verify intended allow and deny cases using an approved subject-aware review or controlled isolated workload identity; do not infer the service account's access from the on-call human's authorization. Confirm the intended subject gained only the intended verb/resource/namespace access; confirm pod admission and application health without broadening privilege. Audit for unintended ClusterRoleBindings, SCC access, or token exposure. Record before/after authorization, incident timeline, reviewers and follow-up prevention. Do not label production-ready until an independent security/platform review and authorized runtime evidence exist.

References: [OCP 4.22 SCC](https://docs.redhat.com/it/documentation/openshift_container_platform/4.22/html/authentication_and_authorization/managing-pod-security-policies), [RBAC](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/authentication_and_authorization/using-rbac), [Chapter 010](../chapters/010-authentication-rbac-scc-and-serviceaccounts.md).
