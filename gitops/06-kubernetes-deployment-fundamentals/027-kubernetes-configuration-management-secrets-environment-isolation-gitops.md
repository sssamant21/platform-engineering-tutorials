# Chapter 027 — Kubernetes Configuration Management, Secrets and Environment Isolation for GitOps

**Part 06 — Kubernetes Deployment Fundamentals** | **Chapter 027 / 100**  
**Audience:** SRE, infrastructure and platform engineers  
**Tools:** Kubernetes, kubectl, GitLab CI, Helm (preview), Argo CD (preview), External Secrets Operator (optional)  
**Reference:** One shared cluster with four namespaces: `demo-dev`, `demo-test`, `demo-staging`, `demo-prod`.

> **Safety:** This lab uses only generic names and a disposable `demo-dev` namespace. Never commit live credentials to Git, print secret values in CI logs, or assume a namespace alone is a strong security boundary. Use a separately governed production cluster when workload risk warrants it.

## 1. Learning objectives

By the end, you can:

1. Distinguish ConfigMaps, Kubernetes Secrets, external secret managers and environment variables.
2. Separate nonsecret configuration from sensitive data in GitOps repositories.
3. Manage configuration per environment without rebuilding application images.
4. Apply least-privilege RBAC, resource quotas, Pod Security Admission and NetworkPolicy.
5. Understand secret encryption at rest, RBAC exposure and the limits of base64 encoding.
6. Safely roll out ConfigMap and Secret changes with predictable Pod behavior.
7. Use External Secrets Operator (ESO) as an example of external secret reconciliation.
8. Diagnose missing configuration, denied access, stale values and cross-namespace exposure.
9. Design an auditable GitLab → GitOps → Argo CD promotion model.

## 2. Configuration architecture

```mermaid
flowchart TD
    A["GitLab verifies the image digest"] --> B["Reviewed GitOps change"]
    B --> C["Argo CD Application per namespace"]
    C --> D["ConfigMap"]
    C --> E["ExternalSecret reference"]
    E --> F["External Secrets Operator"]
    G["Approved provider and scoped identity"] --> F
    F --> H["Kubernetes Secret"]
    D --> I["Workload configuration"]
    H --> I
```

**Core distinction:** A GitOps repository should describe desired configuration and secret *references*. Sensitive values should be stored in a dedicated secret manager and made available using an approved mechanism.

## 3. Configuration mechanisms and tradeoffs

| Mechanism | Suitable for | Limitations |
| --- | --- | --- |
| ConfigMap | Feature flags, log level, nonsecret endpoints | Not confidential |
| Secret | Kubernetes API object containing sensitive values | Base64 is not encryption; RBAC and etcd encryption required |
| Environment variables | Simple process configuration | Changes require Pod restart; process visibility risks |
| Mounted ConfigMap volume | Files and dynamic nonsecret config | Updates eventually propagate; app must reload |
| Mounted Secret volume | Secret files | Rotation propagation and application reload must be handled |
| External Secrets Operator | Sync from cloud/vault secret manager | Adds controller, IAM and availability dependencies |
| CSI Secrets Store | Provider-backed mounted secrets | Driver/provider support and rotation behavior vary |
| Helm values | Environment-specific template inputs | Do not put plaintext secrets in Git |

Ordinary ConfigMap and Secret volume updates propagate eventually. A `subPath` mount does not receive those updates. Applications that read files only at startup still require a reload or replacement. Environment variables are fixed when a container starts. A Kubernetes Secret object can still be read by authorized API clients and, depending on access, by workloads and nodes. Encryption at rest does not replace least-privilege access.

## 4. Hands-on lab prerequisites

- Use a fresh, authorized `demo-dev` sandbox, Bash, Python 3.12, curl and kubectl. Use a separate checkout for this chapter. Create `src/`, `tests/` and `k8s/`.
- Verify the namespace controls from [Chapter 026](026-kubernetes-deployment-fundamentals-gitlab-cicd-gitops.md). Stop if any lab names or matching Pod labels are already in use. Do not update [Chapter 026](026-kubernetes-deployment-fundamentals-gitlab-cicd-gitops.md) or GitOps-managed resources in place.
- Use the new image built in section 5. Private registries need approved pull access for the dedicated ServiceAccount.
- Use one Bash session for cluster commands. Compare the displayed API endpoint to your training inventory and keep kubeconfig unchanged.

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
for resource in configmaps serviceaccounts deployments.apps services; do
  lab auth can-i create "$resource"
done
lab auth can-i patch deployments.apps
lab auth can-i patch configmaps
lab auth can-i create pods --subresource=portforward
if lab auth can-i get secrets; then
  echo "Unexpected namespace-wide Secret read permission. Stop for review." >&2
  unset LAB_ENDPOINT
else
  echo "Inspect the response. An API error does not establish denial." >&2
fi
```

Stop if a required check fails. Also confirm read, watch and cleanup access to lab objects. The final Secret authorization query only checks permission. A denial is expected for many users and does not block the configuration lab.

## 5. Lab A — ConfigMap-driven application configuration

For a fully executable configuration lab, use a small Python application that reads nonsecret environment variables.

Create `src/server.py`:

```python
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer


def config():
    return {
        "environment": os.getenv("APP_ENV", "unknown"),
        "feature_enabled": os.getenv("FEATURE_ENABLED", "false").lower() == "true",
    }


def response(path):
    if path == "/healthz":
        return 200, {"status": "ok"}
    if path == "/config":
        return 200, config()
    return 404, {"error": "not found"}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        code, body = response(self.path)
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
```

Create empty `src/__init__.py`. Use the Dockerfile and context allowlist from [Chapter 021](../05-container-builds-supply-chain-security/021-secure-container-image-builds-registries-immutable-tags.md). Save this chapter’s tests as `tests/test_server.py`.

```python
import os
import unittest
from unittest.mock import patch
from src.server import response


class ServerTests(unittest.TestCase):
    def test_health(self):
        self.assertEqual(response("/healthz"), (200, {"status": "ok"}))

    def test_missing(self):
        self.assertEqual(response("/missing"), (404, {"error": "not found"}))

    def test_config(self):
        for value, enabled in [("false", False), ("true", True), ("TRUE", True)]:
            with patch.dict(os.environ, {"APP_ENV": "dev", "FEATURE_ENABLED": value,
                                         "API_TOKEN": "synthetic"}, clear=True):
                self.assertEqual(response("/config"), (
                    200, {"environment": "dev", "feature_enabled": enabled}
                ))
```

Run `python -B -m unittest discover -s tests -v`. Require all three tests to pass with no skips. A negative broad Secret check cannot rule out named Secret access, list/watch access or indirect access through workload creation. Commit the reviewed training files and use Chapter 021 steps 5–10 in a clean checkout. Record the actual verified image reference. This training endpoint exposes only two nonsecret fields. Never return the complete environment or expose the debug endpoint publicly.

### ConfigMap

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

Save this file for the grouped creation step below. **Do not place secrets in this ConfigMap.**

### Deployment

`k8s/deployment.yaml`:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo-app
  namespace: demo-dev
spec:
  replicas: 2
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

Replace the entire image value with the approved `repository@sha256:…` reference, including exactly one digest prefix. Save the ServiceAccount in section 9 as `k8s/serviceaccount.yaml` before proceeding.

`k8s/service.yaml`:

```yaml
apiVersion: v1
kind: Service
metadata:
  name: demo-app
  namespace: demo-dev
spec:
  selector:
    app.kubernetes.io/name: demo-app
  ports:
    - name: http
      port: 80
      targetPort: http
  type: ClusterIP
```

Validate all four files before creating any objects. The create commands avoid overwriting existing resources. Record the UID of every created object, including partial runs.

Use the Chapter 021 lab naming convention with a dotted registry hostname. The syntax filter accepts a restricted subset of names. Check the exact repository, port and digest against independent approval.

```bash
(
  set -e
  files=(k8s/serviceaccount.yaml k8s/configmap.yaml k8s/deployment.yaml k8s/service.yaml)
  for file in "${files[@]}"; do
    lab create --dry-run=server --validate=strict -f "$file"
  done
  image=$(lab create --dry-run=client -f k8s/deployment.yaml \
    -o jsonpath='{.spec.template.spec.containers[0].image}')
  [[ "$image" =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+(:[1-9][0-9]{0,4})?(/[a-z0-9]+([._-][a-z0-9]+)*)+@sha256:[0-9a-f]{64}$ ]]
  read -r -p "Approved full image reference: " approved
  [[ "$image" == "$approved" ]]
  for file in "${files[@]}"; do
    lab create --save-config -f "$file" -o jsonpath='{.kind}{" "}{.metadata.uid}{"\n"}'
  done
  lab rollout status deployment/demo-app --timeout=240s
)
```

Continue only on success. Server dry run cannot prove that future Pods will pass admission or pull the image.

```bash
lab get pods -l app.kubernetes.io/name=demo-app -o wide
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
{"environment": "dev", "feature_enabled": false}
```

Stop port-forward with Ctrl+C. This checks one selected Pod. For both replicas, repeat with `lab port-forward --address 127.0.0.1 pod/POD_NAME 8080:8080` separately for each actual Pod name. For Service DNS and routing use the approved in-cluster client procedure from Chapter 026 with `/config`.

## 6. Lab B — Configuration change and restart semantics

Change `FEATURE_ENABLED` to `"true"` in `k8s/configmap.yaml`:

```bash
lab apply -f k8s/configmap.yaml
lab get configmap demo-app-config -o jsonpath='{.data.FEATURE_ENABLED}{"\n"}'
```

**Important:** Existing Pods do **not** automatically refresh environment variables sourced from a ConfigMap. Before restart, verify the ConfigMap shows `true` while the same running containers still report `false`. Record Pod UIDs and restart counts because replacements may already have the new value. Then restart this unmanaged Deployment:

```bash
lab rollout restart deployment/demo-app && \
  lab rollout status deployment/demo-app --timeout=240s
```

After rollout, list the new Pods and establish fresh port-forwards. Expect `feature_enabled: true` on both replicas. An old tunnel can close when its Pod terminates.

For GitOps, avoid ad hoc restarts as the steady-state release mechanism. Prefer versioned ConfigMap names or a reviewed checksum annotation in the Pod template so configuration changes produce a new Deployment revision. Argo CD will otherwise reconcile the ConfigMap but may leave existing environment-variable values unchanged.

## 7. Secrets: safe handling and limitations

Kubernetes Secrets are **not** encrypted merely because their `data` fields are base64 encoded. Require:

- Encryption at rest for Kubernetes API storage.
- Restrict `get`, `list` and `watch` on Secrets. Each can expose values. Permission to create Pods or modify workloads can also expose namespace Secrets indirectly through mounts or environment variables. Restrict exec and debug access.
- Restricted access to Pods, nodes and backup data.
- External secret manager and workload identity where possible.
- Rotation, revocation, audit logging and secret-scanning policies.
- No secret values in Git, Helm values, CI artifacts or command history.

By default, upstream Kubernetes stores Secrets unencrypted in etcd unless encryption at rest is configured. Verify your cluster’s actual provider configuration and backup controls. A Pod can consume a referenced Secret through the kubelet without granting the application ServiceAccount API read permission.

### Disposable Secret example — illustration only

```yaml
apiVersion: v1
kind: Secret
metadata:
  name: demo-placeholder
  namespace: demo-dev
type: Opaque
stringData:
  EXAMPLE_TOKEN: "not-a-real-secret"
```

**Do not commit actual secrets.** This object uses a harmless placeholder solely to illustrate the API schema. For real environments, prefer an external secret provider and approved synchronization mechanism.

Avoid `kubectl get secret -o yaml` in incident notes or CI logs, because encoded secret material can be exposed.

## 8. External Secrets Operator architecture

ESO typically reconciles an `ExternalSecret` resource, reads a secret through a configured `SecretStore` or `ClusterSecretStore`, and creates/updates a Kubernetes Secret.

```text
ExternalSecret (namespace)
       |
       v
SecretStore / ClusterSecretStore
       |
       v
Cloud IAM / workload identity
       |
       v
AWS Secrets Manager / Azure Key Vault / Google Secret Manager / Vault
       |
       v
Kubernetes Secret -> Pod consumption
```

Illustrative `ExternalSecret` (requires ESO CRDs, a configured `SecretStore` and an existing authorized provider key):

```yaml
apiVersion: external-secrets.io/v1
kind: ExternalSecret
metadata:
  name: demo-app-credentials
  namespace: demo-dev
spec:
  refreshPolicy: Periodic
  refreshInterval: 1h
  secretStoreRef:
    kind: SecretStore
    name: demo-secret-store
  target:
    name: demo-app-credentials
    creationPolicy: Owner
    deletionPolicy: Retain
  data:
    - secretKey: API_TOKEN
      remoteRef:
        key: training/demo-app
        property: token
```

**Not directly runnable:** ESO API versions, provider authentication and secret-store schema depend on installed operator version. Validate against the cluster CRDs before applying. Never point a disposable lab at production secret paths.

Use a namespaced store in `demo-dev` with provider access limited to the training key. Restrict who can edit ExternalSecrets and stores. A shared ClusterSecretStore needs explicit namespace controls. The provider must support the selected property. The sample application does not consume this optional Secret.

Check the controller’s readiness and refresh timestamp without fetching Secret objects:

```bash
lab get externalsecrets.external-secrets.io demo-app-credentials \
  -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}{" "}{.status.refreshTime}{"\n"}'
```

Compare readiness and refresh time with the expected rotation. A successful refresh does not prove application reload. A JSONPath projection on `kubectl get secret` would still require permission to read the full Secret. With `Retain`, provider deletion can leave an old Secret present. With `Owner`, deleting the ExternalSecret can garbage-collect its target independently of provider deletion policy. Check ownership before cleanup.

## 9. Workload identity and least privilege

Prefer cloud workload identity over long-lived static cloud credentials:

| Platform | Typical identity approach |
| --- | --- |
| Amazon EKS | IRSA or EKS Pod Identity where supported |
| Azure AKS | Microsoft Entra Workload ID |
| Google GKE | Workload Identity Federation for GKE |

An identity should be bound to the specific namespace/service account and only the permitted secret paths or cloud resources. Cloud identity does not replace Kubernetes RBAC, and an application should not automatically receive Kubernetes API access.

### Dedicated ServiceAccount

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: demo-app
  namespace: demo-dev
automountServiceAccountToken: false
```

If the application needs no Kubernetes API access, use `automountServiceAccountToken: false`. If a cloud workload identity integration requires a projected service-account token, configure that specific flow and audience explicitly; do not disable required identity token projection without testing the provider integration.

## 10. Environment isolation controls

Namespaces alone do not isolate nodes, the Kubernetes control plane, cluster-scoped CRDs, privileged workloads or all network traffic.

Recommended controls:

| Control | Why it matters |
| --- | --- |
| Namespace RBAC | Prevent unauthorized cross-environment API access |
| Pod Security Admission | Reject privileged workload configurations |
| NetworkPolicy | Restrict pod ingress and egress where CNI supports it |
| ResourceQuota / LimitRange | Prevent one namespace from consuming excessive resources |
| Dedicated node pools | Reduce noisy-neighbor effects; not a full trust boundary |
| Separate service accounts | Distinct workload and cloud identities |
| Secret-store scoping | Prevent cross-environment secret reads |
| GitOps AppProjects | Limit allowed repositories, destinations and resources |
| Admission policy | Enforce signed images, digest pinning and security context |
| Separate clusters | Stronger isolation for critical production risk |

### Example default-deny ingress and egress

`k8s/networkpolicy.yaml`:

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: default-deny
  namespace: demo-dev
spec:
  podSelector: {}
  policyTypes:
    - Ingress
    - Egress
```

**Review only.** The empty selector covers every Pod in the namespace. This policy adds no allowed traffic. Other selecting policies can still allow traffic because rules are additive. Plan and test client egress, server ingress, DNS, telemetry and provider access using an enforcing CNI. For an isolated source and destination both sides must permit the flow. Node-originated image pulls normally occur outside Pod egress policy. A failed pull alone does not demonstrate egress isolation.

## 11. GitOps repository layout

```text
gitops/
├── charts/demo-app/
├── environments/
│   ├── dev/values.yaml
│   ├── test/values.yaml
│   ├── staging/values.yaml
│   └── prod/values.yaml
├── policies/
│   ├── namespaces/
│   ├── rbac/
│   └── network/
└── argocd/
    ├── demo-dev.yaml
    ├── demo-test.yaml
    ├── demo-staging.yaml
    └── demo-prod.yaml
```

Example nonsecret values:

```yaml
image:
  repository: registry.example.com/training/demo-app
  digest: sha256:REPLACE_WITH_REAL_DIGEST
config:
  appEnv: dev
  featureEnabled: false
externalSecret:
  storeName: demo-secret-store
  remoteKey: training/demo-app
```

Render `config.featureEnabled` as a quoted string in ConfigMap `data`, for example `{{ .Values.config.featureEnabled | quote }}`. Helm booleans and ConfigMap strings are different types. Keep the key reference in Git and the actual `API_TOKEN` in the provider.

## 12. GitLab CI configuration checks

GitLab CI should validate:

1. Environment values files exist and are syntactically valid.
2. The image reference uses an approved immutable digest.
3. Secret values are absent from committed manifests.
4. Helm renders the expected namespace and ConfigMap.
5. Security context, resource limits and probes are present.
6. RBAC, quota and network policies meet organization requirements.
7. A reviewed promotion MR changes only approved environment configuration.

**Example GitLab job (template):**

```yaml
stages: [validate]
config_policy_check:
  stage: validate
  image:
    name: "registry.example.com/platform/helm@sha256:<APPROVED_TOOL_HEX>"
    entrypoint: [""]
  tags: [mr-validation]
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
    - when: never
  script:
    - |
      set -eu
      for env in dev test staging prod; do
        file="environments/$env/values.yaml"
        test -s "$file"
        helm lint charts/demo-app --strict --namespace "demo-$env" -f "$file"
        helm template demo-app charts/demo-app --namespace "demo-$env" -f "$file" >/dev/null
      done
```

Supply an approved image with a shell and Helm, all four values files and a complete chart. This checks lint and rendering only. Add separate checks for rendered namespaces, literal Secret data, digest, RBAC and network constraints. Keep rendered data out of logs and artifacts. Use synthetic inputs and no production cluster credentials.

## 13. Failure-injection lab

Run one change at a time on your disposable resources. For A and C, edit the indicated field, run `lab apply -f k8s/deployment.yaml` and inspect the rollout. Restore the original manifest, reapply, check `lab rollout status deployment/demo-app --timeout=240s` and recheck both replicas before continuing.

### Test A — Missing ConfigMap

Temporarily change `configMapRef.name` to a nonexistent ConfigMap.

**Expected:** Pod startup fails with a configuration error (for a required reference). Inspect events:

```bash
lab describe pods -l app.kubernetes.io/name=demo-app
lab get events --sort-by=.metadata.creationTimestamp
```

**Recovery:** Restore the correct ConfigMap name.

### Test B — Stale environment-variable value

Change ConfigMap data without restarting the Deployment.

**Expected:** Existing Pods continue using old environment-variable values.

**Recovery:** Trigger a reviewed Pod-template change or an authorized rollout restart.

### Test C — Invalid image digest

Use a nonexistent digest in a disposable manifest.

**Expected:** A well-formed absent digest can cause image pull failure. Record an admission denial separately if policy rejects the change first.

**Recovery:** Restore the approved digest and validate registry permissions.

### Test D — Secret store unavailable

In a disposable ESO test, use a nonexistent provider key.

**Expected:** After reconciliation, inspect the Ready condition and timestamp for sync failure. Previously synchronized data may still be present.

**Recovery:** Restore the authorized key reference and verify controller status. Never paste secret values into logs.

### Test E — Cross-namespace access denied

Use `kubectl auth can-i` with an authorized test identity to check secret access in another environment.

**Expected:** Least-privilege identities cannot read unrelated environment secrets. Do not impersonate identities without authorization.

### Test F — Network isolation

Review the default-deny policy in dry run and plan DNS/egress exceptions. Apply only in an isolated namespace after allow rules are ready.

**Expected:** Required connectivity remains available while unauthorized paths are denied, as proven by connectivity tests—not merely by the presence of a NetworkPolicy object.

## 14. Troubleshooting runbook

| Symptom | Likely cause | Investigation |
| --- | --- | --- |
| `CreateContainerConfigError` | Missing ConfigMap/Secret key or reference | Pod events and references |
| App sees stale config | Env var snapshot | Pod revision and rollout |
| Secret sync fails | ESO provider auth/key/permissions | ExternalSecret status and controller logs |
| Unexpected secret access | Excessive RBAC or workload identity | RoleBindings and audit logs |
| Pod rejected | Restricted PSA or admission policy | Admission error and security context |
| Service cannot reach dependency | NetworkPolicy/DNS/egress | CNI and DNS flow tests |
| Config change not deployed | GitOps drift or missing template checksum | Argo CD diff and Pod template |
| ImagePullBackOff | Digest, registry auth or architecture | Pod events and registry |
| Namespace quota exceeded | Resource requests/limits | `kubectl describe quota` |
| Wrong environment configuration | Values overlay or Application destination | Rendered manifests and Argo CD spec |

## 15. Incident response and recovery

1. Identify affected namespace, Deployment, image digest and configuration revision.
2. Determine whether the incident is a configuration, secret, RBAC, network or image issue.
3. Stop unsafe promotions and preserve nonsecret audit evidence.
4. If credentials may be exposed, revoke and rotate through the authorized secret manager.
5. Revert incorrect GitOps configuration or restore an approved secret reference.
6. Confirm ESO sync status where applicable.
7. Verify Deployment rollout, ready endpoints, application health and SLOs.
8. Document root cause, time to recovery and preventive controls.

Do not store secret values in incident tickets, CI artifacts or screenshots.

## 16. Operational monitoring

Track:

- ConfigMap/Secret reference failures and Pod startup errors.
- ExternalSecret synchronization success, age and provider errors.
- Secret rotation completion and application reload behavior.
- RBAC denial/audit events and unexpected cross-namespace access.
- NetworkPolicy connectivity failures and DNS availability.
- Namespace quota utilization and Pod admission failures.
- Argo CD OutOfSync/Degraded states and config drift.
- Application error rate and latency after configuration changes.

Use observed baselines before setting alert thresholds.

## 17. Cleanup

Compare the live UIDs with section 5 before removing any resources.

```bash
lab get service/demo-app deployment/demo-app configmap/demo-app-config serviceaccount/demo-app \
  -o custom-columns='KIND:.kind,NAME:.metadata.name,UID:.metadata.uid'
```

Only for matching lab-owned objects, delete the Service and Deployment with `lab delete service/demo-app` and `lab delete deployment/demo-app --cascade=foreground --wait=true --timeout=180s`. Confirm no remaining workloads depend on the configuration or identity before running `lab delete configmap/demo-app-config` and `lab delete serviceaccount/demo-app`. Skip missing or replaced objects.

Delete an ExternalSecret, Secret, NetworkPolicy or namespace only if you created it in an isolated lab and are explicitly authorized. If Argo CD owns the resources, clean up through a reviewed GitOps change.

## 18. Acceptance checklist

- [ ] Correct cluster context and namespace verified.
- [ ] Nonsecret ConfigMap deployed successfully.
- [ ] Application reads expected environment configuration.
- [ ] ConfigMap update and restart semantics demonstrated.
- [ ] Secret values kept out of Git and CI logs.
- [ ] Kubernetes Secret base64/encryption distinction understood.
- [ ] External secret architecture and identity requirements reviewed.
- [ ] Namespace RBAC, PSA, quotas and NetworkPolicy risks reviewed.
- [ ] Missing ConfigMap failure diagnosed and recovered.
- [ ] Environment-specific GitOps values design documented.
- [ ] No unauthorized production or cross-namespace changes made.

## 19. Evidence worksheet

```text
CHAPTER 027 — CONFIGURATION, SECRETS AND ENVIRONMENT ISOLATION
Date:
Cluster context:
Namespace:
Application image digest:
ConfigMap name and revision:
Initial /config result:
Updated /config result:
Rollout/reload method:
Secret manager and store design:
ESO API version / sync status (if tested):
Workload identity and namespace scope:
RBAC access review:
Pod Security Admission labels:
ResourceQuota / LimitRange:
NetworkPolicy and required flows:
Negative test results:
Recovery validation:
GitOps values review:
Reviewer:
Open risks and owners:
```

## 20. Knowledge checks

1. Why is a Kubernetes Secret not secure merely because it uses base64 encoding?
2. When do environment variables sourced from ConfigMaps update?
3. How do mounted ConfigMap/Secret volumes differ from environment variables?
4. What is the role of External Secrets Operator?
5. Why is workload identity preferable to static cloud keys?
6. What isolation is and is not provided by namespaces?
7. Why can a default-deny NetworkPolicy disrupt DNS and dependencies?
8. How should GitLab CI and Argo CD divide configuration responsibilities?

## 21. Completion

**Pass:** You deploy nonsecret environment configuration, validate configuration updates and restart behavior, diagnose missing references, and document least-privilege secret management and namespace isolation controls.

## Official references

- [Python HTTP response status and reads](https://docs.python.org/3.12/library/http.client.html)

- [Python JSON decoding and repeated names](https://docs.python.org/3.12/library/json.html)

- [Python test outcomes and skips](https://docs.python.org/3.12/library/unittest.html)
- [ConfigMaps](https://kubernetes.io/docs/concepts/configuration/configmap/)
- [Secrets](https://kubernetes.io/docs/concepts/configuration/secret/)
- [Secret handling practices](https://kubernetes.io/docs/concepts/security/secrets-good-practices/)
- [NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [ServiceAccounts](https://kubernetes.io/docs/concepts/security/service-accounts/)
- [Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [ESO ExternalSecret](https://external-secrets.io/latest/api/externalsecret/)
- [ESO SecretStore](https://external-secrets.io/latest/api/secretstore/)
- [ESO resource lifecycle](https://external-secrets.io/latest/guides/ownership-deletion-policy/)
- [Helm template](https://helm.sh/docs/helm/helm_template/)
- [Helm lint](https://helm.sh/docs/helm/helm_lint/)
- [GitLab rules](https://docs.gitlab.com/ci/jobs/job_rules/)
- [Argo CD projects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [EKS identities](https://docs.aws.amazon.com/eks/latest/userguide/service-accounts.html)
- [AKS workload identity](https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview)
- [GKE workload identity](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity)

---

[← Previous · 026](026-kubernetes-deployment-fundamentals-gitlab-cicd-gitops.md) · [GitOps index](../README.md) · [Next · 028 →](028-kubernetes-services-ingress-dns-application-connectivity-gitops.md)
