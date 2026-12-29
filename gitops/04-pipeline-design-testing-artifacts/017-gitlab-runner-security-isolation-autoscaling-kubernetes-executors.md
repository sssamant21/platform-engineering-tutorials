# Chapter 017 — GitLab Runner Security, Isolation, Autoscaling and Kubernetes Executors

**Part 04 — Pipeline Design, Testing and Artifacts** | **Chapter 017 / 100**  
**Audience:** SREs, DevSecOps, Kubernetes and platform engineers  
**Platforms:** GitLab Runner, Kubernetes, AWS EKS, Azure AKS, Google GKE  
**Lab:** Dedicated disposable Kubernetes namespace, GitLab Runner Helm chart, isolated training project  
**Reference environment:** Dev, Test, Staging and Production share one Kubernetes cluster as separate namespaces. CI runner workloads must not gain production namespace privileges.

> **Safety boundary:** Use an authorized training cluster or isolated node pool. Do not install the lab runner in a production namespace, give its service account cluster-admin, mount host Docker sockets or supply cloud production credentials. Helm/Kubernetes commands below create resources: review the target context first.

## 1. Objectives

1. Describe the threat model for CI runners executing untrusted repository code.
2. Apply runner scope, tags, protected refs, Kubernetes RBAC, service accounts and pod security.
3. Deploy a nonprivileged GitLab Runner with the Kubernetes executor using a Helm values file.
4. Set pod resource requests/limits, namespace isolation and network boundaries.
5. Understand autoscaling via runner job concurrency and Kubernetes node provisioning.
6. Diagnose runner scheduling, image pulls, RBAC, quotas, token errors and pending jobs.
7. Design separated MR, trusted-build and release runner pools for EKS/AKS/GKE.
8. Produce operational evidence and cleanup safely.

## 2. Architecture and trust boundaries

1. The runner manager authenticates to GitLab, requests eligible jobs and uses its Kubernetes service account to create job pods.
2. The ephemeral job pod uses a separate service account. Its helper handles checkout and artifact transfer. The build container runs the repository script.
3. The Kubernetes scheduler places admitted pods. A node autoscaler may provision capacity for unschedulable pods if an eligible node pool can accommodate them.
4. A separate trusted release pool can propose GitOps promotions. The training runner has no production authority.

This single-namespace lab is for reviewed synthetic code only. Kubernetes identities that can create pods may indirectly access other identities or Secrets in that namespace. Use stronger isolation for hostile code, including separating managers and job namespaces with reviewed cross-namespace permissions.

**Important:** Kubernetes namespaces provide administrative boundaries but share the cluster control plane and potentially worker nodes. For high-risk untrusted code, prefer a separate CI cluster or stronger isolation, not merely a namespace.

## 3. Runner security threat model

| Threat | Failure mode | Mitigation |
| --- | --- | --- |
| Untrusted MR code | Exfiltrates available variables or tokens | No privileged secrets on MR runners |
| Privileged containers | Escapes expected container boundary | Disable privileged mode, host mounts and host namespaces |
| Overbroad Kubernetes RBAC | Creates or reads resources outside CI namespace | Namespaced, minimal runner service account |
| Shared caches | Cross-branch cache poisoning | Separate trusted/untrusted cache namespaces and keys |
| Broad network access | Reaches metadata endpoints or production services | Default-deny policies plus approved egress |
| Runner token theft | Impersonates runner manager | Secure token storage, rotation and revocation |
| Unbounded concurrency | Starves application nodes | Quotas, limits, dedicated node pools and capacity planning |
| Mutable images | Unexpected tooling drift | Pin images by digest for production |
| Host Docker socket | Host-level control from job | Do not mount Docker socket into MR jobs |
| Insecure artifact transfer | Sensitive output disclosure | Restrict artifacts and avoid credentials |

Protected runner settings and project scopes are helpful controls, **not** a substitute for isolated infrastructure and least-privilege identity.

## 4. Kubernetes executor lifecycle

1. GitLab creates an eligible pipeline job.
2. A registered runner requests the job.
3. Kubernetes executor creates a job pod using the runner's Kubernetes API permissions.
4. Init/helper/build containers perform checkout and execute the script.
5. GitLab receives status, traces and configured artifacts.
6. Runner deletes the completed job pod according to executor behavior and cleanup settings.

Job pod creation requires Kubernetes API permissions; grant only the verbs/resources needed by the installed runner version and selected features. Informer-based monitoring can change required permissions. With `namespace_per_job` enabled, the runner creates a namespace for each job and removes it afterward. A Role in the usual job namespace cannot grant creation or deletion of namespaces. Review the cluster-scoped permissions and bindings in the executor documentation before enabling this option.

## 5. Kubernetes security baseline

### Dedicated namespace

Use a fresh disposable Linux training cluster and a private Bash session outside the application checkout. Keep the same shell for cluster operations. Use the verified context name from the lab inventory. Stop if the displayed server is unexpected, the namespace already exists or any prerequisite check fails.

```bash
kubectl config get-contexts
read -r -p "Verified training context name: " LAB_CONTEXT
labctl() { kubectl --context="${LAB_CONTEXT:?missing context}" "$@"; }
labhelm() { helm --kube-context "${LAB_CONTEXT:?missing context}" "$@"; }
labctl config view --minify -o jsonpath='{.clusters[0].cluster.server}{"\n"}'
```

Confirm the endpoint independently before continuing. The label operation runs only after successful creation. Stop on any unexpected error.

```bash
labctl create namespace ci-training &&
  labctl label namespace ci-training \
    pod-security.kubernetes.io/enforce=restricted \
    pod-security.kubernetes.io/audit=restricted \
    pod-security.kubernetes.io/warn=restricted
```

Create the job identity without any RoleBinding or cloud identity. The chart will create the manager identity separately.

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: ci-training-job
  namespace: ci-training
automountServiceAccountToken: false
```

Save as `job-sa.yaml` and run `labctl create -f job-sa.yaml`.

**Compatibility:** Some runner helper/build images, volume permissions and execution modes may need adjustments under Restricted Pod Security. Validate with the actual runner/chart version. Never silently weaken admission policies to make the lab pass.

### ResourceQuota

```yaml
apiVersion: v1
kind: ResourceQuota
metadata:
  name: ci-training-quota
  namespace: ci-training
spec:
  hard:
    pods: "12"
    requests.cpu: "4"
    requests.memory: 8Gi
    limits.cpu: "8"
    limits.memory: 16Gi
```

Save as `quota.yaml`, then:

```bash
labctl create -f quota.yaml
labctl -n ci-training describe resourcequota ci-training-quota
```

Ensure all job pods and runner manager resources have compatible requests/limits.

### LimitRange

```yaml
apiVersion: v1
kind: LimitRange
metadata:
  name: ci-training-limits
  namespace: ci-training
spec:
  limits:
    - type: Container
      defaultRequest:
        cpu: 100m
        memory: 128Mi
      default:
        cpu: "1"
        memory: 1Gi
```

Save as `limits.yaml` and run `labctl create -f limits.yaml`. Review the effective resources of build, helper, service and init containers. LimitRange defaults can affect quota consumption.

### NetworkPolicy baseline

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: ci-training-default-deny
  namespace: ci-training
spec:
  podSelector: {}
  policyTypes:
    - Ingress
    - Egress
```

Save this as `deny.yaml`. Before installing the runner, have the cluster operator supply a tested, CNI-specific allow policy set. Include DNS, manager access to GitLab and the Kubernetes API, and job access to GitLab and approved artifact endpoints. Node image pulls normally use the node runtime’s registry access. Test those separately. Standard NetworkPolicy has no portable hostname selector. Node-local and metadata paths require separate verification.

Install the approved allows, then run `labctl create -f deny.yaml` in the empty lab namespace. Verify allowed traffic and denial to a controlled test endpoint with an approved probe. Policies are additive, so review every selecting rule. If enforcement is unavailable, record the gap and do not expose untrusted work to this namespace.

## 6. Install GitLab Runner using Helm

### Prerequisites

- Authorized training cluster with sufficient resources.
- Helm 3, Bash, `kubectl`, GitLab project runner creation permissions.
- Kubernetes executor supported by the selected GitLab Runner Helm chart version.
- Egress to GitLab and container registry.
- Runner authentication token created through the modern GitLab UI/API workflow.

### Step 1 — Create project runner

In GitLab project **Settings → CI/CD → Runners**, create a project runner:

- Name: `ci-training-kubernetes`
- Tag: `ci-training-k8s`
- Run untagged: disabled
- Protected: disabled **for this untrusted MR lab only**
- Restrict to disposable training project

Record runner ID and GitLab version. Keep the runner authentication token out of source control.

### Step 2 — Plan Secret delivery

Prefer your approved Secret delivery system. For a private training shell, disable tracing and use standard input so the token stays out of command arguments and files. Check the selected chart’s existing-Secret schema first. The runner authentication token belongs under `runner-token`. The legacy key is empty.

### Step 3 — Inspect and pin the chart, then provision the Secret

```bash
helm repo add gitlab https://charts.gitlab.io
helm repo update gitlab
helm search repo gitlab/gitlab-runner --versions
read -r -p "Approved chart version: " CHART_VERSION
helm show chart gitlab/gitlab-runner --version "${CHART_VERSION:?missing version}"
helm show values gitlab/gitlab-runner --version "$CHART_VERSION" > chart-default-values.yaml
```

Verify the chart version and its bundled Runner version separately. For example, chart 0.96.0 bundles Runner 19.7.0. Record the approved package digest and compare it across rendering and installation. Confirm `runners.secret`, security context fields and service account settings in those defaults. Use the exact approved chart version for every subsequent command. Never display or export the live Secret.

```bash
(
  set +x
  set -euo pipefail
  unset RUNNER_TOKEN
  read -r -s -p "Training runner authentication token: " RUNNER_TOKEN
  printf '\n'
  test -n "$RUNNER_TOKEN"
  printf '%s' "$RUNNER_TOKEN" | labctl -n ci-training create secret generic gitlab-runner-auth \
    --from-file=runner-token=/dev/stdin --from-literal=runner-registration-token=
)
```

Use this Linux example only where the client supports reading from `/dev/stdin`. If creation fails, stop and use the approved delivery mechanism.

### Step 4 — Create `runner-values.yaml`

```yaml
gitlabUrl: https://gitlab.example.com
runners:
  secret: gitlab-runner-auth
  config: |
    [[runners]]
      executor = "kubernetes"
      limit = 2
      [runners.kubernetes]
        namespace = "ci-training"
        image = "python:3.12-slim"
        service_account = "ci-training-job"
        automount_service_account_token = false
        privileged = false
        allow_privilege_escalation = false
        cap_drop = ["ALL"]
        poll_timeout = 180
        cpu_request = "100m"
        cpu_limit = "1"
        memory_request = "128Mi"
        memory_limit = "1Gi"
        helper_cpu_request = "100m"
        helper_cpu_limit = "500m"
        helper_memory_request = "128Mi"
        helper_memory_limit = "512Mi"
        service_cpu_request = "100m"
        service_cpu_limit = "500m"
        service_memory_request = "128Mi"
        service_memory_limit = "512Mi"
        [runners.kubernetes.pod_security_context]
          run_as_non_root = true
          run_as_user = 1000
          run_as_group = 1000
          fs_group = 1000
          [runners.kubernetes.pod_security_context.seccomp_profile]
            type = "RuntimeDefault"

concurrent: 2

rbac:
  create: true
  clusterWideAccess: false
  rules:
    - apiGroups: [""]
      resources: ["pods"]
      verbs: ["create", "delete", "get", "list", "watch"]
    - apiGroups: [""]
      resources: ["pods/attach", "pods/exec"]
      verbs: ["create", "delete", "get", "patch"]
    - apiGroups: [""]
      resources: ["pods/log"]
      verbs: ["get", "list"]
    - apiGroups: [""]
      resources: ["events"]
      verbs: ["list"]
    - apiGroups: [""]
      resources: ["secrets"]
      verbs: ["create", "delete", "get", "update"]
    - apiGroups: [""]
      resources: ["serviceaccounts"]
      verbs: ["get"]
    - apiGroups: [""]
      resources: ["services"]
      verbs: ["create", "get"]

serviceAccount:
  create: true
  name: ci-training-manager

securityContext:
  allowPrivilegeEscalation: false
  privileged: false
  runAsNonRoot: true
  capabilities:
    drop: ["ALL"]
  seccompProfile:
    type: RuntimeDefault

resources:
  requests:
    cpu: 100m
    memory: 128Mi
  limits:
    cpu: 500m
    memory: 512Mi
```

The chart can render wildcard core resources and verbs when `rbac.rules` is empty, even with `clusterWideAccess: false`. The lab uses explicit namespaced permissions for one fixed namespace with informer monitoring, attach execution and warning events. It assumes no per-job namespaces, event streaming, suspendable environments or PodDisruptionBudget creation. Compare the enabled features with the [executor permissions table](https://docs.gitlab.com/runner/executors/kubernetes/). Review the actual rendered Role before installing. Reject wildcard grants and unplanned bindings.

Creating Pods and reading Secrets are powerful permissions even in one namespace. Keep unrelated Secrets and workloads out. The job service account must never inherit the manager Role. Treat this as a disposable training setup and independently review whether the manager and jobs should run in separate namespaces for your deployment.

Replace the example GitLab URL with the approved instance. The UID and group are illustrative for Linux job pods. Verify writable workspaces, image entry points and helper/init compatibility. The manager uses the chart’s own image and UID. Do not disable its API authentication. Verify the manager Deployment separately from the generated job pod.

**Version note:** Chart values and runner configuration keys change across releases. Some modern runner creation attributes, such as tags/locked status, are managed by GitLab at runner creation rather than registration. Verify the effective chart template and server-side runner settings; do not assume `runners.tags` changes an existing `glrt-` runner's tags.

**Pod Security note:** `run_as_non_root` alone does not guarantee every helper/build container satisfies the Restricted profile. Validate actual pod admission, security contexts and images; if denied, use approved runner/image configuration and isolated lab policy rather than disabling production protections.

### Step 5 — Render and inspect before installation

```bash
labhelm template ci-training-runner gitlab/gitlab-runner \
  --version "${CHART_VERSION:?missing version}" \
  --namespace ci-training \
  -f runner-values.yaml > rendered-runner.yaml &&
labctl apply --dry-run=server -f rendered-runner.yaml
```

Server-side dry run may fail if rendered resources depend on installation-time ordering, hooks or API availability; investigate rather than assuming security failure or success. Inspect rendered ServiceAccount, Role/RoleBinding, Deployment and any ClusterRole objects. Confirm no cluster-admin grants or unexpected privileges.

### Step 6 — Install into disposable namespace

```bash
labhelm install ci-training-runner gitlab/gitlab-runner \
  --namespace ci-training \
  --version "${CHART_VERSION:?missing version}" \
  -f runner-values.yaml \
  --wait --timeout 5m &&
labctl -n ci-training get deployments,pods,serviceaccounts &&
labctl -n ci-training get roles,rolebindings &&
labhelm -n ci-training status ci-training-runner
```

The manager deployment may be healthy while job pod creation is still blocked by RBAC, network or admission policies. Verify with a real pipeline.

## 7. Hands-on lab — run a Kubernetes executor job

In a separate Git Bash or Bash session, use a fresh private training project initialized with a README on protected main. Check that no other eligible runner shares the tag. Replace the example URL and verify the remote before editing.

```bash
git clone https://gitlab.example.com/training/demo-app.git demo-app &&
cd demo-app &&
git remote -v &&
git switch main &&
git pull --ff-only origin main &&
git switch -c feature/ch017-kubernetes-runner &&
mkdir -p tests &&
touch tests/__init__.py
```

Keep Helm and Kubernetes files outside this checkout.

```text
demo-app/
├── .gitlab-ci.yml
├── README.md
└── tests/
    ├── __init__.py
    └── test_runner.py
```

`tests/test_runner.py`:

```python
import os
import unittest


class RunnerTests(unittest.TestCase):
    def test_gitlab_context(self):
        self.assertTrue(os.environ.get("CI_JOB_ID"))

    def test_basic_math(self):
        self.assertEqual(2 * 3, 6)


if __name__ == "__main__":
    unittest.main()
```

In `.gitlab-ci.yml`, replace `12345` with the registered runner ID. The checks compare the job-reported runner ID and require a nonzero numeric UID. These job-only variables are available when the job runs. Use the GitLab job record to corroborate the assignment. A nonzero build UID does not prove the helper and service containers run without privileges. Verify the actual manager and pod configuration separately.

```yaml
workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
    - when: never

stages: [validate, test]

default:
  image: python:3.12-slim
  tags:
    - ci-training-k8s
  before_script:
    - test "${CI_RUNNER_ID:-}" = "12345"
    - test -n "${CI_JOB_ID:-}"
    - test "$(id -u)" -ne 0

runner_info:
  stage: validate
  script:
    - python --version

unit_tests:
  stage: test
  needs: [runner_info]
  script:
    - |
      python -B - <<'PY'
      import unittest
      names = [
          "tests.test_runner.RunnerTests.test_gitlab_context",
          "tests.test_runner.RunnerTests.test_basic_math",
      ]
      suite = unittest.defaultTestLoader.loadTestsFromNames(names)
      result = unittest.TextTestRunner(verbosity=2).run(suite)
      if (result.testsRun != len(names) or not result.wasSuccessful()
              or result.skipped or result.expectedFailures):
          raise SystemExit("Required tests did not all pass")
      PY
```

The lab requires each named test to run successfully. The result check also rejects skipped cases and expected failures, which can otherwise leave a successful test command.

`README.md`:

```markdown
# demo-app

Disposable Kubernetes executor runner security lab.
```

Check the YAML in GitLab CI Lint and inspect the staged files. The runner ID and UID tests are diagnostics. Verify actual manager identity and Pod security settings independently because the job controls its script. The workflow permits MR events and default-branch pushes. Pin the image digest for a production deployment.

```bash
git add .gitlab-ci.yml README.md tests/__init__.py tests/test_runner.py &&
git diff --cached --check &&
git diff --cached
```

Start the watcher in Section 8 before opening the MR because the pods can be short-lived.

```bash
git commit -m "ci: test isolated Kubernetes runner" &&
git push -u origin feature/ch017-kubernetes-runner
```

Expected: both jobs succeed and GitLab job details identify the `ci-training-k8s` runner.

## 8. Verify Kubernetes isolation

### Inspect pod lifecycle

In the original cluster shell, start this watch before triggering the pipeline. Stop it with Ctrl+C after observing the pods.

```bash
labctl -n ci-training get pods -w
```

In another shell with the same verified Section 5 context and functions, or after stopping the watch, run the following.

```bash
labctl -n ci-training get events --sort-by=.lastTimestamp
labctl -n ci-training describe resourcequota ci-training-quota
```

### Verify runner service account authorization

Inspect the manager Deployment and a running job pod. Record the service account names and compare them with the Helm settings. Avoid exporting full pod specifications because they can contain job credentials.

```bash
labctl -n ci-training get deployments -o custom-columns='NAME:.metadata.name,ACCOUNT:.spec.template.spec.serviceAccountName'
labctl -n ci-training get pods -o custom-columns='NAME:.metadata.name,ACCOUNT:.spec.serviceAccountName,AUTOMOUNT:.spec.automountServiceAccountToken'
```

Confirm the manager uses `ci-training-manager` and the job uses `ci-training-job` with automatic token mounting disabled. Inspect projected volumes and injected cloud identities separately. Only after confirming those names, use authorized impersonation in the training cluster. Use `demo-prod` only as a simulated namespace name in that cluster. The checks do not create deployments or read Secrets.

```bash
check_lab_access() {
  labctl auth can-i "$2" "$3" -n "$4" \
    --as="system:serviceaccount:ci-training:$1" \
    --as-group=system:serviceaccounts \
    --as-group=system:serviceaccounts:ci-training \
    --as-group=system:authenticated
}
check_lab_access ci-training-manager create pods ci-training
check_lab_access ci-training-manager list secrets ci-training
check_lab_access ci-training-manager delete serviceaccounts ci-training
check_lab_access ci-training-job create pods ci-training
check_lab_access ci-training-job get secrets ci-training
for account in ci-training-manager ci-training-job; do
  check_lab_access "$account" get secrets demo-prod
  check_lab_access "$account" list secrets demo-prod
  check_lab_access "$account" create deployments.apps demo-prod
done
```

Run interactively with shell exit-on-error off. A normal `no` returns nonzero. Only the first check should return `yes`. Stop on unexpected grants. A Forbidden error about impersonation or a connectivity failure is inconclusive. An authorized reviewer must inspect role bindings and resource-specific grants too. These probes sample permissions and cannot establish complete isolation.

## 9. Negative tests

### Test A — Runner tag mismatch

Temporarily change `ci-training-k8s` to `ci-training-no-match` in the disposable MR job. Expected: pending job. Cancel the waiting pipeline promptly. Restore the tag on a new commit and verify recovery.

### Test B — Quota pressure

Use a separate empty disposable namespace for any intentional quota reduction. Keep the manager namespace unchanged. With the operator, submit a server-side dry run of an approved test pod whose requests exceed the test quota. Confirm the API returns a quota-specific rejection. Repeat with a fitting request, then retire the temporary test resources. A dry run does not measure runner retries or scheduling.

### Test C — RBAC denial

Using the authorized operator identity, verify that the runner's service account cannot create deployments in `demo-prod`. Do not actually attempt a privileged deployment as the runner.

### Test D — Network policy

Apply a reviewed default-deny policy **only after** the required DNS, GitLab, registry and Kubernetes API allow rules are in place. Verify that the job can still reach approved endpoints and cannot reach an explicitly designated test endpoint. If the CNI cannot enforce policies, mark this test **Not Verified**.

### Test E — Pod security admission

Inspect actual job pod security contexts and admission events. If the Restricted profile rejects pods, correct approved runner/image settings. Do not loosen production namespace policies to pass.

## 10. Autoscaling and capacity planning

Two distinct layers matter:

1. **Runner concurrency.** The manager-wide `concurrent` and runner `limit` constrain running jobs. `request_concurrency` controls simultaneous job requests. Increasing it does not add execution slots.
2. **Kubernetes node capacity:** Whether the cluster has nodes with enough CPU/memory and compatible selectors/taints for job pods.

Kubernetes Cluster Autoscaler, Karpenter on EKS, AKS cluster autoscaler or GKE node autoscaling can add capacity, subject to provisioning time, quotas, maximum sizes and cloud limits. The runner Helm chart alone does not guarantee node autoscaling.

### Sizing example

For an independent example, each complete job pod requests 500m CPU and 1 GiB of memory. With 8 CPU and 24 GiB free after other workloads, the aggregate upper bound is min(8 / 0.5, 24 / 1) = 16 pods. Node fragmentation and placement constraints may lower it. This lab has a tighter limit of two concurrent jobs on one manager. Count helper and service containers, effective init requests and any pod overhead before comparing the total with remaining quota. An admission rejection creates no unschedulable pod for a node autoscaler to observe.

### Autoscaling controls

- Use a dedicated CI node pool with labels, taints and tolerations.
- Bound job pod CPU/memory requests and limits.
- Cap runner concurrency and namespace quotas.
- Measure p95 queue time and pod scheduling latency.
- Review scale-up latency and scale-down disruption.
- Prefer short-lived isolated credentials and disposable runners.
- Prevent untrusted CI jobs from landing on production application nodes.

## 11. Multi-cloud reference patterns

| Platform | Runner node capacity | Identity | Security priorities |
| --- | --- | --- | --- |
| EKS | Dedicated managed node group / Karpenter NodePool | IRSA or EKS Pod Identity | Restrict IAM trust and IMDS exposure |
| AKS | Dedicated node pool / cluster autoscaler | Microsoft Entra Workload ID | Federated identity, node/network isolation |
| GKE | Dedicated node pool / autoscaler | Workload Identity Federation for GKE | IAM scope, metadata access, node isolation |

The lab is cloud-neutral; production implementations must adapt service accounts, network policies, node selectors, autoscaler settings and IAM trust per provider. Keep CI identities separate from runtime workload identities.

## 12. Troubleshooting runbook

| Symptom | Likely cause | Investigation |
| --- | --- | --- |
| Job pending in GitLab | No eligible runner, tags, protection | Check runner ID, scope and tags |
| Runner manager CrashLoopBackOff | Invalid config, missing token, resources | Inspect pod events and sanitized logs |
| Job pod not created | RBAC or API errors | Review Role/RoleBinding and runner logs |
| Job pod Pending | Taints, placement constraints, insufficient capacity | Inspect pod events and node autoscaler |
| Pod rejected | ResourceQuota, LimitRange or Restricted admission policy | Review securityContext and images |
| ImagePullBackOff | Registry/DNS/credentials | Inspect image pull events and egress |
| Script cannot reach GitLab | DNS/NetworkPolicy/proxy | Validate approved egress and TLS |
| Runner auth fails | Token revoked/rotated or URL mismatch | Check GitLab runner state and Secret |
| Unexpected production access | Overbroad SA/RoleBinding/identity | Quarantine runner and remove access |
| Autoscaler not adding nodes | Limits, quotas, incompatible pod scheduling | Check cloud autoscaler logs and constraints |

## 13. Incident response and rollback

1. Identify affected runner ID, Helm release, namespace, service account and jobs.
2. If compromise suspected, pause runner in GitLab and revoke exposed credentials.
3. Preserve authorized, nonsecret logs and Kubernetes events.
4. Inspect effective RBAC, service account token mounting and network policies.
5. Restore with reviewed Helm values and a controlled `helm upgrade` or rollback.
6. Validate with an unprivileged training pipeline before resuming trusted work.

Helm rollback example (review revision and values first):

```bash
labhelm -n ci-training history ci-training-runner
```

Confirm a compatible earlier revision exists and review its image, identity, RBAC and Secret references. Skip rollback on a first installation. After authorization, use its positive revision number.

```bash
read -r -p "Reviewed revision: " revision
if [[ "$revision" =~ ^[1-9][0-9]*$ ]]; then
  labhelm -n ci-training rollback ci-training-runner "$revision" --wait --timeout 5m
else
  echo "Invalid revision. No rollback performed."
fi
```

Never rollback blindly across runner authentication or Kubernetes API compatibility changes.

## 14. Cleanup

Close the training MR and pause the disposable runner. Drain jobs and confirm no other manager relies on the runner object. Verify the cluster context, namespace ownership and release identity again. Remove the lab release first. Stop if uninstall fails.

```bash
labhelm -n ci-training uninstall ci-training-runner --wait --timeout 5m
```

Verify the manager and job pods have terminated. Retire the server-side runner in GitLab and verify its removal. Only then remove the resources created by this lab.

```bash
labctl -n ci-training delete serviceaccount ci-training-job &&
labctl -n ci-training delete resourcequota ci-training-quota --ignore-not-found &&
labctl -n ci-training delete limitrange ci-training-limits --ignore-not-found &&
labctl -n ci-training delete secret gitlab-runner-auth --ignore-not-found
```

Inventory remaining resources before authorized namespace retirement. Keep network policies in place until workloads are gone. The following lists are partial. Inspect additional namespaced resource types, persistent storage and policy ownership with the lab operator.

```bash
labctl -n ci-training get all
labctl -n ci-training get pvc,secret,configmap,networkpolicy
labctl api-resources --namespaced=true --verbs=list -o name
```

Do not delete a shared namespace. Remove temporary local files containing sensitive configuration and dispose of the training infrastructure under your organization's procedure.

## 15. Acceptance checklist

- [ ] Dedicated runner namespace and project scope verified.
- [ ] Authentication token not committed or logged.
- [ ] Kubernetes executor configured nonprivileged.
- [ ] Runner manager RBAC reviewed for least privilege.
- [ ] Job pods have appropriate security context and bounded resources.
- [ ] Successful GitLab MR pipeline executed on intended runner.
- [ ] Unmatched-tag negative test reproduced and resolved.
- [ ] No runner identity access to production namespace secrets or deployments.
- [ ] NetworkPolicy enforcement tested or explicitly marked Not Verified.
- [ ] Pod Security admission validated without weakening production controls.
- [ ] Runner and node autoscaling limits documented.
- [ ] EKS, AKS and GKE workload identity differences understood.
- [ ] Rollback and runner retirement procedures recorded.

## 16. Evidence template

```text
CHAPTER 017 — KUBERNETES RUNNER SECURITY LAB
Date:
GitLab version/tier:
Runner chart version:
Cluster/provider:
Namespace:
Runner ID:
Manager and job service accounts:
Manager and job authorization results:
Effective token mounts:
MR URL / pipeline ID:
Successful jobs:
Privileged mode:
Pod security enforcement:
Runner RBAC production-denial test:
Network policy test:
Quota/limits:
Observed pending and scheduling time:
Autoscaler type and max capacity:
Tag mismatch test:
Cleanup / runner retirement:
Reviewer:
Open risks and owners:
```

## 17. Knowledge checks

1. Why is namespace isolation insufficient for hostile CI workloads?
2. What permissions does the Kubernetes executor manager need, and how do they differ from job pod permissions?
3. Why can a healthy runner manager still fail to execute jobs?
4. What is the difference between runner concurrency and Kubernetes node autoscaling?
5. Why should MR and release runners use separate identities and infrastructure?
6. How do workload identity patterns differ across EKS, AKS and GKE?
7. Why must NetworkPolicy enforcement be verified against the actual CNI?

## 18. Completion

**Pass:** An authorized isolated Kubernetes runner successfully executes the MR pipeline, least-privilege RBAC is verified, negative scheduling tests are documented, and the runner is retired safely.

## Official references

- [Python unittest results and skips](https://docs.python.org/3.12/library/unittest.html)
- [Kubernetes executor configuration](https://docs.gitlab.com/runner/executors/kubernetes/)
- [Runner Helm installation](https://docs.gitlab.com/runner/install/kubernetes/)
- [Runner Helm configuration](https://docs.gitlab.com/runner/install/kubernetes_helm_chart_configuration/)
- [Runner token migration](https://docs.gitlab.com/ci/runners/new_creation_workflow/)
- [Runner selection and protection](https://docs.gitlab.com/ci/runners/configure_runners/)
- [Runner concurrency](https://docs.gitlab.com/runner/configuration/advanced-configuration/)
- [Workflow rules](https://docs.gitlab.com/ci/yaml/workflow/)
- [Predefined variables](https://docs.gitlab.com/ci/variables/predefined_variables/)
- [Pod Security Standards](https://kubernetes.io/docs/concepts/security/pod-security-standards/)
- [Resource quotas](https://kubernetes.io/docs/concepts/policy/resource-quotas/)
- [Limit ranges](https://kubernetes.io/docs/concepts/policy/limit-range/)
- [Network policies](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Node autoscaling](https://kubernetes.io/docs/concepts/cluster-administration/node-autoscaling/)
- [Service accounts](https://kubernetes.io/docs/tasks/configure-pod-container/configure-service-account/)
- [kubectl auth can-i](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)
- [RBAC practices](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)
- [Helm install](https://helm.sh/docs/helm/helm_install/)
- [Helm rollback](https://helm.sh/docs/helm/helm_rollback/)
- [EKS workload identity](https://docs.aws.amazon.com/eks/latest/userguide/service-accounts.html)
- [AKS workload identity](https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview)
- [GKE workload identity](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity)
- [Runner chart defaults](https://gitlab.com/gitlab-org/charts/gitlab-runner/-/raw/main/values.yaml)

---

[← Previous · 016](016-gitlab-runner-architecture-executors-registration-lifecycle.md) · [GitOps index](../README.md) · [Next · 018 →](018-gitlab-cicd-reusable-pipelines-includes-templates-child-pipelines.md)
