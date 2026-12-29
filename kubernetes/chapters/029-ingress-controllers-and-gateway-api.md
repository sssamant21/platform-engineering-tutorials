# Chapter 029 — Ingress Controllers and Gateway API

**Track:** Kubernetes Administration · **Part 06 — Kubernetes Networking**  
**Status:** Draft — first content review complete, live tests pending  
**Audience:** SRE, DBRE, Kubernetes administrators, platform engineers  
**Prerequisites:** Chapters 026–028; PowerShell 7.3+ on Windows, kubectl, Docker Desktop, kind, Helm, OpenSSL and curl.exe with --cacert support

## 1. Production scenario

A deployment is healthy and its ClusterIP Service works, but users receive HTTP 404, 502, or 503 through the public hostname. The failure could be at DNS, external load balancer, controller, route matching, Service port mapping, EndpointSlice readiness, or the application itself. The goal is to isolate each hop with evidence rather than restarting controllers blindly.

### Learning outcomes

1. Explain the L7 request path and how Ingress differs from Gateway API.
2. Install and inspect an Ingress controller safely in a disposable cluster.
3. Configure host and path routing, TLS termination, and backend Services.
4. Explain GatewayClass, Gateway, HTTPRoute, listeners, and reference permissions.
5. Diagnose routing, controller reconciliation, readiness, and certificate failures.
6. Complete seven hands-on labs with expected results and cleanup.
7. Build a production recovery and monitoring checklist.

## 2. Architecture

DNS resolves the hostname before the connection. The diagram separates live traffic from the controller's configuration work.

```mermaid
flowchart TD
  A[Client] --> B[Edge proxy or load balancer]
  B --> C[Ready backend]
  R[Ingress or Gateway and HTTPRoute] -. desired routes .-> D[Controller]
  S[Services and EndpointSlices] -. destinations .-> D
  D -. configuration .-> B
```

A proxy can send traffic directly to Pod addresses or through a Service VIP. An EndpointSlice describes destinations. It never receives packets. A port-forward to the proxy bypasses public DNS, external load balancing and firewall rules.

Ingress is a Kubernetes API resource for HTTP(S) routing; **an Ingress resource alone does nothing without a compatible controller**. A controller watches desired state and configures a proxy or cloud load balancer. Ingress remains supported, but the API is frozen; Gateway API offers a more expressive, role-oriented alternative.

Compare the resource owners across the two APIs. IngressClass belongs to the Ingress API.

| Resource | Responsibility |
|---|---|
| GatewayClass | Names a controller and infrastructure implementation |
| Gateway | Declares listeners, addresses, and traffic entry points |
| HTTPRoute | Matches requests and forwards to backend Services |
| ReferenceGrant | Explicitly permits certain cross-namespace references |
| IngressClass | Associates an Ingress with its controller |

**Implementation caveat:** Gateway API CRDs and a conforming Gateway controller must both be installed. An Ingress controller does not automatically support Gateway API. Listener TLS, redirects, filters, and advanced policies depend on the chosen implementation and support level.

A Gateway listener's `allowedRoutes` governs attachment, alongside the Route's `parentRefs` and compatible hostnames. For a Route in another namespace to use a backend Service in a third namespace, the Service owner also needs to authorize that reference with a ReferenceGrant in the Service namespace. This grant does not attach the Route to the listener.

## 3. Preparation and safety

Use PowerShell on Windows with Docker Desktop in Linux container mode, kind and kubectl. Confirm the local Docker engine and use one session throughout the exercise. Keep the working folder private and outside Git. Use a disposable three-node cluster with access to `busybox:1.36.1` and `nginx:stable`. Record resolved image IDs because tags may change. Use PowerShell 7.3+ for native argument passing.

```powershell
helm version
openssl version
curl.exe --version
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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch029') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch029 -ErrorAction Stop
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
kind create cluster --name k8s-admin-ch029 --config .\kind-config.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch029-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch029Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch029 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch029Kubectl wait --for=condition=Ready nodes --all --timeout=180s
Invoke-Ch029Kubectl get nodes -o wide
Invoke-Ch029Kubectl version
$clusterUid = Invoke-Ch029Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify `kind-k8s-admin-ch029`, one control plane and two workers. Use the default IPv4 kind network and cluster.local DNS domain. Stop if Docker lacks capacity, images are inaccessible, or the topology differs. Keep this session open through cleanup.

```powershell
$expected = @('k8s-admin-ch029-control-plane','k8s-admin-ch029-worker','k8s-admin-ch029-worker2')
$inventory = Invoke-Ch029Kubectl get nodes -o json | ConvertFrom-Json
if (Compare-Object $expected $inventory.items.metadata.name) { throw 'Unexpected nodes' }
Invoke-Ch029Kubectl create namespace ch029
$nsUid = Invoke-Ch029Kubectl get namespace ch029 -o jsonpath='{.metadata.uid}'
if (!$nsUid) { throw 'Missing namespace identity' }
New-Item -ItemType Directory -Path .\evidence -ErrorAction Stop | Out-Null
```

Use the section 15 checklist as your report. Record UTC timestamps, image IDs, Pod UIDs and addresses at each step. Save transient failures before recovery.

Use a current supported kind node image compatible with the chart and Gateway CRDs. Record its exact version. This lab assumes a fresh cluster without any shared controllers or CRDs. Keep both terminals in the new private directory and run all blocks in the first terminal unless indicated.

## 4. Lab 1 — Backend and Service baseline

Reuse the web Deployment, Service and client pattern from Chapter 028. Test the actual ClusterIP from inside the cluster. A port-forward to a Service selects a Pod and cannot establish that VIP forwarding works.

```powershell
@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch029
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
  namespace: ch029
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
  namespace: ch029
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

Invoke-Ch029Kubectl apply --dry-run=server -f .\baseline.yaml
Invoke-Ch029Kubectl apply -f .\baseline.yaml
Invoke-Ch029Kubectl -n ch029 rollout status deployment/web --timeout=180s
Invoke-Ch029Kubectl -n ch029 wait --for=condition=Ready pod/client --timeout=180s
Invoke-Ch029Kubectl -n ch029 exec client '--' cat /etc/resolv.conf
$webIP = Invoke-Ch029Kubectl -n ch029 get service web -o jsonpath='{.spec.clusterIP}'
if (!$webIP) { throw 'Missing web ClusterIP' }
function Test-Ch029Backend {
    Invoke-Ch029Kubectl -n ch029 get endpointslices -l kubernetes.io/service-name=web -o yaml
    Invoke-Ch029Kubectl -n ch029 exec client '--' wget -T 4 -S -O- "http://$webIP/"
}
Test-Ch029Backend
```

Require two ready web addresses on TCP 80 and an HTTP 200 NGINX page. Stop if either check fails. This NGINX image serves the application only.

## 5. Lab 2 — Install the controller

The community Ingress NGINX controller retired in March 2026. The Kubernetes Ingress API remains available. This lab uses one Traefik installation for both APIs. The selected chart 43.3.1 defaults to Proxy v3.8.2. Its Gateway provider uses Gateway API v1.7.0. Treat these as lab pins and recheck compatibility and advisories before reuse.

```powershell
$bundle = 'https://github.com/kubernetes-sigs/gateway-api/releases/download/v1.7.0/standard-install.yaml'
Invoke-WebRequest -Uri $bundle -OutFile .\standard-install.yaml -ErrorAction Stop
Get-FileHash .\standard-install.yaml
helm show chart traefik --repo https://traefik.github.io/charts --version 43.3.1
if ($LASTEXITCODE -ne 0) { throw 'Check Helm repository and version' }
```

Review the downloaded cluster-scoped definitions and their provenance before applying. The v1.7.0 standard bundle also installs a ValidatingAdmissionPolicy and binding named `safe-upgrades.gateway.networking.k8s.io`. These can deny CRD downgrades and changes from standard to experimental. Use only the fresh lab cluster and stop if any part of installation fails. A local hash records the artifact but cannot authenticate it by itself.

```powershell
Invoke-Ch029Kubectl apply --server-side -f .\standard-install.yaml
foreach ($resource in 'gatewayclasses','gateways','httproutes','referencegrants') {
    Invoke-Ch029Kubectl wait --for=condition=Established "crd/$resource.gateway.networking.k8s.io" --timeout=120s
}
@'
service:
  spec:
    type: ClusterIP
ingressClass:
  name: traefik
  isDefaultClass: false
gatewayClass:
  enabled: true
  name: traefik
gateway:
  enabled: false
providers:
  kubernetesIngress:
    enabled: true
    strictPrefixMatching: true
  kubernetesGateway:
    enabled: true
'@ | Set-Content -Encoding ascii .\values.yaml
helm install traefik traefik --repo https://traefik.github.io/charts --version 43.3.1 `
  --kubeconfig $labConfig --kube-context kind-k8s-admin-ch029 `
  --namespace edge --create-namespace --values .\values.yaml --wait --timeout 5m
if ($LASTEXITCODE -ne 0) { throw 'Inspect the installation before continuing' }
Invoke-Ch029Kubectl -n edge get 'deployment,service,pods' -o wide
Invoke-Ch029Kubectl get ingressclass traefik -o yaml
Invoke-Ch029Kubectl wait --for=condition=Accepted gatewayclass/traefik --timeout=120s
Invoke-Ch029Kubectl get gatewayclass traefik -o yaml
Get-Location
```

Confirm a ready Deployment, ClusterIP Service and both classes. Expect `traefik.io/ingress-controller` and `traefik.io/gateway-controller`. Disabling the chart's default Gateway leaves the Gateway provider enabled for our own listener.

In **terminal 2**, open the exact folder printed above. Keep this loopback forward running through Lab 7. If the proxy Pod restarts, re-establish it.

```powershell
kubectl --kubeconfig .\kind.kubeconfig --context kind-k8s-admin-ch029 -n edge port-forward --address 127.0.0.1 svc/traefik 8081:80 8443:443
```

## 6. Lab 3 — Host and path routing

Use an Exact path so the same hostname can produce both a matched and an unmatched request. The backend serves both `/` and `/index.html`.

```powershell
@'
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: web
  namespace: ch029
  annotations:
    traefik.ingress.kubernetes.io/router.entrypoints: web
spec:
  ingressClassName: traefik
  rules:
    - host: web.ch029.test
      http:
        paths:
          - path: /index.html
            pathType: Exact
            backend:
              service:
                name: web
                port:
                  number: 80
'@ | Set-Content -Encoding ascii .\ingress.yaml
Invoke-Ch029Kubectl apply -f .\ingress.yaml
Invoke-Ch029Kubectl -n ch029 describe ingress web
function Get-Ch029Code {
    param([string]$Site, [string]$Path)
    $code = curl.exe --noproxy '*' -sS --max-time 5 -o NUL -w '%{http_code}' -H "Host: $Site" "http://127.0.0.1:8081$Path"
    if ($LASTEXITCODE -ne 0) { throw 'Check the local forward and proxy' }
    return $code
}
function Wait-Ch029Code {
    param([string]$Site, [string]$Path, [string[]]$Codes)
    foreach ($attempt in 1..30) {
        $code = Get-Ch029Code $Site $Path
        Write-Host "$Site$Path returned $code"
        if ($Codes -contains $code) { return }
        Start-Sleep 2
    }
    throw 'Expected HTTP status not observed'
}
Wait-Ch029Code web.ch029.test /index.html 200
Wait-Ch029Code web.ch029.test / 404
Wait-Ch029Code unmatched.ch029.test /index.html 404
```

Expect 404 from this isolated proxy when nothing matches. Other controllers can use a different default backend. Ingress Prefix compares complete slash-delimited elements, so `/api` matches `/api/v1` but not `/apix`. Longest match wins, then Exact beats Prefix for equal lengths. The entrypoint annotation is specific to Traefik.

## 7. Lab 4 — TLS termination

Keep the HTTP rule intact. Create a separate HTTPS Ingress, then test with the lab certificate as the trust anchor. The private key is unencrypted and temporary. Never commit the lab folder.

```powershell
try {
    openssl req -x509 -nodes -days 2 -newkey rsa:2048 `
      -keyout ch029.key -out ch029.crt -subj "/CN=web.ch029.test" `
      -addext "subjectAltName=DNS:web.ch029.test"
    if ($LASTEXITCODE -ne 0) { throw 'Certificate generation failed' }
    Invoke-Ch029Kubectl -n ch029 create secret tls web-tls --cert=ch029.crt --key=ch029.key
} finally {
    if (Test-Path .\ch029.key) { Remove-Item -LiteralPath .\ch029.key -ErrorAction Stop }
}
@'
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: web-secure
  namespace: ch029
  annotations:
    traefik.ingress.kubernetes.io/router.entrypoints: websecure
    traefik.ingress.kubernetes.io/router.tls: "true"
spec:
  ingressClassName: traefik
  tls:
    - hosts:
        - web.ch029.test
      secretName: web-tls
  rules:
    - host: web.ch029.test
      http:
        paths:
          - path: /index.html
            pathType: Exact
            backend:
              service:
                name: web
                port:
                  number: 80
'@ | Set-Content -Encoding ascii .\secure.yaml
Invoke-Ch029Kubectl apply -f .\secure.yaml
function Test-Ch029Tls {
    # The controller may still be serving its default certificate during reconciliation.
    foreach ($attempt in 1..30) {
        $status = curl.exe --noproxy '*' --cacert .\ch029.crt -sS --max-time 5 -o NUL -w '%{http_code}' `
          --resolve web.ch029.test:8443:127.0.0.1 https://web.ch029.test:8443/index.html
        $exit = $LASTEXITCODE
        if ($exit -eq 0 -and $status -eq '200') {
            Write-Host "Verified HTTPS $status"
            return
        }
        if ($exit -notin 0,60) { throw "Inspect the local forward and curl exit $exit" }
        Start-Sleep 2
    }
    throw 'Check TLS trust, SAN, route and reconciliation'
}
Test-Ch029Tls
```

If the proxy still serves its default certificate, inspect reconciliation and retry the function. Do not bypass verification. The URL controls SNI and hostname verification. The address override avoids public DNS. TLS ends at the proxy and the backend hop here is HTTP.

## 8. Lab 5 — Gateway API routing

Use a different hostname so an existing Ingress cannot produce a false positive. The chart maps Service port 80 to the web entrypoint on 8000. This controller matches the Gateway listener to that **entrypoint port**. The backend reference still uses the application Service port 80.

```powershell
@'
apiVersion: gateway.networking.k8s.io/v1
kind: Gateway
metadata:
  name: web-gateway
  namespace: ch029
spec:
  gatewayClassName: traefik
  listeners:
    - name: http
      protocol: HTTP
      port: 8000
      hostname: gateway.ch029.test
      allowedRoutes:
        namespaces:
          from: Same
---
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: web-route
  namespace: ch029
spec:
  parentRefs:
    - name: web-gateway
      sectionName: http
  hostnames:
    - gateway.ch029.test
  rules:
    - matches:
        - path:
            type: PathPrefix
            value: /
      backendRefs:
        - name: web
          port: 80
'@ | Set-Content -Encoding ascii .\gateway.yaml
Invoke-Ch029Kubectl apply -f .\gateway.yaml
$gatewayUid = Invoke-Ch029Kubectl -n ch029 get gateway web-gateway -o jsonpath='{.metadata.uid}'
$routeUid = Invoke-Ch029Kubectl -n ch029 get httproute web-route -o jsonpath='{.metadata.uid}'
function Wait-Ch029Route {
    param([string]$Resolved)
    foreach ($attempt in 1..45) {
        $g = Invoke-Ch029Kubectl -n ch029 get gateway web-gateway -o json | ConvertFrom-Json
        $r = Invoke-Ch029Kubectl -n ch029 get httproute web-route -o json | ConvertFrom-Json
        if (!$gatewayUid -or !$routeUid -or $g.metadata.uid -cne $gatewayUid -or $r.metadata.uid -cne $routeUid -or
            $g.metadata.deletionTimestamp -or $r.metadata.deletionTimestamp) { throw 'Gateway or Route identity changed' }
        $expectedBackend = if ($Resolved -eq 'True') { 'web' } else { 'missing-service' }
        $backends = @($r.spec.rules | ForEach-Object { $_.backendRefs })
        if ($backends.Count -ne 1 -or $backends[0].name -cne $expectedBackend -or $backends[0].port -ne 80) {
            throw 'Check the intended HTTPRoute backend before evaluating status'
        }
        $parent = @($r.status.parents | Where-Object {
            $_.controllerName -eq 'traefik.io/gateway-controller' -and
            (!$_.parentRef.namespace -or $_.parentRef.namespace -ceq 'ch029') -and
            (!$_.parentRef.kind -or $_.parentRef.kind -ceq 'Gateway') -and
            ($null -eq $_.parentRef.group -or $_.parentRef.group -ceq 'gateway.networking.k8s.io') -and
            $_.parentRef.name -ceq 'web-gateway' -and $_.parentRef.sectionName -eq 'http'
        })
        $listener = @($g.status.listeners | Where-Object name -eq 'http')
        $accepted = @($listener.conditions | Where-Object {
            $_.type -eq 'Accepted' -and $_.status -eq 'True' -and
            $_.observedGeneration -eq $g.metadata.generation
        })
        $gc = @($g.status.conditions | Where-Object {
            $_.observedGeneration -eq $g.metadata.generation -and $_.status -eq 'True'
        } | ForEach-Object { $_.type })
        $rc = @($parent.conditions | Where-Object { $_.observedGeneration -eq $r.metadata.generation })
        $refs = @($rc | Where-Object type -eq ResolvedRefs)
        if ($listener.Count -eq 1 -and $listener[0].attachedRoutes -eq 1 -and $accepted.Count -eq 1 -and
            $parent.Count -eq 1 -and $gc -contains 'Accepted' -and $gc -contains 'Programmed' -and
            ($rc | Where-Object { $_.type -eq 'Accepted' -and $_.status -eq 'True' }) -and
            $refs.Count -eq 1 -and $refs[0].status -eq $Resolved) {
            $rc | Format-Table type,status,reason,observedGeneration | Out-Host
            if ($Resolved -eq 'False' -and $refs[0].reason -ne 'BackendNotFound') { throw 'Unexpected failure reason' }
            return
        }
        Start-Sleep 2
    }
    throw 'Inspect Gateway listener, Route parent, generation and controller logs'
}
Invoke-Ch029Kubectl -n ch029 describe gateway web-gateway
Wait-Ch029Route True
Wait-Ch029Code gateway.ch029.test / 200
```

Require one attached route and current listener acceptance in this isolated lab. A broken backend reference can still count as an attached route. Inspect the route’s ResolvedRefs separately. A local ClusterIP installation may have no external address. A condition from an older generation cannot prove the latest change took effect. Record missing conditions as unverified even if HTTP succeeds.

## 9. Lab 6 — Ingress failure and recovery

Break only the HTTP backend. Keep HTTPS working as an independent control. Capture evidence before restoration. A missing Service may cause Traefik to omit the route entirely.

```powershell
if (Invoke-Ch029Kubectl -n ch029 get svc missing-service --ignore-not-found -o name) { throw 'Negative control exists' }
'[{"op":"replace","path":"/spec/rules/0/http/paths/0/backend/service/name","value":"missing-service"}]' | Set-Content -Encoding ascii .\bad-ingress.json
Wait-Ch029Code web.ch029.test /index.html 200
try {
    Invoke-Ch029Kubectl -n ch029 patch ingress web --type=json --patch-file .\bad-ingress.json
    Invoke-Ch029Kubectl -n ch029 describe ingress web
    Test-Ch029Backend
    Test-Ch029Tls
    Wait-Ch029Code web.ch029.test /index.html @('404','502','503')
    Invoke-Ch029Kubectl -n edge logs deployment/traefik --tail=60
} finally {
    Invoke-Ch029Kubectl apply -f .\ingress.yaml
}
Wait-Ch029Code web.ch029.test /index.html 200
```

Investigate a different response using the proxy logs. A status code alone cannot identify the failing component.

## 10. Lab 7 — Gateway API failure and recovery

Predict how an accepted route can have an invalid reference. The listener can accept the match even when no backend exists. For this single invalid backend, matching requests should receive HTTP 500 under the HTTPRoute specification.

```powershell
'[{"op":"replace","path":"/spec/rules/0/backendRefs/0/name","value":"missing-service"}]' | Set-Content -Encoding ascii .\bad-route.json
Wait-Ch029Route True
Wait-Ch029Code gateway.ch029.test / 200
try {
    Invoke-Ch029Kubectl -n ch029 patch httproute web-route --type=json --patch-file .\bad-route.json
    Wait-Ch029Route False
    Wait-Ch029Code gateway.ch029.test / 500
    Test-Ch029Backend
    Wait-Ch029Code web.ch029.test /index.html 200
} finally {
    Invoke-Ch029Kubectl apply -f .\gateway.yaml
}
Wait-Ch029Route True
Wait-Ch029Code gateway.ch029.test / 200
Test-Ch029Tls
```

If either exercise is interrupted, reapply its original manifest and repeat its recovery checks. If a controller rejects the mutation or produces different conditions or HTTP behavior, preserve the evidence and record the discrepancy. Do not count an interrupted or divergent test as passed.

## 11. Production troubleshooting matrix

| Symptom | Likely investigation | Evidence / recovery |
|---|---|---|
| DNS name does not resolve | Public/private DNS record, LB address | `Resolve-DnsName`, verify DNS and advertised address |
| 404 | Wrong Host header, path, listener, route acceptance | `describe ingress/httproute`, controller logs, curl Host |
| 502 | Upstream connection/reset/protocol mismatch | Proxy logs, app logs, backend protocol and port |
| 503 | No healthy upstreams, empty endpoints, backend unavailable | `get endpointslices`, Pod readiness, Service selectors |
| TLS warning | Expired cert, SAN mismatch, wrong Secret or SNI | Inspect cert chain, hostname, listener/Ingress TLS |
| Timeout | LB health checks, firewall, NetworkPolicy, proxy or app latency | Trace hop by hop, metrics, packet capture if approved |
| Gateway not programmed | Missing/unsupported controller or invalid listener | GatewayClass controller, conditions, events, logs |
| Route not attached | ParentRefs, allowedRoutes, hostname/listener mismatch | HTTPRoute parents and conditions |

**Triage sequence:** client DNS → LB address/health → controller Pods and Service → Ingress/Gateway route conditions → backend Service port → EndpointSlice addresses and readiness → application logs. Correlate timestamps, request IDs, and recent changes.

### Read-only triage rehearsal

Use these checks in the disposable cluster. In production, use separately approved read-only access and scope each query to the affected resources. Redact sensitive annotations and request data before sharing logs.

```powershell
Invoke-Ch029Kubectl -n ch029 describe ingress web
Invoke-Ch029Kubectl -n ch029 get gateway web-gateway -o yaml
Invoke-Ch029Kubectl -n ch029 get httproute web-route -o yaml
Invoke-Ch029Kubectl -n ch029 get svc web -o yaml
Invoke-Ch029Kubectl -n ch029 get endpointslices -l kubernetes.io/service-name=web -o yaml
Invoke-Ch029Kubectl -n ch029 get events --sort-by=.metadata.creationTimestamp
```

If a rollout introduced the failure, restore the last known-good configuration through the deployment system. Verify affected and unaffected hosts, certificate identity, error rate and latency from the original client path.

## 12. Monitoring and SLO guidance

Track controller availability, request volume, 4xx/5xx by host and route, P50/P95/P99 latency, upstream connect failures, active connections, configuration reload/reconciliation errors, Gateway/HTTPRoute conditions, LB health, certificate expiration, and backend EndpointSlice readiness. Instrument the application separately to distinguish proxy errors from app responses.

Example alert ideas (adapt to actual metric names and traffic baseline):
- Sustained 5xx error-budget burn for a critical route.
- No Ready controller replicas or Gateway `Programmed=False`.
- Unexpected zero ready backend endpoints.
- TLS certificate expiring within 14 days.
- Reconciliation errors after a configuration change.

Use short and long burn-rate windows to avoid alerting on low-traffic noise.

## 13. Security and operational practices

- Pin and regularly review controller images, charts, and Gateway API CRD versions.
- Use RBAC, namespace ownership, admission policies, and scoped controller permissions.
- Apply NetworkPolicy and cloud security groups at appropriate layers.
- Terminate TLS deliberately; decide whether backend TLS/mTLS is also required.
- Keep Secrets out of Git; automate certificate issuance and renewal.
- Review cross-namespace Gateway routes and `ReferenceGrant` permissions.
- Test controller upgrades, configuration rollback, and failure-zone resilience.
- Document cloud-specific annotations and load balancer behavior separately from portable Kubernetes APIs.
- Prefer gradual migration: inventory Ingress features, verify Gateway implementation support, canary, compare behavior, then switch traffic with rollback ready.

## 14. Cleanup

Stop the port-forward in terminal 2 with Ctrl+C. Confirm that no private key remains in the lab folder. The controller and CRDs belong exclusively to this disposable cluster and are removed with it. Do not delete shared CRDs.

Save the evidence before cleanup. Verify the local engine, three nodes and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch029)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 3 -or (Compare-Object $expected $nodes)) {
    throw 'Unexpected cluster membership'
}
Invoke-Ch029Kubectl get nodes
$currentUid = Invoke-Ch029Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
$currentNs = Invoke-Ch029Kubectl get namespace ch029 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentNs -ne $nsUid) { throw 'Namespace identity changed' }
Invoke-Ch029Kubectl get pods -A
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch029-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
Invoke-Ch029Kubectl delete namespace ch029 --timeout=180s
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch029-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch029 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch029') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 15. Acceptance checklist

- [ ] Baseline Service returns HTTP 200.
- [ ] Ingress controller is Ready and its IngressClass is identified.
- [ ] Matching host/path routes correctly; unmatched host is rejected/defaulted.
- [ ] Lab TLS succeeds with expected hostname; self-signed status understood.
- [ ] GatewayClass and Gateway API prerequisites are identified.
- [ ] HTTPRoute conditions are verified with a compatible controller.
- [ ] Broken backend is diagnosed from controller/route and EndpointSlice evidence.
- [ ] Configuration is restored and requests succeed.
- [ ] Monitoring, TLS rotation, access controls, and rollback are documented.
- [ ] Disposable resources are cleaned up without touching shared infrastructure.

For each item record Pass, Fail, Blocked or Not Run, UTC time, versions, observed status, sanitized evidence and recovery outcome. A local pass does not establish external DNS or load-balancer health.

### Knowledge check with answers

1. **Why can a Service port-forward pass when the VIP fails?** It tunnels to a selected Pod and bypasses the Service forwarding path.
2. **Why use two distinct hostnames?** A request to the Gateway hostname cannot accidentally match the lab Ingress.
3. **Why inspect the parent and generation?** One Route can attach to multiple parents, and a previous result can remain visible during reconciliation.
4. **What does verified client TLS establish?** The client trusts the presented certificate for the requested hostname. Backend encryption needs separate configuration.
5. **Can a ReferenceGrant fix a listener namespace rejection?** No. The listener must permit attachment. The grant authorizes supported cross-namespace object references.

**Validation status:** Draft. First content review complete. Live installation, PowerShell, routing, controller behavior and cleanup remain unverified.

## 16. Further reading

- [Kubernetes Ingress](https://kubernetes.io/docs/concepts/services-networking/ingress/)
- [Kubernetes Ingress Controllers](https://kubernetes.io/docs/concepts/services-networking/ingress-controllers/)
- [Gateway API documentation](https://gateway-api.sigs.k8s.io/docs/introduction/)
- [Gateway API HTTP routing](https://gateway-api.sigs.k8s.io/guides/user-guides/http-routing/)
- [Kubernetes Services](https://kubernetes.io/docs/concepts/services-networking/service/)
- [Kubernetes statement on Ingress NGINX retirement](https://kubernetes.io/blog/2026/01/29/ingress-nginx-statement/)
- [Traefik chart 43.3.1 defaults](https://github.com/traefik/traefik-helm-chart/blob/v43.3.1/traefik/values.yaml)
- [Traefik Gateway provider](https://doc.traefik.io/traefik/reference/install-configuration/providers/kubernetes/kubernetes-gateway/)
- [Gateway API status and conditions](https://gateway-api.sigs.k8s.io/geps/gep-1364/)
- [Gateway API specification](https://gateway-api.sigs.k8s.io/reference/api-spec/main/spec/)

---

[← Previous · 028](028-coredns-and-service-discovery.md) · [Chapter index](../README.md) · [Next · Chapter 030 — Kubernetes NetworkPolicies and Network Security →](030-kubernetes-networkpolicies-and-network-security.md)
