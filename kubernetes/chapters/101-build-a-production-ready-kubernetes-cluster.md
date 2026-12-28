# Chapter 101 — Build a Production-Ready Kubernetes Cluster

**Track:** Kubernetes Administration · **Part 21 — Final Enterprise Kubernetes Capstone**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** Kubernetes administrators, SREs, cloud/platform engineers, security and reliability reviewers  
**Prerequisites:** Chapters 001–100; approved disposable AWS EKS, Azure AKS, GKE, or self-managed lab account; kubectl, PowerShell 7.4 or newer, Git, IaC tooling, and access to cloud billing, observability and identity systems.

## Project objective

Design, provision, harden and validate a production-ready Kubernetes cluster using repeatable infrastructure-as-code and evidence-based operational controls. **Production-ready** means the design and acceptance criteria are demonstrated in an authorized test environment. This chapter does not authorize direct production provisioning.

**Required outcomes:** reviewed architecture, reproducible build, least-privilege identity, secure network and storage, resilient node capacity, controlled add-ons, policy enforcement, monitoring, backup/restore, cost governance, change management and operational handoff.

## 1. Reference architecture

Build one regional staging cluster for a private HTTP service. Use three zones for the reference design. Record any differences in the implementation and adjust the failure tests accordingly.

| Path | Components | Evidence |
|---|---|---|
| Administration | Federated identity, restricted API endpoint, authorization and admission | Named operator, scoped permissions and denied requests |
| Application | Private frontend, Service and three replicas across zones | TLS probe, ready endpoints and actual Pod placement |
| Platform | System capacity for DNS, networking, storage and controllers | Healthy components and tested replacement capacity |
| Data recovery | Encrypted volumes, independent backups and recoverable keys | Restore to separate storage and verify application data |
| Delivery and monitoring | Reviewed IaC, GitOps, telemetry and independent alert receiver | Rebuild, drift detection, rollback and alert acknowledgement |

Draw these paths for the selected platform. Show network boundaries, zones, shared dependencies and who can restore each component. Avoid placing all system services in one zone. A separate system pool needs its own redundancy.

## 2. Project rules and safety

- Use a **disposable nonproduction account/project/subscription** with a documented budget and expiry.
- Obtain approval for network ranges, cloud IAM roles, public endpoints and billable resources.
- Pin Kubernetes, provider, module, add-on and container versions to supported releases.
- Never commit credentials, kubeconfigs, cloud secrets or unencrypted state files.
- Do not create a public, unrestricted API endpoint merely for convenience.
- Treat all cloud cost figures as provider-, region- and time-dependent. Verify current rates.
- Keep an independent, reviewed break-glass access method.
- Record tests as **Not executed** until actually run. Publication is not proof of validation.

## 3. Lab 01 — Requirements and service-level objectives

Create a design brief defining:
- Environment, provider, region and data residency.
- Target availability, latency, RPO and RTO.
- Expected node/workload count, peak traffic and growth.
- Security/compliance obligations and tenant isolation.
- Workload mix: stateless, stateful, batch and optional GPU.
- Change window, upgrade cadence, maintenance ownership and on-call.
- Cost ceiling, tagging and resource expiry.

**Acceptance:** reviewers approve measurable SLOs, failure domains and budget before provisioning.

**Worked acceptance target.** During a 30-minute staging test at 20 requests per second, including one controlled worker drain, require at least 99.9% successful requests and p95 latency below 300 ms. At exactly 36,000 attempts this permits 36 failures. Count timeouts as failures. Preserve the raw denominator, inspect the drain interval separately and stop on a failed critical transaction. For the data exercise use a five-minute recovery point objective and a 15-minute recovery time objective. These illustrative targets require approval. A short exercise cannot establish monthly availability.

## 4. Lab 02 — Choose deployment model and failure domains

Compare EKS, AKS, GKE and self-managed clusters against requirements. Document the shared-responsibility boundary and provider-specific constraints: node OS image, IAM/workload identity, CNI, load balancer, CSI, autoscaler, supported version skew and regional availability.

For HA, distribute suitable node pools across multiple zones where supported. Multiple zones alone do not guarantee app HA: enforce replica distribution, readiness, PDBs and sufficient spare capacity.

| Decision | Managed service | Self-managed |
|---|---|---|
| API availability | Verify the service tier, endpoint model, supported zones and provider escalation path | Operate redundant API servers, load balancing, certificates and control-plane hosts |
| State recovery | Confirm what the provider will restore and what the customer must back up | Protect etcd snapshots, encryption configuration and keys, and rehearse recovery |
| Workers | Check who updates images, replaces failed capacity and selects zones in the chosen mode | Own OS patching, runtime, kubelet lifecycle and replacement automation |

For each candidate record one reason to accept or reject it. Choose the design whose owners can demonstrate recovery. A three-member voting etcd cluster needs two members for quorum. Distribute them so one zone loss removes at most one. Persistent application data requires its own recovery plan.

## 5. Lab 03 — Infrastructure-as-code repository

Suggested layout:

```text
kubernetes-platform/
  README.md
  docs/
    architecture.md
    adr/
    runbooks/
  infra/
    modules/
    environments/staging/
  clusters/
    staging/
      platform/
      apps/
  policies/
  monitoring/
  tests/
  evidence/
```

Use Terraform, OpenTofu, Pulumi, Bicep, CloudFormation or another approved IaC tool. Configure remote encrypted state with access controls, locking where supported, versioning and recovery. Protect the main branch and require plan review.

Use the following Terraform example only from the repository root with an existing reviewed staging configuration, committed provider lock file, approved remote backend and authenticated lab identity. Independently verify the cloud account, region, backend key and expected workspace first. Use a protected, fresh directory outside the checkout for the saved plan. Keep raw plans and state out of the evidence directory.

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$root101 = 'infra/environments/staging'
$planDir101 = Read-Host 'Existing private directory outside the checkout'
$plan101 = Join-Path (Resolve-Path -LiteralPath $planDir101).Path 'staging.tfplan'
if (Test-Path -LiteralPath $plan101) { throw 'Use a fresh plan directory' }
$expected101 = Read-Host 'Full approved Git commit from the build record'
$head101 = git rev-parse --verify HEAD
if ($LASTEXITCODE -ne 0 -or !$expected101 -or $head101 -cne $expected101) { throw 'Unapproved build revision' }
$changes101 = git status --porcelain
if ($LASTEXITCODE -ne 0 -or $changes101) { throw 'Require a clean reviewed checkout' }
$base101 = Read-Host 'Full baseline commit for the reviewed change'
if ($base101 -cnotmatch '^(?:[0-9a-f]{40}|[0-9a-f]{64})$') { throw 'Invalid baseline' }
git diff --check $base101 $head101 '--'
if ($LASTEXITCODE -ne 0) { throw 'Check baseline availability and whitespace errors' }
terraform fmt -check -recursive infra
if ($LASTEXITCODE -ne 0) { throw 'Format check failed' }
terraform "-chdir=$root101" init '-input=false' '-lockfile=readonly'
if ($LASTEXITCODE -ne 0) { throw 'Initialization failed' }
$workspace101 = terraform "-chdir=$root101" workspace show
if ($LASTEXITCODE -ne 0 -or $workspace101 -cne 'staging') { throw 'Check workspace' }
terraform "-chdir=$root101" validate
if ($LASTEXITCODE -ne 0) { throw 'Validation failed' }
terraform "-chdir=$root101" plan '-input=false' '-lock-timeout=60s' -detailed-exitcode "-out=$plan101"
switch ($LASTEXITCODE) {
    0 { 'No changes. Check the expected build state.' }
    2 { 'Changes proposed. Review the saved plan before approval.' }
    default { throw 'Planning failed' }
}
```

This example assumes a workspace named staging and an existing baseline commit. For a first commit, review the complete initial tree instead of comparing with a prior commit. The diff check detects whitespace problems. Review the actual changes and plan separately. Stop for unreviewed files, unexpected account or backend, replacement of shared resources, broad permissions, public exposure or excess cost. Have the protected pipeline apply the exact reviewed plan only after approval. Record commit, plan identifier, workspace, approver and resulting resource IDs. Replan after any change. Require a clean follow-up plan or explain drift. Rebuild independently in another isolated environment before claiming reproducibility.

## 6. Lab 04 — Provision networking

Design private subnets, pod/service CIDRs, nonoverlapping network ranges, outbound egress, private endpoints, DNS, NAT and ingress boundaries. Confirm whether the provider CNI uses VPC/VNet-native Pod IPs, overlays or delegated address ranges.

**Checks:** no unintended public nodes, restricted control-plane endpoint, network routes, DNS resolution, ingress TLS and egress allowlisting. Validate cross-zone and internet egress costs. Do not assume NetworkPolicy enforcement without checking the CNI.

**Address exercise.** Six workers with up to 30 Pods each and two surge workers allow 240 Pod slots. If each Pod consumes one subnet address, reserve those addresses plus node interfaces, warm allocations, endpoints and provider reservations per subnet. Check each zone under rescheduling. Overlay networks and per-node prefix allocation require different arithmetic. Check for overlap with peered networks, VPNs and the recovery site before applying the network plan.

## 7. Lab 05 — Create cluster and node pools

In the reviewed plan define network and endpoint controls, control-plane version, node identities, zone distribution, pool bounds, supported CNI and bootstrap access. Provision through section 5. Wait for the provider operation to complete and obtain a trusted, protected kubeconfig. Compare the provider resource ID, endpoint, username and kube-system namespace UID with the independent provisioning record. Do not derive expected values from the session under test.

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$file101 = Read-Host 'Absolute trusted lab kubeconfig path'
$ctx101 = Read-Host 'Approved lab context'
$url101 = Read-Host 'Approved HTTPS endpoint'
$user101 = Read-Host 'Expected operator username'
$uid101 = Read-Host 'Enrolled kube-system UID'
if (!$ctx101 -or !$user101 -or !$uid101 -or $url101 -notlike 'https://*') { throw 'Incomplete enrollment' }
$file101 = (Resolve-Path -LiteralPath $file101).Path
$target101 = @('--kubeconfig',$file101,'--context',$ctx101)
function Invoke-Ch101 {
    kubectl @target101 '--request-timeout=20s' @args
    if ($LASTEXITCODE -ne 0) { throw "kubectl failed ($LASTEXITCODE)" }
}
function Confirm-Ch101 {
    $cfg = Invoke-Ch101 config view --minify -o json | ConvertFrom-Json
    $cluster = $cfg.clusters[0].cluster
    if ($cluster.server -cne $url101 -or $cluster.'insecure-skip-tls-verify') { throw 'Check endpoint and TLS' }
    $who = Invoke-Ch101 auth whoami -o 'jsonpath={.status.userInfo.username}'
    if ($who -cne $user101) { throw 'Wrong operator' }
    $uid = Invoke-Ch101 get namespace kube-system -o 'jsonpath={.metadata.uid}'
    if ($uid -cne $uid101) { throw 'Cluster marker mismatch' }
}
Confirm-Ch101
Invoke-Ch101 get nodes -o wide
Invoke-Ch101 get nodes -L topology.kubernetes.io/zone
```

Keep this session for the remaining labs. The UID is a change detector and may survive a restore. Inspect credential plugins before use. Stop on an identity mismatch. Require the approved worker count, versions, Ready conditions, zones, labels, taints and allocatable capacity. An empty node list fails the reference design even if the API responded. For restricted cluster-wide inventory request a scoped owner report.

## 8. Lab 06 — Identity, RBAC and workload identity

Use short-lived federation for people. Keep the operator separate from the reader under test. Have the platform owner provision the following objects through the approved staging path. Use a fresh namespace and substitute a dedicated non-admin username exactly as returned by its identity provider. Pin the Pod Security version to a reviewed minor supported by the target. The example uses v1.34 for the local fixture. Check admission defaults and exemptions first.

Save as `access.yaml`.

```yaml
apiVersion: v1
kind: Namespace
metadata:
  name: ch101
  labels:
    pod-security.kubernetes.io/enforce: restricted
    pod-security.kubernetes.io/enforce-version: v1.34
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata: {name: pod-list, namespace: ch101}
rules:
  - apiGroups: [""]
    resources: ["pods"]
    verbs: ["list"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata: {name: pod-list, namespace: ch101}
subjects:
  - kind: User
    name: ch101-reader
    apiGroup: rbac.authorization.k8s.io
roleRef:
  kind: Role
  name: pod-list
  apiGroup: rbac.authorization.k8s.io
```

Verify a second trusted kubeconfig against the same provider cluster and CA. Use its actual credentials. The minimal reader need not read kube-system.

```powershell
Confirm-Ch101
$readerFile = Read-Host 'Trusted reader kubeconfig path'
$readerContext = Read-Host 'Reader context'
$readerName = Read-Host 'Approved reader username'
if (!$readerFile -or !$readerContext -or !$readerName -or $readerName -ceq $user101) { throw 'Check reader enrollment' }
$readerFile = (Resolve-Path -LiteralPath $readerFile).Path
$reader101 = @('--kubeconfig',$readerFile,'--context',$readerContext,'--request-timeout=20s')
function Confirm-Reader101 {
    Confirm-Ch101
    $view = kubectl @reader101 config view --minify -o json | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0 -or $view.clusters[0].cluster.server -cne $url101 -or
        $view.clusters[0].cluster.'insecure-skip-tls-verify') { throw 'Reader endpoint mismatch' }
    $principal = kubectl @reader101 auth whoami -o 'jsonpath={.status.userInfo.username}'
    if ($LASTEXITCODE -ne 0 -or $principal -cne $readerName) { throw 'Wrong reader' }
}
function Test-ReaderList101 {
    Confirm-Reader101
    kubectl @reader101 get pods -n ch101 -o name
    if ($LASTEXITCODE -ne 0) { throw 'Expected namespace list permission' }
}
Test-ReaderList101
function Test-ReaderDenial101($verb,$resource,$namespace) {
    Confirm-Reader101
    $answer = kubectl @reader101 auth can-i $verb $resource -n $namespace
    $code = $LASTEXITCODE
    if ($code -ne 1 -or @($answer).Count -ne 1 -or $answer -cnotmatch '^no( - .+)?$') {
        throw "Expected explicit denial for $verb $resource in $namespace"
    }
    "$verb $resource in $namespace returned $answer"
}
Test-ReaderDenial101 create rolebindings.rbac.authorization.k8s.io ch101
Test-ReaderDenial101 get pods ch101
Test-ReaderDenial101 patch deployments.apps ch101
foreach ($verb in @('get','list','watch')) { Test-ReaderDenial101 $verb secrets ch101 }
Test-ReaderList101
```

These checks assume the dedicated reader has only the illustrated Pod list permission in this namespace. They query authorization without retrieving any Secret. A collection read uses `list`. Reading a named object uses `get`. Review group and cluster grants too. The negative test queries authorization without attempting to grant privileges. Confirm the reader cannot list Pods in another tenant. Separately bind a workload identity to a dedicated service account and test one permitted and one denied cloud resource. Avoid static credentials and disable automatic API token mounting when unused.

## 9. Lab 07 — Security baseline and policy-as-code

On existing namespaces evaluate audit and warn findings before enforcing. The new lab namespace starts restricted. Pod Security Admission (PSA) enforcement applies to Pods. A Deployment may be accepted while its controller cannot create Pods. Use a direct Pod dry-run under a non-exempt identity with create permission. Supply an approved image pinned by digest. Use the same image in section 14.

```powershell
Confirm-Ch101
$nsUid101 = Read-Host 'Approved ch101 namespace UID'
$policy101 = Read-Host 'Approved enforce-version label such as v1.34'
function Confirm-Policy101 {
    Confirm-Ch101
    $ns = Invoke-Ch101 get namespace ch101 -o json | ConvertFrom-Json
    if (!$nsUid101 -or $ns.metadata.uid -cne $nsUid101 -or $ns.metadata.deletionTimestamp -or
        $policy101 -cnotmatch '^v1[.][0-9]+$' -or
        $ns.metadata.labels.'pod-security.kubernetes.io/enforce' -cne 'restricted' -or
        $ns.metadata.labels.'pod-security.kubernetes.io/enforce-version' -cne $policy101) {
        throw 'Check namespace identity and admission labels'
    }
}
Confirm-Policy101
Invoke-Ch101 auth can-i create pods -n ch101
$image101 = Read-Host 'Approved BusyBox image with sha256 digest'
if ($image101 -cmatch '@sha256:0{64}$' -or $image101 -cnotmatch '^\S+@sha256:[0-9a-f]{64}$') { throw 'Expected pinned image' }
$pod101 = @{
    apiVersion='v1'
    kind='Pod'
    metadata=@{name='admission-check';namespace='ch101'}
    spec=@{
        automountServiceAccountToken=$false
        securityContext=@{runAsNonRoot=$true;runAsUser=10001;seccompProfile=@{type='RuntimeDefault'}}
        containers=@(@{
            name='probe'
            image=$image101
            securityContext=@{allowPrivilegeEscalation=$false;capabilities=@{drop=@('ALL')}}
            resources=@{requests=@{cpu='100m';memory='16Mi'};limits=@{cpu='100m';memory='64Mi'}}
        })
    }
}
function Test-Ch101Admission {
    Confirm-Policy101
    $pod101 | ConvertTo-Json -Depth 12 | kubectl @target101 '--request-timeout=20s' create -n ch101 '--dry-run=server' -f '-'
}
Test-Ch101Admission
if ($LASTEXITCODE -ne 0) { throw 'Investigate compliant Pod failure' }
$pod101.spec.containers[0].securityContext.runAsNonRoot = $false
$denial101 = Test-Ch101Admission 2>&1
$exit101 = $LASTEXITCODE
$text101 = $denial101 | Out-String
$text101
if ($exit101 -ne 1 -or $text101 -notmatch 'violates PodSecurity "restricted:' -or
    $text101 -notmatch 'runAsNonRoot') { throw 'Missing expected restricted Pod Security denial' }
$pod101.spec.containers[0].securityContext.Remove('runAsNonRoot')
Test-Ch101Admission
if ($LASTEXITCODE -ne 0) { throw 'Compliant control failed after denial' }
Confirm-Policy101
```

Use the namespace UID and policy version from the approved provisioning record. Require the first and last dry-runs to succeed and the middle one to name the restricted PodSecurity rule for runAsNonRoot. A schema error, permission failure, unreachable webhook or different policy denial is inconclusive for this control. Never submit the negative fixture without server dry-run. Verify the namespace remains unchanged.

Use separate scoped rules for image provenance, approved registries and requests. Test both allowed and denied inputs for each. Review webhook availability, timeout behavior, exemptions and emergency access.

## 10. Lab 08 — DNS, ingress, certificates and networking

Install/version-pin the approved ingress controller or Gateway API implementation, cert management, CoreDNS integration and CNI configuration. Configure TLS with trusted certificates, health probes, rate limiting where needed and controlled egress.

**Positive tests:** internal DNS resolution, approved service-to-service connection and external HTTPS transaction. **Negative tests:** cross-tenant connection denied and unapproved ingress rejected. Confirm network policy actually blocks traffic, not merely that a request times out.

Choose one routing implementation with a healthy controller and accepted configuration. For Gateway API verify the parent attachment, resolved references and programmed status. Use the section 14 Service after deployment. Start with an allowed request and verify TLS hostname, status and expected body. Keep the destination fixed and change only the caller for the denied case. Correlate with enforcement logs and repeat the allowed request. Check both source egress and destination ingress, including DNS access. Default-deny policies need explicit allowances for required paths.

## 11. Lab 09 — Storage and data protection

```powershell
Confirm-Ch101
Invoke-Ch101 get storageclass
Invoke-Ch101 get csidrivers
Invoke-Ch101 get pv
Invoke-Ch101 get pvc -n ch101
Invoke-Ch101 api-resources '--api-group=snapshot.storage.k8s.io'
```

Document the default class, encryption keys, reclaim policy, expansion support, zone constraints and recovery owner. With WaitForFirstConsumer a Pending claim before scheduling may be expected. Use a consuming Pod and inspect its scheduling events. Avoid bypassing the scheduler with nodeName.

If discovery lists VolumeSnapshot, inspect `Invoke-Ch101 get volumesnapshots.snapshot.storage.k8s.io -n ch101`. Require the CRDs, snapshot controller, compatible CSI components and driver support. Absence of this API cannot determine whether provider backups exist.

Write a marker on a disposable claim and verify persistence after Pod replacement. Capture a consistent backup, restore to a separate claim, mount it in an isolated verifier and compare the marker and checksum. Keep the source intact. If snapshots are unsupported, record the limitation and demonstrate the approved alternative.

## 12. Lab 10 — GitOps bootstrap and add-on ownership

Ensure the cluster has working Pod networking, DNS and repository access before relying on an in-cluster reconciler. Bootstrap Argo CD or Flux with a scoped, reviewed repository. Reconcile platform add-ons in dependency order: remaining CSI prerequisites and CRDs, admission controllers, monitoring, ingress and applications. Avoid competing ownership between Helm, GitOps and operators.

```powershell
Confirm-Ch101
Invoke-Ch101 get deployments -A
Invoke-Ch101 get crds
Invoke-Ch101 get events -n ch101 '--sort-by=.metadata.creationTimestamp'
```

**Acceptance:** approved Git changes converge, drift is detected and a test rollback restores desired state. Record controller identities and emergency recovery procedure if GitOps is unavailable.

## 13. Lab 11 — Observability and actionable alerts

Install a supported metrics/logs/traces stack. Instrument:
- Cluster/API availability and node readiness.
- Pod restarts, OOMKills, Pending Pods and saturation.
- CNI/DNS/ingress and storage health.
- Application request success, p95 latency and throughput.
- GitOps sync, admission webhook and certificate health.
- Backup freshness and cost anomalies.

```powershell
Confirm-Ch101
Invoke-Ch101 get pods -A
Invoke-Ch101 get events -n ch101 '--sort-by=.metadata.creationTimestamp'
Invoke-Ch101 api-resources '--api-group=metrics.k8s.io'
```

Where the resource metrics API is available, commonly through Metrics Server, run `Invoke-Ch101 top nodes` and `Invoke-Ch101 top pods -n ch101`. These samples do not provide historical latency or cost evidence. Event creation order can differ from the latest repeated occurrence. Trigger one synthetic alert and confirm notification to the correct on-call team. A dashboard existing does not prove alert acceptance.

## 14. Lab 12 — Availability, PDBs and topology

Save `web101.yaml`. Replace the all-zero digest and repository with the approved image from section 9 before delivery. Confirm the image includes sh and httpd and permits writes to /tmp as UID 10001. Use a fresh namespace prepared in section 8 with no overlapping workload labels.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web101
  namespace: ch101
spec:
  replicas: 3
  strategy:
    rollingUpdate: {maxUnavailable: 0, maxSurge: 1}
  selector:
    matchLabels: {app: ch101-demo}
  template:
    metadata:
      labels: {app: ch101-demo}
    spec:
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        seccompProfile: {type: RuntimeDefault}
      topologySpreadConstraints:
        - maxSkew: 1
          topologyKey: topology.kubernetes.io/zone
          whenUnsatisfiable: DoNotSchedule
          labelSelector:
            matchLabels: {app: ch101-demo}
        - maxSkew: 1
          topologyKey: kubernetes.io/hostname
          whenUnsatisfiable: DoNotSchedule
          labelSelector:
            matchLabels: {app: ch101-demo}
      containers:
        - name: web
          image: busybox@sha256:0000000000000000000000000000000000000000000000000000000000000000
          command: ["sh", "-ec", "echo ch101-ok > /tmp/index.html && exec httpd -f -p 8080 -h /tmp"]
          securityContext:
            allowPrivilegeEscalation: false
            capabilities: {drop: ["ALL"]}
          resources:
            requests: {cpu: 100m, memory: 16Mi}
            limits: {cpu: 100m, memory: 64Mi}
          startupProbe:
            httpGet: {path: /, port: 8080}
            periodSeconds: 2
            failureThreshold: 30
          readinessProbe:
            httpGet: {path: /, port: 8080}
---
apiVersion: v1
kind: Service
metadata:
  name: web101
  namespace: ch101
spec:
  selector: {app: ch101-demo}
  ports:
    - port: 80
      targetPort: 8080
---
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata: {name: web101, namespace: ch101}
spec:
  minAvailable: 2
  selector:
    matchLabels: {app: ch101-demo}
```

```powershell
Confirm-Ch101
Invoke-Ch101 create '--dry-run=server' -n ch101 -f ./web101.yaml
Invoke-Ch101 get nodes -L topology.kubernetes.io/zone
```

Run the create preview before the first sync. Deliver through the approved GitOps path. Check `Invoke-Ch101 get 'deployment,pdb,pods' -n ch101 -o wide` and the corresponding EndpointSlices. Expect three available replicas on distinct workers and zones, two minimum available and normally one allowed disruption at steady state. Check actual assignments against node labels. Spread constraints balance eligible domains and cannot guarantee that three zones exist. Hard constraints may leave replacements Pending.

A PDB limits voluntary evictions through the eviction API. It cannot prevent zone failure or control a Deployment rolling update. The rollout strategy separately allows one surge Pod and zero unavailable replicas. Require placement capacity for that surge. Rehearse one worker drain only under [Chapter 099 section 11](099-production-change-management-and-sre-runbooks.md) using this chapter’s verified target and namespace in place of the Chapter 099 example. Never force eviction or discard local data to pass. Record the section 3 measurements, replacement placement and restored scheduling state. Test zone loss separately before claiming zone resilience.

## 15. Lab 13 — Capacity, autoscaling and cost controls

Measure CPU/memory requests vs observed p95 usage, node allocatable resources, idle capacity, workload scheduling constraints and cost drivers. Configure node autoscaler/Karpenter/provider-managed scaling only after documenting min/max bounds and cloud quota.

Separate **estimated allocated cost** from **actual billed cost**. Track compute, storage, control-plane fees, load balancers, NAT, cross-zone transfer, logging and backups. A request reduction is not a verified saving until billable capacity or charges decrease.

**Failure-domain worksheet.** Six workers spread evenly across three zones each offer 3 CPU and 12 GiB after system reservations and required DaemonSets. Losing one zone leaves four workers, or 12 CPU and 48 GiB. A workload requesting 10 CPU and 40 GiB leaves 2 CPU and 8 GiB before surge and operating margin. Verify the largest Pod fits a single remaining node and that topology, attached volumes, IPs and quotas permit placement. Aggregate capacity alone cannot prove schedulability.

With a bounded load generator observe scale-out, pending time, readiness and scale-in. Check the application autoscaler’s metric source and requests separately from node provisioning. Confirm maximum spend and ensure scale-in respects disruption budgets.

## 16. Lab 14 — Backup, restore and disaster recovery

Define and verify:
- Provider control-plane/etcd recovery responsibility.
- Kubernetes configuration source-of-truth and restore order.
- Persistent volume and database-native backups.
- Secrets and encryption-key recovery.
- RPO/RTO and recovery site readiness.
- DNS/traffic failover and split-brain prevention.

Restore disposable test data to a separate namespace/cluster and verify record counts/checksums and application correctness. A successful backup job without a tested restore does not satisfy this lab.

Use [Chapter 100](100-advanced-production-recovery-project.md) sections 12 and 18 to place markers on both sides of the recovery point and measure elapsed time through verified service. Recover identity and keys, network and storage dependencies, controllers and data before reopening traffic. Fence the previous writer before any stateful promotion.

## 17. Lab 15 — Upgrade readiness and compatibility

Record Kubernetes minor version, support end dates, CNI/CSI/DNS, admission webhooks, operators, CRD served/storage versions and node images. Validate deprecated APIs and version skew before scheduling upgrades.

```powershell
Confirm-Ch101
Invoke-Ch101 version
Invoke-Ch101 get apiservices
Invoke-Ch101 get crds
Invoke-Ch101 get nodes -o wide
Invoke-Ch101 get pdb -A
```

Design canary/upgrade waves and a provider-supported recovery plan. Managed control-plane downgrades may not be supported; do not claim `terraform apply` reversal will downgrade a cluster safely.

Keep kubectl within one minor version of every API server it reaches. Check component-specific and provider limits separately. Inventory CRD status.storedVersions alongside served and storage flags before retiring a version. Exercise conversion and admission with representative resources. Pause a wave for unexplained API errors, lost redundancy, unavailable recovery or breached SLOs.

## 18. Lab 16 — Security and reliability game day

In the disposable environment, run controlled negative tests:
1. Unauthorized tenant operation denied by RBAC.
2. Restricted policy denies the noncompliant Pod in section 9.
3. Cross-tenant network request denied.
4. Bad application rollout detected and reverted via GitOps.
5. One node drained while service remains healthy.
6. Backup restored and verified.
7. Alert reaches the correct owner.

Capture timestamps, API responses, application metrics and recovery time. If a control is not tested, mark it Not executed rather than Passed.

## 19. Lab 17 — Operational handoff and runbooks

Deliver these runbooks:
- Cluster/API access failure.
- Node NotReady and resource pressure.
- Pod Pending/CrashLoopBackOff/OOMKilled.
- DNS/CNI/ingress incident.
- PVC provisioning and storage latency.
- GitOps reconciliation and admission failure.
- Certificate expiration and credential rotation.
- Backup/restore and region failure.
- Cluster/node pool upgrade.
- Cost anomaly and scaling failure.

Each runbook needs owner, trigger, diagnostics, interpretation, stop conditions, escalation, mitigation, rollback and verification.

**Example handoff.** For a Pending Pod, the platform on-call records namespace, Pod UID and scheduler events. Compare requests against eligible workers and inspect claim binding. If storage is waiting for a consumer, check placement before escalating to the storage owner. If no eligible capacity remains, stop rollout and use the approved capacity plan. Verify the replacement is Ready and the customer probe succeeds. Retain the alert and decisions for review.

## 20. Lab 18 — Final acceptance report

| Domain | Evidence | Pass condition |
|---|---|---|
| Architecture | ADRs, diagram, provider choice | Reviewed against requirements |
| IaC | Reproducible plan/apply and state controls | Build repeatable |
| Networking | DNS, TLS, ingress, egress tests | Allowed flows work; denied flows blocked |
| Identity | RBAC and workload identity tests | Least privilege demonstrated |
| Policy | PSA/admission positive/negative tests | Enforcement demonstrated |
| Resilience | Node disruption and app SLO | Defined SLO maintained |
| Storage | Provision, backup, restore | Test data verified |
| Observability | Dashboard and synthetic alert | Alert delivered |
| GitOps | Reconcile and rollback | Intended revision restored |
| DR | RPO/RTO test evidence | Targets met |
| Upgrade | Compatibility matrix and canary rehearsal | Recovery path and wave gates verified |
| FinOps | Billing and capacity baseline | Costs attributed and budgeted |
| Operations | Runbooks, escalation, approvals | Independent reviewer signs off |

**Acceptance checklist:**
- [ ] All required labs executed in an authorized nonproduction environment.
- [ ] Cloud identity, budget, expiry and cleanup owner recorded.
- [ ] Cluster can be rebuilt from reviewed IaC and GitOps.
- [ ] Security and network isolation tested with negative controls.
- [ ] Node, storage and application recovery exercises passed.
- [ ] Backups actually restored and checked for integrity.
- [ ] Alerting and escalation paths verified.
- [ ] Cost and capacity limits documented.
- [ ] Operational runbooks reviewed by someone other than the author.
- [ ] Evidence and outstanding risks linked to immutable revisions.

For each test record the approved target, UTC interval, expected and actual results, sanitized evidence, owner and status. Use Pass, Fail, Blocked or Not executed. A mandatory gap leaves readiness open. Keep production authorization separate from technical review.

## 21. Troubleshooting matrix

| Symptom | Check first | Typical cause |
|---|---|---|
| Nodes fail to join | IAM, bootstrap, networking, image | Incorrect identity/routes |
| Pods Pending | Events, requests, quotas, taints | Scheduling/capacity |
| DNS fails | CoreDNS, CNI, policy, upstream | Network or resolver |
| PVC Pending | CSI, StorageClass, topology, quotas | Waiting for consumer or provisioning constraints |
| API requests denied | RBAC, webhook, PSA | Authorization/admission |
| GitOps drift | Source revision, sync health, ownership | Competing controllers |
| SLO fails despite Ready Pods | App traces, dependencies, saturation | Service-level fault |
| Cost rises unexpectedly | Node-hours, NAT, LB, disks, logs | Non-CPU billable driver |

## 22. Cleanup and financial closeout

Preserve the cluster for Chapters 102–104 only under an approved handoff with owner, budget and expiry. Otherwise save sanitized evidence and check retention requirements. Remove test routing and workloads through their owners while controllers can still clean up dependent resources. Inspect reclaim policies and retained data before removing storage. Review the exact IaC destruction plan for the dedicated account, workspace and resource IDs. Stop if shared dependencies appear.

Verify provider inventories for disks, load balancers, snapshots, addresses, logging and GPU pools. Record retained assets, charges and owners. Check billing again after reporting lag. Never use this exercise to remove production resources.

## 23. Final capstone sequence

- **101:** Build a production-ready Kubernetes cluster.
- **102:** Deploy a highly available stateful application.
- **103:** Simulate complex Kubernetes failures.
- **104:** Upgrade, recover and validate the production cluster.
- **105:** Kubernetes Administrator and SRE Final Assessment.

## References

- [Terraform initialization](https://developer.hashicorp.com/terraform/cli/commands/init)
- [Terraform plan](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Production environments](https://kubernetes.io/docs/setup/production-environment/)
- [Authorization](https://kubernetes.io/docs/reference/access-authn-authz/authorization/)
- [Pod Security Admission](https://kubernetes.io/docs/concepts/security/pod-security-admission/)
- [Pod Security Standards](https://kubernetes.io/docs/concepts/security/pod-security-standards/)
- [NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [StorageClasses](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [Volume snapshots](https://kubernetes.io/docs/concepts/storage/volume-snapshots/)
- [Topology spread constraints](https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/)
- [Disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Version skew policy](https://kubernetes.io/releases/version-skew-policy/)
- [kubectl top](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_top/)
- [Service accounts](https://kubernetes.io/docs/tasks/configure-pod-container/configure-service-account/)
- [Gateway API](https://kubernetes.io/docs/concepts/services-networking/gateway/)
- [CPU constraints](https://kubernetes.io/docs/tasks/administer-cluster/manage-resources/cpu-constraint-namespace/)

**Draft.** Local API tests cover part of the chapter. Cloud provisioning, live workload qualification and independent acceptance remain pending.

---

[← Previous · 100](100-advanced-production-recovery-project.md) · [Chapter index](../README.md) · [Next · Chapter 102 — Deploy a Highly Available Stateful Application →](102-deploy-a-highly-available-stateful-application.md)
