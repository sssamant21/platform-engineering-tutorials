# Chapter 079 — EKS Security, Identity, Monitoring and Upgrades

**Track:** Kubernetes Administration · **Part 16 — Amazon EKS Administration**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes platform engineers, cloud security and observability teams  
**Prerequisites:** Chapters 061–070 and 076–078; AWS CLI v2, kubectl, PowerShell; approved EKS staging environment; approved AWS and Kubernetes inventory access including CloudTrail. Sections 6 and 18 require separate staging write and impersonation permissions

## 1. Production scenario and mission

An EKS cluster hosts APIs and stateful services. A platform audit finds overly broad Kubernetes privileges, several applications sharing node IAM permissions, disabled control-plane audit logging, missing alerts for node health, and a Kubernetes version approaching the end of its standard support window. The team must strengthen identity and monitoring before scheduling a safe upgrade.

**Mission:** inventory and harden EKS security controls, establish reliable production observability, and prepare an upgrade plan with compatibility, validation and rollback gates.

**Safety boundary:** This chapter is staging-first. IAM policy changes, access entry updates, log configuration, add-on upgrades, node replacement and control-plane version upgrades require approved change windows. Never remove the only working cluster administrator or assume that an EKS control-plane version can be downgraded.

### Learning outcomes

1. Separate AWS IAM, EKS authentication, Kubernetes authorization and workload identity.
2. Audit EKS access entries, access policies and legacy `aws-auth` integration.
3. Design namespace-scoped RBAC and break-glass access.
4. Compare EKS Pod Identity and IAM Roles for Service Accounts (IRSA).
5. Assess workload security controls, secrets encryption and network isolation.
6. Review delivery and interpret EKS control-plane logs and AWS audit signals.
7. Establish CloudWatch, Prometheus and Grafana monitoring with actionable alerts.
8. Assess EKS version support, add-on compatibility and node lifecycle.
9. Build safe control-plane, node and add-on upgrade procedures.
10. Validate incident response, rollback constraints and operational acceptance.

## 2. Security and observability architecture

| Question | Decision or signal | Evidence |
|---|---|---|
| Can this operator reach the API? | Network path, token and EKS identity mapping | Endpoint, STS principal, authenticator logs |
| Can this identity read Pods? | Kubernetes RBAC or EKS access policy | Specific access review and audit record |
| Can this Pod read an S3 object? | Workload AWS credentials and effective IAM authorization | Role session, resource policy and configured CloudTrail data events |
| Is a deployment healthy? | Kubernetes state and actual customer requests | kube-state-metrics, application SLIs and synthetic checks |

CloudWatch Logs can receive control-plane logs. For alerting, configure a matching metric filter and alarm or a separate log alert pipeline. Grafana displays data from configured sources. Neither dashboard presence nor log group existence proves delivery.

EKS authentication and Kubernetes authorization are related but distinct. An AWS IAM permission to call `eks:DescribeCluster` does not automatically grant permission to read Kubernetes Secrets. A workload IAM role authorizes AWS API calls; Kubernetes RBAC authorizes Kubernetes API operations.

## 3. Lab 1 — Verify identity, cluster and change boundary

Use a private workstation directory and a fresh PowerShell session with an approved profile. Check the exact STS session ARN against your approved role and session before proceeding. Clear conflicting credential overrides first. The only local write here is a new kubeconfig. Compare the Kubernetes username and groups with the expected mapping. Stop on any unexpected identity, command failure or missing prerequisite. Keep session identifiers and inventory private.

```powershell
$ErrorActionPreference = 'Stop'
$awsProfile = Read-Host 'Approved staging AWS profile'
$region = Read-Host 'Approved AWS Region'
$expectedAccount = Read-Host 'Approved 12-digit account'
$cluster = Read-Host 'Staging cluster name'
$expectedArn = Read-Host 'Cluster ARN from change record'
if (!$awsProfile -or !$region -or !$cluster -or !$expectedArn -or $expectedAccount -notmatch '^[0-9]{12}$') { throw 'Check inputs' }
function Invoke-Ch079Aws {
    aws @args --profile $awsProfile --region $region --no-cli-pager --output json
    if ($LASTEXITCODE -ne 0) { throw 'AWS request failed' }
}
function Confirm-Ch079Target {
    $caller = Invoke-Ch079Aws sts get-caller-identity | ConvertFrom-Json
    $info = Invoke-Ch079Aws eks describe-cluster --name $cluster | ConvertFrom-Json
    if ($caller.Account -cne $expectedAccount -or $caller.Arn -cne $approvedCaller -or $info.cluster.arn -cne $expectedArn -or $info.cluster.status -ne 'ACTIVE') { throw 'Check identity and cluster' }
    if (!$kubeHash079 -or (Get-FileHash -LiteralPath $kube -Algorithm SHA256 -ErrorAction Stop).Hash -cne $kubeHash079 -or
        !$created079 -or $info.cluster.createdAt -ne $created079) { throw 'Cluster or kubeconfig changed' }
    $url = Invoke-Ch079Kube config view --minify -o 'jsonpath={.clusters[0].cluster.server}'
    if (!$url -or $url -cne $info.cluster.endpoint) { throw 'Wrong API endpoint' }
}
$approvedCaller = Read-Host 'Exact expected STS caller ARN for this session'
if (!$approvedCaller) { throw 'Verify current session' }
Invoke-Ch079Aws sts get-caller-identity
$kube = Join-Path $HOME ("ch079-" + [guid]::NewGuid().ToString() + ".yaml")
$ctx = 'ch079-staging'
Invoke-Ch079Aws eks update-kubeconfig --name $cluster --kubeconfig $kube --alias $ctx
$kubeHash079 = (Get-FileHash -LiteralPath $kube -Algorithm SHA256 -ErrorAction Stop).Hash
function Invoke-Ch079Kube {
    kubectl --kubeconfig $kube --context $ctx @args
    if ($LASTEXITCODE -ne 0) { throw 'kubectl failed' }
}
$eks = (Invoke-Ch079Aws eks describe-cluster --name $cluster | ConvertFrom-Json).cluster
$created079 = $eks.createdAt
Confirm-Ch079Target
$eks | Select-Object -Property @('arn','version','accessConfig','logging')
Invoke-Ch079Kube auth whoami
Invoke-Ch079Kube get nodes -o wide
```

**Stop:** account, cluster or Kubernetes context mismatch. The AWS CLI profile and kubeconfig exec-auth profile may differ; verify both. Do not run mutating commands in production as part of this tutorial.

**Expected:** recorded AWS principal, cluster identity, version and current logging configuration.

Keep the dedicated kubeconfig private and unchanged throughout this session. The checks compare the EKS creation timestamp and local file digest with the session baseline. They cannot authenticate the first download or detect a credential change outside the file. Reconfirm the approved Kubernetes identity with `kubectl auth whoami` using this file and context before writes.

## 4. Lab 2 — Inventory EKS access entries and authentication modes

```powershell
$mode = $eks.accessConfig.authenticationMode
if ($mode -notin @('API','API_AND_CONFIG_MAP','CONFIG_MAP')) { throw 'Unknown access mode' }
if ($mode -ne 'CONFIG_MAP') {
    $entries = Invoke-Ch079Aws eks list-access-entries --cluster-name $cluster | ConvertFrom-Json
    foreach ($principal in $entries.accessEntries) {
        $entry = Invoke-Ch079Aws eks describe-access-entry --cluster-name $cluster --principal-arn $principal | ConvertFrom-Json
        $entry.accessEntry | Select-Object -Property @('principalArn','type','kubernetesGroups')
        if ($entry.accessEntry.type -eq 'STANDARD') {
            Invoke-Ch079Aws eks list-associated-access-policies --cluster-name $cluster --principal-arn $principal
        }
    }
}
if ($mode -ne 'API') {
    Invoke-Ch079Kube -n kube-system get configmap aws-auth '--ignore-not-found' -o yaml
}
```

The legacy `aws-auth` ConfigMap may be absent or unused on access-entry-only clusters. Treat a NotFound response as a configuration fact, not proof of failed authentication.

### Authentication modes

- `CONFIG_MAP`: legacy authentication mapping.
- `API_AND_CONFIG_MAP`: both access entries and legacy mapping.
- `API`: EKS access-entry API authentication.

Migration to access entries is a separately approved change. Verify bootstrap creator access, access policies, node authentication, automation principals and break-glass roles before changing mode. Once access entries are enabled they cannot be disabled. Moving to API only permanently disables the ConfigMap method. In dual mode an access entry takes precedence for a duplicated IAM role. Inventory custom mappings individually. Verify a second administrator, node joins and CI access in separate sessions before retiring mappings.

## 5. Lab 3 — Audit Kubernetes authorization and least privilege

```powershell
Invoke-Ch079Kube get clusterrolebindings
Invoke-Ch079Kube get rolebindings -A
Invoke-Ch079Kube get roles -A
Invoke-Ch079Kube get clusterroles
```

Follow each binding to its role rules and record subject, namespace, verbs and resources. Include policy scopes from section 4. RBAC and EKS access policies can each grant access. An empty `kubectl auth can-i --list` result cannot exclude EKS policy grants. Test individual operations in the actual principal’s session. Impersonation tests Kubernetes authorization without the caller’s EKS policy grants.

### Review priorities

- Broad `cluster-admin` grants to routine users.
- Service accounts bound to cluster-wide privileges.
- Roles granting `secrets`, `pods/exec`, `impersonate` or workload mutation unnecessarily.
- Unused or stale access entries and IAM roles.
- Namespace isolation and privileged controller permissions.
- Break-glass credentials, audit trail and expiration process.

**Expected:** a least-privilege access matrix for human operators, deployment automation, controllers and application service accounts.

## 6. Lab 4 — Create namespace-scoped RBAC in staging

Optional. Use a dedicated staging namespace with no concurrent editors. The operator needs namespace creation, scoped object creation, read and deletion, authorization to grant and bind these rules, and permission to impersonate this service account. Skip if unavailable. Save only these three objects in `ch079-rbac.yaml`. Logs are excluded because they can contain sensitive data.

```yaml
apiVersion: v1
kind: ServiceAccount
automountServiceAccountToken: false
metadata:
  name: readonly
  namespace: ch079
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: pod-reader
  namespace: ch079
rules:
  - apiGroups: [""]
    resources: ["pods"]
    verbs: ["get", "list", "watch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: pod-reader
  namespace: ch079
subjects:
  - kind: ServiceAccount
    name: readonly
    namespace: ch079
roleRef:
  kind: Role
  name: pod-reader
  apiGroup: rbac.authorization.k8s.io
```

```powershell
Confirm-Ch079Target
$labUid = Invoke-Ch079Kube create namespace ch079 -o 'jsonpath={.metadata.uid}'
function Confirm-Ch079Lab {
    Confirm-Ch079Target
    $actual = Invoke-Ch079Kube get namespace ch079 -o 'jsonpath={.metadata.uid}'
    if (!$labUid -or $actual -cne $labUid) { throw 'Namespace ownership changed' }
}
Confirm-Ch079Lab
Invoke-Ch079Kube -n ch079 create '--dry-run=server' -f .\ch079-rbac.yaml
$records = Invoke-Ch079Kube -n ch079 create -f .\ch079-rbac.yaml -o 'go-template={{.kind}}/{{.metadata.name}}={{.metadata.uid}};'
$objects = @('serviceaccount/readonly','role/pod-reader','rolebinding/pod-reader')
$uids = @{}
$seen = @{}
foreach ($entry in (($records -join '') -split ';')) {
    if (!$entry) { continue }
    $key, $value = $entry -split '=', 2
    $key = $key.ToLowerInvariant() -replace '^persistentvolumeclaim/', 'pvc/'
    if (!$value -or $key -notin $objects -or $seen.ContainsKey($key)) { throw 'Unexpected creation record' }
    $seen[$key] = $value
}
if ($seen.Count -ne $objects.Count) { throw 'Incomplete creation evidence. Inspect partial setup.' }
foreach ($key in $objects) { $uids[$key] = $seen[$key] }
function Test-Ch079Permission($verb, $resource, $ns, $expected) {
    $PSNativeCommandUseErrorActionPreference = $false
    $identity = '--as=system:serviceaccount:ch079:readonly'
    $extra = @()
    if ($resource -in 'pods/log','pods/exec') {
        $extra = @("--subresource=$($resource.Split('/')[1])")
        $resource = 'pods'
    }
    $answer = kubectl --kubeconfig $kube --context $ctx auth can-i $verb $resource -n $ns $identity @extra
    $code = $LASTEXITCODE
    if (($expected -eq 'yes' -and $code -ne 0) -or ($expected -eq 'no' -and $code -ne 1) -or "$answer" -notmatch "^$expected(\s|$)") { throw "Unexpected result for $verb $resource in $ns" }
    "$verb $resource $extra in $ns returned $answer"
}
Test-Ch079Permission get pods ch079 yes
Test-Ch079Permission list pods ch079 yes
Test-Ch079Permission watch pods ch079 yes
Test-Ch079Permission get pods/log ch079 no
Test-Ch079Permission get pods/exec ch079 no
Test-Ch079Permission create pods/exec ch079 no
Test-Ch079Permission get secrets ch079 no
Test-Ch079Permission list secrets ch079 no
Test-Ch079Permission watch secrets ch079 no
Test-Ch079Permission delete deployments.apps ch079 no
Test-Ch079Permission get pods default no
```

**Expected outcome.** Pod get, list and watch in ch079 succeed. Reading Pod logs requires a separate grant and should fail here. Both get and create on pods/exec should be denied. Secret get, list and watch, Deployment deletion and Pod reads in default are denied. Impersonation checks require the caller to have permission to impersonate the test identity; a failed impersonation request leaves the test unverified. Unexpected allows may come from other bindings. Never adopt an existing namespace. If creation stops partway, record the created objects and have the owner reconcile them before cleanup.

## 7. Lab 5 — EKS Pod Identity versus IRSA

| Feature | EKS Pod Identity | IRSA |
|---|---|---|
| Trust model | EKS Pod Identity service principal and associations | Cluster OIDC issuer and service account subject |
| Association | EKS Pod Identity association API | IAM role annotation on service account |
| Credential delivery | Pod Identity Agent and credential endpoint | Web identity token and STS |
| Requirements | Supported cluster/platform, agent, IAM setup | IAM OIDC provider, role trust policy |
| Operational concern | Agent health and association lifecycle | OIDC issuer and trust policy correctness |

Both patterns avoid sharing broad node IAM permissions with applications. Do not attach administrator permissions to an application role.

```powershell
Invoke-Ch079Aws eks list-pod-identity-associations --cluster-name $cluster
Invoke-Ch079Kube -n kube-system get daemonset eks-pod-identity-agent '--ignore-not-found'
Invoke-Ch079Kube get serviceaccounts -A -o 'custom-columns=NS:.metadata.namespace,SA:.metadata.name,ROLE:.metadata.annotations.eks\.amazonaws\.com/role-arn'
```

If the Pod Identity Agent is absent, determine whether the cluster intentionally uses IRSA or another approved identity pattern. IRSA uses the cluster IAM OIDC provider. Check the exact service account subject and STS audience. For Pod Identity verify the cluster, namespace and service account association, the role trust for `pods.eks.amazonaws.com` and the node path to EKS Auth. Auto Mode supplies the agent capability. IRSA needs no agent.

Use supported SDKs and inspect credential provider order. Earlier static credentials may override workload identity. Restrict instance metadata access and minimize node role permissions. Host-network Pods retain metadata access. Confirm the effective role with a harmless identity check from an approved test workload, then test authorized and denied reads against synthetic fixtures. Never print credentials.

### Workload identity acceptance

1. Each workload has a dedicated Kubernetes service account.
2. IAM trust policy restricts authorized principals.
3. IAM permissions are scoped to required AWS actions/resources.
4. CloudTrail confirms the intended role is used.
5. A negative test proves unauthorized AWS actions are denied.
6. Credential rotation and role removal have an owner.

## 8. Lab 6 — Audit Secrets, encryption and Pod security

```powershell
Invoke-Ch079Kube get namespaces --show-labels
Invoke-Ch079Kube get serviceaccounts -A
Invoke-Ch079Kube get networkpolicies -A
Invoke-Ch079Kube get priorityclasses
Invoke-Ch079Aws eks describe-cluster --name $cluster --query 'cluster.encryptionConfig'
```

### Controls to evaluate

- Kubernetes Secret access restricted through RBAC.
- AWS KMS key policies and recovery access reviewed.
- External Secrets/Secrets Manager integration controlled.
- Pod Security Admission labels or equivalent admission policies.
- Non-root containers, read-only root filesystem and dropped capabilities.
- Image provenance, signed artifacts and vulnerability scanning.
- NetworkPolicy enforcement verified against actual CNI configuration.
- Admission controllers and workload identity dependencies monitored.

EKS 1.28 and newer use envelope encryption for all Kubernetes API data by default. An empty customer encryption configuration does not mean plaintext storage. Distinguish the AWS owned default key from a customer managed key. Verify key state, policy and recovery ownership without disabling a live key. Check EBS, EFS and application encryption separately. A principal able to create Pods may mount Secrets indirectly even without direct Secret read access.

**Expected:** a security baseline with evidence and remediation ownership, not just a checklist of enabled features.

## 9. Lab 7 — Inventory control-plane and AWS audit logging

EKS control-plane log types include `api`, `audit`, `authenticator`, `controllerManager` and `scheduler`.

```powershell
Invoke-Ch079Aws eks describe-cluster --name $cluster --query 'cluster.logging'
Invoke-Ch079Aws logs describe-log-groups --log-group-name-prefix "/aws/eks/$cluster/"
Invoke-Ch079Aws cloudtrail describe-trails
$group = "/aws/eks/$cluster/cluster"
if ($eks.logging.clusterLogging | Where-Object { $_.enabled -and $_.types -contains 'audit' }) {
    Invoke-Ch079Aws logs describe-log-streams --log-group-name $group --log-stream-name-prefix 'kube-apiserver-audit' --query 'logStreams[].{Stream:logStreamName,Last:lastEventTimestamp}'
}
```

Enabling additional control-plane logs can incur CloudWatch ingestion and retention charges. Review PII, sensitive audit data, retention, access controls and cost before a change.

For a proposed logging change allow up to five free addresses per cluster subnet. Verify delivery after the normal ingestion delay. Record UTC time and principal for a permitted Pod list, then locate the audit event by verb, resource, identity and response code in the restricted log viewer. Stream timestamps alone cannot prove that the request was captured. Use CloudTrail to correlate an approved EKS management action such as an access policy association. Check trail status, selectors and actual delivery. A trail inventory alone cannot establish coverage.

### Logging acceptance

- Audit and authenticator events are available where required.
- Log retention and encryption align with policy.
- CloudTrail captures AWS-side IAM/EKS changes.
- Logs can be correlated with application incidents.
- Alerts exist for privilege changes and authentication anomalies.
- No assumption that CloudTrail replaces Kubernetes audit logging.

## 10. Lab 8 — Build the EKS monitoring inventory

```powershell
Invoke-Ch079Kube get nodes
$metrics = Invoke-Ch079Kube get apiservice v1beta1.metrics.k8s.io '--ignore-not-found' -o name
if ($metrics) {
    Invoke-Ch079Kube top nodes
    Invoke-Ch079Kube top pods -A
}
Invoke-Ch079Kube -n kube-system get 'deployments,daemonsets'
Invoke-Ch079Kube get pods -A '--field-selector=status.phase=Pending'
Invoke-Ch079Kube get events -A '--sort-by=.metadata.creationTimestamp'
```

`kubectl top` needs a working resource metrics API, commonly supplied by Metrics Server. Registration alone does not guarantee availability. Collect utilization history separately. Events here are ordered by creation time, which may differ from the latest occurrence.

### Observability layers

| Layer | Signals | Typical source |
|---|---|---|
| Control plane | API errors, audit, scheduler/controller activity | EKS control-plane logs |
| Nodes | CPU, memory, filesystem, Ready, pressure | kubelet, node exporter, CloudWatch |
| Workloads | Restarts, OOM, pending, readiness | kube-state-metrics, Prometheus |
| Network | Pod IP pressure, CoreDNS, ingress target health | VPC CNI, DNS, ALB/NLB |
| Storage | PVC status, EBS/EFS latency and errors | CSI, CloudWatch |
| Applications | Error rate, latency, throughput, saturation | OpenTelemetry/APM |
| Security | IAM changes, denied access, anomalous behavior | CloudTrail, audit logs |

**Expected:** an owner, dashboard, alert threshold and response runbook for each critical signal.

## 11. Lab 9 — Design actionable alerts and dashboards

### Example PromQL queries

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

Assume one logical scrape per target with a query-visible cluster label. Verify this in the actual data source before aggregating. Use the first two expressions as dashboard values. Summing the Pending gauge keeps a zero for namespaces with observed Pods and none Pending. Filtering with == 1 first would drop those namespaces. Missing series still require a separate telemetry check. The restart query sums per-series increases and can return fractional estimates. An alert on a raw vector can fire even when its value is zero, so use a comparison such as `> 3` after the restart sum if that matches the workload budget.

For the third expression a Ready node contributes no result. False or Unknown produces 1. For example, use a five-minute hold before paging the platform team, then check affected replicas and replacement capacity. Missing data produces no result. Independently compare expected nodes against observed series and alert on failed scrapes and missing exporter targets. Test Ready, False, Unknown and absent data before rollout.

### Alert acceptance

- High severity: customer SLO burn, cluster API unavailable, sustained node unavailability.
- Medium severity: pending capacity, CoreDNS errors, CNI IP pressure, EBS CSI failures.
- Security: unauthorized IAM/EKS access changes and unusual audit events.
- Informational: planned upgrades, capacity trends and cost anomalies.

Each alert must include impact, threshold, owner, runbook link, dashboard, and an action that an on-call engineer can take.

## 12. Lab 10 — Assess Kubernetes and add-on upgrade compatibility

```powershell
Invoke-Ch079Aws eks describe-cluster --name $cluster --query 'cluster.{Version:version,Platform:platformVersion,Status:status}'
Invoke-Ch079Aws eks list-addons --cluster-name $cluster
Invoke-Ch079Aws eks list-nodegroups --cluster-name $cluster
Invoke-Ch079Aws eks describe-cluster-versions
Invoke-Ch079Aws eks list-insights --cluster-name $cluster
$nextMinor = Read-Host 'Approved next Kubernetes minor version'
if ($nextMinor -ne ('{0}.{1}' -f ([version]$eks.version).Major, (([version]$eks.version).Minor + 1))) { throw 'Expected next minor' }
$managed = Invoke-Ch079Aws eks list-addons --cluster-name $cluster | ConvertFrom-Json
foreach ($addon in $managed.addons) {
    Invoke-Ch079Aws eks describe-addon --cluster-name $cluster --addon-name $addon
    Invoke-Ch079Aws eks describe-addon-versions --addon-name $addon --kubernetes-version $nextMinor
}
Invoke-Ch079Kube version
Invoke-Ch079Kube get apiservices
Invoke-Ch079Kube get pdb -A
Invoke-Ch079Kube get crds
```

### Compatibility worksheet

```text
Current Kubernetes version:
Target Kubernetes version:
EKS support window and upgrade deadline:
API deprecations and removed versions:
Add-on compatibility:
VPC CNI / CoreDNS / kube-proxy versions:
EBS/EFS CSI compatibility:
AWS Load Balancer Controller version:
Karpenter compatibility:
Managed node group AMI/version:
Fargate and custom node considerations:
Webhook/CRD/operator compatibility:
kubectl/client version skew:
Application and database validation owners:
```

Verify AWS's current supported-version matrix and version-skew rules before any upgrade. EKS advances one minor per control-plane update. Keep kubectl within one minor of every serving API server. Compare installed builds with supported versions for both sides of the transition. Check insight timestamps and investigate warnings or unknowns. Inspect self-managed components separately, including Helm releases and webhook endpoints. Save customized add-on settings before planning updates.

## 13. Lab 11 — Prepare a staged EKS upgrade runbook

### Phase A — Preflight

1. Approve target version and maintenance window.
2. Inventory API deprecations, CRDs and admission webhooks.
3. Confirm etcd/control-plane responsibility and application-level backup coverage.
4. Verify Kubernetes objects, PV data and database backups independently.
5. Allow up to five free IPs for replacement control-plane interfaces across the configured cluster subnets. Verify connectivity from each candidate subnet, then budget worker surge and Pod addresses separately.
6. Check PDBs, topology spread and graceful termination.
7. Review add-on, Karpenter and managed node group compatibility.
8. Capture SLIs, alerts and rollback options. Align managed and Fargate nodes with the current minor before advancing. Rehearse database restore and failover with measured recovery time and data loss.

### Phase B — Controlled rollout

1. Upgrade nonproduction cluster first.
2. Apply any documented prerequisite fixes, then advance the control plane one minor under the approved runbook. Wait for update success and verify API health, authentication and admission.
3. Update compatible add-ons in a documented order.
4. Canary one worker pool with surge capacity and approved disruption budgets. For Auto Mode account for automatic replacement after upgrade. Verify PDBs, quorum and replica lag before expanding.
5. Validate CSI, ingress, DNS, workload identity and Pod scheduling.
6. Run application and database synthetic tests.
7. Monitor error budget, latency, node health and costs.

### Phase C — Rollback decision

Stop expansion on failed authentication, unavailable admission, lost quorum, a breached application SLO or replication lag above the approved bound. Record the update ID and UTC completion time. Start with the narrowest compatible fix.

EKS supports a limited rollback to the immediately preceding minor after an eligible in-place upgrade. Initiate within seven days of completion. Confirm ACTIVE status, no concurrent update, support for the previous version, feature compatibility and the applicable support policy. A cluster created at its current version or automatically upgraded at the end of extended support is ineligible. Returning to extended support requires the EXTENDED policy and cost approval.

Review ROLLBACK_READINESS insights during the window. Resolve ERROR and UNKNOWN findings without forcing the change. Verify self-managed components and API compatibility separately. Prepare compatible worker versions first so kubelets do not exceed the destination API version. For managed node groups already on the newer minor, use the separate UpdateNodegroupVersion rollback process before reverting the control plane. Verify node readiness and version after each change. Auto Mode handles its own worker rollback. Align incompatible add-ons before reverting the control plane.

This operation preserves etcd state, workloads and persistent data. It does not undo schema migrations, access grants or add-on changes. If ineligible or unsafe, fix forward or use a rehearsed replacement cluster with writer fencing, restore validation and controlled traffic cutover.

### Read-only upgrade status commands

```powershell
Invoke-Ch079Aws eks list-updates --name $cluster
$updateId = Read-Host 'Cluster update ID from the list, blank to skip'
if ($updateId) {
    Invoke-Ch079Aws eks describe-update --name $cluster --update-id $updateId
}
Invoke-Ch079Aws eks list-insights --cluster-name $cluster
Invoke-Ch079Kube get nodes -o wide
Invoke-Ch079Kube get pods -A
Invoke-Ch079Kube get events -A '--sort-by=.metadata.creationTimestamp'
```

For cluster updates inspect status and errors before proceeding. Node group and add-on updates require their corresponding scope on both update queries. The section 3 guard requires ACTIVE for the staging exercises. During an in-progress change use an independently verified read-only session for status checks. This lab never initiates an upgrade or rollback.

## 14. Lab 12 — Security incident and failed-upgrade tabletop

**Scenario:** after a staging control-plane upgrade, the ingress controller cannot authenticate to AWS APIs, an older admission webhook rejects Deployments, and audit logs show an unexpected cluster-admin access policy association.

### Investigation

1. Freeze further upgrade and access changes.
2. Engage security. Preserve CloudTrail evidence for AssociateAccessPolicy, including actor, scope and time. Correlate subsequent Kubernetes requests with audit logs. Verify alternate administrator access, then contain unauthorized grants under incident authority. Do not attribute the grant to the upgrade without evidence.
3. Inspect admission webhook configuration and certificate validity.
4. Confirm Pod Identity/IRSA trust policy and controller service account.
5. Review controller logs and AWS authorization failures.
6. Validate API versions and deprecated resource usage.
7. Confirm application SLO impact and data integrity.
8. Apply only reviewed, reversible fixes where possible.
9. Document whether a separate-cluster recovery path is required.
10. Produce a blameless RCA with preventive controls.

**Expected:** a defensible incident timeline and recovery decision with explicit rollback eligibility and separate security containment.

## 15. Operational runbooks

### A. Kubernetes API access denied

1. Verify `aws sts get-caller-identity`.
2. Check kubeconfig exec profile and target cluster.
3. Confirm endpoint network reachability.
4. Inspect EKS access entries/authentication mode.
5. Check EKS access policies and Kubernetes RBAC.
6. Review authenticator/audit logs.
7. Use break-glass access only through documented approval.

### B. Application cannot access S3/Secrets Manager

1. Identify the Pod's service account.
2. Check Pod Identity association or IRSA annotation.
3. Verify IAM trust policy and resource permissions.
4. Check Pod Identity Agent where applicable.
5. Inspect STS/CloudTrail errors.
6. Validate private networking/VPC endpoint connectivity.
7. Test least-privilege access and restore service.

### C. EKS upgrade causes service degradation

1. Pause further node/add-on rollouts.
2. Review Kubernetes Events and component health.
3. Compare pre/post-upgrade SLIs.
4. Check add-on versions and admission webhooks.
5. Confirm Pod IPs, CSI, DNS and ingress.
6. Revert workload changes where supported.
7. Escalate control-plane incompatibilities; follow section 13 to assess eligibility and recovery options.

## 16. Troubleshooting matrix

| Symptom | Likely cause | Investigation |
|---|---|---|
| kubectl Unauthorized | IAM/authentication/token | STS, kubeconfig, access entries |
| kubectl Forbidden | RBAC/access policy | `kubectl auth can-i` |
| Pod cannot access AWS API | Pod Identity/IRSA trust/permissions | Association, agent, CloudTrail |
| Secret decryption fails | KMS permissions or key state | KMS policy, audit |
| Audit logs missing | EKS log configuration/retention | Cluster logging, CloudWatch |
| Prometheus series absent | Scrape config/exporter | Targets and labels |
| Upgrade blocked | API deprecations, cluster health | EKS insights, webhooks, events |
| Nodes NotReady after upgrade | AMI, bootstrap, CNI | Node conditions and logs |
| CSI mount failures | Add-on/IAM/version mismatch | CSI logs, PVC Events |
| Ingress failures | Controller identity, webhook, API | Controller logs and target health |
| Upgrade rollback requested | Eligibility or compatibility uncertain | Completion time, support policy and rollback insights |

## 17. Cost and governance considerations

```text
CloudWatch control-plane log ingestion and retention:
Container Insights / metrics ingestion:
Managed Prometheus/Grafana pricing:
CloudTrail trails and data events:
KMS key and API request charges:
Security scanning / vulnerability tooling:
Upgrade test cluster runtime:
Temporary duplicate node capacity:
Backup and cross-region recovery storage:
Owner / budget / alert threshold:
```

Budget production security and observability alongside compute and storage. Avoid hard-coded pricing because AWS rates and service configurations change.

## 18. Cleanup and evidence retention

Only for a successful section 6 run in the same exclusive namespace and session. Check the subjects, role rules and object identities against the recorded run. Stop on unexpected changes or concurrent activity. Remove the binding first.

```powershell
Confirm-Ch079Lab
Invoke-Ch079Kube -n ch079 get 'roles,rolebindings,serviceaccounts'
foreach ($obj in @('rolebinding/pod-reader','role/pod-reader','serviceaccount/readonly')) {
    Confirm-Ch079Lab
    $uid = Invoke-Ch079Kube -n ch079 get $obj -o 'jsonpath={.metadata.uid}'
    if (!$uid -or $uid -cne $uids[$obj]) { throw 'Object changed' }
    Invoke-Ch079Kube -n ch079 delete $obj '--timeout=60s'
}
Invoke-Ch079Kube -n ch079 get 'roles,rolebindings,serviceaccounts'
```

These checks cannot prevent a simultaneous replacement. Leave namespace retirement to the owner after full inventory. Retire the dedicated kubeconfig under workstation policy.

Do not delete production access entries, IAM roles, KMS keys, audit log groups, monitoring infrastructure or shared cluster resources as tutorial cleanup. Preserve audit evidence according to organizational retention policy.

## 19. Chapter acceptance checklist

- [ ] AWS account, cluster and kubeconfig identity verified.
- [ ] EKS authentication mode and access entries inventoried.
- [ ] Least-privilege Kubernetes RBAC reviewed.
- [ ] Namespace-scoped RBAC test performed or marked Not run.
- [ ] EKS Pod Identity and IRSA patterns compared.
- [ ] Secret, KMS, Pod security and network policy controls assessed.
- [ ] Control-plane and CloudTrail logging inventory completed.
- [ ] Cluster, node, workload, network and storage monitoring mapped.
- [ ] Actionable alerts and runbook ownership defined.
- [ ] Kubernetes version and add-on compatibility matrix created.
- [ ] Staged upgrade, rollback deadline, blockers and fallback recovery documented.
- [ ] Security/upgrade incident tabletop completed.
- [ ] Cost and evidence retention controls reviewed.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Status:** Draft — documentation reviewed, full runtime validation and independent review pending.

## 20. References

- [Amazon EKS Security](https://docs.aws.amazon.com/eks/latest/userguide/security.html)
- [EKS Access Entries](https://docs.aws.amazon.com/eks/latest/userguide/access-entries.html)
- [EKS Pod Identities](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html)
- [IAM Roles for Service Accounts](https://docs.aws.amazon.com/eks/latest/userguide/iam-roles-for-service-accounts.html)
- [EKS Control Plane Logging](https://docs.aws.amazon.com/eks/latest/userguide/control-plane-logs.html)
- [EKS Update Cluster](https://docs.aws.amazon.com/eks/latest/userguide/update-cluster.html)
- [EKS Kubernetes Versions](https://docs.aws.amazon.com/eks/latest/userguide/kubernetes-versions.html)
- [EKS Best Practices — Security](https://docs.aws.amazon.com/eks/latest/best-practices/security.html)
- [Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [Kubernetes Pod Security Standards](https://kubernetes.io/docs/concepts/security/pod-security-standards/)
- [Kubernetes Version Skew Policy](https://kubernetes.io/releases/version-skew-policy/)
- [EKS rollback eligibility and component order](https://docs.aws.amazon.com/eks/latest/userguide/rollback-cluster.html)
- [EKS cluster insights](https://docs.aws.amazon.com/eks/latest/userguide/cluster-insights.html)
- [EKS access policy evaluation](https://docs.aws.amazon.com/eks/latest/userguide/access-policies.html)
- [Migrating legacy mappings](https://docs.aws.amazon.com/eks/latest/userguide/migrating-access-entries.html)
- [Authentication mode transitions](https://docs.aws.amazon.com/eks/latest/userguide/setting-up-access-entries.html)
- [Default envelope encryption](https://docs.aws.amazon.com/eks/latest/userguide/envelope-encryption.html)
- [Kubernetes authorization checks](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)
- [PromQL comparisons and aggregations](https://prometheus.io/docs/prometheus/latest/querying/operators/)

---

[← Previous · 078](078-eks-networking-load-balancers-and-storage.md) · [Chapter index](../README.md) · [Next · Chapter 080 — EKS Production Operations Project →](080-eks-production-operations-project.md)
