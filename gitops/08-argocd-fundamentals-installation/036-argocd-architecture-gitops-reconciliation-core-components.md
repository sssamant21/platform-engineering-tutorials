# Chapter 036 — Argo CD Architecture, GitOps Reconciliation and Core Components

**Part 08 — Argo CD Fundamentals and Installation**  
**Chapter 036 of 100** | **Audience:** SREs, platform engineers, Kubernetes administrators and infrastructure operators  
**Prerequisites:** Kubernetes Chapters 026–030, Helm Chapters 031–035, GitOps/GitLab fundamentals Chapters 001–025.

> **Safety:** This chapter is architecture-first. The offline exercise uses Helm and local files. Labs A–C require an existing authorized installation and use read-only queries. Do not install cluster-wide components, expose the Argo CD API, change RBAC or enable auto-sync in a shared cluster without change approval. Use generic training resources and never place secrets in Git.

## 1. Learning objectives

By the end of this chapter, you will be able to:

1. Explain Argo CD's role as a Kubernetes GitOps continuous-delivery controller.
2. Identify Argo CD's API server, application controller, repository server, Redis and optional identity, notification and ApplicationSet components.
3. Trace desired-state reconciliation from Git through manifest generation to the Kubernetes API.
4. Describe Applications, Projects, sources, destinations, health, sync and drift.
5. Distinguish automated sync, self-heal and prune, including their failure modes.
6. Explain how Argo CD renders Helm without creating a conventional Helm CLI release.
7. Design four namespace-scoped environments within one Kubernetes cluster.
8. Identify security, high-availability, scaling and recovery considerations.
9. Inspect an existing Argo CD deployment using safe, read-only commands.
10. Produce SRE acceptance evidence and a troubleshooting decision tree.

## 2. Why Argo CD exists

Traditional deployment pipelines often push manifests directly into clusters using privileged CI credentials. This increases credential exposure, obscures drift and can make recovery dependent on an external job.

Argo CD implements a **pull-oriented GitOps model**: an in-cluster controller observes an approved desired-state source and reconciles Kubernetes resources toward it. Git remains the reviewable source of truth for declarative configuration.

```mermaid
flowchart TD
  CI[GitLab CI] -->|Publish image| R[OCI registry]
  CI -->|Propose digest for review| G[GitOps repository]
  G -->|Read approved revision| RS[Repository server]
  AC[Application controller] -->|Request manifests| RS
  RS -->|Desired objects| AC
  AC -->|Sync when authorized| K[Kubernetes API]
  K -->|Observed state| AC
  K --> W[Workloads]
  R -->|Kubelet pulls image| W
  W --> S[Service metrics and SLOs]
```

GitLab CI **does not need unrestricted production kubeconfig** merely to promote an application. A reviewed GitOps merge updates the desired state; Argo CD performs deployment using its configured Kubernetes authorization.

## 3. Our enterprise reference environment

The tutorial uses **one Kubernetes cluster** with four application namespaces:

| Environment | Namespace | Argo CD Application | Typical promotion |
| --- | --- | --- | --- |
| Development | `demo-dev` | `demo-app-dev` | Manual in this lab, automation optional |
| Test | `demo-test` | `demo-app-test` | Approved validation gate |
| Staging | `demo-staging` | `demo-app-staging` | Reviewed promotion |
| Production | `demo-prod` | `demo-app-prod` | Protected approval/change window |

Argo CD control-plane components run in an authorized platform namespace, commonly `argocd`. The four application namespaces remain distinct from the Argo CD control plane.

The same approved Helm chart and verified image digest are promoted through the environments; environment-specific nonsecret values differ. During an in-progress promotion, different namespaces may temporarily run different approved digests.

**Boundary:** Namespaces share the same cluster API, networking foundations and often nodes. For high-criticality production systems, separate clusters/accounts may be required.

## 4. Argo CD core components

| Component | Function | Operational concern |
| --- | --- | --- |
| `argocd-server` | API, UI and CLI endpoints; authentication-facing interface | TLS, SSO, RBAC, availability |
| `argocd-application-controller` | Watches Applications, compares state and orchestrates sync | Reconciliation backlog, API load, sharding |
| `argocd-repo-server` | Fetches sources and generates manifests (Helm/Kustomize/etc.) | Repository credentials, plugins, CPU/memory |
| `argocd-redis` | Caching and performance support | Availability and resource pressure |
| `argocd-dex-server` (optional) | Identity connector when Dex is used | SSO configuration and availability |
| `argocd-applicationset-controller` | Generates Applications from configured generators | Unintended fan-out and scope |
| `argocd-notifications-controller` (optional) | Event-driven notifications | Token management and alert fatigue |
| CRDs | Application, AppProject and ApplicationSet API types | Cluster-scoped installation governance |

The exact deployment topology, component names and optional services depend on the installed Argo CD release and installation method. Verify live objects rather than assuming every component exists.

## 5. Application reconciliation lifecycle

1. A merge changes a tracked branch. Polling or a configured webhook triggers refresh. A pinned commit stays fixed until its reference changes.
2. The application controller requests rendered manifests for the resolved revision from repo-server. Cached results may be reused.
3. The controller compares desired resources with observed cluster state and reports sync status. Refresh alone does not apply a change.
4. A manual request or eligible automated sync initiates an operation. Project rules, sync windows, Kubernetes permissions and admission can constrain it.
5. Kubernetes controllers reconcile workloads. Argo CD assesses resource health independently of the sync operation. Check endpoint readiness and user traffic separately.

**Sync status and health are separate:**
- **Synced:** Live resources match the desired state according to Argo CD comparison.
- **OutOfSync:** A meaningful difference exists.
- **Unknown sync status:** Comparison could not establish agreement. Check Application conditions and rendering errors first.
- **Healthy:** Resource health assessment considers the workload healthy.
- **Degraded / Progressing / Missing / Suspended / Unknown:** Other health conditions requiring interpretation.

An Application can be **Synced but Degraded**. Likewise, a resource can be Healthy while the Application is OutOfSync. Neither state alone proves user-facing SLOs are met.

## 6. Application, AppProject and ApplicationSet

**Application:** A declarative request describing source, rendering options, destination and synchronization behavior.

**AppProject:** A policy boundary for permitted repositories, destinations, resource kinds and project roles. Use Projects to prevent an application team from targeting unauthorized namespaces or cluster-scoped resources.

**ApplicationSet:** A custom resource whose controller generates multiple Applications from approved templates and generators. Useful for fleet management, but mistakes can create or modify many Applications simultaneously.

Use distinct Projects or tightly scoped project rules as needed for application/team separation. A Project is not a replacement for Kubernetes RBAC, admission policy or cluster isolation.

## 7. Example Argo CD Application (design only)

An AppProject resource allowlist checks groups and kinds. The local test separately verifies the lab API versions, object names, Service settings and selectors. Use admission policy for field restrictions in the cluster.

`apps/demo-app-dev.yaml` in the example GitOps repository. This example assumes a protected training branch. The schema examples target Argo CD v3.6.7. Check your installed CRDs before adapting them. Record the resolved Git revision. Pre-create the namespace and authorize the Project separately before any future deployment.

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: demo-app-dev
  namespace: argocd
spec:
  project: demo-platform
  source:
    repoURL: https://gitlab.example.com/platform/demo-gitops.git
    targetRevision: main
    path: charts/demo-app
    helm:
      valueFiles:
        - ../../environments/dev/values.yaml
  destination:
    server: https://kubernetes.default.svc
    namespace: demo-dev
```

Helm resolves this values file relative to `charts/demo-app`. Going up twice reaches the repository root. The resulting path stays inside the same Git checkout. Reject missing files, escapes outside the checkout and unsafe symlinks. Keep missing-file handling strict. Use multiple sources for a values file in a separate repository.

Omitting automated sync leaves this Application manual. Namespace creation is also off by default. The source URL is a placeholder. No approval or deployment is implied.

## 8. Offline lab — Trace the four Applications

Use the assembled [Chapter 033](../07-enterprise-helm-chart-engineering/033-helm-dependencies-oci-registries-chart-packaging-supply-chain-security.md) checkout with the following layout. Save section 7 and section 9 under the indicated paths. Use Python 3.10 or newer. Install PyYAML in your isolated Python environment and use either Helm version from Part 07.

```text
demo-gitops/
├── charts/
│   ├── demo-app/          # Chart.yaml, Chart.lock, values, schema, templates
│   └── platform-common/   # local library chart
├── environments/          # dev, test, staging and prod each have values.yaml
├── apps/demo-app-dev.yaml
└── projects/demo-platform.yaml
```

Argo CD defaults the Helm release name to the Application name. Here `demo-app-dev` produces `demo-app-dev-demo-app`. Part 07 used `demo-dev` and expected `demo-dev-demo-app`. Treat this as a fresh design. Do not rename an existing release in place. Overriding the release name can break selectors when the tracking label is `app.kubernetes.io/instance`.

In a fresh working copy, rebuild the reviewed library before local rendering. For repo-server, ensure the dependency is available under its repository access restrictions. A reviewed vendored dependency is an option. A local build does not establish what the server can fetch.

```bash
set -eu
test -s charts/demo-app/Chart.lock
helm dependency build charts/demo-app --skip-refresh
helm lint charts/demo-app --strict
python tests/trace-apps.py
```

Create `tests/` if needed. Save the following as `tests/trace-apps.py` before running the commands. It derives three additional candidates in memory. It checks the literal rules in section 9 only. It cannot evaluate wildcard policy, RBAC or admission.

```python
from copy import deepcopy
from pathlib import Path
import subprocess
import yaml

class UniqueLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        mapping = super().construct_mapping(node, deep=deep)
        if len(mapping) != len(node.value):
            raise ValueError("duplicate YAML key")
        return mapping

root = Path.cwd().resolve()
def read(path):
    return yaml.load((root / path).read_text(encoding="utf-8"), Loader=UniqueLoader)

def check(ok, message):
    if not ok:
        raise SystemExit(message)

base = read("apps/demo-app-dev.yaml")
project = read("projects/demo-platform.yaml")
rules = project["spec"]
api = "argoproj.io/v1alpha1"
check(base["kind"] == "Application" and project["kind"] == "AppProject"
      and base["apiVersion"] == project["apiVersion"] == api, "resource identity")
check(set(base) == set(project) == {"kind", "apiVersion", "metadata", "spec"}
      and set(base["metadata"]) == {"name", "namespace"}
      and project["metadata"] == {"name": "demo-platform", "namespace": "argocd"},
      "unexpected metadata or operation")
check(set(rules) == {"description", "sourceRepos", "destinations",
                     "clusterResourceWhitelist", "namespaceResourceWhitelist"},
      "unexpected project settings")
check(set(base["spec"]) == {"project", "source", "destination"}
      and set(base["spec"]["source"]) == {"repoURL", "targetRevision", "path", "helm"},
      "unexpected Application options")
check(base["metadata"]["namespace"] == project["metadata"]["namespace"] == "argocd",
      "control-plane namespace")
check(rules["clusterResourceWhitelist"] == [], "cluster scope")
allowed = {(r["group"], r["kind"]) for r in rules["namespaceResourceWhitelist"]}
envs = ("dev", "test", "staging", "prod")
expected_kinds = {("", "Service"), ("", "ConfigMap"), ("", "ServiceAccount"),
                  ("apps", "Deployment"), ("autoscaling", "HorizontalPodAutoscaler"),
                  ("policy", "PodDisruptionBudget")}
check(allowed == expected_kinds and len(rules["namespaceResourceWhitelist"]) == len(allowed), "resource outside baseline")
check(rules["sourceRepos"] == ["https://gitlab.example.com/platform/demo-gitops.git"]
      and len(rules["destinations"]) == len(envs), "project mismatch")
for env in envs:
    app = deepcopy(base)
    spec = app["spec"]
    source = spec["source"]
    ns, release = "demo-" + env, "demo-app-" + env
    if env != "dev":
        app["metadata"]["name"] = release
        spec["destination"]["namespace"] = ns
        source["helm"]["valueFiles"] = [f"../../environments/{env}/values.yaml"]
    check(app["metadata"]["name"] == release and spec["destination"] ==
          {"server": "https://kubernetes.default.svc", "namespace": ns}, "identity")
    check(spec["project"] == project["metadata"]["name"] and
          source["repoURL"] in rules["sourceRepos"] and
          spec["destination"] in rules["destinations"], "project mismatch")
    check("automated" not in spec.get("syncPolicy", {}), "manual sync required")
    check(source["path"] == "charts/demo-app" and source["targetRevision"] == "main",
          "unexpected source")
    check(source["helm"] == {"valueFiles": [f"../../environments/{env}/values.yaml"]},
          "unexpected Helm inputs")
    chart = (root / source["path"]).resolve(strict=True)
    values = (chart / source["helm"]["valueFiles"][0]).resolve(strict=True)
    check(chart.is_relative_to(root) and values.is_relative_to(root), "path escape")
    result = subprocess.run(["helm", "template", release, str(chart), "--namespace", ns,
                             "--include-crds", "-f", str(values)], check=True,
                            text=True, capture_output=True)
    objects = [o for o in yaml.load_all(result.stdout, Loader=UniqueLoader) if o is not None]
    expected = {"Service", "Deployment", "ConfigMap", "ServiceAccount"}
    if env in ("staging", "prod"):
        expected.update({"HorizontalPodAutoscaler", "PodDisruptionBudget"})
    by_kind = {o["kind"]: o for o in objects}
    versions = dict(Service="v1", ServiceAccount="v1", ConfigMap="v1", Deployment="apps/v1",
                    HorizontalPodAutoscaler="autoscaling/v2", PodDisruptionBudget="policy/v1")
    check(len(objects) == len(expected) and by_kind.keys() == expected, "inventory")
    for obj in objects:
        group = obj["apiVersion"].rpartition("/")[0]
        expected_name = release + "-demo-app" + ("-config" if obj["kind"] == "ConfigMap" else "")
        check(obj["apiVersion"] == versions[obj["kind"]] and obj["metadata"]["name"] == expected_name,
              "unexpected API version or object name")
        check((group, obj["kind"]) in allowed and obj["metadata"]["namespace"] == ns,
              "resource outside baseline")
    check(set(by_kind["Service"]["spec"]) == {"type", "selector", "ports"} and
          by_kind["Service"]["spec"]["type"] == "ClusterIP", "unexpected Service exposure")
    dep = by_kind["Deployment"]
    labels = dep["spec"]["selector"]["matchLabels"]
    check(dep["metadata"]["name"] == release + "-demo-app" and
          labels == {"app.kubernetes.io/instance": release, "app.kubernetes.io/name": "demo-app"} and
          labels == by_kind["Service"]["spec"]["selector"] ==
          dep["spec"]["template"]["metadata"]["labels"], "selector drift")
    check(by_kind["ConfigMap"]["data"]["APP_ENV"] == env, "wrong overlay")
    print(release, ns, values.relative_to(root), len(objects))
```

Record the resolved values paths, identities and resource counts. Expect four objects each for Dev and Test, six each for Staging and Production. The offline chart may use the synthetic digest. Mark sync, health, runtime image trust and actual cluster access as untested. A chart-local alternative such as `env/dev-values.yaml` requires moving the file under the chart and changing the reference. Files inside the chart may be packaged with it.

## 9. AppProject least-privilege design

Illustrative `projects/demo-platform.yaml`:

```yaml
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: demo-platform
  namespace: argocd
spec:
  description: Approved demo applications in a single training cluster
  sourceRepos:
    - https://gitlab.example.com/platform/demo-gitops.git
  destinations:
    - server: https://kubernetes.default.svc
      namespace: demo-dev
    - server: https://kubernetes.default.svc
      namespace: demo-test
    - server: https://kubernetes.default.svc
      namespace: demo-staging
    - server: https://kubernetes.default.svc
      namespace: demo-prod
  clusterResourceWhitelist: []
  namespaceResourceWhitelist:
    - {group: "", kind: Service}
    - {group: "", kind: ServiceAccount}
    - {group: "", kind: ConfigMap}
    - {group: apps, kind: Deployment}
    - {group: autoscaling, kind: HorizontalPodAutoscaler}
    - {group: policy, kind: PodDisruptionBudget}
```

The empty cluster allowlist excludes cluster-scoped resources. The namespaced allowlist covers the baseline. Enabling NetworkPolicy requires a separate review and an explicit `networking.k8s.io` entry. Depending on the release, child Pods and ReplicaSets can be hidden in the resource tree. Inspect them with authorized Kubernetes reads. Avoid broadening deployment privileges solely for visibility.

All four destinations are available to this Project. Restrict who can create, edit and sync Applications. Use a separate production Project when the same source and destination permissions should not span environments. Never grant application teams deployment access to the Argo CD namespace.

**Governance warning:** Project policies restrict what Argo CD will sync, but do not by themselves reduce the controller's underlying Kubernetes credentials. Restrict cluster permissions, use namespace-scoped installations where appropriate, and enforce admission controls. Review whether the intended chart needs any namespaced RBAC before blocking it.

## 10. Manual, automated, self-heal and prune

A manually synchronized Application requires an authorized sync action when desired state changes.

Optional fragment under `spec` for installations supporting the `enabled` field. Keep this out of the manual lab.

```yaml
syncPolicy:
  automated:
    enabled: true
    allowEmpty: false
    prune: false
    selfHeal: false
```

Important distinctions:

- **Automated sync:** Attempts synchronization when eligible desired state is OutOfSync.
- **Self-heal:** Allows automated correction of certain live-state drift.
- **Prune:** Deletes managed resources no longer present in desired state.
- **Allow empty:** Controls behavior when desired resources become empty under automated prune.

With this API, an omitted or null `enabled` inside an existing `automated` block enables automation. Explicit `false` disables it. Change the generating template for an ApplicationSet-managed Application. A failed sync is not automatically retried indefinitely for the same revision and parameters. Inspect retry policy and operation history. Disabling self-heal does not preserve a manual change through subsequent syncs. An Application rollback is unavailable while automated sync is enabled. Use a reviewed Git revert and confirm that it is synchronized.

Never enable pruning in a shared environment without reviewing deletion blast radius, ownership, finalizers and data-retention consequences. Self-heal can overwrite emergency live changes; use an explicit break-glass procedure that reconciles Git afterward.

## 11. Helm integration and release ownership

Argo CD uses Helm to **render manifests** and then applies/reconciles those resources. It generally does not create a conventional Helm CLI release record.

Consequences:
- `helm list` may show no release for an Argo CD-managed Helm chart.
- `helm history` is not the authoritative application history.
- `helm rollback` is not the standard recovery method.
- Git commit history, chart version, OCI artifact and Application sync history provide release evidence.
- Rollback should normally revert the approved GitOps desired-state change.

Never let both Argo CD and an independent Helm release own the same Deployment, Service or ConfigMap.

## 12. Lab A — Inspect an existing Argo CD installation (read-only)

Use one dedicated Bash session for sections 12–14. Check the endpoint against the approved inventory first. Run optional queries individually if authorized. If a query fails, stop and record the limitation.

```bash
set -eu
read -r -p "Approved Kubernetes context: " ctx
kubectl --context="${ctx:?}" config view --minify -o jsonpath='{.clusters[0].cluster.server}{"\n"}'
read -r -p "Retype context after checking the API endpoint: " verified
[[ "$ctx" == "$verified" ]] || exit 1
readonly ctx
inspect_kube() { kubectl --context="$ctx" "$@"; }
inspect_kube get deployments,statefulsets,services -n argocd
inspect_kube get pods -n argocd -o wide
inspect_kube get applications.argoproj.io -n argocd
inspect_kube get appprojects.argoproj.io -n argocd
inspect_kube get applicationsets.argoproj.io -n argocd
```

Some commands may be denied by RBAC or unavailable if optional CRDs are not installed. Record the limitation; do not elevate privileges simply to complete the lab.

If the Argo CD CLI is already installed and access is authorized:

```bash
argocd version --client
read -r -p "Verified Argo CD CLI context: " argo_ctx
argocd app list --argocd-context "${argo_ctx:?}" --project demo-platform -o name
```

The Argo CD CLI context is separate from kubectl. Verify the server independently before the query. Do not request or display admin credentials in terminal logs or tickets.

## 13. Lab B — Trace a single Application

Select a **nonproduction Application** that you are authorized to inspect.

```bash
inspect_kube get applications.argoproj.io demo-app-dev -n argocd \
  -o custom-columns='PROJECT:.spec.project,REV:.spec.source.targetRevision,PATH:.spec.source.path,DEST:.spec.destination.namespace,COMMIT:.status.sync.revision,SYNC:.status.sync.status,HEALTH:.status.health.status,OP:.status.operationState.phase,CONDITIONS:.status.conditions[*].type'
inspect_kube get deployments,services -n demo-dev -l app.kubernetes.io/instance=demo-app-dev
inspect_kube get endpointslices.discovery.k8s.io -n demo-dev \
  -l kubernetes.io/service-name=demo-app-dev-demo-app
```

Confirm source and destination against the approved specification before querying workloads. Review sensitive fields only in the authorized console. For multiple sources check each resolved revision. If labels differ, inspect the configured resource tracking method.

Check the following items.

1. `spec.source.repoURL`, `targetRevision` and chart path.
2. `spec.destination.server` and namespace.
3. `spec.project` and Project source/destination restrictions.
4. `status.sync.status`, `status.health.status`, conditions and operation state.
5. Application history and resource ownership labels/annotations.
6. Kubernetes resource readiness and Service endpoints.

Do not assume `demo-app-dev` exists in your cluster. If absent, use an existing approved Application or complete the offline architecture exercise.

## 14. Lab C — Read-only controller diagnostics

With approved permissions:

```bash
inspect_kube get pods -n argocd
inspect_kube get events -n argocd --sort-by=.metadata.creationTimestamp -o custom-columns=TYPE:.type,OBJECT:.involvedObject.name,REASON:.reason
inspect_kube logs -n argocd deployment/argocd-repo-server --tail=100
inspect_kube logs -n argocd statefulset/argocd-application-controller --tail=100
```

The controller may be a Deployment or StatefulSet depending on topology. Inspect the live resources first; do not assume the example resource kind is present.

**Security:** Logs can include repository URLs, metadata or accidentally exposed values. Redact before sharing.

## 15. Reconciliation failure matrix

| Failure | Symptom | Likely layer | First checks |
| --- | --- | --- | --- |
| Git repository unavailable | Comparison/render error | Repo-server/network | Git URL, DNS, proxy, auth |
| Expired Git credentials | Repository authentication error | Repo-server/secrets | Token expiry and scopes |
| Invalid Helm values | Manifest generation error | Helm/render | Chart lint and values schema |
| Missing chart dependency | Render failure | Repo-server/dependency | Chart.lock and registry |
| Unauthorized namespace | Sync denied | Project/RBAC | AppProject destination, Kubernetes auth |
| Kubernetes admission rejection | Sync failure | API/admission | Events, webhook, policy |
| ImagePullBackOff | Degraded Pods | Registry/runtime | Image digest, pull secret, network |
| Readiness failure | Progressing/Degraded | Application/runtime | Probes, logs, resources |
| Prune unexpectedly deletes object | Missing resource | Sync policy/ownership | Git diff, prune settings |
| Self-heal overwrites hotfix | Repeated live drift correction | GitOps ownership | Git desired state and sync policy |
| Repo-server overload | Slow manifest generation | Control-plane capacity | CPU/memory, queue, repo size |
| Application controller backlog | Delayed reconciliation | Controller/API capacity | Metrics, API throttling, sharding |

Always distinguish **manifest generation**, **authorization/admission**, **Kubernetes rollout** and **application SLO** failures.

## 16. Security architecture

Minimum enterprise controls:

- SSO/OIDC integration and least-privilege Argo CD RBAC.
- Scoped AppProjects with approved repositories and destinations.
- Restricted Kubernetes service account permissions.
- Protected GitLab branches, CODEOWNERS and MR approvals.
- Registry digest pinning and signature/provenance verification.
- Encrypted transport to Git and registries.
- Secret injection through approved external secret management, not plaintext Git.
- Admission controls for privileged workloads and cluster-scoped resources.
- Audit logs and controlled break-glass procedures.
- Explicit governance for custom config-management plugins and repository plugins.

**Threat model:** A compromised GitOps repository, Argo CD admin session, repository credential or repo-server plugin can lead to unauthorized Kubernetes changes. Defense-in-depth must operate across Git, CI, registry, Argo CD and Kubernetes.

## 17. Availability and scaling architecture

Argo CD control-plane availability affects deployment and reconciliation, but an existing Kubernetes application can continue serving while Argo CD is unavailable.

Consider:
- Multiple API-server replicas behind a reliable Service.
- Repository-server scaling and cache behavior.
- Application-controller capacity and reconciliation queues. Standard cluster sharding distributes clusters. Four namespaces in one cluster do not imply four controller shards.
- Redis availability and memory pressure.
- Kubernetes API server throttling.
- Repository size and manifest-generation time.
- HA topology, disruption budgets and node placement.
- Persistent configuration/credential backup and restore procedures.
- Version compatibility among Argo CD, Kubernetes, Helm and CRDs.

**Do not assume all Argo CD components are stateless or independently scalable.** Follow the installed release's supported HA architecture.

## 18. SRE observability and alerts

Monitor:

| Signal | Purpose |
| --- | --- |
| Application sync status | Detect desired/live drift |
| Application health status | Detect unhealthy resources |
| Reconciliation duration | Detect backlog or slowness |
| Manifest generation errors | Detect repo/Helm/plugin failures |
| Controller queue and API errors | Detect scaling issues |
| Repo-server CPU/memory | Capacity and OOM prevention |
| Git/registry authentication failures | Credential and access incidents |
| Unexpected prune events | Destructive-change detection |
| Argo CD component availability | Control-plane health |
| Application HTTP 5xx and latency | User-facing release outcome |

Set alert thresholds from measured service objectives. An Argo CD Application being Synced is not a substitute for application telemetry.

## 19. Incident runbook — OutOfSync and Degraded

**Scenario:** A GitLab-approved promotion merges successfully, but Argo CD reports OutOfSync and the application becomes Degraded.

1. Pause further promotion, preserve sanitized evidence and confirm the correct cluster, Application, Project and destination namespace.
2. Identify GitOps commit, chart version and verified image digest.
3. Determine whether manifest generation succeeded.
4. Check Project restrictions, Kubernetes RBAC and admission errors.
5. Inspect Deployment status, Pods, events, Service and EndpointSlices.
6. Compare application error-rate/latency against pre-release baselines.
7. Check retained artifacts, migration compatibility and rollback authority.
8. Revert the GitOps change to the last known-good configuration if necessary.
9. Request an authorized sync for manual Applications. Verify Argo CD convergence and restored user-facing SLIs.
10. Document the root cause, blast radius, recovery time and preventive controls.

Do not manually edit Argo CD-managed Deployments as a normal rollback strategy. Authorized emergency actions must be reconciled with Git.

## 20. Operational commands quick reference

Use the verified contexts and helper from section 12. Keep output local.

```bash
inspect_kube get pods,deployments,statefulsets,services -n argocd
inspect_kube get deployment,pods,svc -n demo-dev -l app.kubernetes.io/instance=demo-app-dev
inspect_kube get endpointslices.discovery.k8s.io -n demo-dev \
  -l kubernetes.io/service-name=demo-app-dev-demo-app
argocd app history demo-app-dev --argocd-context "${argo_ctx:?}"
```

For an OutOfSync Application, check whether comparison succeeded and which revision is pending. For a failed operation, check Project, permissions and admission. For a Synced but Degraded Application, prioritize workload events and endpoints. If both indicators look good but users report errors, follow the request path and check dependencies.

## 21. Cloud considerations: EKS, AKS and GKE

| Area | Amazon EKS | Azure AKS | Google GKE |
| --- | --- | --- | --- |
| Identity | IRSA / EKS Pod Identity where supported | Microsoft Entra Workload ID | Workload Identity Federation for GKE |
| Registry | ECR or approved OCI registry | ACR or approved OCI registry | Artifact Registry or approved OCI registry |
| Ingress | AWS Load Balancer Controller or other approved controller | AKS-supported ingress/gateway integration | GKE-supported ingress/gateway integration |
| Secrets | AWS Secrets Manager and approved controllers | Azure Key Vault and approved controllers | Secret Manager and approved controllers |
| Metrics | Prometheus/managed metrics integration | Azure Monitor/Prometheus integration | Cloud Monitoring/Prometheus integration |
| Control plane | EKS-managed Kubernetes API | AKS-managed Kubernetes API | GKE-managed Kubernetes API |

Choose provider-specific identity, CNI, ingress and secret patterns deliberately. They are not interchangeable simply because the GitOps manifests look similar.

## 22. Acceptance checklist

- [ ] Explain all core Argo CD components and their responsibilities.
- [ ] Distinguish Application sync status from resource health and SLOs.
- [ ] Explain AppProject restrictions and underlying Kubernetes RBAC.
- [ ] Describe manual sync, automated sync, self-heal and prune.
- [ ] Explain Helm rendering vs Helm CLI release ownership.
- [ ] Design four namespace-scoped Applications in one cluster.
- [ ] Validate the correct Helm values-file path strategy.
- [ ] Inspect an existing Argo CD deployment or document the read-only limitation.
- [ ] Trace one Application from source to destination.
- [ ] Review security, HA, observability and disaster recovery risks.
- [ ] Demonstrate an OutOfSync/Degraded incident triage plan.
- [ ] Document GitOps rollback and acceptance evidence.

## 23. Evidence worksheet

```text
CHAPTER 036 — ARGO CD ARCHITECTURE
Date:
Reviewer:
Cluster/context:
Argo CD version (if installed):
Control-plane namespace:
API server:
Application controller:
Repository server:
Redis:
ApplicationSet controller:
SSO/RBAC integration:
AppProject and allowed destinations:
Application source repo/revision/path:
Destination namespace:
Sync status:
Health status:
Helm chart and values path:
Verified image digest:
Controller/repo-server diagnostics:
Security and HA risks:
GitOps rollback commit:
SLO baseline:
Final decision:
Open risks/owners:
```

## 24. Knowledge checks

1. What is the difference between GitLab CI's role and Argo CD's role?
2. Which component renders Helm manifests?
3. Which component compares desired and live Kubernetes resources?
4. Can an Application be Synced but Degraded? Why?
5. Why are AppProjects not sufficient as the only Kubernetes security boundary?
6. What are the risks of automated prune and self-heal?
7. Why does `helm list` not necessarily show an Argo CD-managed Helm deployment?
8. Why can applications remain available during an Argo CD outage?
9. How would you troubleshoot an Application stuck OutOfSync?
10. Why do production-critical environments sometimes need separate clusters?

## 25. Completion and next chapter

**Pass:** You can trace the full Argo CD reconciliation path, identify control-plane components and security boundaries, explain Helm ownership, and produce a read-only architecture and incident-response assessment.

## Official references

- [Service exposure and selectors](https://kubernetes.io/docs/concepts/services-networking/service/)

- [Application CRD v3.6.7](https://github.com/argoproj/argo-cd/blob/v3.6.7/manifests/crds/application-crd.yaml)
- [AppProject CRD v3.6.7](https://github.com/argoproj/argo-cd/blob/v3.6.7/manifests/crds/appproject-crd.yaml)
- [Application list command](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_app_list/)

- [Architecture](https://argo-cd.readthedocs.io/en/stable/operator-manual/architecture/)
- [Helm integration](https://argo-cd.readthedocs.io/en/stable/user-guide/helm/)
- [Projects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [Automated sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Resource health](https://argo-cd.readthedocs.io/en/stable/operator-manual/health/)
- [High availability](https://argo-cd.readthedocs.io/en/stable/operator-manual/high_availability/)
- [Application specification](https://argo-cd.readthedocs.io/en/stable/user-guide/application-specification/)
- [Sync options](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-options/)
- [Application history](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_app_history/)

---

[← Previous · 035](../07-enterprise-helm-chart-engineering/035-enterprise-helm-chart-engineering-security-release-operations-capstone.md) · [GitOps index](../README.md) · [Next · 037 →](037-argocd-installation-namespaces-rbac-initial-configuration.md)
