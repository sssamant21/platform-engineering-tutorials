# Chapter 089 — GKE Security, Workload Identity Federation, IAM, Monitoring and Upgrades

**Track:** Kubernetes Administration · **Part 18 — Google Kubernetes Engine**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** SRE, DBRE, GKE platform, cloud security and observability engineers  
**Prerequisites:** Chapters 061–070, 086–088; Google Cloud CLI, gke-gcloud-auth-plugin, kubectl, Windows PowerShell; approved staging project and GKE cluster

## 1. Production scenario and mission

A GKE application cannot read a Secret Manager secret after a deployment. Its Kubernetes service account is configured for Workload Identity Federation, but the IAM principal binding does not match the workload namespace. At the same time, a security audit identifies broad project-level roles, incomplete audit log ownership and an approaching GKE release-channel upgrade. An admission webhook and a PodDisruptionBudget could block node replacement.

**Mission:** audit human and workload identities, verify secrets access and Pod security, establish observability and audit controls, and design safe GKE upgrade and incident recovery procedures.

**Safety:** IAM grants, service account impersonation, security policy, cluster upgrades and node maintenance are sensitive changes. Use read-only discovery first; perform mutations only in an approved staging project with change approval, rollback planning and emergency access preserved.

### Learning outcomes

1. Distinguish Google Cloud IAM from Kubernetes RBAC.
2. Explain GKE authentication through gke-gcloud-auth-plugin.
3. Use Workload Identity Federation for GKE instead of long-lived service account keys.
4. Audit Secret Manager and CSI secret delivery patterns.
5. Review Pod Security Admission, network policies and image security.
6. Validate Cloud Audit Logs, Cloud Logging and Cloud Monitoring.
7. Establish Prometheus/managed metrics and actionable alerts.
8. Assess release channels, maintenance windows and upgrade compatibility.
9. Diagnose authorization, admission and upgrade failures.
10. Deliver a security and upgrade readiness acceptance report.

## 2. Security and observability architecture

| Question | Decision path | Evidence |
|---|---|---|
| Can the operator list Pods? | The kubeconfig selects the endpoint. The GKE auth plugin supplies credentials. GKE can authorize Kubernetes requests through RBAC or IAM. | Actual subject, verb, resource, namespace and authorization decision |
| Can a Deployment create a replacement Pod? | The controller submits a new request. Admission can reject it even when the Deployment was accepted. | ReplicaSet events, policy decision and webhook health |
| Can the Pod read a secret version? | The workload obtains short-lived credentials through the GKE metadata server. Secret Manager checks the effective principal against the resource policy and applicable controls. | Live Pod identity, resource project, permission and audit event |
| Is the service healthy? | Metrics quantify impact. Request and audit logs help explain individual failures. | SLO window, telemetry freshness, correlated timestamps and incident owner |

Cluster discovery, Kubernetes API authorization and application access to Google APIs are separate tests. A Kubernetes Role cannot grant Secret Manager access. Anyone able to launch arbitrary Pods under a privileged ServiceAccount may inherit its cloud access. Review workload creation and modification rights alongside direct grants.

## 3. Lab 1 — Verify project, identity and cluster

Follow [Chapter 086](086-google-gke-architecture-control-plane-and-cluster-provisioning.md) sections 3, 4, 8 and 12 in a fresh PowerShell session with an approved existing private regional staging cluster. Skip provisioning. Retain the verified account, cluster ID, dedicated kubeconfig and wrappers. Reconfirm after interruptions. Keep raw identity and policy data in the restricted review environment. Record unavailable evidence as unverified.

```powershell
Confirm-Ch086Operator
$gke = Get-Ch086Cluster
$auto = $gke.autopilot.enabled -eq $true
$apis = Invoke-Ch086Kube api-resources -o name
$gke | Select-Object -Property @('name','location','currentMasterVersion','releaseChannel','workloadIdentityConfig','securityPostureConfig') | ConvertTo-Json -Depth 6
```

**Stop** if Google Cloud project, active principal or kubeconfig context is not the approved staging target.

**Expected:** identity, GKE version, release channel and Workload Identity Federation configuration recorded.

## 4. Lab 2 — Audit Google Cloud IAM and Kubernetes RBAC

```powershell
Invoke-Ch086Cloud projects get-iam-policy $project '--format=table(bindings.role,bindings.condition.title)' '--flatten=bindings[]'
Invoke-Ch086Kube get clusterroles
Invoke-Ch086Kube get clusterrolebindings
Invoke-Ch086Kube get roles -A
Invoke-Ch086Kube get rolebindings -A
```

This summary lists direct project roles. In the approved IAM review interface expand the relevant members, nested groups, inherited grants, conditions, resource policies and denies. For each Kubernetes binding, follow roleRef to its rules and check subjects and namespace. Include wildcard permissions, impersonation, bind, escalate, Pod creation, exec and access to logs. Secret list and watch permissions can expose values.

### Access review

- Group-based access where possible.
- Least-privilege IAM roles and minimal project-level grants.
- Namespace-scoped Kubernetes roles for application teams.
- Controlled cluster-admin and break-glass access.
- Separate CI deploy permissions from human administration.
- Periodic review of dormant principals and service accounts.
- Cloud Audit Logs for elevated changes.

**Expected:** principal, role, scope, justification, owner and review date matrix.

## 5. Lab 3 — Namespace-scoped RBAC test

Optional staging exercise. Require an unused namespace with exclusive ownership and no pre-existing cloud grants to this namespace or account. Verify impersonation approval for the subject and groups before testing. Create the namespace separately because a server dry run cannot persist it for subsequent objects. Save `ch089-rbac.yaml`.

```yaml
apiVersion: v1
kind: ServiceAccount
automountServiceAccountToken: false
metadata:
  name: pod-reader
  namespace: ch089
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: pod-reader
  namespace: ch089
rules:
  - apiGroups: [""]
    resources: ["pods"]
    verbs: ["get", "list", "watch"]
  - apiGroups: [""]
    resources: ["pods/log"]
    verbs: ["get"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: pod-reader
  namespace: ch089
subjects:
  - kind: ServiceAccount
    name: pod-reader
    namespace: ch089
roleRef:
  kind: Role
  name: pod-reader
  apiGroup: rbac.authorization.k8s.io
```

```powershell
Confirm-Ch086Operator
$nsUid = Invoke-Ch086Kube create namespace ch089 -o 'jsonpath={.metadata.uid}'
$objects = @('rolebinding/pod-reader','role/pod-reader','serviceaccount/pod-reader')
$ids = @{}
function Confirm-Ch089Lab {
    Confirm-Ch086Operator
    $current = Invoke-Ch086Kube get namespace ch089 -o 'jsonpath={.metadata.uid}'
    if (!$nsUid -or $current -cne $nsUid) { throw 'Namespace changed' }
}
Confirm-Ch089Lab
Invoke-Ch086Kube -n ch089 create '--dry-run=server' -f '.\ch089-rbac.yaml'
$records = Invoke-Ch086Kube -n ch089 create -f '.\ch089-rbac.yaml' -o 'go-template={{.kind}}/{{.metadata.name}}={{.metadata.uid}};'
$seen = @{}
foreach ($entry in (($records -join '') -split ';')) {
    if (!$entry) { continue }
    $key, $value = $entry -split '=', 2
    $key = $key.ToLowerInvariant()
    if (!$value -or $key -notin $objects -or $seen.ContainsKey($key)) { throw 'Unexpected creation record' }
    $seen[$key] = $value
}
if ($seen.Count -ne $objects.Count) { throw 'Incomplete creation evidence. Inspect partial setup.' }
foreach ($key in $objects) { $ids[$key] = $seen[$key] }

function Test-Ch089Access($verb,$resource,$ns,$expected) {
    Confirm-Ch089Lab
    $PSNativeCommandUseErrorActionPreference = $false
    $who = @('--as=system:serviceaccount:ch089:pod-reader',
             '--as-group=system:serviceaccounts','--as-group=system:serviceaccounts:ch089',
             '--as-group=system:authenticated')
    $extra = @()
    $targetResource = $resource
    if ($resource -in 'pods/log','pods/exec') {
        $targetResource = 'pods'
        $extra = @("--subresource=$($resource.Split('/')[1])")
    }
    $result = kubectl --kubeconfig $kube --context $ctx auth can-i $verb $targetResource -n $ns @who @extra
    $code = $LASTEXITCODE
    if (@($result).Count -ne 1) { throw 'No reliable access decision' }
    if (!(($code -eq 0 -and $result -ceq 'yes') -or ($code -eq 1 -and $result -cmatch '^no( - .+)?$'))) {
        throw 'Check impersonation and access review errors'
    }
    if ($code -eq 1) { $result = 'no' }
    "$ns $verb $resource $result"
    if ($result -cne $expected) { throw 'Unexpected effective permission' }
}
Test-Ch089Access get pods ch089 yes
Test-Ch089Access list pods ch089 yes
Test-Ch089Access watch pods ch089 yes
Test-Ch089Access get pods/log ch089 yes
Test-Ch089Access get secrets ch089 no
Test-Ch089Access list secrets ch089 no
Test-Ch089Access watch secrets ch089 no
Test-Ch089Access get pods/exec ch089 no
Test-Ch089Access create pods/exec ch089 no
Test-Ch089Access create pods ch089 no
Test-Ch089Access get pods default no
foreach ($obj in $objects) {
    $uid = Invoke-Ch086Kube -n ch089 get $obj -o 'jsonpath={.metadata.uid}'
    if (!$uid -or $uid -cne $ids[$obj]) { throw 'Identity changed during authorization review' }
}
```

The explicit kubectl invocation preserves the expected nonzero exit for a negative decision. A Forbidden error on impersonation or access review is inconclusive. Stop and record Not run for untested cases. Investigate unexpected grants through other bindings before proceeding. Both get and create on pods/exec and get, list and watch on Secrets must be denied. No Secret is fetched. A successful check covers authorization only. Pod logs can contain sensitive data, so omit the log rule if unnecessary and change the expected log decision to no.
## 6. Lab 4 — Workload Identity Federation for GKE

Workload Identity Federation for GKE enables Kubernetes workloads to access supported Google Cloud APIs using short-lived credentials. In a direct principal binding pattern, IAM grants target a Kubernetes service account identity from the workload identity pool. In a service account impersonation pattern, the Kubernetes principal is permitted to impersonate a Google Cloud service account.

Use an existing approved application Pod, separate from the RBAC exercise.

```powershell
Confirm-Ch086Operator
$appNs = Read-Host 'Approved workload namespace'
$podName = Read-Host 'Running application Pod name'
if ($appNs -cnotmatch '^[a-z0-9][a-z0-9-]*$' -or $podName -cnotmatch '^[a-z0-9][a-z0-9.-]*$') { throw 'Check names' }
$ksa = Invoke-Ch086Kube -n $appNs get pod $podName -o 'jsonpath={.spec.serviceAccountName}'
$pool = $gke.workloadIdentityConfig.workloadPool
$number = Invoke-Ch086Cloud projects describe $project '--format=value(projectNumber)'
if (!$ksa -or $pool -cne "$project.svc.id.goog" -or $number -notmatch '^[0-9]+$') { throw 'Verify workload identity' }
$principal = "principal://iam.googleapis.com/projects/$number/locations/global/workloadIdentityPools/$pool/subject/ns/$appNs/sa/$ksa"
$principal
Invoke-Ch086Kube -n $appNs get serviceaccount $ksa -o 'jsonpath={.metadata.annotations.iam\.gke\.io/gcp-service-account}'
if (!$auto) {
    $nodeName = Invoke-Ch086Kube -n $appNs get pod $podName -o 'jsonpath={.spec.nodeName}'
    if (!$nodeName) { throw 'Pod not assigned' }
    $poolName = Invoke-Ch086Kube get node $nodeName -o 'jsonpath={.metadata.labels.cloud\.google\.com/gke-nodepool}'
    if (!$poolName) { throw 'Check node pool' }
    Invoke-Ch086Cloud container node-pools describe $poolName --cluster $cluster --location $region '--format=value(config.workloadMetadataConfig.mode)'
}
```

Autopilot enables federation by default. On Standard verify GKE_METADATA for the actual pool. Check host networking and credential overrides if the observed identity differs. A configured cluster pool alone cannot prove which credentials the SDK used.

| Pattern | Compare with effective IAM |
|---|---|
| Direct access | Match the computed principal to a secret-level roles/secretmanager.secretAccessor grant or its approved equivalent. No IAM service account annotation is required. |
| Linked IAM service account | Verify the annotation, roles/iam.workloadIdentityUser on that IAM service account for serviceAccount:PROJECT_ID.svc.id.goog[NAMESPACE/KSA], and secret access for the IAM service account. |

Use the cluster project's **number** in the principal path and its **ID** in the pool, even when the secret belongs to another project. Name-based identities can coincide across clusters in the same pool. Check who can create Pods in matching namespaces on every trusted cluster. Use conditions or separate trust boundaries where isolation is required.

### Review gates

1. Cluster workload identity pool is correct.
2. Namespace and Kubernetes service account are stable and owned.
3. IAM binding principal matches namespace and service account.
4. Resource access is scoped to the minimum required secret or bucket.
5. No JSON service account key is embedded in Pods.
6. Audit events and token access errors can be investigated.
7. Network egress to required Google APIs is supported.

**Expected:** workload-to-principal-to-resource map and explicit negative access tests.

## 7. Lab 5 — Secret Manager and secrets delivery

Reuse the application namespace from section 6. Avoid listing Kubernetes Secrets, even with a summary output format.

```powershell
Invoke-Ch086Kube get csidrivers
if ($apis -contains 'secretproviderclasses.secrets-store.csi.x-k8s.io') {
    Invoke-Ch086Kube -n $appNs get secretproviderclasses.secrets-store.csi.x-k8s.io -o name
} else { 'SecretProviderClass unavailable in discovery' }
```

**Do not print secret values** in terminal output, CI logs or the tutorial evidence package. SecretProviderClass CRDs may not be installed; record Not installed if absent.

An SDK calls Secret Manager directly. The managed GKE add-on uses secrets-store-gke.csi.k8s.io and a SecretProviderClass in the Pod namespace. Check the selected version, mount path and Pod events. A mounted file, a synchronized Kubernetes Secret and an environment variable have different update behavior. Confirm the application reopens the file or restarts as required. A pinned version stays pinned until the reference changes.

**Controlled verification.** Have the application owner use the real workload credential path with two enabled synthetic secret versions in the same approved project. Expect success on the permitted fixture and a permission denial on the restricted one. Use an existing in-process check that discards payloads and reports only status, version identifier and time. Correlate the principal and permission with audit evidence. A missing version, timeout or operator CLI success cannot establish workload authorization. Stop on unexpected access. Skip if fixtures or safe diagnostics are unavailable.

### Secrets acceptance

- Secret Manager IAM is resource-scoped.
- Rotation owner and interval documented.
- Application reload/restart behavior defined.
- Workload Identity Federation access verified.
- Secret values excluded from Git, logs and tickets.
- Audit and recovery procedures documented.
- Private networking and Google API access tested.

## 8. Lab 6 — Pod security and admission governance

```powershell
Invoke-Ch086Kube get namespaces --show-labels
Invoke-Ch086Kube get validatingwebhookconfigurations
Invoke-Ch086Kube get mutatingwebhookconfigurations
Invoke-Ch086Kube get networkpolicies -A
Invoke-Ch086Cloud container clusters describe $cluster --location $region '--format=yaml(securityPostureConfig,networkPolicy,networkConfig.datapathProvider)'
```

Compare namespace enforce, audit and warn labels and their versions with cluster defaults and exemptions. Check webhook selectors, failurePolicy, timeout, CA trust and available endpoints. Dry-run a reviewed compliant Pod and a policy-specific negative fixture in staging with server-side dry run where supported. Require the intended policy reason. A webhook outage or authorization error leaves enforcement unverified.

### Pod security review

1. Pod Security Admission or approved policy engine.
2. Run-as-non-root and restricted Linux capabilities.
3. No unnecessary privileged or hostPath access.
4. Seccomp and filesystem restrictions where supported.
5. Trusted images and vulnerability scanning.
6. NetworkPolicy enforced by active GKE dataplane.
7. Admission webhook health and certificate expiry monitored.
8. Autopilot-specific workload restrictions accounted for.

**Expected:** prioritized security findings with remediation owners and dates.

## 9. Lab 7 — Cloud Audit Logs and security events

Use Logs Explorer with a narrow UTC incident window. Replace placeholders with verified values. In the cluster project, start with Kubernetes API audit activity.

```text
resource.type="k8s_cluster"
resource.labels.cluster_name="CLUSTER_NAME"
resource.labels.location="REGION"
protoPayload.serviceName="k8s.io"
log_id("cloudaudit.googleapis.com/activity")
```

For cluster management operations separately query protoPayload.serviceName="container.googleapis.com" in the project and inspect the target resource. For the synthetic test, switch to the secret's project and query the specific version access method.

```text
protoPayload.serviceName="secretmanager.googleapis.com"
protoPayload.methodName="google.cloud.secretmanager.v1.SecretManagerService.AccessSecretVersion"
protoPayload.resourceName:"/secrets/FIXTURE_NAME/"
```

Admin Activity is always generated for covered administrative writes. AccessSecretVersion is a Data Read event. Verify Data Access configuration, exemptions and private log permissions before testing. Compare the timestamp, principalSubject or principalEmail, method, authorization outcome and status. Check for denied events separately. Do not export payloads or full logs.

Log availability depends on permissions, enabled categories, exclusions, retention and organization policies. Do not treat a query returning no entries as proof that logging is disabled.

### Audit acceptance

- Admin Activity and required Data Access audit coverage.
- Kubernetes API activity and GKE control-plane events as configured.
- IAM policy change visibility and alert routing.
- Retention, access controls and export destinations.
- Sensitive-data minimization and cost governance.
- Security incident response ownership.

## 10. Lab 8 — Cloud Monitoring and SLO baselines

```powershell
$gke.loggingConfig | ConvertTo-Json -Depth 6
$gke.monitoringConfig | ConvertTo-Json -Depth 6
Invoke-Ch086Kube get nodes
Invoke-Ch086Kube get pods -A '--field-selector=status.phase=Pending'
Invoke-Ch086Kube get events -A '--sort-by=.metadata.creationTimestamp'
if ($apis -contains 'nodes.metrics.k8s.io') { Invoke-Ch086Kube top nodes }
```

`kubectl top` requires a metrics pipeline. If unavailable, inspect Cloud Monitoring or the approved Prometheus source.

For a 99.9% request success objective over 30 days, 1,000,000 eligible requests allow 1,000 failures. A recent window with 30 failures in 10,000 requests burns budget at 0.003 / 0.001 = 3 times the target rate. Define eligible requests, minimum traffic and missing-data behavior before paging. CPU snapshots alone cannot measure availability.

### SLI baseline

| Domain | Signal | Owner |
|---|---|---|
| Application | 5xx rate, latency, availability | Application/SRE |
| Nodes | Ready, pressure, CPU/memory | Platform |
| Scheduling | Pending Pods and unschedulable duration | Platform |
| Network | DNS, ingress/backend health | Network |
| Storage | PVC Pending, CSI errors | DBRE |
| Security | IAM changes, auth failures | Security |
| Cost | Nodes, disks, logging and egress | FinOps |

**Expected:** monitoring coverage and alert owner for every critical failure domain.

## 11. Lab 9 — Managed Service for Prometheus and alert acceptance

### Example PromQL

Assume a single authoritative upstream kube-state-metrics scrape per target with the labels shown. Check the managed package inventory first. The GKE managed kube-state metrics list includes the Pod phase gauge. Verify a separate source for the restart counter and node condition gauge before relying on those panels. Inspect raw samples, verify the monitoring scope and exclude duplicate scrapes.

```promql
sum by (project_id, location, cluster, namespace) (
  kube_pod_status_phase{phase="Pending"} == bool 1
)
```

```promql
sum by (project_id, location, cluster, namespace) (
  increase(kube_pod_container_status_restarts_total[15m])
)
```

```promql
max by (project_id, location, cluster, node) (
  kube_node_status_condition{condition="Ready",status="true"} == bool 0
) == 1
```

The first query counts current Pending Pods. A sustained count can reflect different Pods over time. The second estimates restart increases per counter before summing, allowing for resets. For the third, a Ready=true gauge of zero becomes one for a non-ready node, including Unknown. The final comparison filters out healthy nodes. A filtering comparison alone would retain the original zero value. With two healthy nodes and one non-ready node expect one result valued 1. Missing samples produce no result for the missing node. Alert independently on collection failure and compare observed nodes with inventory.

### Alert quality criteria

- Every page links to an actionable runbook.
- Customer-impacting SLO burn is prioritized.
- Limit maintenance silences to affected resources with an expiry. Keep customer impact alerts active.
- IAM and policy change alerts reach security owners.
- Synthetic checks validate external client experience.
- Alert tests are documented and non-disruptive.

## 12. Lab 10 — GKE release channels and upgrade compatibility

```powershell
Confirm-Ch086Operator
Invoke-Ch086Cloud container clusters describe $cluster --location $region '--format=yaml(currentMasterVersion,releaseChannel,maintenancePolicy,autopilot)'
Invoke-Ch086Cloud container clusters get-upgrade-info $cluster --location $region
if (!$auto) {
    Invoke-Ch086Cloud container node-pools list --cluster $cluster --location $region '--format=table(name,version,management.autoUpgrade,upgradeSettings.strategy)'
}
Invoke-Ch086Kube get apiservices
Invoke-Ch086Kube get crds
Invoke-Ch086Kube get pdb -A
Invoke-Ch086Cloud container operations list --location $region '--format=table(name,operationType,targetLink,status,startTime)' '--limit=20'
```

If the installed gcloud version does not support `get-upgrade-info`, consult the supported upgrade command/reference and record the tool limitation. Autopilot does not expose node pools for customer administration in the same way as Standard.

Match the operation target to this cluster. Check upgrade insights, target release notes, API removal schedules and actual client requests over a representative interval including infrequent jobs. Listing CRDs and APIService objects cannot reveal all deprecated callers. Test rendered manifests and controllers on a matching target-version staging cluster. Review conversion webhooks and stored versions before retiring an API.

### Upgrade readiness worksheet

```text
Current and target GKE version:
Release channel:
Maintenance exclusions/window:
Deprecated Kubernetes APIs:
Admission webhook/CRD compatibility:
Dataplane and NetworkPolicy:
Persistent Disk/Filestore CSI:
Ingress/Gateway controller:
Observability agents:
PDB and node surge/blue-green capacity:
Quotas and Pod IP headroom:
Application/database validation owners:
Backup and recovery readiness:
```

**Expected:** documented blockers before any version change.

## 13. Lab 11 — Standard and Autopilot upgrade planning

### Standard

- Review control-plane and node pool upgrade paths.
- Confirm node auto-upgrade policy and release channel.
- Validate surge/blue-green capacity where supported.
- Inspect PDBs, StatefulSets and disk topology.
- Verify node image, admission and CNI/CSI compatibility.
- Run staged application acceptance tests.

### Autopilot

- Understand platform-managed node lifecycle.
- Verify workload admission and resource compatibility.
- Review maintenance exclusions and release channel.
- Test application behavior during voluntary disruptions.
- Preserve SLO monitoring and data protection.

### Drain rehearsal on paper

With three desired replicas, minAvailable of two and three healthy replicas, one voluntary eviction is normally available. If one replica is already unready, none remain available for eviction. Inspect observedGeneration, desiredHealthy, currentHealthy and disruptionsAllowed, plus overlapping selectors and pending evictions. A PDB cannot guarantee quorum or prevent an involuntary outage.

During a GKE surge upgrade, draining respects the PDB and termination grace period for up to one hour before remaining Pods can be forcibly evicted. Check the actual strategy for other timelines. For three upgrading zones with one surge node per zone, reserve up to three extra VMs and their IP blocks. Check per-zone availability and volume placement. Maintenance exclusions have limits and cannot indefinitely prevent required upgrades.

Before starting, verify restore evidence, quorum, replication lag, healthy admission endpoints and a named change owner. Compare a staging canary with baseline error rate and latency. If a gate fails, halt further operator-initiated waves, check the running operation's supported controls and escalate. Revert compatible workload changes or use a tested recovery environment.

**No upgrade is executed.** For an eligible two-step GKE minor upgrade, record both the binary and emulated versions. A return to the earlier minor is possible only during the supported interval after the binary step and before the emulated version advances. Node upgrades cannot exceed the emulated version. Verify target availability, release channel and current operation state before planning recovery. Keep an independent application recovery path.

## 14. Lab 12 — Identity and admission incident tabletop

**Scenario:** a deployment loses Secret Manager access after migration to a new namespace. An admission webhook then rejects replacement Pods, while a GKE node upgrade waits for a restrictive PDB.

Namespaces cannot be renamed in place. Compare the old and new subject paths. A failed admission request can leave no new Pod, so check ReplicaSet events before attributing every symptom to the running application. Recover admission and readiness before reevaluating disruption allowance. Avoid blanket webhook bypasses and project-wide grants.

### Response

1. Freeze further changes and declare incident ownership.
2. Verify Google Cloud project and kubeconfig identity.
3. Inspect Workload Identity Federation principal bindings.
4. Confirm Secret Manager IAM scope and API connectivity.
5. Review webhook health, TLS and API compatibility.
6. Check PDB `disruptionsAllowed` and Ready replicas.
7. Capture Cloud Audit Logs and Kubernetes Events.
8. Apply only approved reversible remediations.
9. Validate application SLIs and secret access.
10. Record RCA, contributing factors and preventive actions.

**Expected:** fault isolation across IAM, admission and disruption constraints.

## 15. Lab 13 — Security, monitoring and upgrade acceptance

### Evidence package

For each check record UTC time, sanitized evidence location, expected and observed outcome, reviewer and unresolved blocker. Separate design review from execution. An untested required control keeps the release decision open.

```text
Project, region/zone and cluster:
Standard or Autopilot:
Google Cloud IAM principal matrix:
Kubernetes RBAC ownership:
Workload identity pool and bindings:
Secret Manager rotation and access:
Pod security and network policy findings:
Audit log destinations/retention:
Cloud Monitoring dashboards and SLOs:
Alert routing and runbook links:
Current/target Kubernetes version:
Release channel and maintenance policy:
Deprecated API and webhook assessment:
PDB/surge/quota/IP capacity:
Application and DB validation owners:
Recovery and rollback limitations:
Security/platform reviewer:
Overall outcome: Pass / Fail / Not run
```

## 16. Production troubleshooting runbooks

### A. kubectl authentication or authorization denied

1. Confirm `gcloud auth list` and active project.
2. Check gke-gcloud-auth-plugin and kubeconfig context.
3. Trace a 401 to credential validation and a 403 to authorization or admission using the response reason. Separate endpoint reachability and TLS errors first.
4. Inspect IAM permissions and Kubernetes RBAC.
5. Review audit logs and organization policy.
6. Use approved emergency access only when necessary.

### B. Workload cannot access Secret Manager

1. Identify Kubernetes service account and namespace.
2. Check workload identity pool and principal binding.
3. Confirm secret-level IAM permissions.
4. Verify Google API connectivity and DNS.
5. Check the SDK credential source and metadata server reachability without logging tokens. Distinguish a denied permission from an absent or disabled version.
6. Validate restored access without exposing secret values.

### C. Upgrade stalled

1. Inspect GKE operations and version state.
2. Review PDBs, admission webhooks and deprecated APIs.
3. Check node quota, IP capacity and zone placement.
4. Inspect CNI/CSI/ingress compatibility.
5. Pause additional changes and escalate under change control.
6. Validate application and data integrity after remediation.

## 17. Troubleshooting matrix

| Symptom | Likely cause | Investigation |
|---|---|---|
| kubectl Unauthorized | Auth plugin/token | gcloud and kubeconfig |
| kubectl Forbidden | IAM/RBAC | Role bindings |
| Secret Manager denied | Workload federation/IAM | Principal binding |
| Secret mount failure | CSI/API/network | Provider logs |
| Pod rejected | Admission policy/webhook | Webhook status |
| Audit logs missing | Routing/exclusions/permissions | Cloud Logging |
| Metrics missing | Collection, label or scope mismatch | Raw series, scrape health, project and cluster |
| Upgrade delayed | Eviction budget or unavailable replacements | GKE operation, drain duration and readiness |
| Node replacement slow | Quota/surge/topology | Node pool status |
| Cost spike | Logs/nodes/metrics | Billing reports |

## 18. Cost and governance

```text
Cloud Logging ingestion and retention:
Cloud Monitoring and Prometheus metrics:
Secret Manager operations:
Security scanning and posture:
Node upgrade surge capacity:
GKE staging environment:
Backup and DR:
Network egress and private access:
Budget owner and alert:
```

Estimate daily log volume from event count and mean bytes per event. For example, two million events at 500 bytes each yield 1 GB of raw data before overhead. Check actual ingestion, retention and export billing separately. Review high-cardinality metric labels and temporary upgrade capacity with FinOps. Preserve mandatory audit coverage.

## 19. Cleanup and acceptance checklist

Only after a successful section 5 setup, inspect the three objects and verify that no workload depends on them. Use the original exclusive session with disposal approval. Stop on partial creation, changed rules, unexpected objects or concurrent edits. UID checks cannot prevent a simultaneous replacement. Reconcile uncertain inventory with the owner.

```powershell
Confirm-Ch089Lab
Invoke-Ch086Kube -n ch089 get 'serviceaccounts,roles,rolebindings,pods'
Invoke-Ch086Kube -n ch089 get rolebinding/pod-reader role/pod-reader serviceaccount/pod-reader -o yaml
```

After review, remove the binding first.

```powershell
if ((Read-Host 'Enter approved namespace UID') -cne $nsUid) { throw 'Cancelled' }
foreach ($obj in $objects) {
    Confirm-Ch089Lab
    $uid = Invoke-Ch086Kube -n ch089 get $obj -o 'jsonpath={.metadata.uid}'
    if (!$uid -or $uid -cne $ids[$obj]) { throw 'Object changed' }
    Invoke-Ch086Kube -n ch089 delete $obj '--timeout=90s'
}
Invoke-Ch086Kube -n ch089 get 'serviceaccounts,roles,rolebindings'
```

Confirm the three named objects are absent. Leave namespace retirement to its owner after complete inventory. Retire the dedicated kubeconfig under workstation policy. Preserve shared IAM, secrets, monitoring and audit evidence.

### Acceptance

- [ ] Project, principal, cluster and context verified.
- [ ] Google Cloud IAM and Kubernetes RBAC matrix documented.
- [ ] Namespace RBAC test completed or marked Not run.
- [ ] Workload Identity Federation reviewed.
- [ ] Secret Manager access and rotation controls assessed.
- [ ] Pod security, admission and network policy reviewed.
- [ ] Cloud Audit Logs and retention verified.
- [ ] Cloud Monitoring, Prometheus and SLO alerts assessed.
- [ ] Release channel and upgrade compatibility documented.
- [ ] Standard/Autopilot maintenance responsibilities understood.
- [ ] Identity/admission incident tabletop completed.
- [ ] Cost, security and on-call ownership recorded.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Status:** Draft — runtime validation and independent technical review pending.

## 20. References

- [GKE Authentication](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/cluster-access-for-kubectl)
- [GKE Workload Identity Federation](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity)
- [GKE Security Overview](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/security-overview)
- [GKE Security Posture](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/about-security-posture-dashboard)
- [Secret Manager](https://docs.cloud.google.com/secret-manager/docs/overview)
- [Cloud Audit Logs](https://docs.cloud.google.com/logging/docs/audit)
- [GKE Logging](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/about-logs)
- [GKE Monitoring](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/configure-metrics)
- [Managed Service for Prometheus](https://docs.cloud.google.com/stackdriver/docs/managed-prometheus)
- [GKE Release Channels](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/release-channels)
- [GKE Upgrades](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/cluster-upgrades)
- [Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [Configure workload identity](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/workload-identity)
- [Secret Manager managed CSI component](https://docs.cloud.google.com/secret-manager/docs/secret-manager-managed-csi-component)
- [GKE kube-state metrics inventory](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/kube-state-metrics)
- [Cluster upgrade information](https://docs.cloud.google.com/sdk/gcloud/reference/container/clusters/get-upgrade-info)
- [GKE IAM policies](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/iam)
- [Upgrade a cluster](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/upgrading-a-cluster)
- [GKE audit logging](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/audit-logging)
- [Secret Manager audit methods](https://docs.cloud.google.com/secret-manager/docs/audit-logging)
- [Node pool upgrade strategies](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/node-pool-upgrade-strategies)
- [PromQL comparison operators](https://prometheus.io/docs/prometheus/latest/querying/operators/)
- [kubectl auth can-i](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)

---

[← Previous · 088](088-gke-networking-vpc-native-clusters-load-balancing-and-storage.md) · [Chapter index](../README.md) · [Next · Chapter 090 — GKE Production Administration, Troubleshooting and Recovery Project →](090-gke-production-administration-troubleshooting-and-recovery-project.md)
