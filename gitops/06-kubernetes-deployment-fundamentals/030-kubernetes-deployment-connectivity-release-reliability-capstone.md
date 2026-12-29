# Chapter 030 — Kubernetes Deployment, Connectivity and Release Reliability Capstone

**Part 06 — Final Capstone** | **Chapter 030 / 100**  
**Audience:** Kubernetes administrators, SREs, platform and DevOps engineers  
**Clouds:** Amazon EKS, Azure AKS and Google GKE  
**Reference architecture:** One Kubernetes cluster with separate namespaces `demo-dev`, `demo-test`, `demo-staging`, `demo-prod`.  
**Prior chapters:** 026 Deployments; 027 Configuration, Secrets and Isolation; 028 Services, Ingress and DNS; 029 Deployment Strategies, Autoscaling and Reliability.

> **Safety:** Run hands-on changes only in an approved disposable namespace. Use a real, previously verified immutable OCI image digest; never deploy placeholders. This capstone does not require public ingress, cloud load balancers, production credentials or production cluster access. Namespace separation is not complete security isolation.

## 1. Capstone mission

Deliver an operationally sound Kubernetes application platform and prove that the team can deploy, validate, troubleshoot and recover a release without bypassing GitOps governance.

The exercise covers:

1. A secure digest-pinned Deployment with probes and resource budgets.
2. Nonsecret ConfigMap-based configuration and controlled rollout.
3. ClusterIP Service, ready endpoints in EndpointSlices and DNS discovery.
4. Optional authorized ingress/TLS and NetworkPolicy verification.
5. Rolling updates, HPA, PDB and availability constraints.
6. Negative tests and recovery for common application incidents.
7. GitLab CI validation, reviewed GitOps promotion and Argo CD reconciliation design.
8. SRE readiness scoring and operational evidence.

## 2. Reference architecture

```mermaid
flowchart TD
    A["Reviewed source and CI tests"] --> B["Build once and verify registry digest"]
    B --> C["Reviewed GitOps promotion"]
    C --> D["Argo CD Application per namespace"]
    D --> E["Deployment and ConfigMap"]
    E --> F["Ready Pods"]
    F --> G["Service and EndpointSlices"]
    G --> H["Client health and latency checks"]
    I["HPA and resource metrics"] --> E
    J["Disruption budget"] --> K["Eviction decisions"]
```

GitLab CI produces and verifies the artifact; Argo CD reconciles reviewed GitOps desired state. Promotion reuses the **same image digest**. Application configuration varies per namespace. Production-critical workloads may need stronger isolation than a shared cluster.

## 3. Deliverables and acceptance evidence

| Deliverable | Evidence |
| --- | --- |
| Verified OCI artifact | Registry digest and approved source commit |
| Secure Deployment | Non-root, probes, resources, immutable digest |
| Configuration | ConfigMap, environment readback and update procedure |
| Service discovery | Ready endpoints in EndpointSlices and HTTP health response |
| DNS | Approved in-cluster lookup |
| Rollout | Deployment history, availability and duration |
| Autoscaling | HPA status and metrics prerequisites |
| Disruption control | PDB status and allowed disruptions |
| Isolation | RBAC, Pod Security Admission, quota, NetworkPolicy review |
| GitOps workflow | Environment-specific values and approval plan |
| Failure recovery | Negative-test results and restored health |
| SRE assessment | Scoring, risk register and reviewer decision |

## 4. Capstone repository structure

```text
demo-k8s-capstone/
├── .gitlab-ci.yml
├── README.md
├── src/
│   ├── __init__.py
│   └── server.py
├── tests/
│   └── test_server.py
├── Dockerfile
├── .dockerignore
├── k8s/
│   ├── serviceaccount.yaml
│   ├── configmap.yaml
│   ├── deployment.yaml
│   ├── service.yaml
│   ├── hpa.yaml
│   ├── pdb.yaml
│   └── networkpolicy-review.yaml
├── gitops/
│   └── environments/
│       ├── dev/values.yaml
│       ├── test/values.yaml
│       ├── staging/values.yaml
│       └── prod/values.yaml
└── docs/
    ├── OPERATIONS-RUNBOOK.md
    └── ACCEPTANCE.md
```

Use Python 3.12 and Bash in a fresh training directory. Create the directories shown, an empty `src/__init__.py` and a README describing the lab scope. Save section 22 as `docs/ACCEPTANCE.md`. Sections 5 and 14 support offline checks. Run sections 10–12 and 15 only in an unmanaged, authorized sandbox. Keep all four environment overlays as design examples in this exercise.

## 5. Build the sample application

`src/server.py`:

```python
import json
import os
import signal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class LabServer(ThreadingHTTPServer):
    daemon_threads = False
    block_on_close = True


class Handler(BaseHTTPRequestHandler):
    timeout = 5

    def do_GET(self):
        if self.path == "/healthz":
            code, body = 200, {"status": "ok"}
        elif self.path == "/config":
            code, body = 200, {
                "environment": os.getenv("APP_ENV", "unknown"),
                "feature_enabled": os.getenv("FEATURE_ENABLED", "false").lower() == "true",
            }
        else:
            code, body = 404, {"error": "not found"}
        payload = json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def main(address=("0.0.0.0", 8080)):
    stopping = False

    def request_stop(signum, frame):
        nonlocal stopping
        stopping = True

    with LabServer(address, Handler) as server:
        server.timeout = 0.2
        signal.signal(signal.SIGTERM, request_stop)
        signal.signal(signal.SIGINT, request_stop)
        while not stopping:
            server.handle_request()


if __name__ == "__main__":
    main()
```

The signal handler sets a flag. The main loop checks it between requests and after idle polling. Closing the server waits for non-daemon request threads. Calling `shutdown()` inside the same thread as `serve_forever()` would deadlock. The five-second socket timeout limits inactivity, not total request duration. This training server cannot guarantee a drain deadline or lossless Kubernetes routing. Keep `/config` internal and limit it to nonsecret fields.

`tests/test_server.py`:

```python
import http.client
import json
import os
import threading
import unittest
from unittest.mock import patch
from src.server import Handler, LabServer


class ApplicationTests(unittest.TestCase):
    def check_response(self, path, code, expected, **env):
        with patch.dict(os.environ, env, clear=True):
            with LabServer(("127.0.0.1", 0), Handler) as server:
                worker = threading.Thread(target=server.serve_forever, args=(0.05,))
                worker.start()
                conn = http.client.HTTPConnection(*server.server_address, timeout=3)
                try:
                    conn.request("GET", path)
                    reply = conn.getresponse()
                    raw = reply.read()
                    self.assertEqual(reply.status, code)
                    self.assertEqual(reply.getheader("Content-Type"), "application/json")
                    self.assertEqual(int(reply.getheader("Content-Length")), len(raw))
                    self.assertEqual(json.loads(raw), expected)
                finally:
                    conn.close()
                    server.shutdown()
                    worker.join()

    def test_health(self):
        self.check_response("/healthz", 200, {"status": "ok"})

    def test_missing(self):
        self.check_response("/missing", 404, {"error": "not found"})

    def test_defaults(self):
        self.check_response("/config", 200, {"environment": "unknown", "feature_enabled": False})

    def test_config(self):
        for flag, enabled in [("false", False), ("true", True)]:
            with self.subTest(flag=flag):
                self.check_response("/config", 200,
                                    {"environment": "dev", "feature_enabled": enabled},
                                    APP_ENV="dev", FEATURE_ENABLED=flag, API_TOKEN="synthetic")


if __name__ == "__main__":
    unittest.main()
```

These tests cover HTTP behavior on loopback. Validate SIGTERM separately by stopping the process with a request in flight and recording its response and exit time.

`Dockerfile`:

```dockerfile
# syntax=docker/dockerfile:1
# Training base tag; pin reviewed base digest for production.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY src/__init__.py src/server.py /app/src/
USER 65532:65532
EXPOSE 8080
CMD ["python", "-m", "src.server"]
```

`.dockerignore`:

```dockerignore
**
!Dockerfile
!src/
src/**
!src/__init__.py
!src/server.py
```

Run the four local tests. For the live track, follow the reviewed build, runtime, push, scan and signing workflow in Chapters 021–025 with this source. Use a clean commit and an approved disposable repository. Validate the read-only runtime, dropped capabilities, numeric UID/GID and health endpoint on the same build you publish. Record the verified registry digest independently of the local image ID. Never rebuild a candidate for each environment.

```bash
python -B -m unittest discover -s tests -v
```

## 6. ConfigMap and Deployment

`k8s/serviceaccount.yaml`:

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: demo-app
  namespace: demo-dev
automountServiceAccountToken: false
```

`k8s/configmap.yaml`:

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: demo-app-config
  namespace: demo-dev
data:
  APP_ENV: dev
  FEATURE_ENABLED: "false"
```

`k8s/deployment.yaml`:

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
  minReadySeconds: 5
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
      serviceAccountName: demo-app
      automountServiceAccountToken: false
      terminationGracePeriodSeconds: 30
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
          envFrom:
            - configMapRef:
                name: demo-app-config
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
              drop: ["ALL"]
```

**Prerequisite:** Replace the entire image value with the verified repository and digest, including one `sha256:` prefix. Check architecture support and pull access for the dedicated ServiceAccount. The deployment will not work with the placeholder. Ensure namespace quota accommodates 3 replicas plus one surge Pod.

## 7. ClusterIP Service

`k8s/service.yaml`:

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

No external LoadBalancer or public ingress is required for the core lab.

## 8. Autoscaling and disruption control

`k8s/hpa.yaml`:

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

`k8s/pdb.yaml`:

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

At the 100m CPU request, 70% means 70m per single-container Pod. Six replicas plus one surge Pod require 700m CPU and 448Mi memory in requests, with limits totaling 3500m and 1792Mi. Allow extra room for terminating Pods, clients and injected containers. The five-minute downscale window considers recent recommendations. With three healthy Pods and no outstanding disruptions, the PDB normally allows one eviction. It cannot prevent node failure, direct deletion, scale-down or rolling updates. If the metrics API is absent, document the blocker and omit HPA from the live lab rather than bypassing admission policy.

## 9. NetworkPolicy review artifact

`k8s/networkpolicy-review.yaml`:

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: demo-app-ingress-review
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

**Review-only by default:** This permits ingress from matching same-namespace client Pods on TCP 8080 but may block ingress-controller traffic originating from other namespaces. Test your actual traffic topology and CNI enforcement before applying. Other matching policies can allow additional traffic. Verify client egress, DNS resolution and controller access independently. Keep this file out of bulk apply and GitOps sync paths.

## 10. Deployment and validation sequence

Use a fresh disposable `demo-dev` namespace. Check for existing names and matching Pod labels. Compare the API endpoint to your approved inventory, keep kubeconfig unchanged and use one Bash session. Confirm get, list, watch and cleanup permissions. Stop on unexpected context or missing required access.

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
lab auth can-i create serviceaccounts
lab auth can-i create configmaps
lab auth can-i patch configmaps
lab auth can-i create pods --subresource=portforward
lab auth can-i patch deployments.apps
lab auth can-i create horizontalpodautoscalers.autoscaling
lab auth can-i create poddisruptionbudgets.policy
lab describe quota
```

Create only the core resources. Keep a record of each UID even if a later operation fails. Server dry runs do not guarantee Pod admission or scheduling.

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
  for file in k8s/serviceaccount.yaml k8s/configmap.yaml k8s/deployment.yaml k8s/service.yaml; do
    lab create --dry-run=server --validate=strict -f "$file"
  done
  create_lab k8s/serviceaccount.yaml
  create_lab k8s/configmap.yaml
  create_lab k8s/deployment.yaml
  create_lab k8s/service.yaml
  lab rollout status deployment/demo-app --timeout=240s
  lab get deployment,replicaset,pods,service -o wide
  lab get endpointslices -l kubernetes.io/service-name=demo-app -o yaml
)
```

Confirm three available replicas and distinct ready Pod targets on TCP 8080. Read the conditions on each endpoint. For Pod-backed endpoints, `ready` normally reflects serving without termination. When the Service enables `publishNotReadyAddresses`, even unready backends can have `ready: true`. Check Pod readiness and termination separately and probe the application. Non-ready entries can remain in EndpointSlices. Dual-stack addresses can represent the same Pod twice.

### Optional disruption and scaling checks

If authorized, inspect the PDB before rollout. This is a readout of permitted evictions, not a drain test.

```bash
(
  set -e
  lab create --dry-run=server --validate=strict -f k8s/pdb.yaml
  create_lab k8s/pdb.yaml
  lab get pdb demo-app
  lab describe pdb demo-app
)
```

**Defer HPA creation until after the fixed-replica exercises in sections 11, 12 and 15 A–H.** Then check `lab top pods -l app.kubernetes.io/name=demo-app`. If metrics and capacity are available, run:

```bash
(
  set -e
  lab create --dry-run=server --validate=strict -f k8s/hpa.yaml
  create_lab k8s/hpa.yaml
  lab describe hpa demo-app
  lab get hpa demo-app
)
```

Verify current and desired replica counts, CPU targets and HPA conditions. Record scaling and recovery only if observed under approved bounded load. Avoid further applies of the static replica count while HPA controls scaling. In a chart, plan the transfer of replica ownership before enabling autoscaling.

## 11. HTTP and configuration verification

```bash
lab port-forward --address 127.0.0.1 service/demo-app 8080:80
```

From a second terminal:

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
    "/config": {"environment": "dev", "feature_enabled": False},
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

Run this check with Python 3.12. Require HTTP 200 and the expected JSON on the selected Pod. Redirects and repeated fields fail. For the later configuration exercise, change the expected Boolean to `True` after restart and back to `False` after restoration.

Expected:

```json
{"status":"ok"}
```

```json
{"environment":"dev","feature_enabled":false}
```

Optional PowerShell preview only. Use the Python check above for acceptance because a parsed preview can hide redirects and repeated fields.

```powershell
Invoke-RestMethod http://127.0.0.1:8080/healthz
Invoke-RestMethod http://127.0.0.1:8080/config
```

Stop port-forward with Ctrl+C. The tunnel tests a single selected Pod. To check every replica, list the Pod names and repeat with `lab port-forward --address 127.0.0.1 pod/POD_NAME 8080:8080` for each one.

### Service and DNS acceptance

Use the temporary `dns-check` Pod and `check_service.py` from [Chapter 028](./028-kubernetes-services-ingress-dns-application-connectivity-gitops.md), section 8. Define its section 6 `check_image` function and set `approved="$original"` before creating that client. Confirm permissions for Pod creation and exec. Use the same approved capstone image. Record the UID and test the ClusterIP, short DNS name and full Service name. The client expires after 15 minutes. Without in-cluster evidence, mark connectivity incomplete.

### Rolling update and recovery

Before enabling HPA, run [Chapter 029](./029-kubernetes-deployment-strategies-health-checks-autoscaling-release-reliability.md), sections 7–8, starting with the traffic sampler. The section 10 shell already defines `lab`, `valid_ref` and `original`. Use a second approved compatible image digest. Record the revision, errors, latency and availability during both the forward change and restoration of the original digest. Recheck Service health. If there is no second approved digest, leave image rollback pending. A configuration restart does not establish image rollback.

## 12. ConfigMap change acceptance

Edit `FEATURE_ENABLED` to `"true"` in `k8s/configmap.yaml`, then:

```bash
lab apply -f k8s/configmap.yaml
lab get configmap demo-app-config -o jsonpath='{.data.FEATURE_ENABLED}{"\n"}'
lab get pods -l app.kubernetes.io/name=demo-app -o wide
```

Confirm the ConfigMap shows true while unchanged running containers still return false. Check for replacements or restarts before interpreting the result.

```bash
lab rollout restart deployment/demo-app &&
  lab rollout status deployment/demo-app --timeout=240s
```

Start fresh port-forwards and verify `feature_enabled: true` on each replacement Pod. Restore the original ConfigMap, repeat the restart and confirm false before the next drill.

**GitOps caveat:** Updating ConfigMap data does not refresh environment variables in existing Pods. In managed environments, use a versioned ConfigMap or a checksum annotation in the Pod template so a reviewed Git change triggers a Deployment revision. Manual restart is only for the disposable lab.

## 13. GitOps environment promotion design

Suggested values layout:

```text
gitops/environments/
  dev/values.yaml
  test/values.yaml
  staging/values.yaml
  prod/values.yaml
```

Each file should contain nonsecret settings and a real immutable image digest:

```yaml
image:
  repository: registry.example.com/training/demo-app
  digest: sha256:REPLACE_WITH_REAL_DIGEST
config:
  appEnv: dev
  featureEnabled: false
```

Promote the **same verified digest** through Dev → Test → Staging → Production using reviewed GitOps MRs and explicit production approval. Each environment is a namespace in the same cluster, managed by a distinct Argo CD Application.

These are reference values for Dev. Change `appEnv` per environment and quote the feature flag when rendering ConfigMap string data. Compare the complete rendered image reference to the approved record. Keep this design exercise separate from actual promotion.

## 14. GitLab CI validation design

GitLab CI should validate:

- YAML/Helm syntax and schema.
- Digest pinning and trusted supply-chain evidence.
- Resource requests, limits, probes and security context.
- ConfigMap and Secret references.
- Service selectors and ports.
- HPA/PDB compatibility.
- Environment-specific policy.
- Reviewed GitOps promotion.

Do not put broad production Kubernetes credentials in untrusted MR pipelines.

Illustrative GitLab job:

```yaml
stages: [validate]
kubernetes_manifest_validation:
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
        k8s/serviceaccount.yaml k8s/configmap.yaml k8s/deployment.yaml \
        k8s/service.yaml k8s/hpa.yaml k8s/pdb.yaml k8s/networkpolicy-review.yaml

http_tests:
  stage: validate
  image: python:3.12-slim
  tags: [mr-validation]
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
    - when: never
  script:
    # Expect exactly 4 tests in this fixture. Review the count when adding tests.
    - |
      python -B - <<'PYTEST'
      import unittest
      suite = unittest.defaultTestLoader.discover("tests")
      result = unittest.TextTestRunner(verbosity=2).run(suite)
      if (result.testsRun != 4 or not result.wasSuccessful()
              or result.skipped or result.expectedFailures):
          raise SystemExit("Incomplete or failing training suite")
      PYTEST
```

Supply an approved image with shell, kubeconform and matching bundled schemas. Expect seven objects and no skips. The review-only network policy is validated without applying it. Run the HTTP tests in a separate Python 3.12 job. Strict schema checking cannot verify actual image authorization, cross-object references or cluster behavior.

## 15. Failure-injection matrix

Perform A–H before HPA creation on the isolated baseline. Save the files, make one change, use `lab apply -f` with only the changed file and observe events. Restore and reapply the saved file before the next test. Confirm rollout status, healthy endpoints and in-cluster HTTP recovery. Use section 12 for G.

| Test | Fault | Expected result | Recovery |
| --- | --- | --- | --- |
| A | Confirmed absent well-formed digest | Admission rejection or pull failure on new Pods | Restore approved digest |
| B | Wrong readiness path | New Pods unready, old ready backends may keep serving | Restore `/healthz` |
| C | Wrong liveness path | Restarts can begin after initial availability | Restore `/healthz` |
| D | Wrong Service selector | No matching endpoints | Restore selector |
| E | Wrong Service targetPort | HTTP requests fail | Restore port |
| F | Reference a missing ConfigMap | New Pod configuration error | Restore reference |
| G | ConfigMap updated without restart | Old env var remains | Reviewed rollout |
| H | Insufficient CPU request headroom | FailedScheduling on admitted Pods or ReplicaSet FailedCreate on quota denial | Restore requests/capacity |
| I | HPA metrics unavailable | Unknown CPU metrics / no reliable scaling | Restore metrics |
| J | PDB too strict for maintenance | Voluntary eviction blocked | Review availability requirements |

For each test, capture: injected change, observed symptom, diagnostic command, root cause, recovery action and restored health. Do not drain shared nodes or disable shared metrics services.

## 16. Troubleshooting commands

```bash
lab get deployment,replicaset,pods,svc,hpa,pdb
lab describe deployment demo-app
lab describe service demo-app
lab get endpointslices -l kubernetes.io/service-name=demo-app
lab get events --sort-by=.metadata.creationTimestamp
lab logs -l app.kubernetes.io/name=demo-app -c demo-app --prefix --tail=100
lab rollout history deployment/demo-app
lab rollout status deployment/demo-app --timeout=120s
lab describe hpa demo-app
lab describe pdb demo-app
lab top pods
```

Not all commands succeed in clusters without metrics or optional HPA/PDB resources. Record prerequisites rather than misclassifying these as application failures.

## 17. Incident response exercise

**Scenario:** After a reviewed digest promotion, users see elevated HTTP 503 and p99 latency while Kubernetes reports a partially healthy rollout.

### Investigation

1. Identify the source commit, GitOps MR, digest and namespace.
2. Compare error/latency SLIs before and after the release.
3. Inspect Deployment conditions, ReplicaSets and Pod readiness.
4. Check Service EndpointSlices and ingress/gateway health if applicable.
5. Check ConfigMap revisions, missing references and application logs.
6. Inspect CPU/memory pressure, quota, HPA and PDB status.
7. Determine whether a rollout, network or application regression caused the incident.

### Recovery

1. Freeze further promotion.
2. Restore the last known-good **verified digest** via an approved GitOps revert.
3. Confirm Argo CD desired/live convergence.
4. Verify ready replicas, healthy endpoints and HTTP SLIs.
5. Record time to detect, time to recover, blast radius and corrective actions.

A manual `kubectl rollout undo` may be used only under authorized break-glass policy; Git desired state must be reconciled promptly afterward.

## 18. Operations runbook

Create `docs/OPERATIONS-RUNBOOK.md`:

```markdown
# Kubernetes Deployment and Connectivity Operations Runbook

## First checks
1. Verify cluster context and namespace.
2. Identify the approved GitOps commit and image digest.
3. Check Deployment, Pods, Service, EndpointSlices and events.
4. Check probes, resource pressure and configuration references.
5. Compare application SLIs with the pre-release baseline.

## Containment
- Pause further environment promotion.
- Preserve nonsecret evidence and event timelines.
- Do not bypass admission or security policy.
- Avoid ad hoc live-state changes in Argo CD-managed environments.

## Recovery
1. Select the last known-good retained digest.
2. Open an approved GitOps revert or emergency change.
3. Verify Argo CD reconciliation.
4. Validate ready replicas, service connectivity and error/latency SLIs.
5. Document root cause, blast radius and follow-up owners.

## Escalation
Platform: scheduling, CNI, ingress, DNS, cluster-wide incidents.
Security: secret exposure, admission bypass, compromised image.
Application: crashes, probes, dependency and application regressions.
Release owner: promotion and rollback decisions.
```

## 19. SRE observability and acceptance metrics

| Signal | Acceptance intent |
| --- | --- |
| Available/desired replicas | Workload availability |
| Ready Service endpoints | Correct backend routing |
| Health endpoint success | Basic application readiness |
| HTTP 5xx rate | User-visible failure detection |
| p95/p99 latency | Performance regression detection |
| Pod restart and OOM rate | Stability |
| HPA desired/current replicas | Scaling health |
| PDB disruptions allowed | Maintenance readiness |
| Config change propagation | Configuration consistency |
| Argo CD sync/health | GitOps convergence |
| Rollback duration | Recovery readiness |

Use measured baselines and service objectives; do not invent a universal error-rate or latency threshold.

## 20. Acceptance scoring

| Category | Points |
| --- | ---: |
| Secure image, Deployment and probes | 15 |
| ConfigMap and secret governance | 10 |
| Service, EndpointSlices and DNS | 15 |
| Rollout and graceful recovery | 15 |
| HPA/PDB and capacity controls | 10 |
| Namespace security and isolation review | 10 |
| GitLab CI/GitOps promotion design | 10 |
| Negative tests and incident runbook | 10 |
| Evidence and reviewer sign-off | 5 |
| **Total** | **100** |

**Pass threshold:** At least **85/100** and every critical control must pass: correct context, immutable digest, restricted runtime, ready Service, verified rollback path, and no production security bypass. If an optional integration is unavailable, mark it **Not Tested**; do not award points for unexecuted checks.

## 21. Acceptance checklist

- [ ] Disposable namespace and context verified.
- [ ] Image built, scanned and referenced by real immutable digest.
- [ ] Non-root Deployment has requests, limits and probes.
- [ ] Three Pods ready behind a ClusterIP Service.
- [ ] EndpointSlices contain ready backends.
- [ ] Health and configuration endpoints verified.
- [ ] ConfigMap update and Pod restart semantics demonstrated.
- [ ] HPA/PDB inspected or prerequisite limitation recorded.
- [ ] DNS and ingress dependencies reviewed.
- [ ] Namespace security and NetworkPolicy reviewed.
- [ ] At least four negative tests completed and recovered.
- [ ] GitLab CI/GitOps ownership boundaries documented.
- [ ] Same-digest promotion model validated across four namespaces.
- [ ] SRE incident runbook and rollback reviewed.
- [ ] Reviewer signed off on risks and acceptance evidence.

## 22. Evidence worksheet

```text
CHAPTER 030 — KUBERNETES DEPLOYMENT AND RELEASE CAPSTONE
Date:
Reviewer:
Cloud / cluster / context:
Disposable namespace:
GitLab source commit:
Image repository / verified digest:
Security scan / signature reference:
Deployment replicas desired/available:
Startup/readiness/liveness:
Runtime UID / security context:
Resource requests/limits:
ConfigMap revision / config endpoint:
Service ClusterIP / EndpointSlices:
DNS result:
Ingress/Gateway (if tested):
NetworkPolicy review:
HPA current/desired and metrics:
PDB disruptions allowed:
Negative tests performed:
Failure root causes and recovery times:
GitOps MR and Argo CD design:
Last known-good rollback digest:
Application 5xx / latency before and after:
Score / 100:
Critical controls pass/fail:
Decision: PASS / NOT READY / INCOMPLETE
Open risks / owners / due dates:
```

## 23. Knowledge checks

1. Why must the application image digest be unchanged across environment promotion?
2. Why is Pod `Running` insufficient as a release success signal?
3. What makes an EndpointSlice useful during Service troubleshooting?
4. Why can changing a ConfigMap fail to update existing Pods?
5. How do HPA, resource quota and rollout surge capacity interact?
6. Which disruptions does a PDB not protect against?
7. Why does GitOps rollback require changing Git desired state?
8. Why do namespaces in one cluster share control-plane and node failure risks?
9. What distinguishes a successful Kubernetes rollout from a successful user-facing release?
10. Which evidence would an SRE require before approving production promotion?

## 24. Cleanup

Compare each UID to your creation record. Skip missing or replaced objects.

```bash
lab get deployment,service,configmap,serviceaccount,hpa,pdb,pods \
  -o custom-columns='KIND:.kind,NAME:.metadata.name,UID:.metadata.uid'
```

Only for matching lab resources, remove the optional HPA and PDB separately with `lab delete hpa/demo-app` and `lab delete pdb/demo-app`. Remove the temporary client with `lab delete pod/dns-check`. Delete `service/demo-app` with `lab delete service/demo-app`, then run `lab delete deployment/demo-app --cascade=foreground --wait=true --timeout=180s`. After confirming there are no remaining consumers, remove `configmap/demo-app-config` and `serviceaccount/demo-app` with separate `lab delete` commands.

Do not delete shared namespaces, ingress controllers, DNS, cluster metrics or other teams' resources. For GitOps-managed objects, clean up via reviewed Git changes.

## 25. Part 06 completion

Chapters 026–030 establish a practical Kubernetes deployment foundation: workloads, configuration and secrets, Service networking, health and scaling, and operational recovery.

## References

- [Python HTTP response status and reads](https://docs.python.org/3.12/library/http.client.html)

- [Python JSON decoding and repeated names](https://docs.python.org/3.12/library/json.html)

- [Python test outcomes and skips](https://docs.python.org/3.12/library/unittest.html)
- [Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Horizontal Pod Autoscaling](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
- [Disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Pod lifecycle](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)
- [Probes](https://kubernetes.io/docs/concepts/workloads/pods/probes/)
- [ConfigMaps](https://kubernetes.io/docs/concepts/configuration/configmap/)
- [NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [EndpointSlices](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [DNS discovery](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/)
- [Pod Security Standards](https://kubernetes.io/docs/concepts/security/pod-security-standards/)
- [Python socketserver](https://docs.python.org/3.12/library/socketserver.html)
- [Python HTTP server](https://docs.python.org/3.12/library/http.server.html)
- [Argo CD automatic sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [GitLab job rules](https://docs.gitlab.com/ci/jobs/job_rules/)
- [Python signal handlers](https://docs.python.org/3.12/library/signal.html)
- [Kubernetes 1.34 strict schemas](https://github.com/yannh/kubernetes-json-schema/tree/master/v1.34.0-standalone-strict)

---

[← Previous · 029](029-kubernetes-deployment-strategies-health-checks-autoscaling-release-reliability.md) · [GitOps index](../README.md) · [Next · 031 →](../07-enterprise-helm-chart-engineering/031-helm-architecture-charts-templates-values-fundamentals.md)
