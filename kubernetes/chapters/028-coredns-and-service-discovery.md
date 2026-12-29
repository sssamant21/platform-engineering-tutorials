# Chapter 028 — CoreDNS and Service Discovery

**Track:** Kubernetes Administration · **Part 06 — Kubernetes Networking**  
**Status:** Draft — first content review complete, live validation pending  
**Audience:** SRE, DBRE, Kubernetes administrators, platform engineers  
**Prerequisites:** Chapters 026–027; Docker Desktop, kind, kubectl and PowerShell 7.3+ on Windows

## 1. Production scenario

An application reports intermittent `UnknownHostException` and database connection timeouts following a Kubernetes rollout. Direct connections to the database Pod IP work, but resolving `db.production.svc.cluster.local` sometimes fails. Other Pods resolve the same name successfully.

A DNS incident can originate from the application resolver, Pod `/etc/resolv.conf`, CoreDNS, upstream DNS, a Service or EndpointSlice configuration, node-local DNS caching, or network policies. This chapter teaches a systematic, evidence-driven investigation rather than assuming CoreDNS is the cause.

### Learning outcomes

1. Explain the Kubernetes DNS architecture and CoreDNS request path.
2. Resolve Service names and derive StatefulSet Pod names from a governing Service.
3. Distinguish DNS A/AAAA, SRV, CNAME and search-domain behavior.
4. Interpret `dnsPolicy`, `dnsConfig`, `ndots` and resolver caching.
5. Read CoreDNS Corefile plugins and identify upstream forwarding dependencies.
6. Diagnose NXDOMAIN, SERVFAIL, timeouts, stale answers and DNS latency.
7. Use seven disposable-cluster labs to reproduce and recover common failures.
8. Define monitoring, safe recovery and production acceptance checks.

## 2. DNS architecture

A typical Linux Pod uses its resolver settings to choose a DNS server. This diagram shows a query after a local cache miss. The dashed arrow represents a background watch.

```mermaid
flowchart TD
  A[Application resolver] --> B[Configured nameserver]
  B -->|Direct or via node cache| C[CoreDNS]
  C -->|Cached response| D[Return answer]
  C -->|Cluster zone| E[Kubernetes plugin]
  K[Kubernetes API] -. updates .-> E
  C -->|Forwarded zone| F[Upstream resolver]
  E --> D
  F --> D
```

A cache hit at the application or node can avoid a CoreDNS query entirely. A successful lookup only gives the client a destination. The client still needs a working network path, listener and application handshake.

The Service often named `kube-dns` is a stable ClusterIP fronting CoreDNS Pods. The Service name does not imply the old kube-dns implementation is running.

The **CoreDNS control plane** watches Kubernetes resources through the API. Its **DNS data plane** receives queries and responds using configured plugins. DNS itself does not forward HTTP or database packets.

## 3. Kubernetes DNS naming

For a typical cluster with DNS domain `cluster.local`:

| Resource | Example name | Typical answer |
|---|---|---|
| ClusterIP Service | `api.ch028.svc.cluster.local` | Service ClusterIP (A/AAAA) |
| Headless Service | `db.ch028.svc.cluster.local` | Ready endpoint IP addresses |
| Named Service port | `_http._tcp.api.ch028.svc.cluster.local` | SRV record |
| StatefulSet Pod with headless governing Service | `db-0.db.ch028.svc.cluster.local` | Pod endpoint IP when published |
| ExternalName Service | `docs.ch028.svc.cluster.local` | CNAME to configured external name |

The cluster DNS domain is configurable. Verify the actual value from Pod resolver settings and CoreDNS configuration; do not assume every cluster uses `cluster.local`.

### ClusterIP versus headless DNS

A normal ClusterIP Service typically resolves to the stable virtual IP. A headless Service with `clusterIP: None` resolves to endpoint addresses. DNS answers for headless Services are subject to endpoint readiness, publication settings, caching and timing.

An A record supplies IPv4 and an AAAA record supplies IPv6. For a named TCP port, the SRV owner begins with `_portname._tcp`. A normal Service advertises its Service port and Service hostname. A headless Service advertises endpoint targets and their resolved ports. A client must explicitly support SRV discovery to use this information.

### StatefulSet identities

A StatefulSet with `serviceName: db` and a matching headless Service can give Pods stable DNS identities such as `db-0.db.ch028.svc.cluster.local`. Stable identity does **not** guarantee that the Pod is Ready, the database is leader, or the storage is healthy.

If clients need to discover unready peers during bootstrap, `publishNotReadyAddresses: true` may be appropriate for carefully designed clustered applications; it also exposes unready endpoints and must not be used casually for client traffic.

## 4. Resolver search domains and ndots

A typical Pod resolver file looks like:

```text
nameserver 10.96.0.10
search ch028.svc.cluster.local svc.cluster.local cluster.local
options ndots:5
```

These values are examples only. With `ndots:5`, a name with fewer than five dots may be attempted against search domains before an absolute lookup. This can increase DNS queries for external names and affect latency.

For example, `web.ch028.svc.cluster.local` contains four dots. A search-first resolver may first try `web.ch028.svc.cluster.local.ch028.svc.cluster.local.`. That failed candidate can contribute an NXDOMAIN metric even when the application ultimately succeeds.

Use a trailing dot for an absolute fully qualified DNS name where supported, for example `api.ch028.svc.cluster.local.`. Applications and language runtimes may have their own resolver behavior and caches; `nslookup` results are not necessarily identical to Java, Go, glibc or musl resolution behavior.

## 5. Pod DNS policies

| dnsPolicy | Behavior | Common use |
|---|---|---|
| `ClusterFirst` | Cluster DNS for Kubernetes names, upstream forwarding for other names | Default normal Pods |
| `Default` | Inherits node resolver configuration | Special workloads |
| `ClusterFirstWithHostNet` | Cluster DNS for hostNetwork Pods | Host-network agents |
| `None` | Uses explicit `dnsConfig` | Specialized resolver configurations |

A `hostNetwork: true` Pod should normally specify `ClusterFirstWithHostNet` if it needs cluster DNS. The behavior of node resolver inheritance can vary by runtime and node OS.

### Explicit DNS configuration

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: dns-custom
spec:
  dnsPolicy: None
  dnsConfig:
    nameservers:
      - 10.96.0.10
    searches:
      - ch028.svc.cluster.local
    options:
      - name: ndots
        value: "2"
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
```

This illustration assumes an approved cluster resolver at `10.96.0.10`. Verify the address and search list before use. With `None`, supply at least one nameserver. Sending internal lookups to a public resolver can expose private names.

## 6. CoreDNS Corefile and plugins

A representative Corefile (not necessarily identical to your cluster):

```text
.:53 {
    errors
    health {
        lameduck 5s
    }
    ready
    kubernetes cluster.local in-addr.arpa ip6.arpa {
        pods insecure
        fallthrough in-addr.arpa ip6.arpa
        ttl 30
    }
    prometheus :9153
    forward . /etc/resolv.conf {
        max_concurrent 1000
    }
    cache 30
    loop
    reload
    loadbalance
}
```

### Plugin responsibilities

- `kubernetes`: serves Kubernetes resource records based on API watches.
- `forward`: forwards queries to upstream resolvers.
- `cache`: caches positive and negative answers subject to configuration.
- `errors`: logs DNS processing errors.
- `health` and `ready`: expose health and readiness endpoints.
- `prometheus`: exposes CoreDNS metrics when enabled.
- `loop`: detects certain forwarding loops at startup.
- `reload`: reloads Corefile changes when supported.
- `loadbalance`: can randomize ordering of multi-address answers; it does not replace a Service datapath.

Read the example as a set of rules. The Kubernetes plugin answers for the cluster zone from its synchronized state. The listed fallthrough zones apply to reverse lookups. The forwarder uses the resolver file inside the CoreDNS Pod. Pointing that file back at CoreDNS can create a loop. The `loop` plugin only detects certain simple loops during startup. The `pods insecure` option can synthesize IP-based Pod records without verifying that a matching Pod exists. Never treat such a record as proof of workload identity.

A cached negative answer can outlive the creation of a new StatefulSet peer. Compare TTLs, query times and the application's own cache policy before restarting anything. `cache 30` sets a ceiling for ordinary entries, not a guaranteed 30-second delay. Check configured minimum TTLs and stale-answer behavior.

**Caution:** Plugin behavior, syntax and metrics depend on the CoreDNS version and packaged configuration. Changing the Corefile can break DNS cluster-wide. Use version-controlled configuration and a staged rollout.

## 7. DNS failure taxonomy

| Symptom | Meaning / common cause | First checks |
|---|---|---|
| NXDOMAIN | Name does not exist in DNS view | Spelling, namespace, Service existence |
| SERVFAIL | Resolver failed to answer | CoreDNS errors, upstream, plugin failures |
| Timeout | No response within client deadline | Network path, DNS Service, policy, overload |
| NOERROR with no requested data | Possible NODATA after following aliases | Record type, endpoints, IPv4/IPv6 |
| Stale IP | Client or CoreDNS cache retains old data | TTL, app cache, rollout timing |
| Slow resolution | Search expansion, upstream latency, retries | ndots, resolver metrics, upstream |
| Intermittent failures | Load, endpoint churn, packet loss, node-local issues | Node/Pod distribution, DNS logs |
| Works by IP, fails by name | DNS or name-dependent behavior | Compare resolved IP, TLS SNI and HTTP Host |
| Name resolves, TCP fails | Not necessarily DNS | Service, EndpointSlice, CNI, policy, app |

A DNS answer alone does not guarantee the target Service has ready endpoints or that the application is accepting connections.

## 8. Production architecture patterns

### NodeLocal DNSCache

NodeLocal DNSCache, where installed, places a DNS caching agent on nodes to reduce query latency and pressure on cluster DNS. Its deployment, listening addresses and routing depend on the distribution and networking mode. Do not assume it is present or that every Pod uses it.

### Upstream split-horizon DNS

Organizations often need internal zones, private endpoints and on-premises DNS forwarding. A forwarding misconfiguration can break only corporate domains while Kubernetes Service names continue working.

### Managed Kubernetes

- **EKS:** CoreDNS add-on versions, VPC DNS settings, upstream connectivity and optional node-local caching affect behavior.
- **AKS:** CoreDNS configuration and Azure DNS/private DNS integration vary by cluster networking and private endpoint setup.
- **GKE:** Managed DNS features and datapath options can change observability and configuration access.

Never edit provider-managed CoreDNS components without reviewing supported customization paths.

## 9. Lab environment — isolated kind cluster

Use PowerShell on Windows with Docker Desktop in Linux container mode, kind and kubectl. Confirm the local Docker engine and use one session throughout the exercise. Keep the working folder private and outside Git. Use a disposable three-node cluster with access to `busybox:1.36.1` and `nginx:stable`. Record resolved image IDs because tags may change. Use PowerShell 7.3+ for native argument passing.

```powershell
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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch028') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch028 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
@'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
  - role: worker
  - role: worker
'@ | Set-Content -Encoding ascii .\kind-config.yaml
kind create cluster --name k8s-admin-ch028 --config .\kind-config.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch028-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch028Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch028 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch028Kubectl wait --for=condition=Ready nodes --all --timeout=180s
Invoke-Ch028Kubectl get nodes -o wide
Invoke-Ch028Kubectl version
$clusterUid = Invoke-Ch028Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify `kind-k8s-admin-ch028`, one control plane and two workers. Use the default IPv4 kind network and cluster.local DNS domain. Stop if Docker lacks capacity, images are inaccessible, or the topology differs. Keep this session open through cleanup.

```powershell
$expected = @('k8s-admin-ch028-control-plane','k8s-admin-ch028-worker','k8s-admin-ch028-worker2')
$inventory = Invoke-Ch028Kubectl get nodes -o json | ConvertFrom-Json
if (Compare-Object $expected $inventory.items.metadata.name) { throw 'Unexpected nodes' }
$workerNodes = @($inventory.items | Where-Object {
    !$_.metadata.labels.PSObject.Properties['node-role.kubernetes.io/control-plane']
} | Sort-Object { $_.metadata.name })
$workers = @($workerNodes | ForEach-Object { $_.metadata.name })
if ($workers.Count -ne 2) { throw 'Expected two workers' }
$hostnames = @($workerNodes | ForEach-Object { $_.metadata.labels.'kubernetes.io/hostname' })
$hostLabels = @($workerNodes | ForEach-Object { $_.metadata.labels.'kubernetes.io/hostname' } | Where-Object { $_ } | Sort-Object -Unique)
if ($hostLabels.Count -ne 2) { throw 'Expected two distinct hostname domains' }
Invoke-Ch028Kubectl create namespace ch028
$nsUid = Invoke-Ch028Kubectl get namespace ch028 -o jsonpath='{.metadata.uid}'
if (!$nsUid) { throw 'Missing namespace identity' }
New-Item -ItemType Directory -Path .\evidence -ErrorAction Stop | Out-Null
```

Start the report in section 21 now. Record UTC timestamps, image IDs, Pod UIDs and addresses at each step. Save transient failures before recovery.

## 10. Lab A — Inspect cluster DNS architecture

```powershell
Invoke-Ch028Kubectl -n kube-system rollout status deployment/coredns --timeout=180s
Invoke-Ch028Kubectl -n kube-system get deployment coredns
Invoke-Ch028Kubectl -n kube-system get pods -l k8s-app=kube-dns -o wide
Invoke-Ch028Kubectl -n kube-system get service kube-dns -o wide
Invoke-Ch028Kubectl -n kube-system get endpointslices -l kubernetes.io/service-name=kube-dns
Invoke-Ch028Kubectl -n kube-system get configmap coredns -o yaml
```

**Expected:** CoreDNS Deployment, ready Pods, kube-dns Service and a Corefile in the ConfigMap. Actual labels, replica counts and plugins may vary with kind/Kubernetes versions.

Record the DNS Service IP, CoreDNS replica count, Corefile Kubernetes zone, upstream forwarding and cache settings. **Read-only inspection only.**

## 11. Lab B — Service DNS and search domains

Create a web backend and ClusterIP Service:

```powershell
@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch028
spec:
  replicas: 2
  selector:
    matchLabels:
      app: web
  template:
    metadata:
      labels:
        app: web
    spec:
      containers:
        - name: nginx
          image: nginx:stable
          ports:
            - name: http
              containerPort: 80
          readinessProbe:
            httpGet:
              path: /
              port: http
            periodSeconds: 3
          resources:
            requests:
              cpu: 20m
              memory: 32Mi
---
apiVersion: v1
kind: Service
metadata:
  name: web
  namespace: ch028
spec:
  selector:
    app: web
  ports:
    - name: http
      port: 80
      targetPort: http
---
apiVersion: v1
kind: Pod
metadata:
  name: client
  namespace: ch028
spec:
  containers:
    - name: tools
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
'@ | Set-Content -Encoding ascii .\baseline.yaml

Invoke-Ch028Kubectl apply --dry-run=server -f .\baseline.yaml
Invoke-Ch028Kubectl apply -f .\baseline.yaml
Invoke-Ch028Kubectl -n ch028 rollout status deployment/web --timeout=180s
Invoke-Ch028Kubectl -n ch028 wait --for=condition=Ready pod/client --timeout=180s
Invoke-Ch028Kubectl -n ch028 exec client '--' cat /etc/resolv.conf
$webIP = Invoke-Ch028Kubectl -n ch028 get service web -o jsonpath='{.spec.clusterIP}'
$dnsIP = Invoke-Ch028Kubectl -n kube-system get service kube-dns -o jsonpath='{.spec.clusterIP}'
if (!$webIP -or !$dnsIP) { throw 'Missing Service IP' }
$webName = 'web.ch028.svc.cluster.local.'
function Read-Ch028A {
    param([string]$Name, [string]$Server = '')
    $params = @('-type=a',$Name)
    if ($Server) { $params += $Server }
    $lines = Invoke-Ch028Kubectl -n ch028 exec client '--' nslookup @params
    $lines | Out-Host
    $answers = @()
    $inAnswer = $false
    foreach ($line in $lines) {
        if ($line -match '^Name:') { $inAnswer = $true }
        if ($inAnswer -and $line -match '^Address(?: [0-9]+)?:\s+([0-9.]+)\s*$') {
            $answers += $Matches[1]
        }
    }
    if (!$answers.Count) { throw 'Inspect raw BusyBox answer and output format' }
    $answers | Sort-Object -Unique
}
function Test-Ch028Web {
    param([string]$Destination)
    Invoke-Ch028Kubectl -n ch028 exec client '--' wget -T 4 -O- "http://$Destination/"
}
Write-Host "web=$webIP kube-dns=$dnsIP"
foreach ($answer in @((Read-Ch028A $webName), (Read-Ch028A $webName $dnsIP))) {
    if (($answer -join ',') -ne $webIP) { throw 'Unexpected web A record' }
}
Invoke-Ch028Kubectl -n ch028 exec client '--' nslookup -type=srv _http._tcp.web.ch028.svc.cluster.local.
Test-Ch028Web $webIP
Test-Ch028Web web
Test-Ch028Web $webName
```

Compare the configured resolver with an explicit query to the DNS Service. Both should return the web VIP in this lab. Ignore the DNS server address printed above the answer. Look for port 80 and the web Service name in the SRV reply. The short HTTP URL exercises the client's search path. The numeric URL bypasses name resolution. All three should return the NGINX page. These probes assume the default virtual host.

## 12. Lab C — Headless Service and endpoint DNS

Create a headless Service selecting the web Pods:

```powershell
@'
apiVersion: v1
kind: Service
metadata:
  name: web-headless
  namespace: ch028
spec:
  clusterIP: None
  selector:
    app: web
  ports:
    - name: http
      port: 80
      targetPort: http
'@ | Set-Content -Encoding ascii .\headless.yaml

Invoke-Ch028Kubectl apply -f .\headless.yaml
Invoke-Ch028Kubectl -n ch028 get service web-headless
Invoke-Ch028Kubectl -n ch028 get endpointslices -l kubernetes.io/service-name=web-headless -o wide
function Wait-Ch028Web {
    param([string]$Service)
    foreach ($attempt in 1..30) {
        $pods = (Invoke-Ch028Kubectl -n ch028 get pods -l app=web -o json | ConvertFrom-Json).items
        $wanted = @($pods | Where-Object {
            !$_.metadata.deletionTimestamp -and $_.status.podIP -and
            ($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' })
        } |
            ForEach-Object { "$($_.metadata.uid)/$($_.status.podIP)" } | Sort-Object -Unique)
        $slices = (Invoke-Ch028Kubectl -n ch028 get endpointslices -l "kubernetes.io/service-name=$Service" -o json | ConvertFrom-Json).items
        $ready = @($slices | ForEach-Object { $_.endpoints } |
            Where-Object { $_.conditions.ready -eq $true -and !$_.conditions.terminating } |
            ForEach-Object {
                if ($_.targetRef.kind -ne 'Pod' -or !$_.targetRef.uid -or $_.addresses.Count -ne 1) { throw 'Check IPv4 Pod endpoint' }
                "$($_.targetRef.uid)/$($_.addresses[0])"
            } | Sort-Object -Unique)
        if ($ready.Count -eq 2 -and ($wanted -join ',') -eq ($ready -join ',')) {
            $addresses = @($ready | ForEach-Object { ($_ -split '/')[1] } | Sort-Object -Unique)
            if ($addresses.Count -eq 2) { return $addresses }
        }
        Start-Sleep 2
    }
    throw "Inspect $Service Pod and EndpointSlice convergence"
}
$ips = @(Wait-Ch028Web web-headless)
$answers = @(Read-Ch028A web-headless.ch028.svc.cluster.local.)
if (Compare-Object $ips $answers) { throw 'DNS and ready addresses differ' }
foreach ($ip in $ips) { Test-Ch028Web $ip }
```

Expect two distinct ready addresses and no virtual IP. Compare sets because answer order can vary. If DNS lags behind the controller, save the mismatch, check TTLs and repeat after cache expiry. A persistent mismatch requires investigation.

## 13. Lab D — Reproduce NXDOMAIN and distinguish missing names

Use a single absolute name and query type. Capture the remote exit status separately so a failed kubectl connection cannot count as a negative DNS result.

```powershell
$missing = Invoke-Ch028Kubectl -n ch028 get service does-not-exist --ignore-not-found -o name
if ($missing) { throw 'Negative control exists' }
$negative = Invoke-Ch028Kubectl -n ch028 exec client '--' sh -c 'nslookup -type=a does-not-exist.ch028.svc.cluster.local. 2>&1; echo result=$?'
$negative | Tee-Object -FilePath .\evidence\missing.txt
if (!($negative -match 'NXDOMAIN') -or !($negative -match '^result=[1-9][0-9]*$') -or ($negative -match '^Name:')) { throw 'No explicit NXDOMAIN response' }
if (((Read-Ch028A $webName) -join ',') -ne $webIP) { throw 'Positive control failed' }
Test-Ch028Web web
```

The absent Service and explicit NXDOMAIN together support the diagnosis. A timeout, SERVFAIL or generic nonzero exit code is insufficient. If the client omits the response code, mark A07 blocked until an approved DNS tool confirms it.

**Recovery:** correct the application's Service name/namespace or create the intended Service through approved deployment configuration. Do not restart CoreDNS to fix a nonexistent record.

For a real incident, also inspect namespace typos, stale app configuration, and the effective cluster DNS suffix.

## 14. Lab E — DNS policy contrast

Only run this optional comparison if the node resolver is approved for the synthetic lab name. Compare the inherited resolver with an explicit query to the cluster DNS IP. Create a Pod using `dnsPolicy: Default`, which inherits the kind node's resolver configuration:

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: node-dns
  namespace: ch028
spec:
  dnsPolicy: Default
  containers:
    - name: tools
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
'@ | Set-Content -Encoding ascii .\node-dns.yaml

Invoke-Ch028Kubectl apply -f .\node-dns.yaml
Invoke-Ch028Kubectl -n ch028 wait --for=condition=Ready pod/node-dns --timeout=180s
Invoke-Ch028Kubectl -n ch028 exec node-dns '--' cat /etc/resolv.conf
Invoke-Ch028Kubectl -n ch028 exec node-dns '--' sh -c 'nslookup -type=a web.ch028.svc.cluster.local. 2>&1; echo result=$?'
Invoke-Ch028Kubectl -n ch028 exec node-dns '--' nslookup -type=a $webName $dnsIP
```

**Expected:** `node-dns` resolver settings may differ from `client`. The lookup may fail or succeed depending on kind's node resolver/upstream configuration. **Do not assume failure is deterministic.** Record actual resolver and result.

**Lesson:** DNS policy can change the resolution path without any CoreDNS outage.

## 15. Lab F — CoreDNS readiness and safe observability

```powershell
Invoke-Ch028Kubectl -n kube-system get deployment coredns
Invoke-Ch028Kubectl -n kube-system describe deployment coredns
Invoke-Ch028Kubectl -n kube-system logs -l k8s-app=kube-dns --tail=100 --prefix=true
Invoke-Ch028Kubectl -n kube-system get configmap coredns -o yaml
Invoke-Ch028Kubectl -n kube-system get events --sort-by=.metadata.creationTimestamp
```

**Expected:** CoreDNS health and logs can be inspected. Not every DNS query appears in logs; the `log` plugin may not be enabled. Avoid enabling verbose query logging across a production cluster without evaluating volume and data exposure.

**Do not scale CoreDNS to zero, delete the kube-dns Service or intentionally break the Corefile.** Such actions are unnecessarily disruptive for this chapter.

### Optional metrics

If CoreDNS exposes a Prometheus endpoint and the environment permits port-forwarding, inspect `/metrics` with approved tools. Metric names differ across CoreDNS versions. Typical families include request counts, response codes, request durations, cache hits and forwarder failures. Verify series existence before writing alerts.

## 16. Lab G — Separate a selector failure from a DNS failure

Create a second ordinary ClusterIP Service. Despite its name, `web-alias` is not a CNAME. Check the Corefile first. The expected positive answer assumes standard kind settings without `ignore empty_service`. That option can return NXDOMAIN while no endpoints are ready. If enabled, record this difference and mark A10 blocked for this exercise. Leave cluster DNS settings unchanged.

```powershell
@'
apiVersion: v1
kind: Service
metadata:
  name: web-alias
  namespace: ch028
spec:
  selector:
    app: nonexistent
  ports:
    - port: 80
      targetPort: 80
'@ | Set-Content -Encoding ascii .\alias.yaml

Invoke-Ch028Kubectl apply -f .\alias.yaml
$aliasName = 'web-alias.ch028.svc.cluster.local.'
$aliasIP = Invoke-Ch028Kubectl -n ch028 get service web-alias -o jsonpath='{.spec.clusterIP}'
'{"spec":{"selector":{"app":"web"}}}' | Set-Content -Encoding ascii .\repair.json
try {
    if (!$aliasIP -or ((Read-Ch028A $aliasName) -join ',') -ne $aliasIP) { throw 'Check DNS publication' }
    $slices = (Invoke-Ch028Kubectl -n ch028 get endpointslices -l kubernetes.io/service-name=web-alias -o json | ConvertFrom-Json).items
    if (@($slices | ForEach-Object { $_.endpoints } | Where-Object { $_ }).Count -gt 0) { throw 'Unexpected backend' }
    Invoke-Ch028Kubectl -n ch028 get pods -l app=nonexistent -o wide
    Invoke-Ch028Kubectl -n ch028 get service web-alias -o yaml
    Test-Ch028Web $webIP
    foreach ($ip in (Wait-Ch028Web web)) { Test-Ch028Web $ip }
    $failure = Invoke-Ch028Kubectl -n ch028 exec client '--' sh -c 'wget -T 3 -S -O /dev/null http://$1/ 2>&1; echo result=$?' probe $aliasIP
    $failure | Tee-Object -FilePath .\evidence\alias-failure.txt
    if ($failure -match 'HTTP/\S+ [0-9]{3}\b') { throw 'HTTP response observed. A later timeout cannot prove loss of connectivity.' }
    if (!($failure -match 'refused|timed out') -or !($failure -match '^result=[1-9][0-9]*$')) {
        throw 'Expected connection failure not established'
    }
} finally {
    Invoke-Ch028Kubectl -n ch028 patch service web-alias --type=merge --patch-file .\repair.json
}
Wait-Ch028Web web-alias
if (((Read-Ch028A $aliasName) -join ',') -ne $aliasIP) { throw 'Unexpected DNS change' }
Test-Ch028Web $aliasIP
Test-Ch028Web $aliasName
```

The original Service and both direct Pod addresses provide positive controls. The second VIP should fail before repair and work afterward, with the same DNS address throughout. If forwarding lags behind EndpointSlice updates, record the delay and retry the last two probes. If interrupted, run the repair command explicitly and verify recovery. Save the failed state before repeating the exercise.

## 17. Optional StatefulSet DNS design example

For production stateful systems, use a governing headless Service and a StatefulSet with matching `serviceName`:

```yaml
apiVersion: v1
kind: Service
metadata:
  name: db-peers
spec:
  clusterIP: None
  selector:
    app: db
  ports:
    - name: postgres
      port: 5432
---
apiVersion: apps/v1
kind: StatefulSet
metadata:
  name: db
spec:
  serviceName: db-peers
  replicas: 3
  selector:
    matchLabels:
      app: db
  template:
    metadata:
      labels:
        app: db
    spec:
      containers:
        - name: postgres
          image: postgres:16
          env:
            - name: POSTGRES_PASSWORD
              valueFrom:
                secretKeyRef:
                  name: db-credentials
                  key: password
          ports:
            - name: postgres
              containerPort: 5432
```

**Illustration only — do not deploy as a production database.** This lacks persistent storage, replication, backups, security hardening and a provisioned Secret. A three-replica PostgreSQL StatefulSet does not automatically form a replicated PostgreSQL cluster.

Typical peer DNS names: `db-0.db-peers.namespace.svc.cluster.local`, `db-1...`, `db-2...`. Application failover and writer routing remain separate concerns.

## 18. Production DNS troubleshooting decision tree

1. **Check the exact name and record type.** Compare an absolute query from an affected Pod and a healthy Pod. For NXDOMAIN, verify the namespace, cluster suffix, Service and publication rules. For an unexpected address, compare the VIP or published endpoints with each resolver's cached answer.
2. **If the query times out**, compare the configured resolver and the DNS Service IP. Check UDP and TCP port 53, including TCP fallback after a truncated UDP response. Inspect policies, node-local cache and DNS endpoint readiness.
3. **For SERVFAIL**, separate cluster and upstream zones. Check plugin errors, API watch synchronization and permissions for cluster names. For forwarded names, check the relevant upstream, routes and forwarding configuration.
4. **If resolution succeeds**, compare a fresh application connection to the VIP and the actual target port on each eligible Pod. Preserve TLS identity and HTTP Host. Investigate retries, stale connections, readiness and forwarding.

## 19. Incident response and SRE runbook

### A. Scope and impact

- Identify affected applications, namespaces, nodes, DNS names and time window.
- Determine whether the failure affects Kubernetes Service names, external domains, or both.
- Compare the same query from affected and healthy Pods.
- Record request failure rate, DNS latency, connection errors and recent changes.

### B. Read-only triage

```powershell
Invoke-Ch028Kubectl -n ch028 get pods -o wide
Invoke-Ch028Kubectl -n ch028 get 'services,endpointslices'
Invoke-Ch028Kubectl -n kube-system get deployment coredns
Invoke-Ch028Kubectl -n kube-system get service kube-dns
Invoke-Ch028Kubectl -n kube-system get pods -l k8s-app=kube-dns -o wide
Invoke-Ch028Kubectl -n kube-system logs -l k8s-app=kube-dns --tail=100 --prefix=true
Invoke-Ch028Kubectl -n ch028 get events --sort-by=.metadata.creationTimestamp
```

This is a kind rehearsal. For production use separately authorized read-only access and scope queries to the affected workloads. Keep this lab helper isolated. Avoid collecting sensitive DNS query logs without an approved data-handling process.

### C. Isolation

1. Read `/etc/resolv.conf` from the affected Pod.
2. Query the exact FQDN, then a short name.
3. Compare ClusterIP Service versus headless behavior.
4. Check CoreDNS Service endpoints and Pod readiness.
5. Check Corefile `kubernetes`, `forward`, `cache` and `loop` settings.
6. Check NetworkPolicy, node-local caching and upstream connectivity.
7. If DNS works, inspect Service EndpointSlices and the application datapath.

### D. Recovery

- Fix wrong names/selectors at the source of truth.
- If DNS capacity is impaired, preserve evidence and restore known-good capacity through the approved recovery procedure while investigating.
- Correct upstream forwarding through a controlled change.
- Avoid mass CoreDNS restarts as a default action; they may amplify load and cache misses.
- Validate affected applications, not just `nslookup`.

### E. Validation

- DNS success rate and latency recovered.
- Application connection success and error rate recovered.
- Service endpoints and backend readiness healthy.
- No node/zone-specific failures remain.
- Monitoring, incident timeline, rollback and preventive controls documented.

## 20. Observability and alert design

Track the following, subject to metric availability:

- Request volume from `coredns_dns_requests_total` and response codes from `coredns_dns_responses_total` grouped by `rcode`. Client timeouts may never produce a recorded response.
- DNS request duration percentiles.
- SERVFAIL/NXDOMAIN rates segmented by zone and application impact.
- CoreDNS Pod availability, restarts and CPU/memory usage.
- Upstream forwarding failures and latency.
- Cache hit/miss rates.
- DNS Service EndpointSlice ready endpoint count.
- NodeLocal DNSCache health where installed.
- Application DNS lookup errors and connection timeouts.

**Alerting guidance:** A high NXDOMAIN count can be normal for search-domain expansion or discovery; correlate with application failures. Prefer sustained SERVFAIL/timeouts and impact-based alerts over isolated DNS response codes.

### Suggested operational SLOs (illustrative)

| SLI | Example objective | Caveat |
|---|---|---|
| Internal Service DNS success | 99.9% over 30 days | Exclude legitimately nonexistent names |
| Internal DNS p99 latency | Under 100 ms | Set from observed baseline |
| CoreDNS ready replicas | At least 2 where designed | Small lab clusters may differ |
| Upstream failure rate | Near zero sustained | Segment internal/external zones |

These are examples, **not measured or guaranteed cluster values**.

## 21. Evidence and acceptance

```powershell
New-Item -ItemType Directory -Force .\evidence | Out-Null
(Get-Date).ToUniversalTime().ToString("o") | Set-Content .\evidence\capture-time-utc.txt
Invoke-Ch028Kubectl get nodes -o wide > .\evidence\nodes.txt
Invoke-Ch028Kubectl -n ch028 get pods -o wide > .\evidence\pods.txt
Invoke-Ch028Kubectl -n ch028 get 'services,endpointslices' > .\evidence\services-endpoints.txt
Invoke-Ch028Kubectl -n ch028 get events --sort-by=.metadata.creationTimestamp > .\evidence\events.txt
Invoke-Ch028Kubectl -n kube-system get deployment coredns > .\evidence\coredns-deployment.txt
```

Sanitize evidence before sharing. Do not export Secrets or customer DNS query payloads.

| ID | Acceptance check | Expected evidence |
|---|---|---|
| A01 | Isolated kind cluster | Correct context and Ready nodes |
| A02 | CoreDNS architecture inspected | Deployment, Service, Corefile |
| A03 | Service FQDN resolves | ClusterIP matches A answer, SRV port 80 |
| A04 | Short name resolves | Search-domain behavior observed |
| A05 | Service HTTP works | NGINX response |
| A06 | Headless DNS works | Endpoint IP answers |
| A07 | Missing name diagnosed | Explicit NXDOMAIN, absent Service and successful control |
| A08 | dnsPolicy contrast observed | Resolver settings compared |
| A09 | CoreDNS logs/health inspected | Read-only evidence |
| A10 | Selector failure isolated from DNS | DNS succeeds, HTTP fails |
| A11 | Selector corrected | Ready endpoints and HTTP |
| A12 | Evidence and cleanup | Sanitized report, cluster removed |

A01–A07 and A09–A12 are mandatory. A08 is observational; record the actual result rather than assuming `Default` DNS will fail.

### Incident report template

```markdown
# Chapter 028 — DNS and Service Discovery Acceptance
Operator:
Reviewer:
UTC date:
Cluster context:
Kubernetes version:
CoreDNS version:
Cluster DNS domain:
CoreDNS Service IP:
NodeLocal DNSCache installed? Yes / No / Unknown

| ID | Pass / Fail / Blocked / Not Run | Evidence |
|---|---|---|
| A01 | | |
| A02 | | |
| A03 | | |
| A04 | | |
| A05 | | |
| A06 | | |
| A07 | | |
| A08 | | |
| A09 | | |
| A10 | | |
| A11 | | |
| A12 | | |

Timeline:
Root cause:
Recovery validation:
Rollback:
Remaining risk:
Preventive alerts:
Cleanup confirmation:
Reviewer decision:
```

## 22. Cleanup and rollback

Save the evidence before cleanup. Verify the local engine, three nodes and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch028)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 3 -or (Compare-Object $expected $nodes)) {
    throw 'Unexpected cluster membership'
}
Invoke-Ch028Kubectl get nodes
$currentUid = Invoke-Ch028Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
$currentNs = Invoke-Ch028Kubectl get namespace ch028 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentNs -ne $nsUid) { throw 'Namespace identity changed' }
Invoke-Ch028Kubectl get pods -A
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch028-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
Invoke-Ch028Kubectl delete namespace ch028 --timeout=180s
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch028-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch028 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch028') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 23. Knowledge check

1. Why is the Service named `kube-dns` even when CoreDNS runs?
2. What is the difference between ClusterIP and headless Service DNS?
3. Why can `nslookup` succeed while an application cannot connect?
4. How does `ndots` affect search-domain expansion and latency?
5. When is `ClusterFirstWithHostNet` appropriate?
6. What does the CoreDNS `kubernetes` plugin do?
7. How does the `forward` plugin relate to external domains?
8. Why might `Default` DNS policy fail to resolve cluster Service names?
9. Why is a missing Service not fixed by restarting CoreDNS?
10. What additional safeguards are needed for StatefulSet database discovery?

### Answer key

1. The conventional Service name preserves compatibility across DNS implementations.
2. A regular Service returns its virtual address. Headless discovery exposes published endpoint addresses.
3. A lookup tests neither backend availability nor the application handshake. The application may also use a different resolver or cache.
4. Below the dot threshold, search candidates may precede the absolute query. Each failed candidate can add retries or delay.
5. Use it for Linux host-network Pods that require cluster DNS.
6. It builds DNS answers from Kubernetes API state, including Services and EndpointSlices.
7. It sends matching queries to configured upstream resolvers. A broken upstream can leave cluster-zone lookups healthy.
8. The node resolver may lack a route for the cluster zone.
9. A restart cannot create the missing API object. Fix the name or restore the intended Service.
10. Verify peer publication, readiness, bootstrap and negative caching. Use role-aware writer routing, persistent storage, replication and fencing for database failover.

## 24. Status and next chapter

### Primary references

- [DNS for Services and Pods](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/)
- [Debugging DNS resolution](https://kubernetes.io/docs/tasks/administer-cluster/dns-debugging-resolution/)
- [NodeLocal DNSCache](https://kubernetes.io/docs/tasks/administer-cluster/nodelocaldns/)
- [StatefulSet identities and DNS](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/)
- [CoreDNS Kubernetes plugin](https://coredns.io/plugins/kubernetes/)
- [Forwarding](https://coredns.io/plugins/forward/)
- [Cache behavior](https://coredns.io/plugins/cache/)
- [Prometheus metrics](https://coredns.io/plugins/metrics/)
- [Loop detection](https://coredns.io/plugins/loop/)

**Draft.** First content review complete. PowerShell, live DNS responses, Service routing and cleanup still require cluster validation.

---

[← Previous · 027](027-services-and-load-balancing.md) · [Chapter index](../README.md) · [Next · Chapter 029 — Ingress Controllers and Gateway API →](029-ingress-controllers-and-gateway-api.md)
