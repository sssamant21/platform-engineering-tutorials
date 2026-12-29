# Chapter 027 — Services and Load Balancing

**Track:** Kubernetes Administration · **Part 06 — Kubernetes Networking**  
**Status:** Draft — first content review complete, live validation pending  
**Audience:** SRE, DBRE, Kubernetes administrators and platform engineers  
**Prerequisites:** Chapters 026 (networking and CNI), 016–019 (Pods and workloads); Docker Desktop, kind, kubectl, PowerShell 7.3+ on Windows

## 1. Production scenario and objectives

A web application has three healthy Pods, but traffic to its Service fails intermittently. During a rollout, some requests time out; the application team assumes Kubernetes automatically balances every connection equally. An external LoadBalancer remains Pending on a local cluster, and another Service has no backends despite Pods being Ready.

This chapter separates **Service discovery**, **backend eligibility**, **traffic forwarding**, and **external load-balancer provisioning**.

After completing it, you can:

1. Explain ClusterIP, NodePort, LoadBalancer, ExternalName and headless Services.
2. Trace Service selectors, EndpointSlices, readiness and targetPort resolution.
3. Understand Service forwarding via kube-proxy (iptables/IPVS/nftables where applicable) or eBPF alternatives.
4. Distinguish connection-level distribution from request-level balancing and session affinity.
5. Explain externalTrafficPolicy, internalTrafficPolicy, source-IP preservation and traffic distribution hints.
6. Investigate dual-stack, DNS, port mapping, cloud integrations and common failures.
7. Perform seven practical labs, collect evidence and validate safe recovery.

## 2. Mental model

For a normal selector-based ClusterIP Service, follow two paths.

```mermaid
flowchart TD
  S[Service selector] --> C[EndpointSlice controller]
  P[Pod labels and readiness] --> C
  C --> E[EndpointSlices]
  E -. updates .-> D[Node forwarding rules]
  S -. Service IP and port .-> D
  A[Client using resolved ClusterIP] --> D
  D --> B[Eligible Pod IP and target port]
```

DNS supplies the destination IP to the client. The dotted edges represent configuration updates. Packets never traverse an EndpointSlice object. During a rollout, controller updates, node rules and existing connections can reflect different moments in time.

A Service is an API abstraction with stable identity. Its **ClusterIP is not normally an application process** listening on an interface. The datapath implements forwarding to eligible endpoints. Some implementations bypass kube-proxy entirely.

**Critical distinction:** DNS answers, Service objects, EndpointSlices, packet forwarding and application health are separate layers. Each can fail independently.

## 3. Service types and use cases

Kubernetes defines four Service types. Headless is a configuration of a Service, usually ClusterIP. The following manifests illustrate the API. Keep them separate from the labs, especially the LoadBalancer example which can provision billable infrastructure.

| Type | Exposure | Typical use | Important caveat |
|---|---|---|---|
| ClusterIP | Cluster-internal virtual IP | API, cache, database frontend | Default type; not an external listener |
| NodePort | Node IP plus allocated/static port | Basic external entry, LB backend | Firewall and node routing required |
| LoadBalancer | Provider/integration-provisioned external or internal LB | Cloud-facing TCP/UDP services | Requires controller/provider; may remain Pending locally |
| ExternalName | DNS CNAME mapping | DNS alias to external hostname | No normal Pod endpoints or Service proxying |
| Headless (`clusterIP: None`) | DNS directly returns endpoint addresses | StatefulSet peer discovery | No ClusterIP virtual forwarding |

An Ingress or Gateway is a separate API/controller abstraction for application routing, TLS and other layer-7 behavior. It does not replace the underlying need for reachable endpoints.

### Type ClusterIP

```yaml
apiVersion: v1
kind: Service
metadata:
  name: api
spec:
  type: ClusterIP
  selector:
    app: api
  ports:
    - name: http
      protocol: TCP
      port: 80
      targetPort: http
```

### Type NodePort

```yaml
apiVersion: v1
kind: Service
metadata:
  name: api-nodeport
spec:
  type: NodePort
  selector:
    app: api
  ports:
    - name: http
      port: 80
      targetPort: http
      nodePort: 30080
```

A fixed NodePort must be available and within the cluster's configured NodePort range (often 30000–32767, but configurable). In production, prefer an approved edge architecture and avoid opening every node broadly.

### Type LoadBalancer

```yaml
apiVersion: v1
kind: Service
metadata:
  name: api-public
spec:
  type: LoadBalancer
  selector:
    app: api
  ports:
    - port: 80
      targetPort: http
```

The Service does **not** guarantee a public address. Cloud provider controllers, load-balancer integrations, permissions, subnet selection and quotas determine provisioning. Local kind usually lacks a cloud load-balancer controller; `EXTERNAL-IP: <pending>` can be expected.

### ExternalName and headless

```yaml
apiVersion: v1
kind: Service
metadata:
  name: external-docs
spec:
  type: ExternalName
  externalName: docs.example.org
---
apiVersion: v1
kind: Service
metadata:
  name: db-peers
spec:
  clusterIP: None
  selector:
    app: database
  ports:
    - port: 5432
```

An ExternalName is a DNS alias, not an HTTP redirect, TLS termination, or a TCP proxy. Application TLS/SNI/Host handling may need explicit configuration. Headless Services are especially useful for StatefulSets, but clients must handle returned endpoint addresses and changes.

## 4. Ports: port, targetPort, nodePort and containerPort

For a process listening on TCP 8080, a client can use `ClusterIP:80` or, with NodePort enabled, `NodeIP:30080`. Both paths ultimately target `PodIP:8080`. The NodePort is a separate entry point.

- `port`: Service-facing port.
- `targetPort`: backend container port number or named port; defaults to Service `port` if omitted.
- `nodePort`: node-exposed port for NodePort and certain LoadBalancer configurations.
- `containerPort`: Pod metadata/documentation; declaring it does not make the application listen.

Named `targetPort` is resolved against the port names of selected Pods. A mismatch can produce unusable backend port information even when labels match.

## 5. Selectors, EndpointSlices and readiness

The EndpointSlice controller generally creates and updates EndpointSlices for selector-based Services. Readiness and terminating state affect endpoint conditions; the exact traffic behavior also depends on Service traffic policies and datapath implementation.

Inspect the Service selector, matching Pod labels and **all** EndpointSlices labeled `kubernetes.io/service-name=api` in the same namespace. Compare endpoint target UIDs, addresses and resolved ports. A Pod may appear in more than one slice during updates. Deduplicate before counting. Lab A demonstrates these checks for `echo`.

Check `conditions.ready`, `conditions.serving` and `conditions.terminating` when present. During graceful termination, a terminating endpoint can still be serving; do not equate every terminating endpoint with immediate packet rejection. Legacy Endpoints may be incomplete or truncated at scale; prefer EndpointSlices.

For ordinary Pod endpoints, `serving` reflects readiness even during termination. By default `ready` requires serving and non-terminating. With `publishNotReadyAddresses: true`, the controller can advertise unready Pods as ready for discovery. When only terminating endpoints remain, a proxy may fall back to serving ones for draining. Check these exceptions before concluding that a listed address can handle a new request.

### Selectorless Services

A Service can have no selector and use manually managed EndpointSlices. This is an advanced integration pattern; EndpointSlices must be managed explicitly and must not be confused with automatically generated slices. Kubernetes API-server proxy behavior has restrictions for endpoints not mapped to Pods.

## 6. How Service traffic is balanced

Kubernetes Services do not promise strict round-robin distribution of individual HTTP requests. The datapath often chooses a backend for a **connection** or flow. HTTP keep-alive, HTTP/2 multiplexing, conntrack, topology and session affinity can cause repeated requests to reach one backend.

- **kube-proxy:** Depending on version/configuration, may program iptables or nftables rules on Linux. IPVS is deprecated since Kubernetes 1.35. Check the installed version before interpreting older clusters.
- **eBPF datapath:** May implement Service translation and policy without kube-proxy.
- **conntrack:** Flow state can preserve existing backend mappings after endpoint changes.
- **ClientIP session affinity:** Can pin a client source IP to a backend for a configured timeout; behavior is implementation- and traffic-path-dependent.
- **Traffic distribution preferences:** `PreferSameZone` favors the client zone and `PreferSameNode` favors the client node when supported. `PreferClose` is the deprecated alias for `PreferSameZone`. These settings can influence backend selection, subject to cluster support and traffic policies. A Local policy takes precedence for its traffic direction. With Cluster policy, a preference allows fallback when preferred endpoints are unavailable.

Never infer equal backend request counts from a few `curl` commands.

## 7. Traffic policies and source IP

### externalTrafficPolicy

- `Cluster`: external traffic may be forwarded to backends on other nodes; client source IP may be altered depending on the datapath.
- `Local`: directs externally arriving traffic to local node endpoints, commonly to preserve client source IP and avoid a second hop. Nodes without eligible local endpoints may not serve that traffic; load-balancer health checks and node selection matter.

### internalTrafficPolicy

- `Cluster`: internal traffic can reach cluster-wide eligible endpoints.
- `Local`: internal traffic is restricted to node-local endpoints. If no eligible local endpoint exists, traffic may be dropped even when healthy endpoints exist elsewhere.

**Operational warning:** These settings are not general performance toggles. They alter reachability, failover and capacity requirements. Test them with node loss and rolling updates.

### LoadBalancer specifics

Kubernetes allocates NodePorts by default for LoadBalancer Services, while configurations such as `allocateLoadBalancerNodePorts: false` are supported for datapaths that route directly to Pods. Setting this field to false on an existing Service does not automatically release allocated NodePorts. Do not assume every cloud LB traverses NodePort. Cloud-specific annotations and loadBalancerClass should be verified against the installed controller.

## 8. DNS, IP families and protocol

Typical in-cluster name:

```text
api.ch027.svc.cluster.local
```

The actual cluster DNS suffix may differ. Service DNS records and search domains depend on Pod DNS policy and CoreDNS configuration.

Dual-stack clusters can allocate IPv4 and IPv6 Service addresses according to `ipFamilyPolicy` and `ipFamilies`. The CNI, nodes, Service datapath and external LB must support the intended IP families. SingleStack requests one family, PreferDualStack accepts a single-family fallback, and RequireDualStack requires both families. Compare `spec.clusterIPs` with the A and AAAA answers and test each family separately. Do not assume that an IPv6 address exists in a default kind lab.

Kubernetes Services support TCP, UDP and SCTP subject to platform and CNI support. Application protocols (HTTP, gRPC, database wire protocols) may have their own connection pooling and health-check behaviors.

## 9. Hands-on lab setup

Use PowerShell on Windows with Docker Desktop in Linux container mode, kind and kubectl. Confirm the local Docker engine and use one session throughout the exercise. Keep the working folder private and outside Git. Use a disposable three-node cluster with access to `busybox:1.36.1` and `python:3.12-alpine`. Record resolved image IDs because tags may change. Use PowerShell 7.3+ for native argument passing.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch027') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch027 -ErrorAction Stop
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
kind create cluster --name k8s-admin-ch027 --config .\kind-config.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch027-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch027Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch027 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch027Kubectl wait --for=condition=Ready nodes --all --timeout=180s
Invoke-Ch027Kubectl get nodes -o wide
Invoke-Ch027Kubectl version
$clusterUid = Invoke-Ch027Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify `kind-k8s-admin-ch027`, one control plane and two workers. Use the default IPv4 kind network and cluster.local DNS domain. Stop if Docker lacks capacity, images are inaccessible, or the topology differs. Keep this session open through cleanup.

```powershell
$expected = @('k8s-admin-ch027-control-plane','k8s-admin-ch027-worker','k8s-admin-ch027-worker2')
$inventory = Invoke-Ch027Kubectl get nodes -o json | ConvertFrom-Json
if (Compare-Object $expected $inventory.items.metadata.name) { throw 'Unexpected nodes' }
$workerNodes = @($inventory.items | Where-Object {
    !$_.metadata.labels.PSObject.Properties['node-role.kubernetes.io/control-plane']
} | Sort-Object { $_.metadata.name })
$workers = @($workerNodes | ForEach-Object { $_.metadata.name })
if ($workers.Count -ne 2) { throw 'Expected two workers' }
$hostnames = @($workerNodes | ForEach-Object { $_.metadata.labels.'kubernetes.io/hostname' })
$hostLabels = @($workerNodes | ForEach-Object { $_.metadata.labels.'kubernetes.io/hostname' } | Where-Object { $_ } | Sort-Object -Unique)
if ($hostLabels.Count -ne 2) { throw 'Expected two distinct hostname domains' }
Invoke-Ch027Kubectl create namespace ch027
$nsUid = Invoke-Ch027Kubectl get namespace ch027 -o jsonpath='{.metadata.uid}'
if (!$nsUid) { throw 'Missing namespace identity' }
New-Item -ItemType Directory -Path .\evidence -ErrorAction Stop | Out-Null
```

Start the report in section 21 now. Record UTC timestamps, image IDs, Pod UIDs and addresses at each step. Save transient failures before recovery.

## 10. Lab A — Deploy a healthy backend and ClusterIP Service

Use a Deployment with three replicas and a Service. A lightweight Python HTTP server prints the Pod hostname to make endpoint selection observable.

```powershell
@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: echo
  namespace: ch027
spec:
  replicas: 3
  selector:
    matchLabels:
      app: echo
  template:
    metadata:
      labels:
        app: echo
    spec:
      containers:
        - name: server
          image: python:3.12-alpine
          command:
            - python
            - -u
            - -c
            - |
              from http.server import BaseHTTPRequestHandler, HTTPServer
              import socket
              from pathlib import Path
              class Handler(BaseHTTPRequestHandler):
                  def do_GET(self):
                      if self.path == "/ready" and Path("/tmp/hold").exists():
                          self.send_error(503)
                          return
                      body = (socket.gethostname() + "\n").encode()
                      self.send_response(200)
                      self.send_header("Content-Type", "text/plain")
                      self.send_header("Content-Length", str(len(body)))
                      self.end_headers()
                      self.wfile.write(body)
              HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
          ports:
            - name: http
              containerPort: 8080
          readinessProbe:
            httpGet:
              path: /ready
              port: http
            failureThreshold: 1
            initialDelaySeconds: 2
            periodSeconds: 3
          resources:
            requests:
              cpu: 25m
              memory: 32Mi
            limits:
              memory: 128Mi
---
apiVersion: v1
kind: Service
metadata:
  name: echo
  namespace: ch027
spec:
  type: ClusterIP
  selector:
    app: echo
  ports:
    - name: http
      port: 80
      targetPort: http
'@ | Set-Content -Encoding utf8 .\echo.yaml
Invoke-Ch027Kubectl apply --dry-run=server -f .\echo.yaml
Invoke-Ch027Kubectl apply -f .\echo.yaml
Invoke-Ch027Kubectl -n ch027 rollout status deployment/echo --timeout=180s
Invoke-Ch027Kubectl -n ch027 get 'deployment,pods,service' -o wide
Invoke-Ch027Kubectl -n ch027 get endpointslices -l kubernetes.io/service-name=echo -o wide
```

Expect three Ready replicas and an allocated ClusterIP. Rollout completion alone cannot tell you whether forwarding has converged. Define this helper once. It waits up to roughly a minute for this IPv4 lab's exact set of ready Pod identities and ports.

```powershell
function Wait-Ch027Slices {
    param([string]$Service, [int]$Count, [string]$Excluded = '')
    foreach ($attempt in 1..30) {
        $pods = (Invoke-Ch027Kubectl -n ch027 get pods -l app=echo -o json | ConvertFrom-Json).items
        $slices = (Invoke-Ch027Kubectl -n ch027 get endpointslices -l "kubernetes.io/service-name=$Service" -o json | ConvertFrom-Json).items
        $ready = @()
        $held = @()
        foreach ($slice in $slices) {
            foreach ($ep in $slice.endpoints) {
                if ($ep.targetRef.kind -ne 'Pod' -or !$ep.targetRef.uid -or $ep.addresses.Count -ne 1) {
                    throw 'Expected an identified IPv4 Pod endpoint'
                }
                $key = "$($ep.targetRef.uid)/$($ep.addresses[0])"
                if ($ep.conditions.ready -eq $true -and !$ep.conditions.terminating) {
                    if ($slice.ports[0].port -ne 8080) { throw 'Unexpected target port' }
                    $ready += $key
                } elseif ($ep.conditions.ready -eq $false -and !$ep.conditions.terminating) {
                    $held += $key
                }
            }
        }
        $actual = @($ready | Sort-Object -Unique)
        $wanted = @($pods | Where-Object {
            !$_.metadata.deletionTimestamp -and $_.metadata.uid -ne $Excluded -and
            ($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' })
        } | ForEach-Object { "$($_.metadata.uid)/$($_.status.podIP)" } | Sort-Object)
        $unready = @($pods | Where-Object {
            !$_.metadata.deletionTimestamp -and $_.metadata.uid -ceq $Excluded -and
            ($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'False' })
        } | ForEach-Object { "$($_.metadata.uid)/$($_.status.podIP)" })
        if ($Count -eq 0) { $wanted = @() }
        if ($actual.Count -eq $Count -and ($actual -join ',') -eq ($wanted -join ',') -and
            (!$Excluded -or ($unready.Count -eq 1 -and $held -contains $unready[0]))) {
            Write-Host "$Service ready=$Count $actual excluded=$Excluded"
            return
        }
        Start-Sleep 2
    }
    throw "Inspect $Service EndpointSlices and Pod conditions"
}
Wait-Ch027Slices echo 3
$vip = Invoke-Ch027Kubectl -n ch027 get service echo -o jsonpath='{.spec.clusterIP}'
if (!$vip -or $vip -eq 'None') { throw 'Missing ClusterIP' }
Invoke-Ch027Kubectl -n ch027 get pods -l app=echo -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,IP:.status.podIP,IMAGE:.status.containerStatuses[0].imageID'
```

## 11. Lab B — DNS and Service request distribution

Create a client:

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: client
  namespace: ch027
spec:
  containers:
    - name: toolbox
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
'@ | Set-Content -Encoding ascii .\client.yaml
Invoke-Ch027Kubectl apply -f .\client.yaml
Invoke-Ch027Kubectl -n ch027 wait --for=condition=Ready pod/client --timeout=180s
Invoke-Ch027Kubectl -n ch027 exec client '--' nslookup echo.ch027.svc.cluster.local.
function Get-Ch027Http {
    param([string]$Destination)
    Invoke-Ch027Kubectl -n ch027 exec client '--' wget -T 4 -qO- "http://$Destination/"
}
Get-Ch027Http $vip
1..10 | ForEach-Object { Get-Ch027Http echo.ch027.svc.cluster.local } | Group-Object | Format-Table Count,Name
```

**Expected:** DNS resolves the ClusterIP; HTTP returns Pod hostnames. The sample may not be evenly distributed across replicas. Do not use ten requests to prove fairness.

Capture Service configuration and backend readiness:

```powershell
Invoke-Ch027Kubectl -n ch027 describe service echo
Invoke-Ch027Kubectl -n ch027 get endpointslices -l kubernetes.io/service-name=echo -o yaml
```

## 12. Lab C — Service selector failure and recovery

Change only the selector. Use merge patch files to avoid native shell quoting issues. Save the transcript as you go. The remote shell reports the wget exit code separately so an exec failure stops the lab. Require a nonzero wget exit and a connection refusal or timeout with no HTTP response. Headers followed by a timeout mean a server answered. Keep those attempts separate while forwarding rules converge.

```powershell
'{"spec":{"selector":{"app":"missing"}}}' | Set-Content -Encoding ascii .\break.json
'{"spec":{"selector":{"app":"echo"}}}' | Set-Content -Encoding ascii .\restore.json
function Test-Ch027Pods {
    $backends = (Invoke-Ch027Kubectl -n ch027 get pods -l app=echo -o json | ConvertFrom-Json).items
    if ($backends.Count -ne 3 -or ($backends | Where-Object { $_.metadata.deletionTimestamp -or !$_.status.podIP })) { throw 'Expected three Pods' }
    foreach ($pod in $backends) {
        $reply = Get-Ch027Http "$($pod.status.podIP):8080"
        if ($reply -ne $pod.metadata.name) { throw 'Backend identity mismatch' }
        Write-Host "$($pod.status.podIP) returned $reply"
    }
}
Test-Ch027Pods
Get-Ch027Http $vip
# Expect ordinary ClusterIP records. Check for the CoreDNS ignore empty_service option first.
try {
    Invoke-Ch027Kubectl -n ch027 patch service echo --type=merge --patch-file .\break.json
    Wait-Ch027Slices echo 0
    Invoke-Ch027Kubectl -n ch027 get service echo -o yaml
    Invoke-Ch027Kubectl -n ch027 exec client '--' nslookup echo.ch027.svc.cluster.local.
    Test-Ch027Pods
    $failed = $false
    foreach ($attempt in 1..10) {
        $out = Invoke-Ch027Kubectl -n ch027 exec client '--' sh -c 'wget -T 3 -S -O /dev/null http://$1/ 2>&1; echo result=$?' probe $vip
        $out
        if ($out -match 'HTTP/\S+ [0-9]{3}\b') { Start-Sleep 2; continue }
        if (($out -match 'refused|timed out') -and ($out -match '^result=[1-9][0-9]*$')) {
            $failed = $true
            break
        }
        Start-Sleep 2
    }
    if (!$failed) { throw 'Expected Service failure not established' }
} finally {
    Invoke-Ch027Kubectl -n ch027 patch service echo --type=merge --patch-file .\restore.json
    Wait-Ch027Slices echo 3
}
Get-Ch027Http $vip
Get-Ch027Http echo.ch027.svc.cluster.local
```

The DNS answer should still include the original ClusterIP while each Pod answers directly. The failing path is the VIP with no usable destinations. If node rules lag behind EndpointSlices, repeat the two final probes after a short wait and record the delay. If interrupted, explicitly run the restore patch and verify all three endpoints before continuing.

## 13. Lab D — Isolate readiness from application reachability

Keep three replicas and leave the selector untouched. One temporary file causes only `/ready` to return 503. Predict whether a direct request to `/` will still succeed. A failed readiness probe alone does not restart the container.

```powershell
$target = (Invoke-Ch027Kubectl -n ch027 get pods -l app=echo -o json | ConvertFrom-Json).items[0]
$name = $target.metadata.name
$uid = $target.metadata.uid
if (!$name -or !$uid) { throw 'Missing backend identity' }
$restarts = $target.status.containerStatuses[0].restartCount
Invoke-Ch027Kubectl -n ch027 get pod $name -o wide
try {
    Invoke-Ch027Kubectl -n ch027 exec $name '--' touch /tmp/hold
    Invoke-Ch027Kubectl -n ch027 wait --for=condition=Ready=false "pod/$name" --timeout=60s
    Wait-Ch027Slices echo 2 $uid
    Invoke-Ch027Kubectl -n ch027 describe pod $name
    Invoke-Ch027Kubectl -n ch027 get endpointslices -l kubernetes.io/service-name=echo -o yaml
    $reply = Get-Ch027Http "$($target.status.podIP):8080"
    if ($reply -ne $name) { throw 'Direct HTTP control failed' }
    Write-Host "Unready backend still serves / on $reply"
    $eligible = @((Invoke-Ch027Kubectl -n ch027 get pods -l app=echo -o json | ConvertFrom-Json).items |
        Where-Object { $_.metadata.uid -ne $uid -and !$_.metadata.deletionTimestamp -and
            ($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' }) } |
        ForEach-Object { $_.metadata.name })
    $sample = Get-Ch027Http $vip
    if ($eligible.Count -ne 2 -or $sample -notin $eligible) { throw 'Recheck VIP convergence and backend identity' }
    $sample
} finally {
    $live = Invoke-Ch027Kubectl -n ch027 get pod $name -o json | ConvertFrom-Json
    if ($live.metadata.uid -cne $uid -or $live.metadata.deletionTimestamp) { throw 'Verify original Pod before marker removal.' }
    Invoke-Ch027Kubectl -n ch027 exec $name '--' rm -f /tmp/hold
    Invoke-Ch027Kubectl -n ch027 wait --for=condition=Ready "pod/$name" --timeout=60s
    Wait-Ch027Slices echo 3
}
$after = Invoke-Ch027Kubectl -n ch027 get pod $name -o json | ConvertFrom-Json
if ($after.metadata.uid -ne $uid -or $after.status.containerStatuses[0].restartCount -ne $restarts) {
    throw 'Pod changed or container restarted during the experiment'
}
Test-Ch027Pods
Get-Ch027Http $vip
```

Verify the same UID, unchanged restart count, failed probe event and `ready: false` on the selected endpoint. Two others remain available. A fresh VIP connection should reach one of them after convergence. A handful of responses cannot prove exclusion on every node. If interrupted, remove the marker from the original Pod and repeat the recovery checks. If the Pod was replaced, repeat the experiment with a fresh baseline.

## 14. Lab E — NodePort and local exposure

Create a NodePort Service:

```powershell
@'
apiVersion: v1
kind: Service
metadata:
  name: echo-nodeport
  namespace: ch027
spec:
  type: NodePort
  selector:
    app: echo
  ports:
    - name: http
      port: 80
      targetPort: http
      nodePort: 30080
'@ | Set-Content -Encoding ascii .\nodeport.yaml
Invoke-Ch027Kubectl apply -f .\nodeport.yaml
Invoke-Ch027Kubectl -n ch027 get service echo-nodeport
```

**Expected:** NodePort 30080 allocated, assuming the port is in the configured range and unused.

**Kind/Docker Desktop caveat:** NodePort is exposed on kind node containers, not automatically on your Windows host. A browser request to `localhost:30080` may fail unless the kind cluster was created with a matching `extraPortMappings` configuration. This is not proof of Service failure.

Use a client Pod and node IP to test the node-facing datapath:

```powershell
Wait-Ch027Slices echo-nodeport 3
$node = Invoke-Ch027Kubectl get node k8s-admin-ch027-worker -o json | ConvertFrom-Json
$ips = @($node.status.addresses | Where-Object type -eq InternalIP | ForEach-Object { $_.address })
if ($ips.Count -ne 1) { throw 'Expected one internal address in this IPv4 lab' }
Get-Ch027Http "$($ips[0]):30080"
```

**Expected in typical kind networking:** HTTP returns a backend hostname. If the Pod cannot reach the node IP due to runtime networking restrictions, record the limitation and verify Service objects/ports; do not change the host firewall to force the lab to pass.

## 15. Lab F — Headless Service and direct endpoint discovery

```powershell
@'
apiVersion: v1
kind: Service
metadata:
  name: echo-headless
  namespace: ch027
spec:
  clusterIP: None
  selector:
    app: echo
  ports:
    - name: http
      port: 8080
      targetPort: http
'@ | Set-Content -Encoding ascii .\headless.yaml
Invoke-Ch027Kubectl apply -f .\headless.yaml
Invoke-Ch027Kubectl -n ch027 get service echo-headless -o wide
Wait-Ch027Slices echo-headless 3
Invoke-Ch027Kubectl -n ch027 get pods -l app=echo -o wide
Invoke-Ch027Kubectl -n ch027 exec client '--' nslookup echo-headless.ch027.svc.cluster.local.
Invoke-Ch027Kubectl -n ch027 get endpointslices -l kubernetes.io/service-name=echo-headless -o yaml
Get-Ch027Http echo-headless.ch027.svc.cluster.local:8080
```

**Expected:** `CLUSTER-IP: None`; DNS returns backend Pod addresses rather than a virtual ClusterIP. Exact answer ordering and count depend on DNS cache, endpoint readiness and query timing.

**Stateful workload caution:** A headless Service supports direct peer discovery but does not automatically guarantee ordered startup, quorum, stable storage, or failover.

## 16. Lab G — LoadBalancer and ExternalName behavior

Use only the isolated kind lab with no external provisioning integration. Stop if a controller could expose this workload. Query only the CNAME so that an unreachable example domain does not obscure whether the alias exists.

```powershell
@'
apiVersion: v1
kind: Service
metadata:
  name: echo-lb
  namespace: ch027
spec:
  type: LoadBalancer
  selector:
    app: echo
  ports:
    - name: http
      port: 80
      targetPort: http
---
apiVersion: v1
kind: Service
metadata:
  name: external-docs
  namespace: ch027
spec:
  type: ExternalName
  externalName: docs.example.org
'@ | Set-Content -Encoding ascii .\external-services.yaml
Invoke-Ch027Kubectl apply -f .\external-services.yaml
Invoke-Ch027Kubectl -n ch027 get services echo-lb external-docs -o wide
Invoke-Ch027Kubectl -n ch027 describe service echo-lb
Invoke-Ch027Kubectl -n ch027 exec client '--' nslookup -type=cname external-docs.ch027.svc.cluster.local.
Invoke-Ch027Kubectl -n ch027 get endpointslices -l kubernetes.io/service-name=external-docs
Wait-Ch027Slices echo-lb 3
Get-Ch027Http echo-lb.ch027.svc.cluster.local
```

**Expected:** `echo-lb` may show `EXTERNAL-IP: <pending>` in unmodified kind; `echo-lb` should still work internally. Expect a CNAME pointing to `docs.example.org.` and no controller-generated slices for `external-docs`. DNS resolution to the external domain depends on network access and DNS; an ExternalName Service does not create Kubernetes backends.

**Do not install a load-balancer controller solely to turn Pending into success.** This lab tests your understanding of provider dependencies, not cloud provisioning.

## 17. Optional observation — kube-proxy or replacement datapath

```powershell
Invoke-Ch027Kubectl -n kube-system get daemonsets
Invoke-Ch027Kubectl -n kube-system get pods -o wide
Invoke-Ch027Kubectl get configmap -n kube-system kube-proxy --ignore-not-found -o yaml
```

The ConfigMap may be absent if the cluster uses a replacement datapath. Do not treat absence alone as a defect. In kind, kube-proxy is commonly present. Inspect the configured mode; do not infer the mode solely from the presence of a DaemonSet.

For managed EKS, AKS and GKE clusters, use the platform-specific documentation and approved observability tools. Avoid direct modifications to kube-proxy or eBPF maps during an incident without a validated recovery plan.

## 18. Failure diagnosis: a structured decision tree

Begin from the affected client. For a normal ClusterIP Service, compare the name and numeric VIP on the Service port, then each Pod IP on the resolved target port. Use fresh connections and preserve the expected HTTP Host or TLS server name. For headless discovery, compare DNS directly with endpoint addresses. For ExternalName, trace the CNAME chain. Neither case requires a VIP.

### Troubleshooting matrix

| Symptom | Likely cause | Verification | Remediation |
|---|---|---|---|
| Service DNS fails | CoreDNS, DNS policy, typo | nslookup, resolv.conf | Fix DNS path or name |
| ClusterIP works, application returns 500 | App error | Logs/traces, HTTP response | Investigate app |
| No EndpointSlices/backends | Selector mismatch | Service selector vs Pod labels | Correct selector |
| Endpoint exists but not ready | Readiness probe fails | Pod conditions, EndpointSlice | Fix readiness/app |
| Direct Pod IP works, ClusterIP fails | Service datapath | Node/Service implementation | Follow platform runbook |
| Only NodePort fails externally | Firewall or host exposure | Node IP, port, kind mapping | Fix approved edge path |
| LoadBalancer pending | Missing provider/controller | Service events, cloud controller | Provision supported integration |
| Uneven requests | Persistent connections, affinity | Flow/connection analysis | Tune client/L7 architecture |
| Client source IP unexpected | SNAT / traffic policy | Backend logs and policy | Review externalTrafficPolicy |
| Local traffic policy drops requests | No local endpoints | Pod/node placement | Restore local capacity or policy |
| Traffic fails during rollout | Readiness/termination timing | EndpointSlice conditions | Adjust probes/draining |
| ExternalName TLS errors | Host/SNI mismatch | TLS error and DNS target | Configure app/TLS correctly |

## 19. SRE production runbook

### A. Establish scope and impact

1. Record incident time, affected Service, namespace, cluster and change history.
2. Classify failures as DNS, Service IP, direct Pod IP, NodePort, external LB or application layer.
3. Compare behavior by node, availability zone, source client and protocol.
4. Capture latency, error rate, request volume, connection resets and rollout events.

### B. Capture read-only evidence

```powershell
Invoke-Ch027Kubectl -n ch027 get service echo -o wide
Invoke-Ch027Kubectl -n ch027 get pods -l app=echo -o wide
Invoke-Ch027Kubectl -n ch027 get endpointslices -l kubernetes.io/service-name=echo -o yaml
Invoke-Ch027Kubectl -n ch027 get events --field-selector 'involvedObject.kind=Service,involvedObject.name=echo' --sort-by=.metadata.creationTimestamp
Invoke-Ch027Kubectl -n ch027 describe service echo
Invoke-Ch027Kubectl -n ch027 describe deployment echo
```

These commands rehearse the runbook in kind. In production use an approved read-only context and the affected resource names. Keep the lab helper isolated. Redact literal environment variables, annotations and internal addresses before sharing evidence. Never dump Secrets or unrelated workloads.

### C. Narrow the fault

1. Check Service selector and Pod labels.
2. Check EndpointSlice `ready`, `serving`, `terminating` conditions.
3. Compare direct Pod IP, ClusterIP and DNS.
4. Inspect Service port-to-targetPort mapping.
5. Identify kube-proxy/eBPF datapath and traffic policies.
6. For external failures, inspect LB controller events, targets, health checks and network ACLs.
7. Verify client connection reuse, keep-alive, retries and timeouts.

### D. Recover and validate

1. Prefer the smallest source-of-truth correction; avoid broad Service deletion.
2. Preserve the previous Service manifest and controller settings for rollback.
3. Validate all Ready backends, Service HTTP and application-level SLOs.
4. Verify cross-node and cross-zone paths, external ingress and source-IP expectations.
5. Record root cause, contributing factors and preventive alert changes.

### Stateful workloads

PostgreSQL, Redis, MongoDB, Elasticsearch and Kafka require application-aware routing. A Service does **not** know which replica is primary or writable unless selectors, readiness and controllers encode that state. Do not place all database replicas behind one writable Service without validating leader routing and failover semantics.

## 20. Observability and alerting

Recommended signals:

- Distinct ready backends versus expected capacity for each route. A writer Service may intentionally select only one of three healthy database Pods.
- DNS error rate and latency.
- Service connection failures and timeouts.
- Application HTTP/gRPC p95/p99, 5xx and retry rates.
- kube-proxy sync errors/latency **if kube-proxy exists**.
- eBPF datapath drops/forwarding metrics **if provided by your CNI**.
- Load-balancer target health and controller reconciliation errors.
- Conntrack utilization and drops when relevant.
- EndpointSlice churn during rollouts.

**Alert example:** A Service expected to carry traffic has zero eligible endpoints for a sustained window, with an application-impact condition. Avoid paging solely because an ExternalName Service has no Pod endpoints.

Metric names vary by Kubernetes version and monitoring stack; verify exported series before writing PromQL.

## 21. Acceptance matrix

Before cleanup, repeat the end-to-end checks for A13. Compare the returned names with the current Pod inventory.

```powershell
Wait-Ch027Slices echo 3
Test-Ch027Pods
Get-Ch027Http $vip
Get-Ch027Http echo.ch027.svc.cluster.local
```

| ID | Requirement | Evidence |
|---|---|---|
| A01 | Disposable cluster isolated | Correct context, Ready nodes |
| A02 | Backend 3/3 Ready | Deployment and Pod output |
| A03 | ClusterIP and EndpointSlices | Service and slice output |
| A04 | Service DNS/HTTP | nslookup and hostname response |
| A05 | Selector failure reproduced | Zero eligible endpoints, DNS and direct Pod controls work, VIP fails |
| A06 | Selector recovery | Ready endpoints, HTTP success |
| A07 | Readiness exclusion | Same Pod UID, direct HTTP succeeds, ready count 3 → 2 → 3 |
| A08 | NodePort configured | NodePort and node-path test or documented limitation |
| A09 | Headless DNS | Compare DNS with ready Pod IPs and test port 8080 |
| A10 | LoadBalancer dependency | Pending or provisioned status correctly interpreted |
| A11 | ExternalName behavior | CNAME answer and no generated endpoints |
| A12 | Service datapath identified | kube-proxy or replacement evidence |
| A13 | Recovery validation | Ready endpoints and successful HTTP |
| A14 | Cleanup and report | Sanitized evidence, cluster deleted |

A01–A07, A09–A11, A13–A14 are required. A08 may be marked **Blocked** if kind host/node network access prevents the NodePort test; A12 may be **Unknown** if inspection permissions or implementation obscure the datapath. Never mark a blocked or unknown test Passed.

### Incident report template

```markdown
# Chapter 027 — Service and Load Balancing Acceptance
Operator:
Reviewer:
UTC date:
Cluster context:
Kubernetes version:
Service datapath:
External LB controller:

| Test | Pass / Fail / Blocked / Unknown / Not Run | Evidence |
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
| A13 | | |
| A14 | | |

Incident timeline:
Root cause:
Recovery and rollback:
Remaining risk:
Monitoring gaps:
Cleanup confirmation:
Reviewer decision:
```

## 22. Cleanup and rollback

Save the evidence before cleanup. Verify the local engine, three nodes and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch027)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 3 -or (Compare-Object $expected $nodes)) {
    throw 'Unexpected cluster membership'
}
Invoke-Ch027Kubectl get nodes
$currentUid = Invoke-Ch027Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
$currentNs = Invoke-Ch027Kubectl get namespace ch027 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentNs -ne $nsUid) { throw 'Namespace identity changed' }
Invoke-Ch027Kubectl get pods -A
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch027-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
Invoke-Ch027Kubectl delete namespace ch027 --timeout=180s
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch027-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch027 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch027') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 23. Knowledge check

1. Why is a ClusterIP not the same as a Pod IP?
2. How do port, targetPort, containerPort and nodePort differ?
3. What controls whether a Pod becomes a ready Service endpoint?
4. Why can Service DNS work when the Service has zero usable endpoints?
5. Why do ten HTTP requests not prove fair load balancing?
6. What changes when externalTrafficPolicy is Local?
7. How does a headless Service differ from a ClusterIP Service?
8. Why can LoadBalancer remain Pending on kind?
9. What does ExternalName do, and what does it not do?
10. Why do database writer Services need application-aware leader selection?

### Answer key

1. A ClusterIP provides a stable virtual destination for the Service lifetime. Replacing a Pod can change its address.
2. In this lab the Service receives TCP 80, resolves the named target `http` to the declared container port 8080, and the NodePort variant also accepts TCP 30080 on eligible node addresses. The process must bind 8080.
3. Selection, a resolvable port and Pod readiness normally determine availability. Inspect termination and publication exceptions in section 5.
4. Ordinary Service DNS describes the allocated VIP independently of the backend count.
5. Small samples vary. Many requests can also share one connection and one backend.
6. External traffic uses local endpoints. Check each node's capacity and LB health checks. Upstream proxies can still change the observed source address.
7. Headless DNS exposes endpoint addresses. The client chooses a destination and must reconnect as the set changes.
8. A standard kind cluster lacks a controller that provisions an external load balancer.
9. ExternalName supplies a CNAME. The client handles the connection, HTTP Host and TLS identity.
10. A healthy follower can reject writes. A role-aware controller should track the writable leader, and the database must guard against stale writers during failover.

## 24. Status and next chapter

### Primary references

- [Kubernetes Services and named ports](https://kubernetes.io/docs/concepts/services-networking/service/)
- [EndpointSlice conditions](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Virtual IPs and Service proxies](https://kubernetes.io/docs/reference/networking/virtual-ips/)
- [DNS records for Services and Pods](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/)
- [IPv4 and IPv6 dual-stack](https://kubernetes.io/docs/concepts/services-networking/dual-stack/)
- [Readiness probes](https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/)
- [kubectl patch](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_patch/)
- [kind configuration and NodePort mappings](https://kind.sigs.k8s.io/docs/user/configuration/)

**Draft.** First content review complete. PowerShell execution, cluster behavior and cleanup remain unverified.

---

[← Previous · 026](026-kubernetes-networking-architecture-and-cni.md) · [Chapter index](../README.md) · [Next · Chapter 028 — CoreDNS and Service Discovery →](028-coredns-and-service-discovery.md)
