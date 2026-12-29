# Chapter 026 — Kubernetes Deployment Fundamentals for GitLab CI/CD and GitOps

**Part 06 — Kubernetes Deployment Fundamentals** | **Chapter 026 / 100**  
**Audience:** Kubernetes administrators, SREs, infrastructure/platform engineers  
**Toolchain:** kubectl, GitLab CI, Helm (later chapters), Argo CD (later chapters)  
**Reference architecture:** One Kubernetes cluster with four namespaces: `demo-dev`, `demo-test`, `demo-staging`, `demo-prod`.

> **Scope and safety:** All resources are generic training examples. Run commands in a disposable cluster or explicitly approved `demo-dev` namespace. Do not apply to production. Namespaces provide logical isolation, not a separate control plane or complete security boundary. For critical production workloads, evaluate separate clusters and cloud-account boundaries.

## 1. Learning objectives

After this chapter, you can:

1. Describe Kubernetes desired state, API server, controllers and reconciliation.
2. Explain Pods, Deployments, ReplicaSets, Services, ConfigMaps, Secrets and namespaces.
3. Deploy a non-root sample workload using an **immutable image digest**.
4. Inspect rollouts, health probes, events, logs, resource requests and limits.
5. Distinguish `kubectl apply`, Helm release management and Argo CD GitOps reconciliation.
6. Design GitLab CI as the artifact producer, not an uncontrolled production deployer.
7. Troubleshoot image pulls, scheduling, crash loops, readiness and service connectivity.
8. Recover through a reviewed GitOps revert and validate application SLOs.

## 2. Platform architecture

```mermaid
flowchart TD
    A["Protected GitLab build"] --> B["Verified image digest and evidence"]
    B --> C["Reviewed GitOps change"]
    C --> D["Argo CD Application per namespace"]
    D --> E["Kubernetes API"]
    E --> F["Deployment controller"]
    F --> G["ReplicaSet controller"]
    G --> H["Pods"]
    E --> I["Service selector"]
    I --> J["EndpointSlice controller"]
    H --> J
    J --> K["EndpointSlices used for routing"]
```

**Separation of duties:** GitLab CI builds and validates a single immutable artifact. Approved GitOps changes promote the same digest. Argo CD reconciles the desired state. A green CI job is not itself production release authorization.

## 3. Core objects and operational roles

| Object | Responsibility | SRE checks |
| --- | --- | --- |
| Namespace | Groups resources and policies | Quotas, RBAC, isolation |
| Pod | Smallest scheduled workload unit | Phase, restarts, probes |
| Deployment | Manages stateless replicas and rolling updates | Available replicas, conditions |
| ReplicaSet | Maintains Pod count for Deployment revision | Desired/current/ready |
| Service | Stable access to matching Pods | Selectors, EndpointSlices |
| ConfigMap | Nonsecret configuration | Correct keys and rollout strategy |
| Secret | Sensitive values stored via Kubernetes API | RBAC, encryption, external management |
| ServiceAccount | Workload API identity | Least privilege |
| NetworkPolicy | Pod network traffic rules | CNI enforcement and required flows |
| ResourceQuota | Namespace resource budget | Usage, hard limits |
| LimitRange | Default/min/max per-object resources | Admission and scheduling |

For this selector-based Service the EndpointSlice controller tracks matching Pods. A non-ready Pod can remain listed with `ready: false`. Check endpoint conditions before counting usable backends. The Service itself creates no Pods.

## 4. Reconciliation and deployment lifecycle

1. A manifest is submitted to the Kubernetes API.
2. The API server authenticates and authorizes the caller before admission. Admission can mutate or reject the request. Validation and admission must succeed before persistence.
3. The Deployment controller creates or scales ReplicaSets. The ReplicaSet controller submits separate Pod creation requests, which face their own admission checks.
4. The scheduler selects nodes for pending Pods.
5. The kubelet directs the container runtime to use a cached image or pull it according to the pull policy, then start the containers.
6. Startup/readiness/liveness probes influence lifecycle and traffic.
7. EndpointSlices reflect backend addresses and readiness conditions.
8. Controllers continue reconciling actual state toward desired state.

A Pod in `Running` phase is not necessarily `Ready`. Deployment rollout status measures controller progress. Service routing and application health require separate checks.

## 5. Hands-on lab prerequisites

- Kubernetes cluster with authorized access to create resources in a disposable namespace.
- `kubectl` configured with the **correct** context.
- An OCI image from [Chapter 021](../05-container-builds-supply-chain-security/021-secure-container-image-builds-registries-immutable-tags.md)/025 with an actual digest, reachable by the cluster.
- The sample image listens on port 8080 and responds to `GET /healthz`.
- Namespace policies permitting the chosen workload.
- Bash, curl and Python 3.12. Use a fresh `k8s/` directory and a dedicated unmanaged lab namespace. Do not run manual writes or failure injections on GitOps-managed objects.

Use one Bash session. Compare the displayed API endpoint with your approved training inventory. A context name alone is insufficient. Keep the kubeconfig unchanged during the lab.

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
lab auth can-i create deployments.apps
lab auth can-i create services
lab auth can-i create pods --subresource=portforward
lab auth can-i get pods --subresource=log
lab auth can-i list endpointslices.discovery.k8s.io
```

Stop on an unexpected context or missing required permission. Check get, list, watch, patch and delete permissions for the operations you will perform. Use a dedicated namespace without other workloads matching the sample labels. If provisioned by an administrator, skip the writes in section 6.

Do not assume you can create namespaces; ask a cluster administrator to provision `demo-dev` with approved controls when necessary.

## 6. Namespace and guardrails

The following is a **reference** manifest for an authorized administrator. Do not apply it without permission:

`k8s/namespace.yaml`:

```yaml
apiVersion: v1
kind: Namespace
metadata:
  name: demo-dev
  labels:
    pod-security.kubernetes.io/enforce: restricted
    pod-security.kubernetes.io/audit: restricted
    pod-security.kubernetes.io/warn: restricted
```

Administrator only, for a new namespace. Stop if it already exists. The labels use the cluster’s current policy version by default. Review policy changes before upgrades.

```bash
lab create -f k8s/namespace.yaml
lab get namespace demo-dev --show-labels
```

`k8s/quota.yaml`:

```yaml
apiVersion: v1
kind: ResourceQuota
metadata:
  name: demo-dev-quota
  namespace: demo-dev
spec:
  hard:
    requests.cpu: "2"
    requests.memory: 2Gi
    limits.cpu: "4"
    limits.memory: 4Gi
    pods: "10"
---
apiVersion: v1
kind: LimitRange
metadata:
  name: demo-dev-defaults
  namespace: demo-dev
spec:
  limits:
    - type: Container
      defaultRequest:
        cpu: 100m
        memory: 64Mi
      default:
        cpu: 500m
        memory: 256Mi
```

Apply only if authorized:

```bash
lab create -f k8s/quota.yaml
lab describe quota
lab describe limitrange
```

These namespace-wide defaults affect other workloads too. With two replicas plus one surge Pod, the sample requests 300m CPU and 192Mi memory with aggregate limits of 1500m CPU and 768Mi memory. Terminating Pods, additional containers and other workloads can increase actual usage. Check quota headroom and schedulable capacity separately.

## 7. Deployment manifest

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
  revisionHistoryLimit: 5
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
            timeoutSeconds: 2
          livenessProbe:
            httpGet:
              path: /healthz
              port: http
            periodSeconds: 10
            timeoutSeconds: 2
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
              drop:
                - ALL
```

**Before applying:** Replace `registry.example.com/training/demo-app@sha256:REPLACE_WITH_ACTUAL_DIGEST` with your **actual verified** registry image reference. The placeholder is deliberately invalid. If the registry is private, configure an authorized read-only image pull identity. Confirm the image supports your node architecture.

### Why these settings?

- Two ready replicas can preserve service when one fails if the survivor can handle the load. Both may run on one node without placement constraints.
- `maxUnavailable: 0` attempts to preserve existing capacity during rollout; quota and available cluster resources must support surge Pods.
- Startup allows roughly 60 seconds (12 attempts at five-second intervals). Until it succeeds, readiness and liveness are suppressed. Readiness failure removes a backend from normal traffic. Repeated startup or liveness failure causes the kubelet to restart this container.
- `runAsNonRoot`, seccomp, dropped capabilities and read-only root filesystem support restricted workload operation.
- Resource requests influence scheduling; limits constrain resource usage.
- `automountServiceAccountToken: false` avoids an unnecessary API token for this simple application.

## 8. Service manifest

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
      port: 80
      targetPort: http
      protocol: TCP
```

A ClusterIP Service is internal to the cluster by default. Exposing it externally requires separately reviewed ingress or load-balancer configuration.

## 9. Apply and validate

Keep the files unchanged during validation and application. Inspect the approved reference and reserve the object names first. Stop on any error. Creation in this step deliberately refuses to overwrite existing objects.

Use the Chapter 021 lab naming convention with a dotted registry hostname. The syntax filter accepts a restricted subset of names. Check the exact repository, port and digest against independent approval.

```bash
preflight() (
  set -e
  for file in k8s/deployment.yaml k8s/service.yaml; do
    lab create --dry-run=client --validate=strict -f "$file"
    lab create --dry-run=server --validate=strict -f "$file"
  done
  image=$(lab create --dry-run=client -f k8s/deployment.yaml \
    -o jsonpath='{.spec.template.spec.containers[0].image}')
  [[ "$image" =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+(:[1-9][0-9]{0,4})?(/[a-z0-9]+([._-][a-z0-9]+)*)+@sha256:[0-9a-f]{64}$ ]]
  read -r -p "Paste the independently approved repository@digest: " approved
  [[ "$image" == "$approved" ]]
)
preflight
```

Proceed only on exit 0. The next block repeats preflight immediately before creation. Client dry runs can still use API discovery. Server dry runs exercise admission for the submitted resources without persistence. Neither creates the future Pods or confirms pulls, scheduling, probes or Service routing.

```bash
(
  set -e
  preflight
  lab create --save-config -f k8s/deployment.yaml -o jsonpath='{.kind}{" "}{.metadata.uid}{"\n"}'
  lab create --save-config -f k8s/service.yaml -o jsonpath='{.kind}{" "}{.metadata.uid}{"\n"}'
  lab rollout status deployment/demo-app --timeout=240s
  lab get deployments,replicasets,pods,services -o wide
  lab get endpointslices -l kubernetes.io/service-name=demo-app -o yaml
)
```

Record each successfully created object and UID even if the next operation fails. Expect 2/2 available replicas and two distinct ready Pod backends. Inspect EndpointSlice addresses, target references, ports and conditions. Dual-stack clusters can list a Pod in multiple address families. The 180-second progress deadline reports lack of progress. It does not trigger automatic rollback. The 240-second client wait is independent.

### Verify from your workstation

```bash
lab port-forward --address 127.0.0.1 service/demo-app 8080:80
```

In a **second** terminal:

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

Expected:

```json
{"status":"ok"}
```

Stop port-forward with Ctrl+C. For a manual PowerShell preview only, use `Invoke-RestMethod http://127.0.0.1:8080/healthz`. Use the Python check above for acceptance because the preview can hide redirects and repeated fields.

Port-forwarding to a Service selects a backing Pod and tunnels to its target port. It does not exercise cluster DNS, the Service virtual IP or normal client network policy.

### Verify the Service path

From an existing authorized client Pod in `demo-dev` with curl, use the following commands in the first terminal. Confirm the Pod identity, container selection and permission to create `pods/exec` requests. Use a designated client only. If none is available, mark this check pending.

```bash
read -r -p "Approved client Pod name: " client
lab exec "pod/${client:?missing client}" -- curl --noproxy '*' --fail --silent \
  --show-error --max-time 5 --write-out '\nHTTP %{http_code}\n' http://demo-app:80/healthz
```

Check the curl exit code and require the same JSON response followed by HTTP 200. If resolution fails, inspect the cluster DNS configuration. Compare with a request to the Service ClusterIP from the same client to distinguish name resolution from routing or policy failures.

## 10. Inspect Kubernetes operational state

```bash
lab describe deployment demo-app
lab get pods -l app.kubernetes.io/name=demo-app
lab describe pods -l app.kubernetes.io/name=demo-app
lab logs -l app.kubernetes.io/name=demo-app -c demo-app --prefix --tail=100
lab get events --sort-by=.metadata.creationTimestamp
lab rollout history deployment/demo-app
lab top pods
```

`kubectl top` requires Metrics Server or a compatible metrics API. Missing metrics do not prove the workload is unhealthy.

Inspect actual deployed image references:

```bash
lab get deployment demo-app \
  -o jsonpath='{.spec.template.spec.containers[0].image}'
```

Check that the reference matches the approved registry digest. Inspect running Pod specifications and runtime image IDs too.

```bash
lab get pods -l app.kubernetes.io/name=demo-app \
  -o custom-columns='POD:.metadata.name,IMAGE:.spec.containers[*].image,ID:.status.containerStatuses[*].imageID'
```

An image ID may represent a runtime or platform-specific identity. For a multi-platform index verify the selected platform manifest separately. Event creation order is not the last occurrence time of aggregated events.

## 11. Failure injection — safe lab scenarios

Run one experiment at a time on the objects you created in the disposable `demo-dev` namespace. Save the known-good files first. Change only the specified field, use `lab apply -f k8s/deployment.yaml` for Deployment changes or `lab apply -f k8s/service.yaml` for selector changes. Restore the saved file, apply it and repeat section 9’s rollout and network checks before proceeding. Do not repeat the initial create commands.

### Scenario A — Unavailable image digest

Change the Deployment image to a syntactically valid but confirmed absent digest in your training repository. Apply the manifest and observe:

```bash
lab get pods -l app.kubernetes.io/name=demo-app
lab describe pods -l app.kubernetes.io/name=demo-app
lab rollout status deployment/demo-app --timeout=60s
```

If admission permits the update, expect pull failures. Admission rejection is a different outcome. A 60-second client timeout alone does not establish cause. With `maxUnavailable: 0`, old ready replicas may remain available, provided capacity and policies permit.

**Recovery:** Restore the last verified digest in the manifest and apply it; confirm full rollout and health.

### Scenario B — Readiness failure

Temporarily set readiness probe path to `/missing`.

Expected: new Pods do not become Ready and are excluded from normal Service endpoints. Liveness still uses `/healthz`, so readiness failure alone should not force restarts.

**Recovery:** Restore `/healthz`; verify ready replicas and EndpointSlices.

### Scenario C — Resource pressure

For the example quota, set both CPU request and limit to `2100m` for the new Pod. This exceeds the 2 CPU request quota while keeping request equal to limit. Use only where that quota is active. Inspect `lab describe replicasets -l app.kubernetes.io/name=demo-app` and namespace events.

The Deployment update can succeed while the ReplicaSet reports `FailedCreate` and no new Pod exists. For a separate scheduling test, restore the normal resources and add a Pod `nodeSelector` for a confirmed absent training label such as `training.example.com/pool: unavailable`. With admission permitted and no matching nodes or autoscaler pool, expect Pending Pods with `FailedScheduling` events.

**Recovery:** Restore both CPU values and remove the temporary selector. Confirm the rollout and ready backends.

### Scenario D — Service selector mismatch

Change the Service selector to a nonexistent label.

Expected: EndpointSlices have no matching ready endpoints and Service requests fail.

**Recovery:** Restore selector `app.kubernetes.io/name: demo-app`.

### Scenario E — Unhealthy application

Use a separately built disposable image whose `/healthz` returns a failure response.

An endpoint failing from the first request keeps startup failing and prevents readiness and liveness from starting. To observe liveness separately, the application must first pass startup and then fail repeatedly. Do not infer root cause solely from Pod phase.

**Recovery:** Restore the previously approved image digest.

## 12. Kubernetes rollout vs GitOps reconciliation

### Imperative/manual operations

```bash
lab rollout status deployment/demo-app --timeout=240s
lab rollout history deployment/demo-app
read -r -p "Reviewed known-good revision: " revision
if [[ "$revision" =~ ^[1-9][0-9]*$ ]]; then
  lab rollout history deployment/demo-app --revision="$revision"
  lab rollout undo deployment/demo-app --to-revision="$revision" --dry-run=server -o yaml
fi
```

This is a preview only. For an authorized unmanaged lab rollback, verify the retained revision and digest, then repeat the undo command without `--dry-run=server`. Check rollout status and both network paths. Undo restores the Pod template, not the Service, configuration data or registry contents. If Argo CD owns the Deployment, it may subsequently reconcile back to the Git-declared version.

### GitOps-managed operations

The durable recovery procedure is:

1. Identify the last known-good image digest.
2. Open a reviewed GitOps revert/update MR.
3. Update the Helm values or manifest in the correct environment path.
4. Sync the approved revision according to application policy. Automated sync with self-heal can reverse manual changes. Direct Argo CD rollback is unavailable with automated sync enabled.
5. Verify Deployment rollout, application health and SLOs.
6. Preserve the incident timeline and audit evidence.

For emergency response, follow the organization's approved break-glass procedure; reconcile Git desired state promptly afterward.

## 13. GitLab CI/CD integration boundary

GitLab CI is responsible for:

- Linting Kubernetes manifests and Helm templates.
- Running unit, integration, policy and security checks.
- Building a trusted image once and publishing by digest.
- Producing verified SBOM, signature and provenance evidence.
- Proposing reviewed GitOps digest updates.

Argo CD is responsible for reconciling Kubernetes resources from the GitOps repository.

**Do not** place broad production `kubectl apply` credentials in general MR pipelines. CI runners should not hold cluster-admin credentials merely to release applications.

Illustrative offline GitLab validation job using kubeconform and locally bundled schemas. Align the schema version with the target cluster. The example uses Kubernetes 1.34.0.

```yaml
stages: [validate]
manifest_validation:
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
        k8s/namespace.yaml k8s/quota.yaml k8s/deployment.yaml k8s/service.yaml
```

Replace the tool reference with a real approved digest. The image must contain a shell, kubeconform and the reviewed strict schemas under `/schemas/v1.34.0-standalone-strict/`. Supply all four files and ensure five resources are validated without skips. Schema validation alone may accept placeholder image strings. Check the exact approved digest separately and use trusted server-side validation for the actual target. No cluster credential is needed in this MR job.

## 14. Helm and Argo CD preview

Later chapters will implement full Helm chart engineering and Argo CD Applications. The desired architecture is:

```text
gitops/
  charts/demo-app/
  environments/dev/values.yaml
  environments/test/values.yaml
  environments/staging/values.yaml
  environments/prod/values.yaml
  argocd/demo-dev.yaml
  argocd/demo-test.yaml
  argocd/demo-staging.yaml
  argocd/demo-prod.yaml
```

The shared Helm chart uses environment-specific values, but every approved promotion preserves the same application image digest. Each Argo CD Application targets the corresponding namespace. Namespace-specific RBAC, NetworkPolicy, quotas, admission controls and workload identities remain necessary.

## 15. Troubleshooting runbook

| Symptom | Likely cause | Safe investigation |
| --- | --- | --- |
| Deployment unavailable | Image, probe, scheduling or crash | Describe Deployment and Pods |
| `ImagePullBackOff` | Invalid digest, auth, DNS or architecture | Pod events, registry pull |
| `CrashLoopBackOff` | App exits, config or permissions | Logs, exit code, previous logs |
| `Pending` Pods | CPU/memory, affinity, taints or image pull | Pod conditions, events and node capacity |
| ReplicaSet cannot create Pods | ResourceQuota, LimitRange or Pod admission | ReplicaSet `FailedCreate` events |
| `Running` but not Ready | Readiness probe or dependency | Probe status and endpoint data |
| Service returns no response | Selector, port, endpoints, NetworkPolicy | Service and EndpointSlices |
| 403 from Kubernetes API | RBAC or admission policy | `kubectl auth can-i`, events |
| OOMKilled | Memory limit or workload spike | Container last state, metrics |
| Rollout stalled | Probe failure or insufficient surge capacity | Deployment conditions/events |
| Argo CD OutOfSync | Desired/live drift or sync failure | Application conditions and Git diff |

## 16. SRE monitoring and operational readiness

Track:

- Deployment available/desired replica ratio.
- Pod restart rate and OOMKilled events.
- Rollout success/failure and duration.
- Readiness and liveness probe failure rates.
- Service error rate, latency and availability SLIs.
- CPU/memory requests, limits and actual usage.
- Image pull failures and registry latency.
- Argo CD sync/health state and reconciliation failures.
- Namespace quota utilization and cluster scheduling pressure.

Use real observation windows to define SLOs. Do not treat a green rollout as proof that the application meets user-facing availability or latency objectives.

## 17. Cleanup and rollback

Only clean up resources **you created** in the disposable namespace:

```bash
lab get service/demo-app deployment/demo-app -o custom-columns='KIND:.kind,NAME:.metadata.name,UID:.metadata.uid'
# Compare with the recorded UIDs first. Skip missing or replaced objects.

```

After checking ownership, run `lab delete service/demo-app` and `lab delete deployment/demo-app` separately for the matching objects. Skip both if ownership is unclear. Delete quota, LimitRange or namespace **only if** you created them for an isolated lab and have explicit authorization. Never delete a shared environment namespace or another team's resources.

If Argo CD manages these resources, remove them through the approved GitOps change rather than repeatedly deleting live objects.

## 18. Acceptance checklist

- [ ] Correct cluster context and namespace verified.
- [ ] Namespace security and quota controls reviewed.
- [ ] Deployment image pinned to an actual verified digest.
- [ ] Non-root runtime and restricted security context validated.
- [ ] Two replicas become available.
- [ ] Startup, readiness and liveness probes function.
- [ ] Service routes to ready endpoints.
- [ ] Resource requests and limits are present.
- [ ] Invalid digest failure is diagnosed and recovered.
- [ ] Readiness failure is diagnosed and recovered.
- [ ] Service selector failure is diagnosed and recovered.
- [ ] GitLab CI vs Argo CD responsibilities explained.
- [ ] GitOps rollback path documented.
- [ ] No production namespace or credentials changed.

## 19. Evidence worksheet

```text
CHAPTER 026 — KUBERNETES DEPLOYMENT FUNDAMENTALS
Date:
Cluster/context:
Namespace:
Approved image repository and digest:
Deployment and Service UIDs:
Deployment replicas desired/available:
Pod UID / node placement:
Runtime UID and security controls:
Startup/readiness/liveness status:
Service and EndpointSlices:
Health endpoint response:
Resource requests and limits:
Quota utilization:
Rollout duration:
Failure injection A / recovery:
Failure injection B / recovery:
Failure injection C / recovery:
Failure injection D / recovery:
Failure injection E / recovery:
In-cluster client and Service response:
GitOps desired-state review:
Reviewer:
Open risks and owners:
```

## 20. Knowledge checks

1. What is the difference between a Pod, ReplicaSet and Deployment?
2. Why can a Pod be Running but not Ready?
3. How does a Service determine which Pods receive traffic?
4. Why does an immutable image digest matter for GitOps rollback?
5. What does `maxUnavailable: 0` require from cluster capacity?
6. Why can manual `kubectl rollout undo` conflict with Argo CD reconciliation?
7. Why do four namespaces in one cluster share important failure domains?
8. What should GitLab CI do before proposing a GitOps promotion?

## 21. Completion

**Pass:** An approved disposable workload is deployed by digest, is healthy behind a ClusterIP Service, and the operator demonstrates safe diagnosis and recovery from image, readiness, scheduling and Service configuration failures.

## References

- [Python HTTP response status and reads](https://docs.python.org/3.12/library/http.client.html)

- [Python JSON decoding and repeated names](https://docs.python.org/3.12/library/json.html)

- [Deployment behavior](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Services](https://kubernetes.io/docs/concepts/services-networking/service/)
- [EndpointSlices](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Resource requests and limits](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [ResourceQuota](https://kubernetes.io/docs/concepts/policy/resource-quotas/)
- [Pod Security Standards](https://kubernetes.io/docs/concepts/security/pod-security-standards/)
- [Kubernetes API access](https://kubernetes.io/docs/concepts/security/controlling-access/)
- [Startup, readiness and liveness probes](https://kubernetes.io/docs/concepts/workloads/pods/probes/)
- [Port forwarding](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_port-forward/)
- [kubectl apply](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_apply/)
- [Rollout undo](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_rollout/kubectl_rollout_undo/)
- [Container images](https://kubernetes.io/docs/concepts/containers/images/)
- [Argo CD auto-sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [GitLab job rules](https://docs.gitlab.com/ci/jobs/job_rules/)
- [Service debugging](https://kubernetes.io/docs/tasks/debug/debug-application/debug-service/)
- [Authorization checks](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)
- [Kubeconform schema locations](https://github.com/yannh/kubeconform)
- [Kubernetes JSON schemas for offline validation](https://github.com/yannh/kubernetes-json-schema/tree/master/v1.34.0-standalone-strict)

---

[← Previous · 025](../05-container-builds-supply-chain-security/025-enterprise-container-supply-chain-security-artifact-promotion-capstone.md) · [GitOps index](../README.md) · [Next · 027 →](027-kubernetes-configuration-management-secrets-environment-isolation-gitops.md)
