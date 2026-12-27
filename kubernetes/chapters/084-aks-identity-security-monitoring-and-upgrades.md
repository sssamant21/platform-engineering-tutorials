# Chapter 084 — AKS Identity, Security, Monitoring and Upgrades

**Track:** Kubernetes Administration · **Part 17 — Azure Kubernetes Service**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** SRE, DBRE, AKS platform, Azure security and observability engineers  
**Prerequisites:** Chapters 061–070, 081–083; Azure CLI, kubectl, Windows PowerShell, kubelogin; approved AKS staging cluster and subscription

## 1. Production scenario and mission

An AKS platform is preparing a Kubernetes version upgrade while security audit findings remain open. Several workloads still use static service principal credentials, Azure RBAC and Kubernetes RBAC ownership is unclear, Key Vault secrets are not rotated consistently, and container monitoring misses node provisioning failures. A staging upgrade also reveals an outdated admission webhook and a node image rollout blocked by a PodDisruptionBudget.

**Mission:** audit identity and workload security, establish operational telemetry, and design a staged AKS upgrade with application acceptance, rollback boundaries and incident response procedures.

**Safety:** changing Entra group membership, Azure role assignments, managed identities, admission policies, logging, cluster versions or node images can disrupt access and services. All mutating labs are staging-only, require change approval and must preserve emergency administrator access.

### Learning outcomes

1. Separate Microsoft Entra authentication, Azure RBAC and Kubernetes RBAC.
2. Understand AKS-managed identities and federated workload identity.
3. Validate Key Vault, CSI secrets and rotation controls.
4. Assess Pod security, network policy and image provenance.
5. Verify diagnostic settings, audit coverage and Azure Monitor delivery.
6. Design Prometheus queries, Grafana panels and actionable alerts.
7. Inventory AKS upgrade compatibility and version support.
8. Prepare node image, add-on and control-plane upgrade plans.
9. Troubleshoot identity and upgrade-related incidents.
10. Produce an operational security and reliability acceptance report.

## 2. Identity and observability architecture

| Request | Identity and decision | Evidence |
|---|---|---|
| Retrieve AKS user credentials | Azure Resource Manager checks Azure role assignments | Scope and permission to retrieve user credentials |
| Read a Pod as an operator | kubelogin obtains an Entra token. AKS authenticates the caller and evaluates authorization. | Actual subject, groups, relevant grants and audit event |
| Read a Pod from a workload | Kubernetes service account and native RBAC | Binding, role rules and an operation-specific access review |
| Pull an image | Kubelet identity and registry permissions for managed identity pulls | Node identity, registry scope and pull events |
| Read a vault secret through an SDK | A projected service account token is exchanged for an Entra access token. Key Vault evaluates access. | Federated credential, effective identity, vault audit and network path |

The AKS control-plane identity manages Azure dependencies such as network resources. The kubelet and application have separate responsibilities. Trace these paths independently. Telemetry can help correlate requests without exposing their credentials.

**Authorization distinction:** Azure permissions to administer the AKS resource do not automatically imply permission to read Kubernetes Secrets. Kubernetes authorization depends on the cluster's selected authorization model and role bindings.

## 3. Lab 1 — Verify Azure identity, cluster and access mode

For the existing private staging cluster, use [Chapter 081](081-azure-aks-architecture-and-provisioning.md) sections 3–6 and 11 in a fresh PowerShell session. Skip provisioning. Keep the isolated kubeconfig and helpers in that session. The inventory requires approved read access across the selected resources. The optional RBAC lab also needs scoped writes and impersonation.

```powershell
Confirm-Ch081Target
Invoke-Ch081Kube auth whoami
$aks = Get-Ch081Cluster
$aksId = $aks.id
$aks | Select-Object -Property @('id','kubernetesVersion','aadProfile','enableRbac','disableLocalAccounts','identity','identityProfile','oidcIssuerProfile','securityProfile')
```

Compare the Azure principal, tenant, subscription and cluster ID with the change record. Match the Kubernetes subject and groups to the expected mapping. Stop on discrepancies or failed commands. Keep identities and logs in the restricted exercise record. Never export kubeconfig credentials, tokens, Secret objects or vault contents.

## 4. Lab 2 — Audit Microsoft Entra and Azure RBAC

```powershell
Invoke-Ch081Azure role assignment list --scope $aksId --include-inherited
$reviewNs = Read-Host 'Existing application namespace approved for review'
if (!$reviewNs -or $reviewNs -notmatch '^[a-z0-9]([-a-z0-9]*[a-z0-9])?$') { throw 'Check namespace' }
Invoke-Ch081Kube get namespace $reviewNs
if ($aks.aadProfile.enableAzureRbac) {
    Invoke-Ch081Azure role assignment list --scope "$aksId/namespaces/$reviewNs" --include-inherited
}
Invoke-Ch081Kube get clusterrolebindings
Invoke-Ch081Kube -n $reviewNs get rolebindings
Invoke-Ch081Kube -n $reviewNs get roles
Invoke-Ch081Kube get clusterroles
```

The Azure Kubernetes Service Cluster User Role can permit credential retrieval. Azure Kubernetes Service RBAC Reader grants Kubernetes read operations at its assigned scope. Check `aadProfile.enableAzureRbac` for Azure authorization of Entra identities. Native Kubernetes RBAC can coexist and governs Kubernetes service accounts. Trace subject, role reference, verbs, resources and scope. Verify group membership and time-bound role activation separately. A role listing alone cannot prove effective access.

### Access review

- Entra groups instead of long-lived individual grants.
- Separate AKS resource management from Kubernetes administration.
- Minimize cluster-admin privileges and review stale principals.
- Apply namespace-scoped roles for application teams.
- Audit elevated access, break-glass accounts and approvals.
- Confirm Conditional Access and credential rotation policies.
- Document cluster local-account settings and authorized recovery paths.

**Expected:** an access matrix listing principal, role, scope, business justification, owner and review date.

## 5. Lab 3 — Verify kubelogin and Kubernetes authorization

Use the kubeconfig already converted in Chapter 081. Run each access review under the principal being audited. For a negative check, require an explicit no response. A login error, unreachable server or failed impersonation leaves the result unverified.

```powershell
Confirm-Ch081Target
kubectl --kubeconfig $kube --context $ctx auth can-i list pods -n $reviewNs
kubectl --kubeconfig $kube --context $ctx auth can-i get secrets -n $reviewNs
kubectl --kubeconfig $kube --context $ctx auth can-i create deployments.apps -n $reviewNs
```

Compare all three responses with the access matrix. These requests ask for authorization decisions without retrieving secrets or creating workloads. Check indirect access as well. A subject allowed to create workloads may be able to mount namespace Secrets.

### Optional service account exercise

Use a dedicated staging namespace with no concurrent editors. The operator needs namespace creation, scoped object creation, read and deletion, authorization to grant and bind these rules, and permission to impersonate this service account and the three groups shown below. Skip if unavailable. Save only these three objects in `ch084-rbac.yaml`. Logs are excluded because they can contain sensitive data.

```yaml
apiVersion: v1
kind: ServiceAccount
automountServiceAccountToken: false
metadata:
  name: readonly
  namespace: ch084
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: pod-reader
  namespace: ch084
rules:
  - apiGroups: [""]
    resources: ["pods"]
    verbs: ["get", "list", "watch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: pod-reader
  namespace: ch084
subjects:
  - kind: ServiceAccount
    name: readonly
    namespace: ch084
roleRef:
  kind: Role
  name: pod-reader
  apiGroup: rbac.authorization.k8s.io
```

```powershell
Confirm-Ch081Target
$labUid = Invoke-Ch081Kube create namespace ch084 -o 'jsonpath={.metadata.uid}'
function Confirm-Ch084Lab {
    Confirm-Ch081Target
    $actual = Invoke-Ch081Kube get namespace ch084 -o 'jsonpath={.metadata.uid}'
    if (!$labUid -or $actual -cne $labUid) { throw 'Namespace ownership changed' }
}
Confirm-Ch084Lab
Invoke-Ch081Kube -n ch084 create '--dry-run=server' -f .\ch084-rbac.yaml
$uids = @{}
$objects = @('serviceaccount/readonly','role/pod-reader','rolebinding/pod-reader')
$records = Invoke-Ch081Kube -n ch084 create -f .\ch084-rbac.yaml -o 'go-template={{.kind}}/{{.metadata.name}}={{.metadata.uid}};'
$seen = @{}
foreach ($entry in (($records -join '') -split ';')) {
    if (!$entry) { continue }
    $key, $value = $entry -split '=', 2
    $key = $key.ToLowerInvariant()
    if (!$value -or $key -notin $objects -or $seen.ContainsKey($key)) { throw 'Unexpected creation record' }
    $seen[$key] = $value
}
if ($seen.Count -ne $objects.Count) { throw 'Incomplete creation evidence. Inspect partial setup.' }
foreach ($key in $objects) { $uids[$key] = $seen[$key] }
function Test-Ch084Permission($verb, $resource, $ns, $expected) {
    Confirm-Ch084Lab
    $PSNativeCommandUseErrorActionPreference = $false
    $who = @('--as=system:serviceaccount:ch084:readonly',
        '--as-group=system:serviceaccounts','--as-group=system:serviceaccounts:ch084',
        '--as-group=system:authenticated')
    $extra = @()
    $targetResource = $resource
    if ($resource -in 'pods/log','pods/exec') {
        $targetResource = 'pods'
        $extra = @("--subresource=$($resource.Split('/')[1])")
    }
    $answer = kubectl --kubeconfig $kube --context $ctx auth can-i $verb $targetResource -n $ns @who @extra
    $code = $LASTEXITCODE
    if (@($answer).Count -ne 1 -or ($expected -eq 'yes' -and $code -ne 0) -or ($expected -eq 'no' -and $code -ne 1) -or "$answer" -cnotmatch "^$expected( - .+)?$") { throw "Unexpected result for $verb $resource in $ns" }
    "$verb $resource in $ns returned $answer"
}
Test-Ch084Permission get pods ch084 yes
Test-Ch084Permission list pods ch084 yes
Test-Ch084Permission watch pods ch084 yes
Test-Ch084Permission get pods/log ch084 no
Test-Ch084Permission get secrets ch084 no
Test-Ch084Permission list secrets ch084 no
Test-Ch084Permission watch secrets ch084 no
Test-Ch084Permission get pods/exec ch084 no
Test-Ch084Permission create pods/exec ch084 no
Test-Ch084Permission delete deployments.apps ch084 no
Test-Ch084Permission get pods default no
foreach ($obj in $objects) {
    $uid = Invoke-Ch081Kube -n ch084 get $obj -o 'jsonpath={.metadata.uid}'
    if (!$uid -or $uid -cne $uids[$obj]) { throw 'Identity changed during authorization review' }
}
```

**Expected outcome.** Pod get, list and watch in ch084 succeed. Pod log reads, both exec verbs, Secret get/list/watch, Deployment deletion and Pod reads in default are denied. Impersonation checks require the caller to have permission to impersonate the test identity; a failed impersonation request leaves the test unverified. Unexpected allows may come from other bindings. Never adopt an existing namespace. If creation stops partway, record the created objects and have the owner reconcile them before cleanup.

## 6. Lab 4 — Audit managed identities and AKS Workload Identity

AKS Workload Identity uses Kubernetes projected service account tokens and Microsoft Entra federated identity credentials to obtain Azure access tokens without embedding static client secrets in Pods.

For this exercise choose an existing approved application using a user-assigned managed identity in the same subscription. Keep the RBAC test account separate. Review one workload at a time.

```powershell
$podName = Read-Host 'Approved running application Pod'
$identityGroup = Read-Host 'Managed identity resource group'
$identityName = Read-Host 'User-assigned managed identity name'
if (!$podName -or !$identityGroup -or !$identityName) { throw 'Missing workload details' }
$sa = Invoke-Ch081Kube -n $reviewNs get pod $podName -o 'jsonpath={.spec.serviceAccountName}'
if (!$sa) { throw 'Check service account' }
$use = Invoke-Ch081Kube -n $reviewNs get pod $podName -o 'jsonpath={.metadata.labels.azure\.workload\.identity/use}'
$clientId = Invoke-Ch081Kube -n $reviewNs get serviceaccount $sa -o 'jsonpath={.metadata.annotations.azure\.workload\.identity/client-id}'
$mi = Invoke-Ch081Azure identity show -g $identityGroup -n $identityName | ConvertFrom-Json
$issuer = $aks.oidcIssuerProfile.issuerUrl
$subject = "system:serviceaccount:${reviewNs}:$sa"
if (!$issuer -or !$aks.oidcIssuerProfile.enabled -or !$aks.securityProfile.workloadIdentity.enabled -or $use -cne 'true' -or !$clientId -or $clientId -ne $mi.clientId) { throw 'Review identity wiring' }
$creds = Invoke-Ch081Azure identity federated-credential list -g $identityGroup --identity-name $identityName | ConvertFrom-Json
$matching = @($creds | Where-Object {
    $_.issuer -ceq $issuer -and $_.subject -ceq $subject -and $_.audiences -ccontains 'api://AzureADTokenExchange'
})
if ($matching.Count -eq 0) { throw 'No matching subject-based federation' }
```

This example assumes exact subject-based federation. Preserve the issuer’s trailing slash and case. The service account annotation uses the identity client ID. Review Azure role grants using its principal object ID. The label `azure.workload.identity/use: "true"` belongs on the Pod template. Inspect a newly created Pod after a configuration change because admission injects the token projection and SDK settings at creation.

A matching credential establishes configuration only. Verify which credential the supported SDK actually selects. Use disposable fixtures to demonstrate one authorized operation and one expected denial, recording sanitized status and correlation IDs. Check for earlier static credentials in the SDK chain before retiring them.

### Required checks

1. OIDC issuer enabled and expected.
2. The selected user-assigned managed identity has only the required permissions.
3. Federated credential subject matches namespace/service account.
4. Audience and issuer match expected token exchange.
5. Pod/service account labels and annotations are correct.
6. Azure role assignment scopes are minimal.
7. Token acquisition and negative authorization tests are documented.

**Expected:** workload-to-identity map with owner, permissions and credential lifecycle.

## 7. Lab 5 — Key Vault and CSI secrets design

Azure Key Vault can supply application secrets through approved SDK/workload identity patterns or Secrets Store CSI Driver integrations. Mounting a secret does not automatically make it safe: filesystem access, rotation, audit and application reload behavior matter.

```powershell
$aks.addonProfiles.azureKeyvaultSecretsProvider
Invoke-Ch081Kube get csidrivers
$apis = Invoke-Ch081Kube api-resources -o name
foreach ($api in @('secretproviderclasses.secrets-store.csi.x-k8s.io','secretproviderclasspodstatuses.secrets-store.csi.x-k8s.io')) {
    if ($apis -contains $api) { Invoke-Ch081Kube -n $reviewNs get $api -o name }
}
```

Distinguish the managed add-on from a separately installed provider. API discovery cannot establish successful mounts. Check the namespace, referenced SecretProviderClass, actual identity, vault permission model and private endpoint path. A 403 can reflect firewall rules as well as permissions.

### Rotation rehearsal

1. Use a non-sensitive staging fixture and record its current version identifier. Check autorotation settings, poll interval and whether the object is pinned to a version.
2. Have the authorized owner publish a new version. Compare the provider status and application observation time without printing values.
3. A file consumer needs to reopen or watch the mounted file. A subPath mount misses automatic updates. An environment variable sourced from a synced Kubernetes Secret needs Pod replacement.
4. Verify the application accepts the new credential before retiring the old one. Record propagation time and recovery steps. Syncing into Kubernetes creates another copy requiring access controls.

### Secrets acceptance

- Key Vault RBAC and managed identity scope reviewed.
- Secret material not logged or committed to Git.
- Rotation cadence and application reload strategy documented.
- CSI mount and network/private endpoint access validated.
- Recovery procedures for expired credentials and inaccessible vault.
- Audit logs retained and protected.

## 8. Lab 6 — Pod security, network policy and image controls

```powershell
Invoke-Ch081Kube get namespaces --show-labels
Invoke-Ch081Kube get networkpolicies -A
Invoke-Ch081Kube get validatingwebhookconfigurations
Invoke-Ch081Kube get mutatingwebhookconfigurations
Invoke-Ch081Kube get clusterrolebindings
$aks.securityProfile
$aks.networkProfile
```

Distinguish enforce, audit and warn labels, including the policy version. Under an approved staging test plan use a conforming fixture and a single policy violation with server dry run. Require the expected admission reason. An unrelated authorization failure is inconclusive. For network policy, compare allowed and denied clients using the same ready endpoint as in [Chapter 083](083-aks-networking-load-balancing-and-storage.md).

### Security baseline

- Pod Security Admission or approved policy engine.
- Run as non-root where supported.
- Drop Linux capabilities and restrict privilege escalation.
- Read-only root filesystem where practical.
- Image scanning, signed artifacts and trusted registries.
- NetworkPolicy enforcement confirmed for active CNI/dataplane.
- Admission webhook availability and certificate monitoring.
- No unapproved hostPath or privileged containers.

**Expected:** evidence-based security findings with remediation owners and severity.

## 9. Lab 7 — Audit Azure diagnostic logs and activity records

```powershell
Invoke-Ch081Azure monitor diagnostic-settings list --resource $aksId
Invoke-Ch081Azure monitor activity-log list --resource-id $aksId --offset 24h --max-events 20 --query '[].{When:eventTimestamp,Action:operationName.value,Result:status.value,Correlation:correlationId}'
$aks.addonProfiles.omsagent
$aks.azureMonitorProfile.metrics
```

The activity query samples up to 20 management events on the AKS resource. Inspect the appropriate subscription, identity and role assignment scopes separately. Container Insights and managed Prometheus have distinct collection paths. Check data collection rules, destinations, retention and actual ingestion.

| Evidence needed | Source | Verification |
|---|---|---|
| Azure management change | Azure Activity Log | Match resource, operation, time and correlation ID |
| Kubernetes API access | AKS diagnostic logs | Match identity, verb, namespace, object and response code |
| Interactive login or Conditional Access | Entra sign-in logs | Check tenant, principal, application and result |
| Application vault operation | Key Vault resource logs | Correlate caller, operation and result without secret values |

The kube-audit-admin category excludes get and list events. If read auditing is required, review kube-audit collection and ingestion costs. Record UTC time for an authorized `Invoke-Ch081Kube -n $reviewNs get pods -o name` request and look for the **list** verb after delivery. A can-i check submits a permission review and does not perform the requested operation. If the configured category excludes reads, use an already approved write such as the lab RoleBinding creation to check delivery and document the gap.

### Audit acceptance

- AKS diagnostic settings route required categories.
- Log Analytics/workspace access is least privilege.
- Retention and regional compliance requirements met.
- Authentication and authorization events are queryable.
- Alerts exist for role assignment and identity changes.
- Cost and sensitive-data handling approved.

## 10. Lab 8 — Establish monitoring and SLO baselines

```powershell
Invoke-Ch081Kube get nodes
$metricApis = Invoke-Ch081Kube api-resources -o name
if ($metricApis -contains 'nodes.metrics.k8s.io') { Invoke-Ch081Kube top nodes }
if ($metricApis -contains 'pods.metrics.k8s.io') { Invoke-Ch081Kube -n $reviewNs top pods }
Invoke-Ch081Kube get pods -A '--field-selector=status.phase=Pending'
Invoke-Ch081Kube get events -A '--sort-by=.metadata.creationTimestamp'
Invoke-Ch081Azure aks nodepool list -g $resourceGroup --cluster-name $cluster --query '[].{Pool:name,State:provisioningState,Count:count,Max:maxCount}'
```

The resource metrics API supplies point-in-time usage. Check historical series separately. Events are sorted by creation time, which can differ from their most recent occurrence. A VM that never registers cannot appear as a NotReady Kubernetes node. Compare requested pool capacity, Azure provisioning failures and registered Ready nodes. Investigate quota, address space and bootstrap errors before raising scaling limits.

**Example SLO.** With 50 failures in 25,000 eligible application requests, success is 99.8%. Against a 99.9% success objective, the observed error fraction is twice the allowed rate. A single window cannot establish a monthly breach. Record zero traffic separately from missing telemetry.

### SLI inventory

| Domain | Signal | Owner |
|---|---|---|
| API | Error rate, latency, throughput | Application/SRE |
| Nodes | Ready, pressure, CPU/memory | Platform |
| Scheduling | Pending duration, unschedulable Pods | Platform |
| Network | CNI IP pressure, CoreDNS, ingress | Network |
| Storage | PVC Pending, Azure Disk/Files errors | DBRE |
| Security | Auth failures, role changes | Security |
| Cost | VMSS, disks, logging and egress | FinOps |

**Expected:** baseline dashboards and alert thresholds tied to actual incident actions.

## 11. Lab 9 — Prometheus, Grafana and alert acceptance

### Example PromQL

Assume one logical scrape per target and a query-visible cluster label unique within the workspace. Verify labels and ingestion filters before using these examples. Use the first two expressions for dashboard panels. The sum preserves zero for reporting namespaces with no Pending Pods. A missing series is unknown. Azure Monitor lists all three metrics in its default kube-state set. Confirm they reach your workspace after any custom filtering. The restart query sums per-container increases and can return fractional estimates.

```promql
sum by (cluster, namespace) (
  kube_pod_status_phase{phase="Pending"}
)
```

```promql
sum by (cluster, namespace) (
  increase(kube_pod_container_status_restarts_total[15m])
)
```

```promql
max by (cluster, node) (
  kube_node_status_condition{condition="Ready",status=~"false|unknown"}
) == 1
```

The node expression emits 1 for a reported False or Unknown condition and no series for Ready. Missing data also yields no result. Compare expected nodes against observed series and monitor exporter and scrape health separately. A comparison without bool filters results. Avoid an alert on an unfiltered restart sum because a zero-valued series can still activate an alert.

**Staging test cases.** With an illustrative five-minute hold, a two-minute NotReady condition should clear before firing. A sustained six-minute condition should fire after the hold and rule evaluation. An absent exporter should trigger a separate data coverage alert. In Grafana record the cluster, time range and alert route. Verify the notification, runbook link and resolution with the receiving team.

### Alert acceptance

1. Critical customer SLO burn has a paging path.
2. Node/Pod failures have an actionable threshold.
3. Storage and network failures link to runbooks.
4. Security events are routed to security operations.
5. Alerts are tested without disrupting production.
6. Noise, suppression and maintenance handling are documented.

## 12. Lab 10 — Assess AKS upgrade compatibility

```powershell
$aks = Get-Ch081Cluster
$aks | Select-Object -Property @('kubernetesVersion','currentKubernetesVersion','provisioningState','autoUpgradeProfile','supportPlan')
Invoke-Ch081Azure aks get-upgrades -g $resourceGroup -n $cluster
Invoke-Ch081Azure aks get-versions --location $location
$pools = Invoke-Ch081Azure aks nodepool list -g $resourceGroup --cluster-name $cluster | ConvertFrom-Json
foreach ($pool in $pools) {
    $pool | Select-Object -Property @('name','mode','orchestratorVersion','currentOrchestratorVersion','osSku','nodeImageVersion','upgradeSettings')
    Invoke-Ch081Azure aks nodepool get-upgrades -g $resourceGroup --cluster-name $cluster --nodepool-name $pool.name
}
Invoke-Ch081Kube version
Invoke-Ch081Kube get apiservices
Invoke-Ch081Kube get crds
Invoke-Ch081Kube get pdb -A
```

Use the cluster’s offered upgrades to choose the next step. Regional availability alone cannot establish eligibility. Supported non-LTS clusters advance sequentially by minor version. For LTS, use only an offered LTS transition that meets validation and skew requirements. Keep kubectl within one minor of each serving API server. Check recent API usage and rendered manifests because listing CRDs cannot detect every removed API.

### Compatibility worksheet

```text
Current AKS Kubernetes version:
Target supported version:
Current support window and deadline:
Deprecated/removed Kubernetes APIs:
Admission webhook/CRD compatibility:
CNI/dataplane and network policy:
Azure Disk/Files CSI:
Ingress controller:
Metrics and logging agents:
Node OS and image versions:
System/user pool upgrade order:
Max surge / subnet IP headroom:
PDBs and stateful workload constraints:
Database/application acceptance owners:
```

**Expected:** documented compatibility matrix and upgrade blockers before any control-plane change.

## 13. Lab 11 — Prepare a controlled AKS upgrade runbook

### Phase A — Preflight

1. Confirm supported version, regional availability and maintenance window.
2. Audit deprecated APIs and admission webhook compatibility.
3. Verify backups, application recovery and DR readiness.
4. Budget surge per pool and check quota and node addresses. For eight workers plus two surge nodes on Overlay, reserve ten node IPs and ten /24 Pod blocks for that pool alone. Include other pools and network consumers.
5. Check PDBs, zone placement and stateful storage.
6. Capture baseline SLIs and alert routing.
7. Validate upgrade plan in staging before production.

### Phase B — Staged execution

1. Obtain approval and announce maintenance.
2. Validate API endpoint, identity and monitoring.
3. Where supported, stage the control plane first. Verify authentication, admission and API compatibility before advancing a canary pool. For a full cluster upgrade account for sequential pool updates.
4. Monitor system add-ons, CoreDNS, CNI, CSI and ingress.
5. Validate application synthetic tests and database integrity.
6. Stop further expansion on lost quorum, blocked evictions, failed authentication, breached SLOs or excess replication lag. Record replacement time, UTC completion per pool and cost impact.
7. Complete acceptance checks before closing change.

### Phase C — Recovery constraints

Plan for a forward fix, compatible workload revision or tested replacement cluster if the control plane is incompatible. Fence the old writer and validate recovery before database cutover.

**Node pool rollback is a separate operation.** Within seven days of upgrade completion, check for a recorded previous version using Azure CLI 2.88.0 or newer. This optional command reads the available target. It does not initiate rollback.

```powershell
$poolName = Read-Host 'Recently upgraded pool from section 12'
if (!$poolName -or $pools.name -notcontains $poolName) { throw 'Unknown pool' }
Invoke-Ch081Azure aks nodepool get-rollback-versions -g $resourceGroup --cluster-name $cluster --name $poolName
```

Review current eligibility, capacity, security patch exposure and disruption budgets. Resolve concurrent operations and disable the Kubernetes automatic upgrade channel under change control before rollback. If the previous node image must also be restored, disable the node OS upgrade channel as part of the approved plan. Document channel restoration and re-upgrade ownership.

The CLI selects the last recorded target. It cannot choose an arbitrary image, chain multiple rollbacks or reverse an OS SKU change. Pool rollback leaves the control plane, application data and unrelated configuration unchanged. Verify every node and application after the operation.

**No upgrade command is executed in this chapter.**

## 14. Lab 12 — Identity and upgrade incident tabletop

**Scenario:** following a staging AKS upgrade, a workload can no longer read Key Vault, an admission webhook rejects new Pods, and node image rollout is blocked by a restrictive PDB.

### Response

1. Freeze further changes and establish incident command.
2. Verify Azure subscription and Kubernetes context.
3. Inspect workload identity federation and Key Vault authorization.
4. Review webhook health, TLS certificates and API compatibility.
5. Inspect PDB disruptionsAllowed and node pool upgrade status.
6. Check Kubernetes Events, Azure Activity Log and diagnostics.
7. Prefer scoped reversible changes with owner approval.
8. Validate application SLOs and secret access after remediation.
9. Record whether separate-cluster recovery is necessary.
10. Publish blameless RCA and preventive controls.

**Worked decision.** Three replicas require two available. A replacement Pod is rejected by a webhook, leaving two healthy replicas and zero allowed disruptions. Pause further drains. Verify the rejection reason and restore the approved webhook configuration before retrying placement. Separately trace a running Pod’s vault failure through token exchange, vault authorization and networking. Restore a third healthy replica and check the live PDB before considering another eviction. Record which symptom each action resolved.

## 15. Lab 13 — Security and upgrade operational acceptance

### Evidence package

```text
Subscription, tenant and cluster:
Authentication and authorization model:
Entra groups and Azure RBAC assignments:
Kubernetes RBAC access matrix:
Managed identity / workload federation inventory:
Key Vault integration and rotation owner:
Pod security / network policy findings:
Diagnostic log destinations and retention:
Dashboards and actionable alerts:
AKS and node pool version matrix:
PDB / surge / quota readiness:
Application and database test owners:
Rollback/recovery constraints:
Cost owner and change window:
Open risks and remediation dates:
Independent technical reviewer:
Overall outcome: Pass / Fail / Not run
```


For each check include UTC time, owner, expected result, observed result and a restricted evidence link. A failed required control blocks acceptance. Otherwise missing required evidence means Not run. A tabletop demonstrates decision-making only. Never attach tokens, vault contents or raw audit payloads.

## 16. Production incident runbooks

### A. kubectl access denied

1. Separate endpoint resolution and TLS failures from HTTP 401 authentication and 403 authorization failures. Confirm Azure account and tenant.
2. Verify kubeconfig context and kubelogin token acquisition.
3. Check Azure RBAC and Kubernetes authorization model.
4. Inspect Entra group membership and role assignment scope.
5. Review audit logs and Conditional Access errors.
6. Use approved break-glass access only when necessary.

### B. Pod cannot read Key Vault

1. Identify service account and Pod identity labels.
2. Validate OIDC issuer and federated credential subject.
3. Check managed identity and Key Vault role assignments.
4. Confirm private endpoint, DNS and outbound network.
5. Inspect CSI/provider logs if CSI is used.
6. Test least-privilege access and application recovery.

### C. AKS upgrade stalled

1. Inspect upgrade state and node pool health.
2. Check PDBs, quotas and subnet IP headroom.
3. Review CNI/CSI/ingress and admission webhooks.
4. Verify application and database SLIs.
5. Keep subsequent pool changes paused until the blocker clears. Do not bypass the PDB to meet the maintenance deadline.
6. Escalate incompatible control-plane issues; use approved recovery path.

## 17. Troubleshooting matrix

| Symptom | Likely cause | Investigation |
|---|---|---|
| kubectl Unauthorized | Entra/kubelogin token | az account, kubeconfig |
| kubectl Forbidden | Azure RBAC/Kubernetes RBAC | Role scope, auth can-i |
| Key Vault access denied | Workload identity/permissions | Federation, role assignments |
| CSI secrets mount fails | Identity/network/provider | CSI logs, private DNS |
| Pod admission fails | Webhook/cert/policy | Webhook logs and API |
| Read audit event missing | Category excludes reads or delivery failed | Category, destination and ingestion time |
| Metrics missing | Agent/exporter/scrape | Azure Monitor/Prometheus |
| Upgrade blocked | API/webhook compatibility | AKS upgrade checks |
| Node image rollout stuck | PDB, quota, surge | Node pool status |
| Application degraded after upgrade | CNI/CSI/ingress/add-ons | Events and SLIs |

## 18. Cost and governance

```text
Azure Monitor / Log Analytics ingestion:
Managed Prometheus/Grafana:
Key Vault operations and private endpoints:
Defender for Containers or scanning tools:
Temporary upgrade surge VM capacity:
AKS staging test cluster:
Backup/DR retention:
Log retention and data transfer:
Owner and budget threshold:
```

Review current Azure pricing and retention requirements rather than hard-coding rates.

## 19. Cleanup and acceptance checklist

Only for a successful section 5 run in the same exclusive namespace and session. Check the subjects, role rules and object identities against the recorded run. Stop on unexpected changes or concurrent activity. Remove the binding first.

```powershell
Confirm-Ch084Lab
Invoke-Ch081Kube -n ch084 get 'roles,rolebindings,serviceaccounts'
foreach ($obj in @('rolebinding/pod-reader','role/pod-reader','serviceaccount/readonly')) {
    Confirm-Ch084Lab
    $uid = Invoke-Ch081Kube -n ch084 get $obj -o 'jsonpath={.metadata.uid}'
    if (!$uid -or $uid -cne $uids[$obj]) { throw 'Object changed' }
    Invoke-Ch081Kube -n ch084 delete $obj '--timeout=60s'
}
Invoke-Ch081Kube -n ch084 get 'roles,rolebindings,serviceaccounts'
```

These checks cannot prevent a simultaneous replacement. Leave namespace retirement to the owner after full inventory. Retire the dedicated kubeconfig under workstation policy.

Do not delete shared Azure role assignments, managed identities, Key Vault resources, diagnostic settings, monitoring infrastructure or production access.

### Acceptance

- [ ] Azure identity, subscription and AKS context verified.
- [ ] Entra, Azure RBAC and Kubernetes RBAC model documented.
- [ ] Least-privilege RBAC lab completed or marked Not run.
- [ ] Managed identities and workload federation reviewed.
- [ ] Key Vault/CSI secret access and rotation assessed.
- [ ] Pod security, network policy and image controls reviewed.
- [ ] Diagnostic logs and audit retention validated.
- [ ] Monitoring, SLOs and alert ownership established.
- [ ] AKS upgrade compatibility matrix completed.
- [ ] Staged upgrade runbook and recovery constraints documented.
- [ ] Identity/upgrade incident tabletop completed.
- [ ] Cost and security governance owners identified.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Status:** Draft — runtime validation and independent technical review pending.

## 20. References

- [AKS Microsoft Entra Authentication](https://learn.microsoft.com/en-us/azure/aks/entra-id-control-plane-authentication)
- [Azure RBAC for Kubernetes Authorization](https://learn.microsoft.com/en-us/azure/aks/entra-id-authorization)
- [AKS Workload Identity](https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview)
- [AKS Managed Identities](https://learn.microsoft.com/en-us/azure/aks/managed-identity-overview)
- [AKS Key Vault Secrets Store CSI](https://learn.microsoft.com/en-us/azure/aks/csi-secrets-store-driver)
- [AKS Monitoring](https://learn.microsoft.com/en-us/azure/aks/monitor-aks)
- [AKS control-plane-only upgrade](https://learn.microsoft.com/en-us/azure/aks/upgrade-aks-control-plane)
- [AKS Node Image Upgrade](https://learn.microsoft.com/en-us/azure/aks/upgrade-node-image)
- [Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [Kubernetes Pod Security Standards](https://kubernetes.io/docs/concepts/security/pod-security-standards/)
- [Kubernetes Version Skew](https://kubernetes.io/releases/version-skew-policy/)
- [CSI rotation and application reload](https://learn.microsoft.com/en-us/azure/aks/csi-secrets-store-configuration-options)
- [Workload federation configuration](https://learn.microsoft.com/en-us/azure/aks/workload-identity-deploy-cluster)
- [User credential retrieval](https://learn.microsoft.com/en-us/azure/aks/control-kubeconfig-access)
- [Kubernetes access reviews](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)
- [PromQL filtering and aggregation](https://prometheus.io/docs/prometheus/latest/querying/operators/)
- [Managed Prometheus default metrics](https://learn.microsoft.com/en-us/azure/azure-monitor/containers/prometheus-metrics-scrape-default)
- [Federated credential CLI](https://learn.microsoft.com/en-us/cli/azure/identity/federated-credential?view=azure-cli-latest)
- [AKS cluster authorization](https://learn.microsoft.com/en-us/azure/aks/concepts-cluster-authorization)
- [AKS node pool rollback](https://learn.microsoft.com/en-us/azure/aks/roll-back-node-pool-version)

---

[← Previous · 083](083-aks-networking-load-balancing-and-storage.md) · [Chapter index](../README.md) · [Next · Chapter 085 — AKS Production Operations Project →](085-aks-production-operations-project.md)
