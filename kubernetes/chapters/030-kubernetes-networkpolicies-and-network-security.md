# Chapter 030 — Kubernetes NetworkPolicies and Network Security

**Track:** Kubernetes Administration · **Part 06 — Kubernetes Networking (final capstone)**  
**Status:** Draft — first content review complete, live validation pending  
**Audience:** SRE, DBRE, Kubernetes administrators, platform engineers  
**Prerequisites:** Chapters 026–029; PowerShell 7.3+, Docker Desktop in Linux mode, kind, kubectl and Helm 3.13+

## 1. Production scenario

An internal API must accept connections from an approved frontend but reject other workloads. The API also requires DNS and access to a database. A default-deny policy is deployed; suddenly DNS resolution fails and the application cannot connect to its database. Operators need to distinguish policy denial from DNS, Service, EndpointSlice, CNI, or application failure, and recover without broadly reopening traffic.

The labs use an NGINX stand-in for the API and exercise client-to-API traffic and DNS. The database leg is a design exercise in section 11. No database is deployed.

### Learning objectives

1. Explain NetworkPolicy's L3/L4 semantics and the difference between ingress and egress isolation.
2. Verify that the installed CNI actually enforces NetworkPolicy.
3. Implement namespace-wide default deny, allowlisted ingress, egress, and DNS exceptions.
4. Understand Pod and namespace selectors, additive policies, ports, and IPBlock caveats.
5. Reproduce and diagnose cross-namespace and DNS failures.
6. Validate enforcement using allowed and denied probes, not just API acceptance.
7. Produce a rollback plan, security acceptance report, and monitoring checklist.

## 2. Security architecture and limits

For each new Pod-to-Pod TCP connection, evaluate two independent questions.

```mermaid
flowchart TD
  A[New connection] --> B{Source egress permits it?}
  B -->|No| C[Blocked]
  B -->|Yes| D{Destination ingress permits it?}
  D -->|No| C
  D -->|Yes| E[Allowed by standard policy]
  E --> F[Check routing and listener]
```

This is a decision model. A DNS lookup is a separate connection with a different destination and port. A successful lookup says nothing about access to TCP 80.

NetworkPolicy is a **namespaced, declarative** API. Policies select Pods in their own namespace. If any ingress policy selects a Pod, ingress becomes isolated and only explicitly allowed ingress traffic is permitted. Egress isolation works independently. Multiple policies are **additive**: they allow a union of traffic and do not create ordered deny rules. For Pod-to-Pod traffic, both source egress and destination ingress must allow the connection when each side is isolated.

For ordinary traffic between separate Pods, a direction with no selecting policy is open under standard NetworkPolicy. A selected direction with no matching allow rule is closed. Replies to permitted connections are implicitly allowed. You do not need an extra policy for the client's ephemeral return port. Existing connections can behave differently across implementations after policy changes, so use fresh connections.

A policy with `podSelector: {}` selects every Pod in its namespace. With `policyTypes: [Ingress]`, an omitted ingress list or `ingress: []` grants nothing, whereas `ingress: [{}]` allows every source and port. Another policy cannot subtract that permission. Traffic from a Pod's own node is a special case. A passing kubelet readiness probe cannot establish reachability from another Pod.

NetworkPolicy does **not** itself provide application-layer HTTP authorization, TLS, identity-based service authorization, or a general-purpose firewall for all host/node traffic. Standard NetworkPolicy supports TCP, UDP, and SCTP where supported; it cannot reliably express FQDN allowlists or HTTP paths. Some CNIs offer additional proprietary policy APIs.

**Important:** NetworkPolicy enforcement depends on the CNI. The Kubernetes API may accept resources even when no implementation enforces them. NetworkPolicy behavior around NAT, external load balancers, hostNetwork Pods, and node-originated traffic can vary. Validate actual packet paths in the target platform.

## 3. Lab prerequisites and safeguards

All labs are intended for a disposable cluster. **Do not run default-deny policies in production without an inventory, tested allow rules, and a rollback window.**

This example follows the Cilium kind installation guide with kube-proxy retained. Verify that the kind node image and host kernel meet Cilium's requirements. Use a fresh cluster. The default CNI is disabled at creation, so nodes may be NotReady until the networking plugin starts. Never install a second CNI over an existing one for this exercise.

Use PowerShell on Windows with Docker Desktop in Linux container mode, kind and kubectl. Confirm the local Docker engine and use one session throughout the exercise. Keep the working folder private and outside Git. Use a disposable three-node cluster with access to `busybox:1.36.1` and `nginx:stable`. Record resolved image IDs because tags may change. Use PowerShell 7.3+ for native argument passing.

```powershell
helm version
docker context show
docker version
kind version
kubectl version --client
```

Run one block at a time and stop on unexpected errors.

```powershell
# Use a fresh PowerShell session. Close it after cleanup to drop the provider setting.
if ($env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Use a local Docker context without environment overrides' }
$env:KIND_EXPERIMENTAL_PROVIDER = 'docker'
$labEndpoint = docker context inspect --format '{{.Endpoints.docker.Host}}'
if ($LASTEXITCODE -ne 0 -or !$labEndpoint -or $labEndpoint -notmatch '^(npipe:////[.]/pipe/|unix:///)') {
    throw 'Check the local Docker Desktop pipe or Unix socket before creating lab resources'
}
$labEndpoint
if ((Read-Host 'Verify the displayed endpoint belongs to your local Docker Desktop. Type LOCAL to continue') -cne 'LOCAL') {
    throw 'Local engine not confirmed'
}
$engine = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine) { throw 'Check Docker context' }
$existing = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch030') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch030 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
@'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
networking:
  disableDefaultCNI: true
nodes:
  - role: control-plane
  - role: worker
  - role: worker
'@ | Set-Content -Encoding ascii .\kind-config.yaml
kind create cluster --name k8s-admin-ch030 --config .\kind-config.yaml --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch030-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch030Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch030 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context

Invoke-Ch030Kubectl get nodes -o wide
Invoke-Ch030Kubectl version
$clusterUid = Invoke-Ch030Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify `kind-k8s-admin-ch030`, one control plane and two workers. Use the default IPv4 kind address ranges and cluster.local DNS domain. Stop if Docker lacks capacity, images are inaccessible, or the topology differs. Keep this session open through cleanup.

```powershell
$expected = @('k8s-admin-ch030-control-plane','k8s-admin-ch030-worker','k8s-admin-ch030-worker2')
$inventory = Invoke-Ch030Kubectl get nodes -o json | ConvertFrom-Json
if (Compare-Object $expected $inventory.items.metadata.name) { throw 'Unexpected nodes' }
New-Item -ItemType Directory -Path .\evidence -ErrorAction Stop | Out-Null
```

Install the pinned chart only after the topology and cluster checks above.

```powershell
helm install cilium oci://quay.io/cilium/charts/cilium --version 1.20.6 `
  --kubeconfig $labConfig --kube-context kind-k8s-admin-ch030 `
  --namespace kube-system --set image.pullPolicy=IfNotPresent --set ipam.mode=kubernetes
if ($LASTEXITCODE -ne 0) { throw 'Inspect Cilium installation' }
Invoke-Ch030Kubectl -n kube-system rollout status daemonset/cilium --timeout=300s
Invoke-Ch030Kubectl -n kube-system rollout status deployment/cilium-operator --timeout=300s
Invoke-Ch030Kubectl wait --for=condition=Ready nodes --all --timeout=300s
Invoke-Ch030Kubectl -n kube-system rollout status deployment/coredns --timeout=180s
Invoke-Ch030Kubectl -n kube-system get pods -o wide
Invoke-Ch030Kubectl get networkpolicies -A
Invoke-Ch030Kubectl get ciliumnetworkpolicies.cilium.io -A
Invoke-Ch030Kubectl get ciliumclusterwidenetworkpolicies.cilium.io
```

Record versions, node placement and any existing policies. Stop if other policies affect these clients or DNS. A ready agent proves neither ingress nor egress enforcement. Start the evidence table in section 10 now. Run probes from all three clients before changing any rule.

Lab design uses two namespaces and three client Pods.

- `ch030-app`: `api` and `client-internal`.
- `ch030-client`: `client-allowed` and `client-blocked`.
- The API is an NGINX deployment and ClusterIP Service on TCP 80.
- Client Pods use `busybox:1.36.1` and run `sleep 36000`.

## 4. Lab 1 — Deploy and verify the baseline

```powershell
@'
apiVersion: v1
kind: Namespace
metadata:
  name: ch030-app
---
apiVersion: v1
kind: Namespace
metadata:
  name: ch030-client
  labels:
    access-group: approved
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: api
  namespace: ch030-app
spec:
  replicas: 1
  selector:
    matchLabels:
      app: api
  template:
    metadata:
      labels:
        app: api
    spec:
      containers:
        - name: nginx
          image: nginx:stable
          ports:
            - containerPort: 80
          readinessProbe:
            httpGet:
              path: /
              port: 80
            initialDelaySeconds: 2
            periodSeconds: 5
---
apiVersion: v1
kind: Service
metadata:
  name: api
  namespace: ch030-app
spec:
  selector:
    app: api
  ports:
    - name: http
      port: 80
      targetPort: 80
---
apiVersion: v1
kind: Pod
metadata:
  name: client-internal
  namespace: ch030-app
  labels:
    role: internal
spec:
  containers:
    - name: busybox
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 36000"]
---
apiVersion: v1
kind: Pod
metadata:
  name: client-allowed
  namespace: ch030-client
  labels:
    role: allowed
spec:
  containers:
    - name: busybox
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 36000"]
---
apiVersion: v1
kind: Pod
metadata:
  name: client-blocked
  namespace: ch030-client
  labels:
    role: blocked
spec:
  containers:
    - name: busybox
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 36000"]
'@ | Set-Content -Encoding ascii .\ch030-baseline.yaml
```

```powershell
Invoke-Ch030Kubectl create -f .\ch030-baseline.yaml
$nsIds = @{}
foreach ($ns in 'ch030-app','ch030-client') {
    $nsIds[$ns] = Invoke-Ch030Kubectl get namespace $ns -o jsonpath='{.metadata.uid}'
    if (!$nsIds[$ns]) { throw 'Missing namespace UID' }
}
Invoke-Ch030Kubectl -n ch030-app rollout status deployment/api --timeout=180s
$clients = [ordered]@{'client-allowed'='ch030-client'; 'client-blocked'='ch030-client'; 'client-internal'='ch030-app'}
$clientIds = @{}
foreach ($client in $clients.Keys) {
    Invoke-Ch030Kubectl -n ($clients[$client]) wait --for=condition=Ready "pod/$client" --timeout=180s
    $clientIds[$client] = Invoke-Ch030Kubectl -n ($clients[$client]) get pod $client -o jsonpath='{.metadata.uid}'
    if (!$clientIds[$client]) { throw 'Missing client identity' }
    Invoke-Ch030Kubectl -n ($clients[$client]) exec $client '--' cat /etc/resolv.conf
}
Invoke-Ch030Kubectl -n ch030-app get 'pods,svc,endpointslices' -o wide
Invoke-Ch030Kubectl -n ch030-client get pods -o wide --show-labels
$vip = Invoke-Ch030Kubectl -n ch030-app get service api -o jsonpath='{.spec.clusterIP}'
$api = (Invoke-Ch030Kubectl -n ch030-app get pods -l app=api -o json | ConvertFrom-Json).items[0]
$direct = $api.status.podIP
if (!$vip -or !$direct -or !$api.metadata.uid) { throw 'Missing API identity' }
```

Define the probes once. Each HTTP test opens a new connection to a numeric address. The remote shell prints the tool's result separately so a failed kubectl exec stops the lab. A timeout or refusal before any HTTP response supports a connectivity failure. An HTTP response proves a server answered even if the body later times out. Only the controlled policy changes and recovery can link that failure to policy.

```powershell
function Test-Ch030Path {
    param([string]$Client, [string]$Target, [bool]$ExpectOpen)
    $namespace = $clients[$Client]
    foreach ($attempt in 1..4) {
        if ($Target -eq 'DNS') {
            $lines = Invoke-Ch030Kubectl -n $namespace exec $Client '--' sh -c 'nslookup -type=a api.ch030-app.svc.cluster.local. 2>&1; echo result=$?'
            $ok = ($lines -match '^result=0$') -and ($lines -match ('^Address.*\s' + [regex]::Escape($vip) + '\s*$'))
        } else {
            $lines = Invoke-Ch030Kubectl -n $namespace exec $Client '--' sh -c 'wget -T 3 -S -O /dev/null http://$1/ 2>&1; echo result=$?' probe $Target
            $ok = ($lines -match '^result=0$') -and ($lines -match 'HTTP/\S+ 200\b')
        }
        $failed = ($lines -match '^result=[1-9][0-9]*$') -and ($lines -match 'timed out|refused|no servers could be reached')
        if ($Target -ne 'DNS' -and ($lines -match 'HTTP/\S+ [0-9]{3}\b')) { $failed = $false }
        if ($Target -eq 'DNS' -and ($lines -match '^Name:|NXDOMAIN|SERVFAIL|NOERROR|server can.t find .*REFUSED')) { $failed = $false }
        $record = "$([DateTime]::UtcNow.ToString("o")) $Client $Target attempt=$attempt " + ($lines -join ' ')
        $record | Tee-Object -FilePath .\evidence\probes.txt -Append | Out-Host
        if (($ExpectOpen -and $ok) -or (!$ExpectOpen -and $failed)) { return }
        Start-Sleep 2
    }
    throw "Inspect unexpected result for $Client to $Target"
}
function Test-Ch030Matrix {
    param([string]$Phase, [bool]$DnsOpen, [string[]]$Allowed)
    $Phase | Tee-Object -FilePath .\evidence\probes.txt -Append | Out-Host
    $currentVip = Invoke-Ch030Kubectl -n ch030-app get service api -o jsonpath='{.spec.clusterIP}'
    if ($currentVip -cne $vip) { throw 'Service address changed. Repeat baseline.' }
    $slices = (Invoke-Ch030Kubectl -n ch030-app get endpointslices -l kubernetes.io/service-name=api -o json | ConvertFrom-Json).items
    $ready = @($slices | ForEach-Object { $_.endpoints } | Where-Object {
        $_.conditions.ready -eq $true -and !$_.conditions.terminating
    })
    $targets = @($ready | ForEach-Object {
        if ($_.targetRef.kind -ne 'Pod' -or !$_.targetRef.uid) { throw 'Unexpected API endpoint target' }
        "$($_.targetRef.uid)/$($_.addresses[0])"
    } | Sort-Object -Unique)
    if ($targets.Count -ne 1 -or $targets[0] -ne "$($api.metadata.uid)/$direct") { throw 'Backend changed or unready. Recheck baseline.' }
    foreach ($client in $clients.Keys) {
        $source = Invoke-Ch030Kubectl -n ($clients[$client]) get pod $client -o json | ConvertFrom-Json
        if (!$clientIds[$client] -or $source.metadata.uid -cne $clientIds[$client] -or $source.metadata.deletionTimestamp -or
            !($source.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' })) {
            throw 'Source Pod changed or unready. Repeat baseline.'
        }
        Test-Ch030Path $client DNS $DnsOpen
        foreach ($address in $direct,$vip) {
            Test-Ch030Path $client $address ($Allowed -contains $client)
        }
    }
}
$allClients = @($clients.Keys)
$both = @('client-allowed','client-internal')
Test-Ch030Matrix baseline $true $allClients
```

Require the API A record and HTTP 200 on both paths for every client. If the EndpointSlice is still converging, inspect it and repeat the baseline. Record any retries. Repeat each phase after convergence and investigate inconsistent results. The helper assumes the supplied BusyBox output format and IPv4. Count duplicate reports of the same Pod UID and IPv4 address once. A DNS reply followed by a timeout, an HTTP error or an unfamiliar diagnostic leaves denial unproven.

## 5. Lab 2 — Namespace default-deny ingress and egress

```powershell
@'
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: default-deny-all
  namespace: ch030-app
spec:
  podSelector: {}
  policyTypes: [Ingress, Egress]
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: default-deny-all
  namespace: ch030-client
spec:
  podSelector: {}
  policyTypes: [Ingress, Egress]
'@ | Set-Content -Encoding ascii .\ch030-default-deny.yaml
```

```powershell
Invoke-Ch030Kubectl apply -f .\ch030-default-deny.yaml
Invoke-Ch030Kubectl get networkpolicy -A
Test-Ch030Matrix isolated $false @()
```

Expect DNS and both numeric HTTP paths to fail for all clients on this cluster. If only DNS fails, the application path has not been shown to be isolated. If DNS still works, inspect the resolver path and node-local exceptions. Investigate unexpected successes, existing allows and agent health before continuing. This phase alone cannot determine which direction blocked the request.

## 6. Lab 3 — Restore DNS egress safely

Discover the actual DNS Service, endpoints and labels:

```powershell
Invoke-Ch030Kubectl -n kube-system get svc kube-dns -o wide
Invoke-Ch030Kubectl get namespace kube-system --show-labels
Invoke-Ch030Kubectl -n kube-system get pods --show-labels
Invoke-Ch030Kubectl -n kube-system get endpointslices -l kubernetes.io/service-name=kube-dns
```

The example below assumes CoreDNS Pods have label `k8s-app: kube-dns` and reside in namespace `kube-system`. **Verify and adjust labels first.** Namespace label `kubernetes.io/metadata.name` is normally set by Kubernetes, but verify it too.

```powershell
@'
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-dns-egress
  namespace: ch030-client
spec:
  podSelector: {}
  policyTypes: [Egress]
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
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-dns-egress
  namespace: ch030-app
spec:
  podSelector: {}
  policyTypes: [Egress]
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
'@ | Set-Content -Encoding ascii .\ch030-dns-egress.yaml
```

```powershell
Invoke-Ch030Kubectl apply -f .\ch030-dns-egress.yaml
Test-Ch030Matrix dns-only $true @()
```

**Expected:** DNS lookup succeeds, but HTTP still fails because API ingress and client egress are denied. If DNS does not recover, inspect CNI service NAT behavior, actual DNS endpoint labels, node-local DNS configuration, and whether the DNS Pods themselves have restrictive ingress policies. A NodeLocal DNSCache setup may need a different exception.

## 7. Lab 4 — Allow approved client traffic

```powershell
@'
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-approved-api-ingress
  namespace: ch030-app
spec:
  podSelector:
    matchLabels:
      app: api
  policyTypes: [Ingress]
  ingress:
    - from:
        - namespaceSelector:
            matchLabels:
              access-group: approved
          podSelector:
            matchLabels:
              role: allowed
      ports:
        - protocol: TCP
          port: 80
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-approved-api-egress
  namespace: ch030-client
spec:
  podSelector:
    matchLabels:
      role: allowed
  policyTypes: [Egress]
  egress:
    - to:
        - namespaceSelector:
            matchLabels:
              kubernetes.io/metadata.name: ch030-app
          podSelector:
            matchLabels:
              app: api
      ports:
        - protocol: TCP
          port: 80
'@ | Set-Content -Encoding ascii .\ch030-allow-api.yaml
```

The namespaceSelector and podSelector under **one** `from` item are ANDed. Separate list items would be ORed and could accidentally broaden access.

```powershell
Invoke-Ch030Kubectl apply -f .\ch030-allow-api.yaml
Test-Ch030Matrix approved $true @('client-allowed')
```

Only the approved client should succeed. The blocked client shares its namespace but lacks the required role. At this point the blocked client also lacks an egress allow. Its failure alone cannot prove that the API's ingress rule is correct.

## 8. Lab 5 — Same-namespace access and selector semantics

The `client-internal` Pod in `ch030-app` is blocked by default-deny egress, and the API has no matching ingress allow. Add both sides.

```powershell
@'
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-internal-api-ingress
  namespace: ch030-app
spec:
  podSelector:
    matchLabels:
      app: api
  policyTypes: [Ingress]
  ingress:
    - from:
        - podSelector:
            matchLabels:
              role: internal
      ports:
        - protocol: TCP
          port: 80
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-internal-api-egress
  namespace: ch030-app
spec:
  podSelector:
    matchLabels:
      role: internal
  policyTypes: [Egress]
  egress:
    - to:
        - podSelector:
            matchLabels:
              app: api
      ports:
        - protocol: TCP
          port: 80
'@ | Set-Content -Encoding ascii .\ch030-internal.yaml
```

```powershell
Invoke-Ch030Kubectl apply -f .\ch030-internal.yaml
Test-Ch030Matrix internal $true $both
```

The bare peer Pod selector selects Pods in the policy's own namespace. The internal client now provides a working control while you change permissions for the cross-namespace client.

## 9. Lab 6 — Isolate each direction and restore access

Remove one allow at a time while retaining both default-deny policies. DNS should continue working for everyone. The internal client should keep reaching both addresses. The blocked client should remain blocked. Use the same session and unchanged manifests.

```powershell
foreach ($direction in 'ingress','egress') {
    $where = if ($direction -eq 'ingress') { 'ch030-app' } else { 'ch030-client' }
    $rule = "allow-approved-api-$direction"
    Test-Ch030Matrix "before-$direction" $true $both
    try {
        Invoke-Ch030Kubectl -n $where delete networkpolicy $rule
        Invoke-Ch030Kubectl -n ch030-app get networkpolicy -o yaml
        Invoke-Ch030Kubectl -n ch030-client get networkpolicy -o yaml
        Test-Ch030Matrix "without-$direction" $true @('client-internal')
    } finally {
        Invoke-Ch030Kubectl apply -f .\ch030-allow-api.yaml
    }
    Test-Ch030Matrix "restored-$direction" $true $both
}
```

Next, change only the source namespace label while preserving the Pod role and the client's egress permission. This tests the namespace half of the combined ingress peer selector.

```powershell
try {
    Invoke-Ch030Kubectl label namespace ch030-client access-group=paused --overwrite
    Test-Ch030Matrix namespace-paused $true @('client-internal')
} finally {
    Invoke-Ch030Kubectl label namespace ch030-client access-group=approved --overwrite
}
Test-Ch030Matrix namespace-restored $true $both
```

If interrupted, inspect the two namespaces, restore the approved label and reapply the approved pair before repeating recovery checks. A failed assertion can skip the commands following a finally block. Never remove the default denies to recover one path.

### Triage by symptom

| Observation | Next check |
|---|---|
| DNS fails while numeric HTTP succeeds | Resolver, DNS peers, UDP and TCP 53, node-local cache |
| No ready endpoint | Pod readiness, selector and EndpointSlice updates |
| Only VIP fails | Service translation, target port and CNI handling of NAT |
| Both numeric paths fail for one client | Compare source egress, destination ingress and workload labels with a working client |
| Both numeric paths fail for every client unexpectedly | Listener, backend health, routes, agent state and shared policies |
| Unexpected access persists | Other selecting allows, nonstandard policy resources, labels and enforcement mode |

Kubernetes has no standard per-packet NetworkPolicy denial event. When available, correlate CNI verdicts with the probe timestamp, source, destination and port. Protect flow metadata. A blocked path without a policy verdict is an observation, not a packet-level diagnosis.

## 10. Lab 7 — Part 06 networking acceptance project

Run the final matrix and verify application access by name from both intended clients.

```powershell
Test-Ch030Matrix final $true $both
foreach ($client in $both) {
    Invoke-Ch030Kubectl -n ($clients[$client]) exec $client '--' wget -T 4 -S -O /dev/null http://api.ch030-app.svc.cluster.local/
}
Invoke-Ch030Kubectl get nodes -o wide
Invoke-Ch030Kubectl get namespace ch030-client ch030-app kube-system --show-labels
Invoke-Ch030Kubectl -n ch030-app get 'pods,svc,endpointslices,networkpolicies' -o wide
Invoke-Ch030Kubectl -n ch030-client get 'pods,networkpolicies' -o wide
```

Use this as the expected matrix. Each client column covers **both** numeric HTTP paths. Record actual results separately for each address. DNS refers to the three clients, not the NGINX container.

| Phase | DNS | Allowed | Blocked | Internal |
|---|---|---|---|---|
| Baseline | Yes | 200 | 200 | 200 |
| Isolated | No | Denied | Denied | Denied |
| DNS only | Yes | Denied | Denied | Denied |
| Approved | Yes | 200 | Denied | Denied |
| Internal | Yes | 200 | Denied | 200 |
| Without approved ingress | Yes | Denied | Denied | 200 |
| Ingress restored | Yes | 200 | Denied | 200 |
| Without approved egress | Yes | Denied | Denied | 200 |
| Egress restored | Yes | 200 | Denied | 200 |
| Namespace paused | Yes | Denied | Denied | 200 |
| Namespace restored | Yes | 200 | Denied | 200 |
| Final | Yes | 200 | Denied | 200 |

For each row record UTC time, source Pod and node, destination, expected and observed results, retry history, policy changes and sanitized evidence. Mark Pass, Fail, Blocked or Not Run. A persistent timeout with no working baseline is inconclusive. For the Part 06 report, link the independent evidence for cross-node networking, Service routing, DNS, Ingress and Gateway from Chapters 026–029. Carry forward any untested paths. This chapter cannot certify external routing or TLS.

## 11. Production hardening

### Policy design

- Start with application traffic inventory: clients, backends, ports, DNS, observability, identity and external dependencies.
- Introduce default deny incrementally per namespace with prevalidated allow policies.
- Use stable, governance-controlled namespace and Pod labels; protect labels from unauthorized changes through RBAC and admission policies.
- Specify ingress and egress separately and validate both.
- Prefer scoped namespace+Pod selectors to broad namespace-wide access.
- Review `ipBlock` CIDRs carefully; their interaction with Service NAT and Pod IP ranges is implementation-dependent.
- Keep external egress controls at the appropriate cloud firewall, NAT, proxy, or CNI layer; standard NetworkPolicy cannot match domain names.
- Test probes, webhooks, metrics scraping, service mesh sidecars, and infrastructure agents before enforcing isolation.

### Database design exercise

Suppose the API now needs PostgreSQL on TCP 5432. First inventory the actual writer Service, selected endpoint labels and target port. Permit egress only from API Pods to the database namespace and writer Pods on the target port. For an ingress-isolated database, allow that same port from the application namespace and API Pods. Test a new connection from the API and a denied attempt from an unrelated Pod. Repeat after a controlled leader switch. NetworkPolicy does not identify the current writer, authenticate database users or encrypt sessions. Keep application credentials, TLS and role-aware routing separate. The supplied policies intentionally leave the database path closed.

### Operational controls

- Version-control policies with peer review and rollback commits.
- Use staging canaries and record allowed/denied traffic before rollout.
- Audit namespace labels, policy additions, and controller/CNI upgrades.
- Alert on sustained CNI health degradation, policy programming failures, DNS failure rates, and sudden service connection errors.
- Track security exceptions with owner, expiry, and justification.
- Revalidate policies after CNI upgrades, Service datapath changes, or network architecture changes.

## 12. Incident response runbook

1. **Scope:** identify source Pod, destination, namespace, protocol, port, time window and affected tenants.
2. **Baseline:** confirm Pods, readiness, Service, EndpointSlice and DNS before changing policies.
3. **Inspect:** list all selecting policies in both namespaces; remember allow rules are additive.
4. **Verify enforcement:** inspect CNI status and flow telemetry, and compare a known-good with a denied test Pod.
5. **Recover narrowly:** restore a specific previously approved rule or revert the exact change; avoid global allow-all.
6. **Validate:** rerun both positive and negative connectivity tests to ensure security remains effective.
7. **Document:** capture timeline, policy diff, CNI evidence, root cause, remediation and preventive action.

## 13. Cleanup

Save the evidence before cleanup. Verify the local engine, three nodes and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch030)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 3 -or (Compare-Object $expected $nodes)) {
    throw 'Unexpected cluster membership'
}
Invoke-Ch030Kubectl get nodes
$currentUid = Invoke-Ch030Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
foreach ($ns in 'ch030-app','ch030-client') {
    $currentNs = Invoke-Ch030Kubectl get namespace $ns -o jsonpath='{.metadata.uid}'
    if (!$nsIds[$ns] -or $currentNs -ne $nsIds[$ns]) { throw 'Namespace identity changed' }
}
Invoke-Ch030Kubectl get pods -A
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch030-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
Invoke-Ch030Kubectl delete namespace ch030-app ch030-client --timeout=180s
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch030-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch030 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch030') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 14. Acceptance checklist

- [ ] NetworkPolicy-capable CNI verified by live enforcement test.
- [ ] Baseline connectivity established before applying restrictions.
- [ ] Default-deny ingress and egress demonstrated.
- [ ] DNS exception restored name resolution without reopening HTTP access.
- [ ] Approved client allowed and blocked client denied.
- [ ] Same-namespace client allowed with both ingress and egress rules.
- [ ] Failure injection and targeted rollback executed.
- [ ] EndpointSlice, DNS, CNI and policy failure domains distinguished.
- [ ] Production monitoring, access controls, exception process and rollback documented.
- [ ] Lab resources removed safely.

### Knowledge check and answers

1. **Does a second deny-all policy revoke a broad allow?** No. Standard allows accumulate within a direction. Narrow the policy that grants access.
2. **Why did DNS recover before HTTP?** The resolver exception covers port 53 to matching DNS Pods. TCP 80 to the API needs separate permissions.
3. **Why test the Pod IP too?** It bypasses Service translation while retaining workload policy enforcement.
4. **Why does removing the ingress allow isolate ingress here?** Client egress stays allowed, default-deny ingress remains, and the working internal client checks backend availability.
5. **What remains untested?** These probes do not explicitly exercise TCP DNS fallback, database traffic, external clients or every possible node placement.

**Status:** Draft. First content review complete. Live installation, enforcement, recovery and cleanup remain unverified.

## 15. Further reading

- [Kubernetes Network Policies](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Kubernetes DNS for Services and Pods](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/)
- [Kubernetes Services](https://kubernetes.io/docs/concepts/services-networking/service/)
- [Cilium installation on kind](https://docs.cilium.io/en/stable/installation/kind/)
- [kind networking configuration](https://kind.sigs.k8s.io/docs/user/configuration/)
- [Calico documentation](https://docs.tigera.io/calico/latest/about)

**Part 06 checkpoint:** Chapters 026–030 received a first content review. Runtime validation remains pending.

---

[← Previous · 029](029-ingress-controllers-and-gateway-api.md) · [Chapter index](../README.md) · [Next · Chapter 031 — Kubernetes Volumes, PersistentVolumes and PersistentVolumeClaims →](031-kubernetes-volumes-pvs-and-pvcs.md)
