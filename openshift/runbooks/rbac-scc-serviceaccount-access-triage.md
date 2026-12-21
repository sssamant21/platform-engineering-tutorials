# Runbook — RBAC, SCC and ServiceAccount Access Triage

**Severity:** security-sensitive | **Default mode:** read-only | **Audience:** platform on-call, security, application and DBRE | **Status:** draft.

## Trigger
A user receives `Forbidden`, an Operator/workload cannot access the API, or a pod is rejected for an SCC/securityContext violation.

## 1. Contain and identify
Record incident ID, time, affected namespace, sanitized error, impact and whether the failure began after a deployment or RBAC/SCC change. Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Production incident reads require separate approval. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap. Never share bearer tokens, kubeconfig, Secret data or full admission logs containing credentials.

## 2. Classify
- **401 Unauthorized:** authentication/credential/identity provider problem; engage identity platform.
- **403 Forbidden:** authenticated but unauthorized for a specific verb/resource/scope; inspect bindings.
- **Pod admission denied:** inspect SCC requirements, workload service account, UID/SELinux strategy, privileged flags, capabilities, volumes and host access. A service account's API RBAC and pod SCC eligibility are different checks.
- **Running pod with API 403:** verify the pod's actual service account and namespace-specific bindings; do not assume the human deployer's permissions transfer to the pod.

## 3. Authorized diagnostics

**Prerequisites:** Use an approved, least-privileged incident identity with access to the affected namespace. Confirm the context and namespace before querying. `oc auth can-i` evaluates the current identity unless impersonation is explicitly authorized. Each collection read requires its own `list` permission; reading the named pod requires `get` on that pod. A describe can issue related event reads, so the example uses a selected-field named get instead. A denied or inconclusive check means **skip that read**, document the limitation and request the appropriate owner to collect evidence—never elevate privileges for triage.

Linux/macOS Bash (replace the placeholders locally; do not paste angle brackets into a shell; complete the local target gate before running the loop):

```bash
NS="your-namespace"
POD="your-pod"
for resource in rolebindings serviceaccounts events; do
  if allowed=$(oc auth can-i list "$resource" -n "$NS" 2>/dev/null) && [ "$allowed" = "yes" ]; then
    oc get "$resource" -n "$NS" || printf 'INCOMPLETE %s: read failed\n' "$resource" >&2
  else
    printf 'SKIP %s: list not authorized or check failed\n' "$resource"
  fi
done
if allowed=$(oc auth can-i get "pods/$POD" -n "$NS" 2>/dev/null) && [ "$allowed" = "yes" ]; then
  oc get pod "$POD" -n "$NS" -o custom-columns='NAME:.metadata.name,SA:.spec.serviceAccountName,PHASE:.status.phase,SCC:.metadata.annotations.openshift\.io/scc' || echo "INCOMPLETE named pod: read failed" >&2
else
  echo "SKIP named pod: get not authorized or check failed"
fi
```

PowerShell 7 (complete the local target gate before running the remaining block as an isolated script):

```powershell
# Classify native exit status explicitly in this isolated script.
if (Get-Variable -Name PSNativeCommandUseErrorActionPreference -ErrorAction SilentlyContinue) { $PSNativeCommandUseErrorActionPreference = $false }
$Ns = "your-namespace"
$Pod = "your-pod"
foreach ($Resource in @("rolebindings", "serviceaccounts", "events")) {
    $Allowed = oc auth can-i list $Resource -n $Ns 2>$null
    if ($LASTEXITCODE -eq 0 -and $Allowed -is [string] -and $Allowed -ceq "yes") {
        oc get $Resource -n $Ns
        if ($LASTEXITCODE -ne 0) { Write-Warning "INCOMPLETE ${Resource}: read failed" }
    } else {
        Write-Output "SKIP ${Resource}: list not authorized or check failed"
    }
}
$Allowed = oc auth can-i get "pods/$Pod" -n $Ns 2>$null
if ($LASTEXITCODE -eq 0 -and $Allowed -is [string] -and $Allowed -ceq "yes") {
    oc get pod $Pod -n $Ns -o custom-columns='NAME:.metadata.name,SA:.spec.serviceAccountName,PHASE:.status.phase,SCC:.metadata.annotations.openshift\.io/scc'
    if ($LASTEXITCODE -ne 0) { Write-Warning "INCOMPLETE named pod: read failed" }
} else {
    Write-Output "SKIP named pod: get not authorized or check failed"
}
```

The loops report skipped and failed reads; neither a completed loop nor absence of output proves health. Expected authorization result is `yes` or `no`; API connectivity failures, expired credentials and `Forbidden` are **not** evidence of permission. Event and pod descriptions can contain sensitive values; minimize scope and redact before sharing. A namespace-scoped RoleBinding may reference a ClusterRole, but this does not itself grant cluster-wide access.

For designated security administrators **only**, separately check cluster-scoped permissions before running the matching reads:

```sh
oc auth can-i list clusterrolebindings
oc auth can-i get securitycontextconstraints.security.openshift.io/restricted-v2
oc auth can-i get securitycontextconstraints.security.openshift.io/restricted-v3
oc auth can-i use securitycontextconstraints.security.openshift.io/restricted-v2
```

Run `oc get clusterrolebindings` only if the first result is `yes`; run `oc describe scc restricted-v2` only if its named get check exits 0 with exact `yes`; for restricted-v3, run `oc describe scc restricted-v3` only under its own matching check. The `use` result tests the current identity's authorization and is **not** proof that a particular workload will pass SCC admission. `oc adm policy who-can use scc restricted-v2` is an optional security-administrator diagnostic; its visibility and RBAC requirements must be validated on the target cluster before use. SCC RBAC grants, direct SCC users/groups and the actual workload admission outcome must be evaluated together. Do not treat a denied check as justification to add privileges.

## 4. Decision and ownership
- Identity provider/OAuth problem: identity team + platform on-call.
- Namespace RoleBinding missing or mis-scoped: application owner requests change; platform/security reviews and executes under least privilege.
- SCC admission conflict: application adjusts workload security context/image first; DBRE validates database image/UID/volume constraints; platform/security approves any exceptional SCC access.
- Cluster-wide privilege request: formal security exception, change record and time-bounded access review; never emergency-grant `cluster-admin` or `privileged` SCC merely to bypass a failed lab.

## 5. Approved remediation gates
Require cluster identity, exact target, before-state export stored securely, risk/impact assessment, least-privilege alternative, change window, approval, rollback owner and post-change test. Use an isolated namespace first. Changes to OAuth configuration or SCC policy may impact many workloads; no blanket rollback command is safe. For a newly created binding, rollback only that specific binding after confirming ownership and no other consumers.

## 6. Verification and closure
Verify only the intended subject gained the intended verb/resource/namespace access; confirm pod admission and application health without broadening privilege. Audit for unintended ClusterRoleBindings, SCC access, or token exposure. Record before/after authorization, incident timeline, reviewers and follow-up prevention. Do not label production-ready until an independent security/platform review and authorized runtime evidence exist.

References: [OCP 4.22 SCC](https://docs.redhat.com/it/documentation/openshift_container_platform/4.22/html/authentication_and_authorization/managing-pod-security-policies), [RBAC](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/authentication_and_authorization/using-rbac), [Chapter 010](../chapters/010-authentication-rbac-scc-and-serviceaccounts.md).
