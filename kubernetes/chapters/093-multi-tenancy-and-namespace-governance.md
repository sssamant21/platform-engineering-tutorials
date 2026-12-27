# Chapter 093 — Multi-Tenancy and Namespace Governance

**Track:** Kubernetes Administration · **Part 19 — GitOps and Platform Automation**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** Kubernetes administrators, SREs, platform engineers, security engineers  
**Prerequisites:** Chapters 021–045, 091–092; kubectl, Git, PowerShell, a disposable Linux IPv4 cluster with a CNI that enforces NetworkPolicy, and authorization to administer a test cluster.

## Learning outcomes

Choose an isolation model, verify effective authorization, distinguish admission decisions from scheduling failures, and test traffic in both directions. Capture evidence before onboarding a tenant or expanding access.

## 1. Multi-tenancy architecture

A **tenant** is an independently governed team, application, business unit or customer. Kubernetes namespaces provide naming and administrative boundaries, **not** a complete security boundary. Namespaces do not isolate nodes, the kernel, cluster-scoped APIs, shared storage, the control plane or the network by themselves.

Common patterns:

| Model | Isolation | Tradeoff |
|---|---|---|
| Shared cluster, namespace per team | Logical and policy-based | Efficient but shared failure domains |
| Shared cluster, dedicated node pools | Stronger scheduling separation | Control plane remains shared. Placement controls must prevent unintended co-location. |
| Dedicated cluster per tenant | Stronger operational boundary | Higher cost and fleet complexity |
| Virtual clusters | Tenant-specific API abstraction | Extra controllers and security assumptions |

For untrusted tenants or strict regulatory boundaries, evaluate dedicated clusters rather than relying on namespaces alone. Define a threat model, trust level, compliance requirements, shared infrastructure, and blast radius before choosing. Dedicated pools require both placement requirements and controls over who may tolerate their taints. A toleration alone does not require placement there.

**Reference design.** platform administrators own cluster-scoped policy, ingress, CNI, DNS, storage classes and observability. Tenant teams own approved namespaced workloads. Admission, RBAC, network policy and quotas enforce the contract.

## 2. Governance contract

Every tenant should have an owner, cost center, environment, support channel, approved namespaces, namespace administrator group, service account inventory, resource budget, network egress requirements, data classification, escalation contact and deletion/retention procedure.

Recommended labels: `platform.example.com/team`, `platform.example.com/environment`, `platform.example.com/cost-center`, and `platform.example.com/managed-by`. Avoid placing secrets or personal information in labels. Document which actor may create namespaces and which changes require platform approval.

Treat security-sensitive labels as access controls. Restrict changes to namespace labels, selected workload labels and service accounts through authorization and admission. A tenant able to assign itself a trusted label can gain a network path. Labels are not authenticated application identities.

| Control | Platform responsibility | Tenant evidence |
|---|---|---|
| Identity | Approve groups, namespace roles and cloud bindings | Review members and service account usage |
| Capacity | Set quotas, defaults and surge allowance | Show peak requests, rollout headroom and owner |
| Connectivity | Approve dependencies and enforce isolation | Supply source, destination, protocol and port |
| Retirement | Check reconcilers, backups and data retention | Confirm handoff and release unused resources |

## 3. Lab prerequisites and safety (Lab 01)

Use one exclusive disposable cluster with no sensitive data, cloud grants, existing tenants or concurrent GitOps writers. Run the sections in order in one PowerShell session. The operator administers both namespaces. The example deployer is only an authorization subject. Never issue it credentials. All persisted changes require staging approval. Use a trusted dedicated kubeconfig with certificate verification and compare the destination with an independently approved inventory.

```powershell
$ErrorActionPreference = 'Stop'
# Handle expected native denials explicitly in this dedicated session.
$PSNativeCommandUseErrorActionPreference = $false
$kube = Read-Host 'Absolute path to approved kubeconfig'
$ctx = Read-Host 'Approved disposable context'
$server = Read-Host 'Expected API URL'
$subject = Read-Host 'Expected Kubernetes username'
if (!(Test-Path -LiteralPath $kube -PathType Leaf) -or !$ctx -or !$subject -or $server -notlike 'https://*') { throw 'Check inputs' }
$alpha = 'ch093-alpha'
$beta = 'ch093-beta'
$nsIds = @{}
$ids = @{}
function Invoke-Ch093Kube {
    kubectl --kubeconfig $kube --context $ctx @args
    if ($LASTEXITCODE -ne 0) { throw 'kubectl failed' }
}
function Confirm-Ch093Target {
    $view = Invoke-Ch093Kube config view --minify -o json | ConvertFrom-Json
    $remote = $view.clusters[0].cluster
    if ($remote.'insecure-skip-tls-verify') { throw 'TLS certificate verification is disabled' }
    $url = $remote.server
    if ($url -cne $server) { throw 'Unexpected endpoint' }
    $who = Invoke-Ch093Kube auth whoami -o 'jsonpath={.status.userInfo.username}'
    if ($who -cne $subject) { throw 'Unexpected identity' }
}
function Confirm-Ch093Lab($ns) {
    Confirm-Ch093Target
    $uid = Invoke-Ch093Kube get namespace $ns -o 'jsonpath={.metadata.uid}'
    if (!$uid -or $uid -cne $nsIds[$ns]) { throw 'Namespace changed' }
}
function New-Ch093Objects($ns,$file,$names) {
    Confirm-Ch093Lab $ns
    Invoke-Ch093Kube -n $ns create '--dry-run=server' -f $file
    $records = Invoke-Ch093Kube -n $ns create -f $file -o 'go-template={{.kind}}/{{.metadata.name}}={{.metadata.uid}};'
    $seen = @{}
    foreach ($entry in (($records -join '') -split ';')) {
        if (!$entry) { continue }
        $key, $uid = $entry -split '=', 2
        $key = $key.ToLowerInvariant()
        if (!$uid -or $key -notin $names -or $seen.ContainsKey($key)) { throw 'Unexpected creation evidence' }
        $seen[$key] = $uid
    }
    if ($seen.Count -ne $names.Count) { throw 'Inspect partial creation before continuing' }
    foreach ($name in $names) { $ids["$ns/$name"] = $seen[$name] }
}
Confirm-Ch093Target
Invoke-Ch093Kube auth can-i create namespaces
Invoke-Ch093Kube version
Invoke-Ch093Kube get networkpolicies -A
```

Verify CNI enforcement, DNS mode, admission defaults and cluster-wide policies with the platform owner. Stop if either name is already in use. Do not adopt existing namespaces or continue after a partial failure.

```powershell
foreach ($ns in @($alpha,$beta)) {
    Confirm-Ch093Target
    $nsIds[$ns] = Invoke-Ch093Kube create namespace $ns -o 'jsonpath={.metadata.uid}'
    Confirm-Ch093Lab $ns
    $team = $ns.Substring(6)
    Invoke-Ch093Kube label namespace $ns "platform.example.com/team=$team" 'platform.example.com/environment=lab'
    Invoke-Ch093Kube get namespace $ns '--show-labels'
}
```

Record both UIDs and verify the team labels alpha and beta. The beta namespace is a test control, not a production tenant configuration. Keep access restricted until all controls have been tested.

## 4. RBAC: least-privilege namespace access (Lab 02)

A RoleBinding grants namespaced permissions in its own namespace even if it references a ClusterRole. Grants are additive. Check all other bindings and authorizers. Save `alpha-rbac.yaml`.

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: alpha-deployer
  namespace: ch093-alpha
automountServiceAccountToken: false
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: workload-editor
  namespace: ch093-alpha
rules:
- apiGroups: ["apps"]
  resources: ["deployments"]
  verbs: ["get", "list", "watch", "create", "update", "patch"]
- apiGroups: [""]
  resources: ["pods"]
  verbs: ["get", "list", "watch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: alpha-deployer-binding
  namespace: ch093-alpha
subjects:
- kind: ServiceAccount
  name: alpha-deployer
  namespace: ch093-alpha
roleRef:
  kind: Role
  name: workload-editor
  apiGroup: rbac.authorization.k8s.io
```

**Security boundary.** A Deployment editor can influence Pod templates, mounted Secrets, service accounts and network labels. Denial of direct Secret reads cannot establish confidentiality against that editor. For real tenants, isolate sensitive workloads and enforce approved identities, volumes, images and labels before granting workload write access.

```powershell
New-Ch093Objects $alpha '.\alpha-rbac.yaml' @('serviceaccount/alpha-deployer','role/workload-editor','rolebinding/alpha-deployer-binding')
function Test-Ch093Access($ns,$verb,$resource,$expected) {
    Confirm-Ch093Lab $ns
    $identityArgs = @('--as=system:serviceaccount:ch093-alpha:alpha-deployer',
        '--as-group=system:serviceaccounts','--as-group=system:serviceaccounts:ch093-alpha',
        '--as-group=system:authenticated')
    $reply = kubectl --kubeconfig $kube --context $ctx auth can-i $verb $resource -n $ns @identityArgs
    $code = $LASTEXITCODE
    if (@($reply).Count -ne 1) { throw 'No reliable decision' }
    if ($code -eq 0 -and $reply -ceq 'yes') { $actual = 'yes' }
    elseif ($code -eq 1 -and $reply -cmatch '^no( - .+)?$') { $actual = 'no' }
    else { throw 'Review impersonation and authorization errors' }
    "$ns $verb $resource $actual"
    if ($actual -cne $expected) { throw 'Unexpected permission' }
}
Test-Ch093Access $alpha create deployments.apps yes
Test-Ch093Access $beta create deployments.apps no
Test-Ch093Access $alpha get secrets no
Test-Ch093Access $alpha create pods no
Test-Ch093Access $alpha get pods yes
Test-Ch093Access $alpha delete deployments.apps no
Test-Ch093Access $beta get pods no
Test-Ch093Access $alpha patch networkpolicies.networking.k8s.io no
Test-Ch093Access $alpha create rolebindings.rbac.authorization.k8s.io no
```

Impersonating the account and its groups requires specific permissions. If unavailable, mark these cases Not run. A Forbidden response to impersonation or access review is inconclusive. No Secret is requested. These checks cover authorization, not admission.

## 5. Human access and escalation (Lab 03)

**Review only.** Map the verified identity provider group to an approved read role. Keep platform administration and time-limited emergency access separate.

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: alpha-viewers
  namespace: ch093-alpha
subjects:
- kind: Group
  name: k8s-alpha-viewers
  apiGroup: rbac.authorization.k8s.io
roleRef:
  kind: ClusterRole
  name: view
  apiGroup: rbac.authorization.k8s.io
```

Validate the identity provider's actual group claims. The built-in `view` role deliberately excludes Secrets, but other bindings may grant more access. Inspect aggregated rules, custom resources, ConfigMaps and log access for sensitive content. Document onboarding, offboarding and emergency access review.

## 6. ResourceQuota: tenant budgets (Lab 04)

Save `alpha-quota.yaml`. ResourceQuota limits aggregate declared resources and object counts. It does not reserve capacity on nodes. A replica surge can exhaust quota even when the steady-state workload fits.

```yaml
apiVersion: v1
kind: ResourceQuota
metadata:
  name: alpha-budget
  namespace: ch093-alpha
spec:
  hard:
    requests.cpu: "2"
    requests.memory: 4Gi
    limits.cpu: "4"
    limits.memory: 8Gi
    pods: "10"
    services: "5"
    persistentvolumeclaims: "4"
```

```powershell
New-Ch093Objects $alpha '.\alpha-quota.yaml' @('resourcequota/alpha-budget')
Invoke-Ch093Kube -n $alpha describe resourcequota alpha-budget
```

Wait until status.hard reflects the specification and record status.used. At 500m CPU request per Pod, four replicas consume the full two-core request budget. A fifth surge Pod needs another 500m. A Deployment can be accepted while its ReplicaSet receives FailedCreate. Inspect the actual rejection before changing quota.

## 7. LimitRange: defaults and boundaries (Lab 05)

Save `alpha-limitrange.yaml`. These limits apply to individual containers. ResourceQuota aggregates across applicable Pods in the namespace.

```yaml
apiVersion: v1
kind: LimitRange
metadata:
  name: alpha-container-limits
  namespace: ch093-alpha
spec:
  limits:
  - type: Container
    defaultRequest:
      cpu: 100m
      memory: 128Mi
    default:
      cpu: 500m
      memory: 512Mi
    min:
      cpu: 25m
      memory: 32Mi
    max:
      cpu: "2"
      memory: 2Gi
```

```powershell
New-Ch093Objects $alpha '.\alpha-limitrange.yaml' @('limitrange/alpha-container-limits')
Invoke-Ch093Kube -n $alpha describe limitrange alpha-container-limits
```

Save `probe.yaml` for server previews only. Substitute an approved immutable Linux BusyBox digest throughout before cluster use. Run these checks before creating any live Pods. Account for any platform-injected sidecars or runtime overhead.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: admission-probe
  namespace: ch093-alpha
spec:
  automountServiceAccountToken: false
  securityContext:
    runAsNonRoot: true
    runAsUser: 10001
    seccompProfile: {type: RuntimeDefault}
  containers:
    - name: probe
      image: busybox:1.36
      command: ["sh", "-c", "exit 0"]
      securityContext:
        allowPrivilegeEscalation: false
        capabilities: {drop: ["ALL"]}
```

```powershell
Confirm-Ch093Lab $alpha
Invoke-Ch093Kube -n $alpha create '--dry-run=server' -f '.\probe.yaml' -o yaml
```

Expect 100m CPU and 128Mi memory requests with 500m and 512Mi limits. Prepare these independent copies, keeping all security fields. Set CPU request and limit to the same value on each container. Leave memory defaulted.

| File | Containers and CPU per container | Expected admission evidence |
|---|---|---|
| fit.yaml | Two named one and two, 1000m each | Allowed at exactly 2 CPU requested with empty quota usage |
| over-quota.yaml | Same two containers, 1100m each | 2200m total exceeds requests.cpu while both containers fit the LimitRange |
| below-min.yaml | One container, 10m | Below 25m container minimum while aggregate quota fits |

Use this negative preview helper. Inspect the actual error for the named control and resource. RBAC denial, a malformed manifest or another webhook error cannot pass the test.

```powershell
function Test-Ch093Rejection($file) {
    Confirm-Ch093Lab $alpha
    kubectl --kubeconfig $kube --context $ctx -n $alpha create '--dry-run=server' -f $file
    if ($LASTEXITCODE -eq 0) { throw "Unexpected admission of $file" }
}
Invoke-Ch093Kube -n $alpha create '--dry-run=server' -f '.\fit.yaml'
Test-Ch093Rejection '.\over-quota.yaml'
Test-Ch093Rejection '.\below-min.yaml'
```

Server previews do not consume quota persistently. LimitRange defaults apply at admission. Existing Pods retain their specifications. Throttling and OOM kills are runtime symptoms.

## 8. Pod Security Admission (Lab 06)

Pod Security Admission (PSA) uses privileged, baseline and restricted profiles. Pin a version supported by the API server. Start with warn and audit on both new namespaces. Stop on a label conflict and review existing controls. Never lower an existing policy to run this exercise.

```powershell
$profileVersion = Read-Host 'Approved PSA minor, for example v1.34'
if ($profileVersion -cnotmatch '^v1\.[0-9]+$') { throw 'Check PSA version' }
foreach ($ns in @($alpha,$beta)) {
    Confirm-Ch093Lab $ns
    Invoke-Ch093Kube label namespace $ns 'pod-security.kubernetes.io/warn=restricted' "pod-security.kubernetes.io/warn-version=$profileVersion" 'pod-security.kubernetes.io/audit=restricted' "pod-security.kubernetes.io/audit-version=$profileVersion"
}
```

Copy probe.yaml to `psa-negative.yaml` and change only allowPrivilegeEscalation to true. Preview it with server dry run. Expect a warning and an audit annotation when applicable. Audit evidence requires access to the API audit backend. A stricter cluster default or another control may already reject the request. Record the cause and keep that protection in place.

```powershell
Confirm-Ch093Lab $alpha
Invoke-Ch093Kube -n $alpha create '--dry-run=server' -f '.\psa-negative.yaml'
```

After owner review and remediation, enforce restricted on the two empty namespaces. Verify the positive fixture still passes and the negative response specifically cites Pod Security and privilege escalation.

```powershell
foreach ($ns in @($alpha,$beta)) {
    Confirm-Ch093Lab $ns
    Invoke-Ch093Kube label namespace $ns 'pod-security.kubernetes.io/enforce=restricted' "pod-security.kubernetes.io/enforce-version=$profileVersion"
}
Invoke-Ch093Kube -n $alpha create '--dry-run=server' -f '.\probe.yaml'
Test-Ch093Rejection '.\psa-negative.yaml'
```

Enforcement occurs on Pods. A controller object can persist even when admission blocks its Pods. Inspect ReplicaSet events. Applying stricter labels does not evict existing Pods.

## 9. NetworkPolicy: deny by default (Lab 07)

**Approved staging changes.** Establish a positive baseline before introducing isolation. Use only an empty disposable environment where temporary cross-namespace test traffic is explicitly permitted. If platform controls already isolate tenants, keep them in place and document which baseline checks are unavailable.

Save `traffic.yaml` without namespace fields. The commands supply each namespace explicitly. Use the same approved BusyBox digest with httpd, wget, nslookup and timeout. The server returns its namespace via the downward API so a wrong destination is detectable. Pods expire after 30 minutes. Stop and reconcile expired fixtures before continuing.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: server
  labels: {app: server}
spec:
  automountServiceAccountToken: false
  activeDeadlineSeconds: 1800
  securityContext:
    runAsNonRoot: true
    runAsUser: 10001
    seccompProfile: {type: RuntimeDefault}
  containers:
    - name: check
      image: busybox:1.36
      command: ["sh", "-ec", "mkdir -p /tmp/site && echo $TENANT > /tmp/site/index.html && exec httpd -f -p 8080 -h /tmp/site"]
      securityContext:
        allowPrivilegeEscalation: false
        capabilities: {drop: ["ALL"]}
      resources:
        requests: {cpu: 50m, memory: 64Mi}
        limits: {cpu: 100m, memory: 128Mi}
      env:
        - name: TENANT
          valueFrom:
            fieldRef:
              fieldPath: metadata.namespace
      ports:
        - containerPort: 8080
      readinessProbe:
        httpGet: {path: /, port: 8080}
---
apiVersion: v1
kind: Pod
metadata:
  name: client
  labels: {app: client}
spec:
  automountServiceAccountToken: false
  activeDeadlineSeconds: 1800
  securityContext:
    runAsNonRoot: true
    runAsUser: 10001
    seccompProfile: {type: RuntimeDefault}
  containers:
    - name: check
      image: busybox:1.36
      command: ["sleep", "1800"]
      securityContext:
        allowPrivilegeEscalation: false
        capabilities: {drop: ["ALL"]}
      resources:
        requests: {cpu: 50m, memory: 64Mi}
        limits: {cpu: 100m, memory: 128Mi}
---
apiVersion: v1
kind: Service
metadata:
  name: web
spec:
  type: ClusterIP
  selector: {app: server}
  ports:
    - port: 80
      targetPort: 8080
```

```powershell
$addresses = @{}
foreach ($ns in @($alpha,$beta)) {
    New-Ch093Objects $ns '.\traffic.yaml' @('pod/server','pod/client','service/web')
    Invoke-Ch093Kube -n $ns wait '--for=condition=Ready' pod/server pod/client '--timeout=180s'
    $addresses[$ns] = Invoke-Ch093Kube -n $ns get pod/server -o 'jsonpath={.status.podIP}'
    if (!$addresses[$ns]) { throw 'No backend IP' }
    Invoke-Ch093Kube -n $ns get endpointslices -l 'kubernetes.io/service-name=web' -o wide
}
function Confirm-Ch093Path($from,$to) {
    Confirm-Ch093Lab $from
    Confirm-Ch093Lab $to
    foreach ($pair in @(@($from,'client'),@($to,'server'))) {
        $nsName,$roleName = $pair
        $live = Invoke-Ch093Kube -n $nsName get "pod/$roleName" -o json | ConvertFrom-Json
        $uid = $ids["$nsName/pod/$roleName"]
        $ready = @($live.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' })
        if (!$uid -or $live.metadata.uid -cne $uid -or $live.metadata.deletionTimestamp -or $ready.Count -ne 1) {
            throw 'Traffic fixture changed or unavailable'
        }
    }
    $ip = Invoke-Ch093Kube -n $to get pod/server -o 'jsonpath={.status.podIP}'
    if (!$ip -or $ip -cne $addresses[$to]) { throw 'Backend changed' }
    return $ip
}
function Test-Ch093Path($from,$to,$expected) {
    $ip = Confirm-Ch093Path $from $to
    $reply = kubectl --kubeconfig $kube --context $ctx -n $from exec client '--' wget -T 4 -O - "http://${ip}:8080/"
    $code = $LASTEXITCODE
    if ((Confirm-Ch093Path $from $to) -cne $ip) { throw 'Repeat the controls' }
    "$from to $to exit=$code"
    if ($expected -eq 'allow') {
        if ($code -ne 0 -or @($reply).Count -ne 1 -or $reply -cne $to) { throw 'Positive control failed' }
    } elseif ($expected -eq 'block') {
        if ($code -eq 0) { throw 'Unexpected connectivity' }
        'Candidate block only. Inspect stderr, endpoint health and CNI evidence.'
    } else { throw 'Unknown expectation' }
}
foreach ($from in @($alpha,$beta)) {
    foreach ($to in @($alpha,$beta)) { Test-Ch093Path $from $to allow }
}
```

Expect four correct responses before isolation. Confirm that EndpointSlices list the respective ready server address on 8080. Save `alpha-default-deny.yaml`.

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: default-deny
  namespace: ch093-alpha
spec:
  podSelector: {}
  policyTypes: ["Ingress", "Egress"]
```

```powershell
New-Ch093Objects $alpha '.\alpha-default-deny.yaml' @('networkpolicy/default-deny')
Invoke-Ch093Kube -n $alpha get networkpolicies -o yaml
```

After the CNI converges, open fresh connections. Alpha client to alpha server and both cross-namespace paths should now fail. Beta to beta must still work. After confirming the endpoints still have the original IPs, run the intermediate checks.

```powershell
Test-Ch093Path $beta $beta allow
Test-Ch093Path $alpha $alpha block
Test-Ch093Path $alpha $beta block
Test-Ch093Path $beta $alpha block
```

Check for other permits if any isolated path succeeds. Standard NetworkPolicy allows the union of matching rules per direction. Both source egress and destination ingress must permit a new connection. Replies to permitted connections are implicitly allowed. Node and host-network traffic need separate review.

## 10. Controlled DNS and intra-tenant access (Lab 08)

Save `alpha-web.yaml`. Within a peer, podSelector alone matches Pods in the policy namespace. Even though beta uses identical labels it cannot match these peers.

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: client-egress
  namespace: ch093-alpha
spec:
  podSelector:
    matchLabels: {app: client}
  policyTypes: [Egress]
  egress:
    - to:
        - podSelector:
            matchLabels: {app: server}
      ports:
        - {protocol: TCP, port: 8080}
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: server-ingress
  namespace: ch093-alpha
spec:
  podSelector:
    matchLabels: {app: server}
  policyTypes: [Ingress]
  ingress:
    - from:
        - podSelector:
            matchLabels: {app: client}
      ports:
        - {protocol: TCP, port: 8080}
```

```powershell
New-Ch093Objects $alpha '.\alpha-web.yaml' @('networkpolicy/client-egress','networkpolicy/server-ingress')
Invoke-Ch093Kube -n $alpha exec client '--' cat /etc/resolv.conf
Invoke-Ch093Kube -n kube-system get pods -l 'k8s-app=kube-dns' -o wide
Invoke-Ch093Kube -n kube-system get services -o wide
```

Compare the client resolver with the DNS Service, actual endpoint labels and CNI handling of Service translation. Save `alpha-dns.yaml` only for the matching Pod-backed resolver design. NodeLocal DNSCache or managed DNS can use a different destination. Obtain the platform-specific narrow rule in that case. Do not allow all egress to compensate.

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-dns
  namespace: ch093-alpha
spec:
  podSelector:
    matchLabels: {app: client}
  policyTypes: ["Egress"]
  egress:
  - to:
    - namespaceSelector:
        matchLabels:
          kubernetes.io/metadata.name: kube-system
      podSelector:
        matchLabels:
          k8s-app: kube-dns
    ports:
    - protocol: UDP
      port: 53
    - protocol: TCP
      port: 53
```

```powershell
New-Ch093Objects $alpha '.\alpha-dns.yaml' @('networkpolicy/allow-dns')
```

The DNS namespaceSelector and podSelector are in one peer, so both must match. Separate list items would allow either peer. Allow UDP and TCP 53 for DNS. This does not restrict which names can be queried.

## 11. Verify isolation with real traffic (Lab 09)

After convergence run each check on a fresh connection. Direct Pod IP tests avoid DNS and Service translation. The final pair tests the actual Service name and port.

```powershell
Test-Ch093Path $alpha $alpha allow
Test-Ch093Path $beta $beta allow
Test-Ch093Path $beta $alpha block
Test-Ch093Path $alpha $beta block
Invoke-Ch093Kube -n $alpha exec client '--' timeout 8 nslookup web
$body = Invoke-Ch093Kube -n $alpha exec client '--' wget -T 4 -qO- 'http://web:80/'
if (@($body).Count -ne 1 -or $body -cne $alpha) { throw 'Service response mismatch' }
Invoke-Ch093Kube -n $alpha get 'pods,services,endpointslices,networkpolicies' -o wide
Invoke-Ch093Kube -n $alpha get events '--sort-by=.metadata.creationTimestamp'
```

| New TCP connection | Baseline | Alpha default deny | After scoped allows |
|---|---|---|---|
| Alpha to alpha | Allow | Block | Allow |
| Beta to alpha | Allow | Block | Block at alpha ingress |
| Alpha to beta | Allow | Block | Block at alpha egress |
| Beta to beta | Allow | Allow | Allow |

Recheck both positive paths after negative tests. A failed exec, missing binary, expired Pod, stale address, HTTP error or unavailable server invalidates a negative result. Correlate expected failures with flow logs or CNI diagnostics where available. Compare the lookup with the alpha Service VIP. Direct success with failed DNS suggests a resolver path issue. Successful DNS with failed Service traffic calls for EndpointSlice, port mapping and dataplane checks. Record UTC, namespace UIDs, CNI version, exact selectors, destination IP, port and evidence. These checks cover selected IPv4 paths only.

## 12. Service accounts and workload identity (Lab 10)

**Design example only.** The traffic fixtures already disable token mounting at Pod level. Create one service account per workload trust boundary. Disable automatic token mounting when the application does not call the Kubernetes API:

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: alpha-api
  namespace: ch093-alpha
automountServiceAccountToken: false
```

Inspect the actual admitted Pod for projected tokens and injected identity volumes. Pod settings can override service account defaults. A Deployment author can choose another service account unless admission restricts that choice. For cloud API access, use the provider's workload identity mechanism (EKS Pod Identity/IRSA, AKS Workload Identity or GKE Workload Identity Federation) with narrowly scoped IAM. Kubernetes RBAC and cloud IAM are separate authorization systems. Avoid long-lived service-account token Secrets and do not store credentials in Git.

## 13. Namespace lifecycle through GitOps (Lab 11)

Use [Chapter 091](091-gitops-with-argo-cd-and-flux.md) to separate platform-owned tenant controls from application delivery.

| Protected path | Allowed changes |
|---|---|
| platform/tenants/alpha/ | Namespace labels, roles, quota, defaults, identities and network policies |
| platform/policies/ | Admission and exception controls |
| apps/alpha/ | Approved workloads within the alpha destination |
| environments/ | Reviewed revision pins per environment |

Platform owns namespace creation and cluster-scoped controls. Tenants may propose approved namespaced workload changes. Configure Argo CD AppProjects or Flux reconciliation permissions so a tenant cannot deploy cluster-scoped resources or write into another tenant's namespace. Protect main branches and require code owners, automated schema/policy tests, staging promotion and documented rollback. Verify effective controller permissions independently. Provision controls before tenant write access. Do not allow an application reconciler to prune the namespace or its guardrails.

## 14. Admission policy and exception governance (Lab 12)

Adapt the [Chapter 092](092-policy-as-code-with-kyverno-and-gatekeeper.md) label exercise to the intended tenant scope. Its original policy targets policy-lab and checks a nonempty label only. Enforce the actual namespace-to-team mapping and protect trusted labels. Validate service account choices, registries and resources separately. Use audit before enforce and avoid contradictory controls. Explicitly document exception scope, reason, owner, expiration, approver and monitoring. Never use a broad exemption for all tenant namespaces to resolve one application issue.

## 15. Troubleshooting and incident recovery (Lab 13)

| Symptom | Likely control | Investigation | Safe response |
|---|---|---|---|
| 403 Forbidden | Authorization or admission | Response reason, access review, quota and policy evidence | Correct only the identified cause |
| `exceeded quota` | ResourceQuota | `kubectl describe quota` | Right-size request or approved budget |
| Pod rejected by PSA | Pod Security Admission | Events, namespace labels, Pod spec | Correct the Pod template |
| Service unreachable | NetworkPolicy/CNI/DNS | Positive/negative tests, CNI logs | Restore narrow necessary flow |
| GitOps sync failure | Ownership/admission | Controller events, policy errors | Revert bad Git revision |
| Pods Pending | Scheduling/capacity | Events, requests, nodes, taints | Adjust capacity or requests |

**Recovery exercise.** Use the transition in sections 9–11. Measure the interval from observed denial to restored alpha HTTP and DNS while both cross-tenant paths remain blocked. Adding another empty deny policy cannot cancel an existing allow. For GitOps-managed objects correct the owning revision and verify reconciliation. Keep emergency access audited and time-limited.

## 16. Operational acceptance (Lab 14)

Record Pass, Fail or Not run per control. Separate schema checks and modeled results from live authorization, admission and traffic evidence.

- [ ] Tenant ownership, inventory, lifecycle and cost center documented.
- [ ] Deployment editor permissions, indirect Secret access and admission restrictions reviewed.
- [ ] Cross-tenant authorization and Secret access negative tests denied.
- [ ] ResourceQuota and LimitRange defaults/denials demonstrated.
- [ ] Pod Security warn/audit and enforce behavior verified.
- [ ] CNI NetworkPolicy enforcement demonstrated with positive and negative traffic controls.
- [ ] Required DNS, observability and service flows remain functional.
- [ ] Workload identities have least-privilege Kubernetes and cloud permissions.
- [ ] GitOps scope, approvals, policy exceptions and rollback tested.
- [ ] Alerting, incident evidence, escalation and deletion procedures reviewed.
- [ ] Lab execution evidence and independent technical review recorded before marking Complete.

## Cleanup and rollback

Use the original session after explicit disposal approval. Save evidence and stop if any object changed ownership, is shared, has unexpected dependents or is reconciled from Git. The UID check cannot prevent concurrent replacement. For partial runs reconcile the inventory manually with the platform owner.

```powershell
function Remove-Ch093Object($ns,$name) {
    Confirm-Ch093Lab $ns
    $uid = Invoke-Ch093Kube -n $ns get $name -o 'jsonpath={.metadata.uid}'
    if (!$uid -or $uid -cne $ids["$ns/$name"]) { throw 'Object changed' }
    Invoke-Ch093Kube -n $ns delete $name '--timeout=90s'
}
foreach ($ns in @($alpha,$beta)) {
    Confirm-Ch093Lab $ns
    Invoke-Ch093Kube -n $ns get 'deployments,pods,services,pvc,roles,rolebindings,networkpolicies'
}
```

For a successful full run, revoke access first and remove workloads before relaxing isolation. Keep the restricted namespace labels in place.

```powershell
Remove-Ch093Object $alpha 'rolebinding/alpha-deployer-binding'
foreach ($ns in @($alpha,$beta)) {
    foreach ($obj in @('pod/client','service/web','pod/server')) {
        Remove-Ch093Object $ns $obj
    }
}
foreach ($obj in @('role/workload-editor','serviceaccount/alpha-deployer',
    'networkpolicy/client-egress','networkpolicy/server-ingress','networkpolicy/allow-dns',
    'networkpolicy/default-deny','limitrange/alpha-container-limits','resourcequota/alpha-budget')) {
    Remove-Ch093Object $alpha $obj
}
```

Recheck both inventories and report residual resources. Leave namespace retirement to the owner after full namespaced resource discovery, GitOps checks, PVC and backing storage review, retention approval and UID verification. Preserve unrelated resources.

## References

- [Multi-tenancy](https://kubernetes.io/docs/concepts/security/multi-tenancy/)
- [RBAC authorization](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [RBAC good practices](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)
- [Resource quotas](https://kubernetes.io/docs/concepts/policy/resource-quotas/)
- [Limit ranges](https://kubernetes.io/docs/concepts/policy/limit-range/)
- [Pod Security Admission](https://kubernetes.io/docs/concepts/security/pod-security-admission/)
- [Pod Security Standards](https://kubernetes.io/docs/concepts/security/pod-security-standards/)
- [Network policies](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [DNS for Services and Pods](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/)
- [Service accounts for Pods](https://kubernetes.io/docs/tasks/configure-pod-container/configure-service-account/)
- [Authorization checks](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)
- [NodeLocal DNSCache](https://kubernetes.io/docs/tasks/administer-cluster/nodelocaldns/)

**Status — Draft.** Runtime validation and independent technical review remain pending.

---

[← Previous · 092](092-policy-as-code-with-kyverno-and-gatekeeper.md) · [Chapter index](../README.md) · [Next · Chapter 094 — Kubernetes Cost Management and FinOps →](094-kubernetes-cost-management-and-finops.md)
