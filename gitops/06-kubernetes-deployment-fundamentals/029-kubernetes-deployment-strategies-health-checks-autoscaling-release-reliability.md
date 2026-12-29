# Chapter 029 — Kubernetes Deployment Strategies, Health Checks, Autoscaling and Release Reliability

**Part 06 — Kubernetes Deployment Fundamentals** | **Chapter 029 / 100**  
**Audience:** SRE, Kubernetes administrators, infrastructure and platform engineers  
**Toolchain:** Kubernetes, kubectl, GitLab CI, Helm and Argo CD  
**Environment model:** One shared Kubernetes cluster with separate `demo-dev`, `demo-test`, `demo-staging` and `demo-prod` namespaces.

> **Safety:** Execute failure injection only in an approved disposable namespace. All examples use generic names and require an actual authorized image digest. Manual `kubectl` changes are for isolated labs; GitOps-managed environments must be updated through approved desired-state changes.

## 1. Learning objectives

1. Compare RollingUpdate, Recreate, blue/green and canary deployment patterns.
2. Explain readiness, liveness and startup probes, including failure interactions.
3. Configure `maxSurge`, `maxUnavailable`, `minReadySeconds` and `progressDeadlineSeconds`.
4. Describe Horizontal Pod Autoscaler (HPA) and its metrics prerequisites.
5. Understand PodDisruptionBudgets (PDBs), graceful shutdown and node drain behavior.
6. Diagnose stuck rollouts, readiness failures, resource pressure and scaling oscillations.
7. Separate GitLab CI artifact creation from Argo CD release reconciliation.
8. Demonstrate safe release rollback and post-deployment SLO validation.
9. Build an SRE release-readiness checklist for EKS, AKS and GKE.

## 2. Release reliability architecture

```mermaid
flowchart TD
    A["Reviewed GitOps digest"] --> D["Deployment"]
    H["HPA scale target"] --> D
    D --> O["Old ReplicaSet"]
    D --> N["New ReplicaSet"]
    O --> P["Pods"]
    N --> P
    P --> R["Readiness and EndpointSlices"]
    R --> S["Service traffic"]
    P --> M["CPU metrics"]
    M --> H
    B["Disruption budget"] --> E["Eviction API decisions"]
```

GitOps promotion should preserve the same immutable digest across Dev, Test, Staging and Production. Configuration can differ by namespace. Namespaces do not provide independent control planes or eliminate cluster-wide failure domains.

## 3. Deployment strategies

| Strategy | How it works | Strength | Operational risk |
| --- | --- | --- | --- |
| RollingUpdate | Gradually replace Pods | Built-in, incremental | Requires surge capacity and healthy readiness |
| Recreate | Stop old Pods before new | Simple, avoids version overlap | Usually causes downtime |
| Blue/green | Keep two release environments, switch traffic | Fast cutover/rollback | Extra capacity and careful data compatibility |
| Canary | Shift limited traffic to new version | Reduced blast radius | Needs traffic control and observability |
| Progressive delivery | Automated traffic and metric gates | Controlled risk | Additional controllers and policy complexity |

Kubernetes Deployment natively supports **RollingUpdate** and **Recreate**. For blue/green, two Deployments and a reviewed Service selector change can switch new connections. Existing connections may persist. Weighted canaries need traffic management or a controller. Recreate orders replacement during upgrades but cannot prevent overlap after manual Pod deletion. Two ReplicaSets coexisting during a rolling update do not automatically constitute a weighted canary.

## 4. RollingUpdate mathematics

For a Deployment with `replicas: 4`:

```yaml
strategy:
  type: RollingUpdate
  rollingUpdate:
    maxSurge: 1
    maxUnavailable: 0
```

The rolling update targets at most **5 non-terminating replicas** and aims for **4 available**. Terminating Pods can still consume resources, so five is not a hard ceiling on live Pods or resource use. Scheduling capacity, quotas, image pulls, probes and Pod termination can prevent the desired progression.

Percentage values are rounded according to Kubernetes Deployment semantics: `maxSurge` rounds up; `maxUnavailable` rounds down. At three replicas, 25% surge rounds to one and 25% unavailable rounds to zero. The two settings cannot both be explicitly zero.

`minReadySeconds` specifies how long a newly ready Pod must remain ready without container crashes before counting as available. Normal Service traffic can reach a ready Pod during this interval. `progressDeadlineSeconds` sets the window after which Kubernetes reports rollout progress failure; it does **not** automatically roll back a Deployment.

## 5. Health probes

| Probe | Purpose | Failure result |
| --- | --- | --- |
| Startup | Allow initialization time | Repeated failure eventually restarts container |
| Readiness | Decide whether Pod should receive normal Service traffic | Pod removed from ready endpoints |
| Liveness | Detect stuck/unrecoverable process | Container restarted after threshold |

Design principles:

- Readiness should indicate ability to serve traffic, including truly required dependencies.
- Liveness should avoid fragile downstream checks that cause restart storms during shared dependency incidents.
- Startup probes protect slow-starting applications from premature liveness/readiness failures.
- Timeouts and thresholds should reflect measured startup and recovery behavior.
- Probe success is not proof that user-facing latency/error SLOs are satisfied.

For the manifest below, startup has a nominal 12 × 5 = 60 second failure window. Readiness and liveness start only after startup succeeds. Two failed readiness probes remove the Pod from normal traffic without restarting it. Three failed liveness probes trigger a container restart. Probe scheduling and timeouts affect observed timing. The shared health endpoint is a lab simplification.

## 6. Lab prerequisites

- Use a fresh disposable `demo-dev` namespace, Bash, kubectl, jq and a local `k8s/` directory. Keep manual experiments separate from Argo CD-managed objects. Stop if the names or matching Pod labels are already in use.
- Prepare two distinct approved image digests from the same training repository. Both images must support the security settings below, serve `/healthz` on port 8080 and return 404 for `/missing`. Use only the first digest if the second is unavailable and record the rolling update as pending.
- Check node architecture, pull access, quota and spare capacity. Verify get, list, watch, patch and cleanup permissions. For optional HPA and PDB exercises, check creation permissions separately.
- Use one shell for changes. Check the displayed Kubernetes API endpoint against the approved cluster inventory before confirming.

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
lab auth can-i patch deployments.apps
lab auth can-i create horizontalpodautoscalers.autoscaling
lab auth can-i create poddisruptionbudgets.policy
lab describe quota
```

Stop on missing required access. A failed `kubectl top nodes` can mean insufficient node-level permission. Check workload metrics and the HPA conditions before diagnosing metrics failure.

## 7. Lab A — Production-style Deployment manifest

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
  replicas: 3
  revisionHistoryLimit: 5
  minReadySeconds: 10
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
      terminationGracePeriodSeconds: 30
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 65532
        runAsGroup: 65532
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: demo-app
          image: registry.example.com/training/demo-app@sha256:REPLACE_WITH_REAL_DIGEST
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
            failureThreshold: 2
          livenessProbe:
            httpGet:
              path: /healthz
              port: http
            periodSeconds: 10
            timeoutSeconds: 2
            failureThreshold: 3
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

Replace the entire image reference with the approved repository and digest, including one `sha256:` prefix. The lab image must be compatible with non-root/read-only execution.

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
```

Validate and apply:

Use the Chapter 021 lab naming convention with a dotted registry hostname. The syntax filter accepts a restricted subset of names. Check the exact repository, port and digest against independent approval.

```bash
valid_ref() {
  [[ "$1" =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+(:[1-9][0-9]{0,4})?(/[a-z0-9]+([._-][a-z0-9]+)*)+@sha256:[0-9a-f]{64}$ ]]
}
create_lab() {
  lab create --save-config -f "$1" -o jsonpath='{.kind}{" "}{.metadata.uid}{"\n"}'
}
read -r -p "Approved original repository@digest: " original
(
  set -e
  valid_ref "$original"
  actual=$(lab create --dry-run=client -f k8s/deployment.yaml \
    -o jsonpath='{.spec.template.spec.containers[0].image}')
  [[ "$actual" == "$original" ]]
  for file in k8s/deployment.yaml k8s/service.yaml; do
    lab create --dry-run=server --validate=strict -f "$file"
  done
  create_lab k8s/deployment.yaml
  create_lab k8s/service.yaml
  lab rollout status deployment/demo-app --timeout=240s
  lab get deployment,replicaset,pods,service -o wide
  lab get endpointslices -l kubernetes.io/service-name=demo-app -o yaml
)
```

Record every created UID, including partial runs. Stop on error. Confirm three available replicas, three distinct ready Pod targets on TCP 8080 and a successful Service test. Server dry runs cannot establish Pod admission or scheduling. The client timeout is separate from the controller's 180-second lack-of-progress deadline.

### Measure traffic during the change

Use the restricted Python client from [Chapter 028, section 8](./028-kubernetes-services-ingress-dns-application-connectivity-gitops.md) with its approved digest. Create and check only the client Pod in this sandbox. It expires after 15 minutes. If the client or authorized exec is unavailable, record the traffic check as pending. Save this as `observe.py`.

```python
import http.client
import json
import math
import sys
import time

count = int(sys.argv[1])
if not 1 <= count <= 300:
    raise SystemExit("Choose 1 to 300 samples")

success_ms = []
errors = server_errors = 0
for i in range(count):
    if i:
        time.sleep(1)
    conn = http.client.HTTPConnection("demo-app", 80, timeout=2)
    start = time.monotonic()
    try:
        conn.request("GET", "/healthz")
        result = conn.getresponse()
        if 500 <= result.status < 600:
            server_errors += 1
        payload = result.read(4097)
        if (result.status != 200 or len(payload) > 4096
                or json.loads(payload, object_pairs_hook=list) != [("status", "ok")]):
            raise ValueError("unexpected health response")
        success_ms.append(1000 * (time.monotonic() - start))
    except (OSError, ValueError, http.client.HTTPException):
        errors += 1
    finally:
        conn.close()

success_ms.sort()
p95 = success_ms[math.ceil(0.95 * len(success_ms)) - 1] if success_ms else None
print(json.dumps({"requests": count, "errors": errors, "http_5xx": server_errors,
                  "success_p95_ms": p95}))
sys.exit(int(errors > 0))
```

```bash
lab exec -i dns-check -- python - 10 < observe.py
```

Require a healthy baseline before proceeding. In a second verified shell, define the section 6 helper and run `lab exec -i dns-check -- python - 240 < observe.py` before starting the update. Confirm the observation window spans the rollout. The script uses a fresh connection for each request. It measures successful requests separately from errors. This small sample cannot establish a production SLO or prove long-request draining.

## 8. Lab B — Observe a rolling update

Keep the original manifest unchanged. Use a reviewed second digest, inspect the current image, and change only the named container. Keep other writers out of the sandbox. Do this before enabling autoscaling.

```bash
change_image() (
  set -e
  [[ $# -eq 2 ]] || exit 1
  valid_ref "$1" || exit 1
  valid_ref "$2" || exit 1
  [[ "$1" != "$2" && "${1%@*}" == "${2%@*}" ]] || exit 1
  live=$(lab get deployment demo-app -o json) || exit 1
  patch=$(jq -ce --arg old "$1" --arg new "$2" '
    select(.metadata.resourceVersion | type == "string" and length > 0)
    | select(.spec.template.spec.containers[0].name == "demo-app")
    | select(.spec.template.spec.containers[0].image == $old)
    | [{op:"test", path:"/metadata/resourceVersion", value:.metadata.resourceVersion},
       {op:"test", path:"/spec/template/spec/containers/0/image", value:$old},
       {op:"replace", path:"/spec/template/spec/containers/0/image", value:$new}]
  ' <<< "$live") || exit 1
  lab patch deployment demo-app --type=json -p "$patch" --dry-run=server || exit 1
  lab patch deployment demo-app --type=json -p "$patch" || exit 1
  lab rollout status deployment/demo-app --timeout=240s || exit 1
  observed=$(lab get deployment demo-app -o jsonpath='{.spec.template.spec.containers[0].image}') || exit 1
  [[ "$observed" == "$2" ]] || exit 1
  lab rollout history deployment/demo-app || exit 1
  lab get replicasets,pods -l app.kubernetes.io/name=demo-app -o wide
)
read -r -p "Approved second repository@digest: " candidate
change_image "$original" "$candidate"
```

Run the function directly as shown. Because Bash can ignore errexit when a function is tested as a condition, each gate through rollout history explicitly stops on failure. A failed server dry run must never be followed by a write. The JSON Patch tests the resource version and original image in the same API request as the replacement. Even a status update can cause a conflict. On failure, inspect the live object and approvals afresh. Never retry with the preconditions removed.

Observe old and new replicas in another verified shell using `lab get pods -l app.kubernetes.io/name=demo-app --watch`. Stop the watch with Ctrl+C. By default rollout status follows the latest revision, so verify the resulting image and revision against your intended change. Record timing, availability, traffic errors and latency.

For the isolated rollback drill, first confirm the original artifact is still trusted and available. Run `change_image "$candidate" "$original"`, recheck Service health and ensure the live template matches the original lab file before continuing. A successful scale change alone does not create a new Deployment revision.

## 9. Lab C — Graceful shutdown and readiness

Kubernetes sends termination signals and allows a grace period; the application must actually handle termination and drain traffic correctly. A `terminationGracePeriodSeconds` value alone does not guarantee zero dropped requests.

For HTTP servers, design shutdown to:

1. Stop accepting new work or mark readiness false.
2. Allow routing endpoints and upstream load balancers time to converge.
3. Complete in-flight requests within a bounded period.
4. Exit before the termination grace period expires.

A `preStop` sleep is not a universal solution and consumes the termination grace period. Test real request draining under load.

Inspect:

```bash
lab describe pods -l app.kubernetes.io/name=demo-app
lab get endpointslices -l kubernetes.io/service-name=demo-app -o yaml
```

Observe terminating endpoints during section 8. They normally report `ready: false` and may retain `serving: true` while draining. Check application shutdown logs and in-flight requests. The earlier Python training server has no explicit drain handler. Record draining as unverified unless you test a shutdown-aware build with active requests.

## 10. Lab D — Horizontal Pod Autoscaler

Create `k8s/hpa.yaml`:

```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: demo-app
  namespace: demo-dev
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: demo-app
  minReplicas: 3
  maxReplicas: 6
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 70
  behavior:
    scaleDown:
      stabilizationWindowSeconds: 300
```

CPU utilization is calculated relative to container **CPU requests**, not CPU limits. Metrics availability, sufficient load, quota and schedulable capacity are required for scaling.

For this single-container Pod the 70% target corresponds to 70m CPU against a 100m request. With complete metrics, three ready Pods and mean utilization of 105%, the simplified recommendation is `ceil(3 × 105 / 70) = 5`. Tolerance, missing samples, unready Pods, scaling policies and stabilization can alter the outcome. Include CPU requests for relevant sidecars. The 300-second downscale window considers recent recommendations. It is not a guarantee of a scale-down exactly five minutes later.

At six replicas plus one surge Pod the sample requests **700m CPU and 448Mi memory** with aggregate limits of **3500m CPU and 1792Mi memory**. The [Chapter 026](026-kubernetes-deployment-fundamentals-gitlab-cicd-gitops.md) example quota of four CPU cores in limits leaves only 500m before other workloads, terminating Pods and injected containers. Check both quota and placement.

```bash
lab top pods -l app.kubernetes.io/name=demo-app
```

When Pod metrics are available and the optional HPA is authorized:

```bash
(
  set -e
  lab create --dry-run=server --validate=strict -f k8s/hpa.yaml
  create_lab k8s/hpa.yaml
  lab describe hpa demo-app
  lab get hpa demo-app
)
```

Inspect current/target CPU and `AbleToScale`, `ScalingActive` and `ScalingLimited`. If an approved bounded workload is available, capture the baseline, maintain the agreed rate and duration, then stop and monitor recovery. Stop early on quota pressure or SLO violations. Record peak replicas and time back to baseline. The health sampler is not a CPU load generator. Without observed scaling, report metrics visibility only.

**Ownership:** After enabling HPA, avoid applying this lab’s fixed replica count. For GitOps, plan the transfer of ownership before removing `spec.replicas` from existing managed objects. A naive removal can briefly reset replicas to one. Argo CD diff exclusions alone do not guarantee sync-time preservation. If needed, scope `ignoreDifferences` to the Deployment’s `/spec/replicas` and review `RespectIgnoreDifferences=true` for existing resources.

## 11. Lab E — PodDisruptionBudget

Create `k8s/pdb.yaml`:

```yaml
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: demo-app
  namespace: demo-dev
spec:
  minAvailable: 2
  selector:
    matchLabels:
      app.kubernetes.io/name: demo-app
```

Apply:

```bash
(
  set -e
  lab create --dry-run=server --validate=strict -f k8s/pdb.yaml
  create_lab k8s/pdb.yaml
  lab get pdb demo-app
  lab describe pdb demo-app
)
```

A PDB governs certain **voluntary evictions** (for example, node drain using the Eviction API); it does not prevent involuntary node failures or guarantee a Deployment rollout has no disruption. PDB configuration must be compatible with replica count, readiness and maintenance procedures.

At steady state with three healthy Pods and no pending disruptions, expect one allowed disruption. At six healthy Pods, the fixed minimum of two can allow four. Check `status.currentHealthy`, `desiredHealthy`, `disruptionsAllowed` and `observedGeneration`. This budget tracks readiness independently of Deployment `minReadySeconds`. Direct Pod deletion, Deployment updates and HPA scale-down do not use the Eviction API. Existing unavailability can still reduce the budget. Never drain a shared node for this lab.

## 12. Scaling and reliability interactions

| Condition | Consequence | Mitigation |
| --- | --- | --- |
| HPA requests more replicas than quota permits | ReplicaSet FailedCreate when Pod quota blocks admission | Capacity and quota planning |
| Surge Pods cannot schedule | Rollout stalls | Reserve headroom |
| Aggressive liveness probe | Restart loops | Probe tuning |
| Readiness depends on flaky external service | Broad endpoint loss | Separate critical vs optional dependencies |
| PDB too strict | Node maintenance blocked | Match PDB to replica capacity |
| HPA and GitOps both own replicas | Continuous drift | Clarify field ownership |
| No zone spread | Replicas may share failure domain | Topology spread/affinity |
| Missing metrics | HPA cannot calculate desired scale | Repair metrics pipeline |

## 13. Optional topology spread

For production-like reliability, distribute replicas across available zones/nodes when the cluster topology supports it.

Place this optional fragment under `spec.template.spec` before creation. It is not a standalone object.

```yaml
topologySpreadConstraints:
  - maxSkew: 1
    topologyKey: topology.kubernetes.io/zone
    whenUnsatisfiable: ScheduleAnyway
    labelSelector:
      matchLabels:
        app.kubernetes.io/name: demo-app
```

`ScheduleAnyway` is a preference, not a hard guarantee of multi-zone placement. A cluster with one zone cannot deliver multi-zone fault tolerance.

## 14. Failure-injection exercises

Run A–D on the manual three-replica baseline before enabling HPA, or in a separate fresh lab. Keep a known-good copy of `k8s/deployment.yaml`. Change one field per exercise, run `lab apply -f k8s/deployment.yaml`, inspect the new revision and repeat the Service test. Restore the file, reapply, run `lab rollout status deployment/demo-app --timeout=240s` and verify healthy traffic before the next exercise.

### Test A — Broken readiness

Change readiness path from `/healthz` to `/missing`.

Expected: new Pods remain unready; rollout stalls; existing ready Pods may continue serving.

Recover by restoring the probe path and reapplying the approved manifest.

### Test B — Broken liveness

Change liveness path to `/missing` in a disposable revision.

Expected: containers repeatedly restart after startup and liveness thresholds. A Pod may pass readiness and the ten-second availability interval before the third liveness failure. Even a completed rollout can regress. Inspect restarts, events and traffic over several probe periods.

Recover by restoring the correct path. Avoid using liveness checks that depend on optional downstream services.

### Test C — Unavailable image

Use a well-formed but confirmed absent digest in the approved training repository. Record an admission rejection separately if it prevents any pull attempt.

Expected: `ImagePullBackOff` and rollout failure; prior ready replicas may remain serving with `maxUnavailable: 0`.

Recover by restoring the previously verified digest.

### Test D — Insufficient surge capacity

Avoid changing shared quotas. In an isolated sandbox with a verified 2 CPU request quota, set both CPU request and limit to `2100m` on the new template. For a separate scheduling failure use a temporary node selector with no matching node or autoscaler pool.

Quota can deny Pod creation entirely. Check ReplicaSet events for `FailedCreate`. With the unmatched selector, admitted Pods can remain Pending with `FailedScheduling`. Restore the saved template after each trial.

### Test E — Missing HPA metrics

Temporarily test in a disposable environment without metrics availability, or inspect an existing HPA with unknown metrics.

Expected: HPA cannot calculate the desired replica count reliably. Do not disable shared Metrics Server.

### Test F — PDB blocks eviction

Review `kubectl describe pdb` and the `DisruptionsAllowed` value. Do **not** drain a shared node. If using a dedicated disposable node pool, conduct an authorized maintenance drill with rollback prepared.

## 15. Troubleshooting commands

```bash
lab get deployment,replicaset,pods,hpa,pdb
lab describe deployment demo-app
lab rollout status deployment/demo-app --timeout=120s
lab rollout history deployment/demo-app
lab describe hpa demo-app
lab describe pdb demo-app
lab get events --sort-by=.metadata.creationTimestamp
lab logs -l app.kubernetes.io/name=demo-app -c demo-app --prefix --tail=100
lab top pods
```

The 120-second diagnostic timeout can expire before the 180-second progress deadline. Inspect the Deployment conditions before declaring a controller failure. Skip HPA and PDB commands if those objects are absent. If metrics are unavailable, investigate the metrics API rather than assuming the application is idle.

## 16. GitLab CI, Helm and Argo CD release controls

GitLab CI should validate:

- Manifest and Helm template syntax.
- Resource requests/limits and probe definitions.
- Image digest pinning and signature/provenance.
- Rollout strategy and environment-specific constraints.
- Policy compliance and approved promotion rules.

Argo CD should reconcile the reviewed desired state. For production, use approval gates, sync windows and/or manual sync policy as appropriate. A CI job should not directly mutate production Deployments merely because its tests passed.

Example Helm values:

```yaml
image:
  repository: registry.example.com/training/demo-app
  digest: sha256:REPLACE_WITH_REAL_DIGEST
deployment:
  maxSurge: 1
  maxUnavailable: 0
  minReadySeconds: 10
autoscaling:
  enabled: true
  minReplicas: 3
  maxReplicas: 6
  cpuUtilization: 70
```

A production chart should omit or appropriately manage `spec.replicas` when HPA is enabled. Do not paste this values fragment into an unrelated chart without checking its schema.

## 17. SRE incident runbook

**Scenario:** A new release reports healthy Pods but increased HTTP 5xx and p99 latency.

1. Identify release commit, image digest, namespace and rollout start time.
2. Compare user-facing SLIs before and after deployment.
3. Inspect readiness/liveness/startup failures and restart counts.
4. Check new vs old ReplicaSets, resource pressure and Pod placement.
5. Inspect Service EndpointSlices, ingress/controller metrics and dependencies.
6. Review HPA decisions, CPU/memory saturation and quota headroom.
7. Stop further environment promotion.
8. Revert the GitOps digest to the retained, verified known-good image if release regression is confirmed.
9. Validate Argo CD sync, Deployment availability, error rate and latency recovery.
10. Document timeline, root cause, corrective actions and rollback readiness.

**Manual `kubectl rollout undo`** is a break-glass action only when authorized; Argo CD may restore Git desired state unless Git is updated.

## 18. SRE observability and release acceptance

Track:

- Deployment available/desired replica ratio and rollout duration.
- Pod readiness, restarts, OOMKills and scheduling failures.
- HPA current/desired replicas and CPU utilization.
- PDB disruptions allowed and blocked evictions.
- HTTP success rate, p95/p99 latency and traffic volume.
- Service ready endpoints and ingress backend health.
- GitOps sync/health conditions and drift.
- Registry pull failures and admission policy denials.

Use real baselines and error budgets. Do not claim release success from Kubernetes rollout status alone.

## 19. Cleanup

Only remove resources created in your disposable lab:

```bash
lab get hpa,pdb,service,deployment -o custom-columns='KIND:.kind,NAME:.metadata.name,UID:.metadata.uid'
```

Compare each live UID to its creation record. For matching lab-owned objects only, run `lab delete hpa/demo-app` if created, then `lab delete pdb/demo-app` if created, followed by `lab delete service/demo-app` and `lab delete deployment/demo-app`. Skip missing or replaced objects. Remove the temporary Chapter 028 client only after confirming its UID.

Do not delete shared namespaces or other teams' resources. For Argo CD-managed workloads, perform cleanup through a reviewed GitOps change.

## 20. Acceptance checklist

- [ ] Correct context and disposable namespace confirmed.
- [ ] Deployment uses an actual verified image digest.
- [ ] Three replicas become available behind a Service.
- [ ] RollingUpdate surge/unavailability behavior observed.
- [ ] Startup, readiness and liveness probes validated.
- [ ] `minReadySeconds` and progress deadline understood.
- [ ] HPA created and metrics status verified, or prerequisite documented.
- [ ] PDB created and disruptions-allowed state inspected.
- [ ] Readiness and image-pull failures diagnosed and recovered.
- [ ] Resource headroom and scheduling risks documented.
- [ ] GitOps rollback path and SLO acceptance criteria reviewed.
- [ ] No unauthorized production changes made.

## 21. Evidence worksheet

```text
CHAPTER 029 — DEPLOYMENT STRATEGIES AND RELEASE RELIABILITY
Date:
Cluster/context:
Namespace:
Source commit:
Original image digest:
New image digest:
Desired/available replicas:
maxSurge/maxUnavailable:
minReadySeconds:
Progress deadline:
Rollout duration:
Startup/readiness/liveness results:
HPA min/max/current/desired:
CPU metrics availability:
PDB minAvailable/disruptionsAllowed:
Zone/node placement:
Failure injections and recovery:
Service error rate and latency:
GitOps MR / Argo CD status:
Rollback digest and verification:
Reviewer:
Open risks and owners:
```

## 22. Knowledge checks

1. What distinguishes RollingUpdate from Recreate?
2. Why is a Kubernetes rolling update not automatically a weighted canary?
3. What does `progressDeadlineSeconds` do, and what does it not do?
4. Why can a Pod be Running but not available?
5. How does CPU-based HPA use requests rather than limits?
6. What disruptions are and are not protected by a PDB?
7. Why can HPA and GitOps disagree over `spec.replicas`?
8. Why must application SLOs be checked after a successful rollout?

## 23. Completion

**Pass:** The operator demonstrates a safe rolling update, validates probes and Service readiness, inspects autoscaling and disruption policy, and recovers from a broken release through the approved desired-state workflow.

## References

- [Python JSON decoding and repeated names](https://docs.python.org/3.12/library/json.html)

- [Conditional updates with JSON Patch](https://kubernetes.io/docs/reference/using-api/api-concepts/)
- [Deployment strategies](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Horizontal Pod Autoscaling](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
- [Disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Pod lifecycle](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)
- [Probe behavior](https://kubernetes.io/docs/concepts/workloads/pods/probes/)
- [Topology spread](https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/)
- [Resource quotas](https://kubernetes.io/docs/concepts/policy/resource-quotas/)
- [EndpointSlice conditions](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Resource requests and limits](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [Disruption budget status](https://kubernetes.io/docs/tasks/run-application/configure-pdb/)
- [Resource metrics pipeline](https://kubernetes.io/docs/tasks/debug/debug-cluster/resource-metrics-pipeline/)
- [Argo CD sync options](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-options/)
- [Argo CD automated sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Rollout status](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_rollout/kubectl_rollout_status/)
- [Kubernetes 1.34 strict schemas](https://github.com/yannh/kubernetes-json-schema/tree/master/v1.34.0-standalone-strict)

---

[← Previous · 028](028-kubernetes-services-ingress-dns-application-connectivity-gitops.md) · [GitOps index](../README.md) · [Next · 030 →](030-kubernetes-deployment-connectivity-release-reliability-capstone.md)
