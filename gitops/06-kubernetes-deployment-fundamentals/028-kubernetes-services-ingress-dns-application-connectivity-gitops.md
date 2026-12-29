# Chapter 028 — Kubernetes Services, Ingress, DNS and Application Connectivity for GitOps

**Part 06 — Kubernetes Deployment Fundamentals** | **Chapter 028 / 100**  
**Audience:** Kubernetes SRE, infrastructure and platform engineers  
**Platforms:** AWS EKS, Azure AKS, Google GKE  
**Reference environment:** A single Kubernetes cluster with separate `demo-dev`, `demo-test`, `demo-staging` and `demo-prod` namespaces, each managed through environment-specific GitOps desired state.

> **Lab safety:** Use a disposable namespace and generic sample applications only. Do not create public load balancers, change shared DNS zones, or modify production ingress controllers without authorization. Kubernetes Services, Ingress resources and NetworkPolicies are distinct layers; a resource existing does not prove that traffic is routed or secured.

## 1. Learning objectives

After this chapter, you can:

1. Explain Pod IPs, Services, EndpointSlices, kube-proxy/service dataplanes and cluster DNS.
2. Compare ClusterIP, NodePort, LoadBalancer and headless Services.
3. Configure an internal Service for a digest-pinned application.
4. Diagnose selectors, endpoints, target ports, readiness and DNS failures.
5. Explain Ingress controller responsibilities, host/path routing and TLS.
6. Understand Gateway API as an alternative for supported controllers.
7. Enforce ingress/egress connectivity with NetworkPolicy without breaking DNS.
8. Apply GitLab CI validation and Argo CD reconciliation boundaries.
9. Compare EKS, AKS and GKE connectivity integrations.
10. Perform an SRE incident investigation and rollback.

## 2. Networking reference architecture

```mermaid
flowchart TD
    A["Internal client"] --> B["Cluster DNS"]
    B --> C["Service ClusterIP and port"]
    C --> D["Service data plane"]
    E["External client"] --> F["DNS and approved edge address"]
    F --> G["Ingress or Gateway data plane"]
    G -->|"Service VIP or direct backends"| H["Ready Pod on TCP 8080"]
    D --> H
    I["EndpointSlices"] --> D
    I --> G
```

The diagram separates name resolution, forwarding and backend discovery. The external controller may use endpoint data directly or route through the Service. GitLab produces the image and reviewed GitOps changes. Argo CD reconciles the corresponding manifests.

A Service selects endpoints, while an Ingress or Gateway routes inbound HTTP(S) traffic using a controller. DNS only resolves names; it does not establish application readiness.

## 3. Kubernetes network building blocks

| Component | Responsibility | SRE inspection |
| --- | --- | --- |
| Pod IP | Pod network identity | `kubectl get pods -o wide` |
| Service ClusterIP | Stable virtual service endpoint | Service IP, selector, ports |
| EndpointSlice | Backend endpoint inventory and readiness | EndpointSlice addresses/conditions |
| CoreDNS | Internal name resolution | DNS Pods, ConfigMap, queries |
| kube-proxy/eBPF dataplane | Service forwarding implementation | Platform/CNI diagnostics |
| Ingress | HTTP(S) routing rules | Controller, class, status, events |
| Gateway API | Role-oriented traffic routing APIs | Installed CRDs/controller, route conditions |
| NetworkPolicy | Pod traffic restrictions | CNI support, allow/deny tests |
| External load balancer | Entry point outside cluster | Cloud LB health, firewall, target groups |

A Service without matching ready Pods may exist but provide no useful backend. A NetworkPolicy requires a CNI implementation that enforces it.

## 4. Service types

| Type | Typical use | Operational note |
| --- | --- | --- |
| ClusterIP | Internal application traffic | Default Service type |
| NodePort | Expose a port on nodes | Avoid broad internet exposure |
| LoadBalancer | Cloud-managed LB | Cost, firewall and lifecycle implications |
| ExternalName | DNS alias to another name | Does not proxy or validate external service |
| Headless (`clusterIP: None`) | Direct endpoint discovery | Common for stateful systems |

Headless is a Service configuration, not a fifth `spec.type` value. It uses `spec.clusterIP: None` and provides no virtual IP. Ingress is not itself a Service type. It requires a compatible controller. Gateway API similarly requires installed CRDs and an implementing controller.

## 5. Lab prerequisites

- Use Bash, Python 3.12, curl and kubectl in a fresh disposable `demo-dev` namespace. Create a local `k8s/` directory. Avoid existing Chapter 026 or 027 objects and matching Pod labels. Do not run these manual changes against GitOps-managed resources.
- Use the verified Python image from Chapter 026 or 027 with `GET /healthz` on port 8080. Confirm runtime architecture and read-only registry access. Do not use a floating tag.
- For the optional edge lab, use only an approved private controller, hostname, certificate and listener. Creating an Ingress can provision a chargeable or public load balancer.

Keep one Bash session. Check the displayed API endpoint against the approved training cluster before confirming the context.

```bash
# Use a trusted, stable kubeconfig and an independently approved HTTPS endpoint.
# Stop on failed required permissions. This check cannot detect all identity changes.
unset LAB_CONTEXT confirmed LAB_ENDPOINT
verify_context() {
  local endpoint
  kubectl config get-contexts || return 1
  read -r -p "Approved training context: " LAB_CONTEXT || return 1
  [[ -n "$LAB_CONTEXT" ]] || return 1
  endpoint=$(kubectl --context="$LAB_CONTEXT" config view --minify \
    -o jsonpath='{.clusters[0].cluster.server}') || return 1
  [[ "$endpoint" == https://?* ]] || return 1
  printf 'Training endpoint: %s\n' "$endpoint"
  read -r -p "Retype context after independently checking endpoint: " confirmed || return 1
  [[ "$LAB_CONTEXT" == "$confirmed" ]] || return 1
  LAB_ENDPOINT=$endpoint
}
lab() {
  local current
  [[ -n "${LAB_ENDPOINT:-}" && -n "${LAB_CONTEXT:-}" && "$LAB_CONTEXT" == "${confirmed:-}" ]] || return 1
  current=$(kubectl --context="$LAB_CONTEXT" config view --minify \
    -o jsonpath='{.clusters[0].cluster.server}') || return 1
  [[ "$current" == "$LAB_ENDPOINT" ]] || return 1
  kubectl --context="$LAB_CONTEXT" --namespace=demo-dev "$@"
}
verify_context || echo "Unverified context. Stop and repeat this entire block." >&2
for resource in deployments.apps services pods; do
  lab auth can-i create "$resource"
done
lab auth can-i list endpointslices.discovery.k8s.io
lab auth can-i create pods --subresource=portforward
lab auth can-i create pods --subresource=exec
```

Stop on an unexpected endpoint or missing required permission. Confirm get, list, watch, patch and cleanup permissions for the selected exercises. For optional edge discovery use `lab get ingressclass` and `lab get gatewayclass` where authorized. An empty list, an unsupported API and an RBAC denial have different causes.

## 6. Lab A — Deploy a Service-backed application

Create `k8s/deployment.yaml`:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo-app
  namespace: demo-dev
  labels:
    app.kubernetes.io/name: demo-app
spec:
  replicas: 2
  progressDeadlineSeconds: 180
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0
  selector:
    matchLabels:
      app.kubernetes.io/name: demo-app
  template:
    metadata:
      labels:
        app.kubernetes.io/name: demo-app
    spec:
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 65532
        runAsGroup: 65532
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: demo-app
          image: registry.example.com/training/demo-app@sha256:REPLACE_WITH_ACTUAL_DIGEST
          imagePullPolicy: IfNotPresent
          ports:
            - name: http
              containerPort: 8080
          startupProbe:
            httpGet:
              path: /healthz
              port: http
            failureThreshold: 12
            periodSeconds: 5
          readinessProbe:
            httpGet:
              path: /healthz
              port: http
            periodSeconds: 5
          livenessProbe:
            httpGet:
              path: /healthz
              port: http
            periodSeconds: 10
          resources:
            requests:
              cpu: 100m
              memory: 64Mi
            limits:
              cpu: 500m
              memory: 256Mi
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities:
              drop: ["ALL"]
```

Replace the entire image field value with the approved `repository@sha256:…` reference. Confirm registry pull permissions and node architecture. Never deploy the placeholder as-is.

Create `k8s/service.yaml`:

```yaml
apiVersion: v1
kind: Service
metadata:
  name: demo-app
  namespace: demo-dev
spec:
  type: ClusterIP
  selector:
    app.kubernetes.io/name: demo-app
  ports:
    - name: http
      protocol: TCP
      port: 80
      targetPort: http
```

Server-side validation and deployment:

Use the Chapter 021 lab naming convention with a dotted registry hostname. The syntax filter accepts a restricted subset of names. Check the exact repository, port and digest against independent approval.

```bash
check_image() {
  local found
  found=$(lab create --dry-run=client -f "$1" -o "jsonpath=$2") || return 1
  [[ "$found" =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+(:[1-9][0-9]{0,4})?(/[a-z0-9]+([._-][a-z0-9]+)*)+@sha256:[0-9a-f]{64}$ && "$found" == "$approved" ]]
}
read -r -p "Independently approved full image reference: " approved
(
  set -e
  check_image k8s/deployment.yaml '{.spec.template.spec.containers[0].image}'
  for file in k8s/deployment.yaml k8s/service.yaml; do
    lab create --dry-run=server --validate=strict -f "$file"
  done
  for file in k8s/deployment.yaml k8s/service.yaml; do
    lab create --save-config -f "$file" -o jsonpath='{.kind}{" "}{.metadata.uid}{"\n"}'
  done
  lab rollout status deployment/demo-app --timeout=240s
  lab get deployment,pods,service -o wide
)
```

Stop on any error and record the UID of each successfully created object, even on partial failure. Initial creation refuses to overwrite an existing object. Server dry run does not create the future Pods.

Expected: two ready Pods and one ClusterIP Service.

## 7. Lab B — Verify endpoints and service connectivity

```bash
lab get endpointslices -l kubernetes.io/service-name=demo-app -o yaml
lab describe service demo-app
lab get pods -l app.kubernetes.io/name=demo-app -o wide
```

Check for two distinct ready Pod targets and TCP port 8080 across all slices. Look at `conditions.ready`, `targetRef` and addresses. Not-ready targets can remain listed. Dual-stack clusters can represent each Pod once per address family.

Use local port forwarding:

```bash
lab port-forward --address 127.0.0.1 service/demo-app 8080:80
```

In a second terminal:

```bash
python - <<'PYTHON'
import http.client
import json


def unique(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


expected = {
    "/healthz": {"status": "ok"},
}
for path, wanted in expected.items():
    conn = http.client.HTTPConnection("127.0.0.1", 8080, timeout=5)
    try:
        conn.request("GET", path)
        response = conn.getresponse()
        body = response.read(4097)
        if response.status != 200 or len(body) > 4096:
            raise SystemExit(f"Unexpected status or size at {path}")
        actual = json.loads(body, object_pairs_hook=unique)
        if actual != wanted or any(type(actual[k]) is not type(v) for k, v in wanted.items()):
            raise SystemExit(f"Unexpected response at {path}")
        print(json.dumps(actual))
    finally:
        conn.close()
PYTHON
```

Run this check with Python 3.12. Require HTTP 200 and the expected JSON on the selected Pod. Redirects and repeated fields fail.

Expected: `{"status":"ok"}`.

Stop port forwarding with Ctrl+C. For a manual PowerShell preview only, use `Invoke-RestMethod http://127.0.0.1:8080/healthz`. Use the Python check above for acceptance because the preview can hide redirects and repeated fields.

**Interpretation:** A successful port-forward validates a path to a selected backend, but does not by itself validate all cluster DNS, CNI or NetworkPolicy paths.

## 8. Lab C — DNS and service discovery

The short name `demo-app` uses the client namespace search list. From another namespace use `demo-app.demo-dev` or the full name `demo-app.demo-dev.svc.<cluster-domain>`. Confirm the suffix in the client’s resolver configuration. A normal ClusterIP Service resolves to its virtual IPs, even if no backends are ready. A selector-based headless Service normally returns ready backend addresses.

Save `k8s/client.yaml` using the **same verified Python image** as the Deployment. This temporary client overrides the server command, has no API token and expires after 15 minutes. If exec is unavailable, use a platform-approved client and record the limitation.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: dns-check
  namespace: demo-dev
  labels:
    app.kubernetes.io/name: dns-check
spec:
  restartPolicy: Never
  activeDeadlineSeconds: 900
  automountServiceAccountToken: false
  securityContext:
    runAsNonRoot: true
    runAsUser: 65532
    runAsGroup: 65532
    seccompProfile:
      type: RuntimeDefault
  containers:
    - name: client
      image: registry.example.com/training/demo-app@sha256:REPLACE_WITH_ACTUAL_DIGEST
      command: ["python", "-B", "-c", "import time; time.sleep(900)"]
      securityContext:
        allowPrivilegeEscalation: false
        readOnlyRootFilesystem: true
        capabilities:
          drop: ["ALL"]
      resources:
        requests: {cpu: 25m, memory: 32Mi}
        limits: {cpu: 100m, memory: 64Mi}
```

```bash
(
  set -e
  check_image k8s/client.yaml '{.spec.containers[0].image}'
  lab create --dry-run=server --validate=strict -f k8s/client.yaml
  lab create -f k8s/client.yaml -o jsonpath='{.metadata.uid}{"\n"}'
  lab wait --for=condition=Ready pod/dns-check --timeout=120s
  lab exec dns-check -- python -c 'print(open("/etc/resolv.conf").read())'
)
```

Save this diagnostic as `check_service.py` on the workstation. It runs inside the client through standard input. The numeric IP check runs first so a DNS failure does not hide the direct Service result.

```python
import http.client
import ipaddress
import json
import socket
import sys

ips = {ipaddress.ip_address(x) for x in json.loads(sys.argv[1])}
domain = sys.argv[2].rstrip(".")
if not ips or not domain:
    raise SystemExit("Missing Service IPs or cluster domain")
failed = False
for target in [*sorted(map(str, ips)), "demo-app", f"demo-app.demo-dev.svc.{domain}."]:
    conn = http.client.HTTPConnection(target, 80, timeout=5)
    try:
        if target.startswith("demo-app"):
            answers = {ipaddress.ip_address(r[4][0]) for r in
                       socket.getaddrinfo(target, 80, type=socket.SOCK_STREAM)}
            if not answers or not answers.issubset(ips):
                raise ValueError(f"unexpected DNS answers {answers}")
            print(target, "resolved to", sorted(map(str, answers)))
        conn.request("GET", "/healthz")
        response = conn.getresponse()
        payload = response.read(4097)
        if (response.status != 200 or len(payload) > 4096
                or json.loads(payload, object_pairs_hook=list) != [("status", "ok")]):
            raise ValueError(f"unexpected health result, HTTP {response.status}")
        print(target, "healthy")
    except (OSError, ValueError, http.client.HTTPException) as error:
        print(target, "failed", error)
        failed = True
    finally:
        conn.close()
sys.exit(int(failed))
```

```bash
read -r -p "Confirmed cluster DNS suffix: " domain
ips=$(lab get service demo-app -o jsonpath='{.spec.clusterIPs}') &&
  lab exec -i dns-check -- python - "$ips" "${domain:?missing suffix}" < check_service.py
```

Require success from each configured address family and both names. If IP requests work but names fail, inspect DNS search domains, resolver reachability and policy. If DNS answers are correct but HTTP fails, check endpoints, target ports and policy before blaming DNS. This is one client’s view. It does not prove cross-namespace reachability.

### CoreDNS troubleshooting

Where authorized, inspect the configured DNS service and resolver Pods using the confirmed context. Provider names and labels vary. Check for NodeLocal DNSCache or managed DNS before assuming traffic goes directly to CoreDNS. Do not modify shared DNS.

## 9. Lab D — Ingress and TLS reference

The Ingress API is frozen. Kubernetes recommends Gateway API for new designs where supported. An Ingress resource alone does not create a functioning route. It needs an installed compatible controller, an IngressClass, network reachability, and (for HTTPS) a valid certificate.

Create `k8s/ingress.yaml` only after confirming the approved ingress class and hostname:

```yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: demo-app
  namespace: demo-dev
spec:
  ingressClassName: REPLACE_WITH_APPROVED_CLASS
  tls:
    - hosts:
        - demo-dev.example.com
      secretName: demo-dev-tls
  rules:
    - host: demo-dev.example.com
      http:
        paths:
          - path: /healthz
            pathType: Exact
            backend:
              service:
                name: demo-app
                port:
                  name: http
```

**Template only:** Replace the class and hostname with approved values; `demo-dev-tls` must exist and contain an authorized certificate/key, usually provisioned by a certificate controller or approved secret integration. Do not create public DNS or certificates as an unapproved lab step.

Use the same approved host in the rule and TLS configuration. Keep the TLS Secret in `demo-dev`. Only the exact health path is exposed because the Chapter 027 server also has a training configuration endpoint. TLS termination at the edge does not guarantee encryption to the backend.

```bash
lab create --dry-run=server --validate=strict -f k8s/ingress.yaml
```

Dry run creates no route. Only after a separate authorized private deployment, inspect the actual object and check HTTPS with hostname and trust-chain verification. Do not disable certificate validation. Use the approved private CA bundle if required.

```bash
lab describe ingress demo-app
lab get ingress demo-app -o wide
read -r -p "Approved private hostname: " host
[[ "$host" =~ ^[a-zA-Z0-9.-]+$ ]] &&
  curl --noproxy '*' --fail --silent --show-error --max-time 10 --write-out '\nHTTP %{http_code}\n' "https://$host/healthz"
```

Require HTTP 200 and the expected JSON. Confirm that the controller does not expose unrelated application paths.

## 10. Gateway API overview

Gateway API separates infrastructure ownership and application routing:

- `GatewayClass`: cluster-scoped resource identifying the controller and optional configuration for a class of Gateways.
- `Gateway`: listener and traffic entry point.
- `HTTPRoute`: HTTP matching and backend routing.
- `ReferenceGrant`: controlled cross-namespace reference permissions.

A Gateway API deployment requires installed CRDs, a compatible controller, and approved listener/TLS configuration. Do not assume it replaces an existing Ingress controller automatically.

Example HTTPRoute **template**:

```yaml
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: demo-app
  namespace: demo-dev
spec:
  parentRefs:
    - name: approved-gateway
      namespace: gateway-system
  hostnames:
    - demo-dev.example.com
  rules:
    - matches:
        - path:
            type: Exact
            value: /healthz
      backendRefs:
        - name: demo-app
          port: 80
```

Use this as an alternative to Ingress. Confirm the listener hostname, TLS and `allowedRoutes` permit HTTPRoute attachment from `demo-dev`. Listener namespace selection defaults to the Gateway’s own namespace. Route attachment uses `allowedRoutes`, without a ReferenceGrant. A backend Service in a different namespace would require a ReferenceGrant there. This example uses the local Service port 80. Inspect the intended parent’s `Accepted` and `ResolvedRefs` conditions for the current generation, the Gateway’s `Programmed` condition and an actual HTTPS request.

## 11. Lab E — NetworkPolicy and DNS allowances

A default-deny egress policy can block DNS resolution. Do not apply it to a shared namespace without a complete, tested allowlist.

Example **reference-only** default-deny:

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: default-deny
  namespace: demo-dev
spec:
  podSelector: {}
  policyTypes: [Ingress, Egress]
```

Reference pair for traffic from the labeled client to the application in the same namespace. Never apply these examples to a shared environment. Selecting a Pod for egress isolation can cut off its DNS unless an appropriate rule already permits it.

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-demo-app-internal
  namespace: demo-dev
spec:
  podSelector:
    matchLabels:
      app.kubernetes.io/name: demo-app
  policyTypes: [Ingress]
  ingress:
    - from:
        - podSelector:
            matchLabels:
              app.kubernetes.io/name: dns-check
      ports:
        - protocol: TCP
          port: 8080
```

The matching client egress rule below assumes the CNI evaluates destination Pod IPs and port 8080 after Service translation. Verify this on your platform. Pre-translation policy can see the virtual IP and port 80 instead.

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-client-to-app
  namespace: demo-dev
spec:
  podSelector:
    matchLabels:
      app.kubernetes.io/name: dns-check
  policyTypes: [Egress]
  egress:
    - to:
        - podSelector:
            matchLabels:
              app.kubernetes.io/name: demo-app
      ports:
        - protocol: TCP
          port: 8080
```

These rules alone do not permit DNS. Add the approved resolver-specific policy before testing default-deny. For direct CoreDNS access, use one peer with both namespace and Pod selectors to require both matches. Separate peer entries would allow either match. Compare successful requests from the labeled client with a controlled negative test from a different approved client. Verify DNS separately so a resolver failure cannot be mistaken for an application traffic denial.

This does **not** allow external ingress-controller Pods in other namespaces. Their access must be separately authorized. DNS egress allowances must match actual CoreDNS Pod labels/namespaces and DNS ports (UDP/TCP 53); cluster DNS architectures vary. Validate with real connectivity tests.

**Important:** NetworkPolicy is generally additive allow policy, and enforcement depends on the CNI. A network policy object present in the API is not proof of traffic isolation.

## 12. EKS, AKS and GKE considerations

| Concern | EKS | AKS | GKE |
| --- | --- | --- | --- |
| Service LoadBalancer | AWS cloud LB integration | Azure Load Balancer integration | Google Cloud Load Balancing |
| Ingress / Gateway | AWS Load Balancer Controller or other approved controller | Application Gateway for Containers / approved ingress controller | GKE Ingress / Gateway controllers |
| Pod networking | Amazon VPC CNI or configured alternative | Azure CNI variants | GKE dataplane modes |
| DNS | CoreDNS | CoreDNS | Cluster DNS implementation |
| NetworkPolicy | CNI/engine dependent | Network policy engine dependent | Dataplane / NetworkPolicy configuration |
| Identity | EKS Pod Identity or IRSA | Microsoft Entra Workload ID | Workload Identity Federation for GKE |

Provider controllers and available features vary by cluster version and installation. Verify installed components before using cloud-specific annotations. A `LoadBalancer` Service may incur charges and create externally reachable infrastructure; avoid it in this lab.

## 13. GitLab CI and GitOps operational separation

GitLab CI should:

1. Validate YAML and Helm rendering.
2. Run unit/integration and security checks.
3. Build and publish one immutable image digest.
4. Verify signature, SBOM and provenance.
5. Propose a reviewed GitOps digest or routing change.

Argo CD should:

1. Reconcile the approved Kubernetes desired state.
2. Report sync/health status and drift.
3. Apply changes according to approved sync policy.
4. Preserve a traceable deployment history.

Avoid giving untrusted merge-request jobs cluster-admin or DNS administration credentials.

### Validation pipeline template

```yaml
stages: [validate]
kubernetes_network_manifest_validation:
  stage: validate
  image:
    name: "registry.example.com/platform/kubeconform@sha256:<APPROVED_TOOL_HEX>"
    entrypoint: [""]
  tags: [mr-validation]
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
    - when: never
  script:
    - |
      set -eu
      kubeconform -strict -summary -kubernetes-version 1.34.0 \
        -schema-location '/schemas/{{.NormalizedKubernetesVersion}}-standalone-strict/{{.ResourceKind}}{{.KindSuffix}}.json' \
        k8s/deployment.yaml k8s/service.yaml k8s/client.yaml
```

Use an approved image with a shell, kubeconform and bundled strict schemas matching your cluster. Expect three validated core lab files and no skips. Check both image values independently against the approved reference. Validate optional manifests separately using the installed Gateway API version and relevant schemas. This job needs no cluster credentials and cannot prove admission, DNS or routing.

## 14. Failure injection and recovery

Use only the unmanaged disposable lab. Save known-good files. For A–D change one field, run `lab apply -f k8s/service.yaml` or `lab apply -f k8s/deployment.yaml` as appropriate and inspect Pods, EndpointSlices and the in-cluster diagnostic. Restore and reapply the saved file after each test. Require a successful rollout, two ready backends and a passing client test before continuing.

| Test | Fault | Expected observation | Recovery |
| --- | --- | --- | --- |
| A | Service selector mismatch | No ready endpoints | Restore labels/selector |
| B | Set numeric `targetPort: 8081` with no listener | DNS resolves but connections fail | Restore named port |
| C | Readiness path `/missing` | New Pods stay unready. Old ready replicas can still serve traffic with zero unavailable | Restore `/healthz` |
| D | Well-formed absent digest | Admission denial or pull failure on new Pods. Inspect events | Restore verified digest |
| E | Invalid hostname/TLS | HTTPS validation fails | Restore authorized host/cert |
| F | Default-deny without DNS allowance | DNS queries fail | Apply approved allow policy / revert |
| G | Missing ingress controller | Ingress exists without functioning route | Install/configure controller through platform change |
| H | Cross-namespace route not permitted | HTTPRoute rejected/unaccepted | Review listener `allowedRoutes` and hostname |

Do not apply Tests E–H to shared production ingress, DNS or gateway resources.

### Key diagnostic commands

```bash
lab get pods,svc -o wide
lab get endpointslices -l kubernetes.io/service-name=demo-app -o yaml
lab describe service demo-app
lab get events --sort-by=.metadata.creationTimestamp
lab logs -l app.kubernetes.io/name=demo-app -c demo-app --prefix --tail=100
lab rollout status deployment/demo-app --timeout=240s
```

A client timeout alone does not identify the cause. Inspect Deployment conditions and ReplicaSet events for failed creation.

## 15. SRE incident response runbook

**Scenario:** Users report intermittent HTTP 503 errors after a GitOps routing change.

1. Identify the affected namespace, hostname, application and change commit.
2. Confirm DNS resolves to the intended ingress/load balancer.
3. Inspect ingress/gateway controller health, configuration and route conditions.
4. Check Service selector, port and ready endpoints in EndpointSlices.
5. Check Deployment rollout, Pod readiness, restarts and application logs.
6. Review NetworkPolicy and cloud firewall changes.
7. Compare Git desired state with Argo CD live state.
8. Revert the faulty GitOps change through an approved MR or break-glass procedure.
9. Verify recovery using health checks, HTTP error rates and latency SLIs.
10. Document root cause, blast radius, timeline and preventive actions.

Automated sync with self-heal can reverse live edits. Revert the desired state in Git and confirm that Argo CD reconciled the intended revision.

## 16. Observability and alerting

Track:

- Service availability and ready endpoint count.
- HTTP 4xx/5xx, p95/p99 latency and request volume.
- Ingress/Gateway controller reconciliation errors.
- TLS certificate expiration and handshake errors.
- CoreDNS errors, latency and saturation.
- CNI/NetworkPolicy drops and connectivity failures.
- Load balancer target health and backend failures.
- Argo CD OutOfSync/Degraded conditions.
- Rollout failure rate and image pull errors.

Set alert thresholds using measured baselines and business SLOs, not arbitrary sample numbers.

## 17. Cleanup

Only remove resources created for this lab:

```bash
lab get pod/dns-check service/demo-app deployment/demo-app \
  -o custom-columns='KIND:.kind,NAME:.metadata.name,UID:.metadata.uid'
```

Remove any lab-owned edge routes first through their approved process. Compare live UIDs with the creation record. Only for matching objects, run `lab delete pod/dns-check`, `lab delete service/demo-app` and `lab delete deployment/demo-app` separately. Skip missing or replaced objects. Remove only lab-owned policies after confirming the remaining traffic controls. Do not delete shared gateway/controller resources or namespaces. For Argo CD-managed objects, clean up through GitOps.

## 18. Acceptance checklist

- [ ] Correct cluster context and namespace verified.
- [ ] Workload uses a real immutable image digest.
- [ ] Two ready Pods and a ClusterIP Service exist.
- [ ] EndpointSlices contain healthy backends.
- [ ] Port-forwarded health check succeeds.
- [ ] DNS service discovery validated or limitation documented.
- [ ] Ingress controller/class and TLS requirements understood.
- [ ] Gateway API ownership and route conditions understood.
- [ ] NetworkPolicy DNS and ingress dependencies documented.
- [ ] Service selector/port/readiness failure tests completed.
- [ ] GitLab CI and Argo CD responsibilities separated.
- [ ] GitOps rollback and SRE runbook reviewed.
- [ ] No unauthorized public networking changes made.

## 19. Evidence worksheet

```text
CHAPTER 028 — SERVICES, INGRESS, DNS AND CONNECTIVITY
Date:
Cluster / cloud:
Namespace:
Approved image digest:
Deployment ready/desired:
Service ClusterIP / port / targetPort:
EndpointSlice ready endpoints:
Port-forward health response:
Client and resource UIDs:
Service IP and DNS health results:
Internal DNS result:
IngressClass / GatewayClass:
Ingress or HTTPRoute conditions (if tested):
TLS verification (if tested):
NetworkPolicy enforcement / DNS allowances:
Cloud LB health (if applicable):
Selector failure and recovery:
TargetPort failure and recovery:
Readiness failure and recovery:
GitOps change and rollback plan:
Reviewer:
Open risks / owners:
```

## 20. Knowledge checks

1. Why can a Service exist without reachable backends?
2. How do EndpointSlices relate to Pod readiness?
3. What does CoreDNS do, and what does it not do?
4. Why does an Ingress need a controller?
5. How does Gateway API separate infrastructure and application routing?
6. Why can default-deny egress break DNS?
7. Why is a successful port-forward not proof of external ingress health?
8. Which networking failure domains are shared by Dev/Test/Staging/Prod namespaces in one cluster?

## 21. Completion

**Pass:** The operator demonstrates a healthy digest-pinned Deployment behind a ClusterIP Service, validates EndpointSlices and DNS, diagnoses common routing failures, and documents safe ingress/gateway and NetworkPolicy practices.

## References

- [Python HTTP response status and reads](https://docs.python.org/3.12/library/http.client.html)

- [Python JSON decoding and repeated names](https://docs.python.org/3.12/library/json.html)

- [Services](https://kubernetes.io/docs/concepts/services-networking/service/)
- [EndpointSlices](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Service DNS](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/)
- [Ingress](https://kubernetes.io/docs/concepts/services-networking/ingress/)
- [Network policies](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Debugging Services](https://kubernetes.io/docs/tasks/debug/debug-application/debug-service/)
- [Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Port forwarding](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_port-forward/)
- [GatewayClass scope and parameters](https://gateway-api.sigs.k8s.io/reference/api-types/gatewayclass/)
- [Gateway cross-namespace routing](https://gateway-api.sigs.k8s.io/guides/user-guides/multiple-ns/)
- [ReferenceGrant semantics](https://github.com/kubernetes-sigs/gateway-api/blob/v1.4.0/apis/v1beta1/referencegrant_types.go)
- [Route conditions](https://github.com/kubernetes-sigs/gateway-api/blob/v1.4.0/apis/v1/shared_types.go)
- [EKS load balancing](https://docs.aws.amazon.com/eks/latest/userguide/aws-load-balancer-controller.html)
- [Azure Application Gateway for Containers](https://learn.microsoft.com/en-us/azure/application-gateway/for-containers/overview)
- [GKE Gateway API](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/gateway-api)
- [GitLab job rules](https://docs.gitlab.com/ci/jobs/job_rules/)
- [Argo CD automated sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Pod Security Standards](https://kubernetes.io/docs/concepts/security/pod-security-standards/)
- [Gateway listener defaults](https://github.com/kubernetes-sigs/gateway-api/blob/v1.4.0/apis/v1/gateway_types.go)
- [Kubernetes 1.34 strict schemas](https://github.com/yannh/kubernetes-json-schema/tree/master/v1.34.0-standalone-strict)
- [HTTPRoute v1.4.0 CRD](https://github.com/kubernetes-sigs/gateway-api/blob/v1.4.0/config/crd/standard/gateway.networking.k8s.io_httproutes.yaml)

---

[← Previous · 027](027-kubernetes-configuration-management-secrets-environment-isolation-gitops.md) · [GitOps index](../README.md) · [Next · 029 →](029-kubernetes-deployment-strategies-health-checks-autoscaling-release-reliability.md)
