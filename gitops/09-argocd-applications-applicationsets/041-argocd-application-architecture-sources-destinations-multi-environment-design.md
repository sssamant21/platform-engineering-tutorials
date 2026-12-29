# Chapter 041 — Argo CD Application Architecture, Sources, Destinations and Multi-Environment Design

**Part 09 — Argo CD Applications and ApplicationSets** | **Chapter 041 of 100**  
**Audience:** SREs, platform engineers, Kubernetes administrators  
**Prerequisites:** Chapters 036–040, Helm Part 07, GitLab CI/CD foundations  
**Lab environment:** One Kubernetes cluster with namespaces `demo-dev`, `demo-test`, `demo-staging`, `demo-prod`; Argo CD control plane in `argocd`.

> **Safety:** Run write exercises only in an approved disposable cluster or namespace. Keep production Applications manual-sync, with pruning and self-heal disabled until formally approved. Example GitLab URLs and image digests are placeholders. Never commit credentials or use customer-specific application names.

## 1. Objectives

By the end, you can:

1. Model Argo CD Applications as source-to-destination declarations.
2. Explain the differences among Application, AppProject and ApplicationSet.
3. Select Git, Helm repository, OCI and Kustomize sources appropriately.
4. Design four environments with explicit promotion gates in a single Kubernetes cluster.
5. Use chart-relative Helm values overlays and immutable image digests.
6. Explain single-source and multiple-source Application constraints.
7. Define AppProject source/destination/resource restrictions.
8. Avoid application ownership collisions, uncontrolled pruning and dangerous deletion.
9. Validate Applications offline and in an authorized cluster.
10. Diagnose source, destination, render and reconciliation failures.

## 2. Enterprise architecture

```mermaid
flowchart TD
  CI[GitLab CI] -->|Publish signed image| R[OCI registry]
  CI -->|Propose digest| G[Reviewed GitOps repository]
  G -->|Chart and overlays| RS[Argo CD repo-server]
  RS -->|Desired resources| C[Application controller]
  C -->|Authorized sync| K[Kubernetes API]
  K --> D[demo-dev]
  K --> T[demo-test]
  K --> S[demo-staging]
  K --> P[demo-prod]
```

The four environments use separate namespaces in one cluster. Kubelets pull the referenced application image when starting Pods. Their Application objects live in the Argo CD control-plane namespace and point to distinct destination namespaces. Production may need independent cluster isolation when required by risk and compliance.

## 3. Argo CD object model

| Object | Purpose | Typical owner |
| --- | --- | --- |
| `Application` | Defines desired source, destination, project and sync policy | Application/platform team |
| `AppProject` | Restricts allowed repositories, destinations, resource kinds and roles | Platform security team |
| `ApplicationSet` | Generates Applications from generators/templates | Platform automation team |
| `Secret` (repository) | Provides Git/registry access | Approved secret controller |
| Kubernetes workloads | Live resources reconciled by Application controller | Argo CD under authorized RBAC |

The ApplicationSet controller uses generators and templates to maintain Application objects. The application controller reconciles their workloads. Keep a single owner for each Application when adopting ApplicationSets.

## 4. Application specification anatomy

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

Important fields:

- `metadata.name`: unique Application name in the Argo CD namespace.
- `spec.project` names the AppProject. Explicitly select the restricted training Project.
- `spec.source.repoURL`: repository containing desired configuration.
- `spec.source.targetRevision`: branch, tag or commit (or chart version for a chart source).
- `spec.source.path`: path for a Git directory/chart.
- `spec.source.helm.valueFiles`: chart-relative values files for a single-source Git chart.
- `spec.destination.server` identifies the registered cluster. Use either `server` or the registered cluster `name`.
- `spec.destination.namespace` supplies a default for namespaced manifests that omit their namespace. An explicit `metadata.namespace` remains in effect. Check every rendered object.
- `spec.syncPolicy` controls synchronization. Omitting it here leaves sync manual. Pre-create each namespace through the approved process.

Argo CD can track a branch like `main` to follow reviewed Git changes, while promotion evidence must capture the exact resolved commit. A shared chart change on `main` affects all four desired states. Manual sync controls when changes are applied. For independent chart promotion, reference an immutable revision per environment and update the corresponding validation policy.

## 5. Source types and selection

| Source type | Typical configuration | Operational consideration |
| --- | --- | --- |
| Git directory of YAML | `repoURL`, `targetRevision`, `path` | No templating unless configured |
| Git-hosted Helm chart | Git URL + chart directory `path` | Values files resolve against chart path |
| Helm chart repository | Repository URL + `chart` + chart version | Verify chart provenance and pin version |
| OCI Helm chart | OCI-capable chart source | Registry credentials and version/digest policy |
| Kustomize | Git path with `kustomization.yaml` | Overlay drift and patch order |
| Multiple sources | `spec.sources` array | Cross-repo values and collision risks |

For Helm repositories use `chart` and pin a chart version in `targetRevision`. For a chart in Git use `path` and a Git revision. The chart's `appVersion` is informational. Verify the actual workload image separately.

Argo CD v3.6.7 supports two OCI patterns. Choose the syntax matching the repository registration.

- **Helm OCI repository.** Register the repository as Helm with OCI enabled. Use `repoURL: registry.example.com/platform/charts`, `chart: demo-app` and `targetRevision: 0.1.0`.
- **Native OCI source.** Use `repoURL: oci://registry.example.com/platform/charts/demo-app`, `path: .` and the approved tag or manifest digest in `targetRevision`. Check layer count and accepted media types. An extra provenance layer can make a signed Helm artifact unsuitable for a native single-layer source.

Both alternatives need separate Project approval and repository access.

## 6. Recommended GitOps repository layout

```text
demo-gitops/
├── charts/
│   ├── demo-app/          # Chart.yaml, Chart.lock, values, schema and templates
│   └── platform-common/   # local library dependency
├── environments/
│   ├── dev/values.yaml
│   ├── test/values.yaml
│   ├── staging/values.yaml
│   └── prod/values.yaml
├── projects/demo-platform.yaml
├── apps/                  # four demo-app-ENV.yaml definitions
├── tests/                 # Chapter 040 preflight and ownership check below
└── docs/
    ├── promotion-policy.md
    └── recovery-runbook.md
```

Use the completed [Chapter 040](../08-argocd-fundamentals-installation/040-argocd-installation-application-operations-recovery-capstone.md) working copy. The single-source paths resolve from `charts/demo-app` to files inside the same Git checkout. Local shell commands run from the repository root.

## 7. Values overlays and immutable images

Keep the complete Part 07 defaults and schema. The existing synthetic image is for offline work. For promotion merge both `image.repository` and `image.digest` into each approved environment file. A change in shared defaults affects every environment inheriting it. Helm checks digest syntax. Verify the registry, signer and provenance independently before synchronization.

`environments/dev/values.yaml`

```yaml
replicaCount: 2
config:
  appEnv: dev
  featureEnabled: true
  logLevel: debug
autoscaling:
  enabled: false
podDisruptionBudget:
  enabled: false
networkPolicy:
  enabled: false
```

`environments/prod/values.yaml`

```yaml
replicaCount: 3
config:
  appEnv: prod
  featureEnabled: false
  logLevel: warn
autoscaling:
  enabled: true
  minReplicas: 3
  maxReplicas: 8
podDisruptionBudget:
  enabled: true
  minAvailable: 2
```

Test and Staging retain their Chapter 032 overlays. Dev and Test use two fixed replicas. Staging and Production omit Deployment `spec.replicas` because the HPA manages scaling. Their minimum is three and their maxima are six and eight respectively. When HPA is enabled, `replicaCount` is a fallback for fixed scaling. One promotion wave uses the same verified image. Record temporary differences during staged rollout.

## 8. AppProject governance

`projects/demo-platform.yaml`:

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

This Project allows every listed destination for the authorized source. Enforce each environment pairing in CI. This baseline excludes NetworkPolicy and hook Jobs. Require review before extending it. A Project's allowed destinations do not grant permission to the underlying Argo CD controller ServiceAccount. Kubernetes RBAC and admission policies must independently enforce least privilege.

## 9. Four Application manifests

Save section 4 as `apps/demo-app-dev.yaml`. Copy its structure into the other three files. Save each as `apps/NAME.yaml` where NAME is the Application name shown. Change all three fields together.

| Application name | Helm valueFiles entry | Destination namespace |
| --- | --- | --- |
| `demo-app-dev` | `../../environments/dev/values.yaml` | `demo-dev` |
| `demo-app-test` | `../../environments/test/values.yaml` | `demo-test` |
| `demo-app-staging` | `../../environments/staging/values.yaml` | `demo-staging` |
| `demo-app-prod` | `../../environments/prod/values.yaml` | `demo-prod` |

Keep the default Helm release name equal to the Application name. The training chart renders the Dev Deployment as `demo-app-dev-demo-app`. Only Dev is in scope for live exercises.

## 10. Lab A — Offline render and compare

Use Python 3.10+, PyYAML and Helm 3.22 or 4. Run Chapter 040 preflight first. Keep this exact offline repository URL and branch in the fixtures. Review any live substitution independently in every checker. It checks all four saved Application files, the Project, the locked dependency and selectors. Save the following as `tests/ownership.py` to check resource identities across the four renders.

```python
from pathlib import Path
import subprocess
import yaml

def require(ok, reason):
    if not ok:
        raise SystemExit(reason)

class Unique(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep=deep)
        if len(result) != len(node.value):
            raise ValueError("duplicate mapping key")
        return result

versions = dict(Service="v1", ServiceAccount="v1", ConfigMap="v1", Deployment="apps/v1",
                HorizontalPodAutoscaler="autoscaling/v2", PodDisruptionBudget="policy/v1")
owners = {}
for env in ("dev", "test", "staging", "prod"):
    release, ns = "demo-app-" + env, "demo-" + env
    path = Path("apps") / (release + ".yaml")
    require(path.resolve() == Path.cwd() / path, "redirected Application")
    app = yaml.load(path.read_text(encoding="utf-8"), Loader=Unique)
    require(set(app) == {"apiVersion", "kind", "metadata", "spec"} and
            app["apiVersion"] == "argoproj.io/v1alpha1" and app["kind"] == "Application"
            and app["metadata"] == dict(name=release, namespace="argocd"), "identity")
    spec = app["spec"]
    src = spec["source"]
    require(set(spec) == {"source", "project", "destination"} and
            spec["project"] == "demo-platform" and
            set(src) == {"repoURL", "targetRevision", "path", "helm"} and
            src["repoURL"] == "https://gitlab.example.com/platform/demo-gitops.git"
            and src["targetRevision"] == "main", "unexpected source or policy")
    require(app["metadata"]["name"] == release and
            spec["destination"] == dict(server="https://kubernetes.default.svc", namespace=ns),
            "unexpected target")
    require(src["path"] == "charts/demo-app" and
            src["helm"] == {"valueFiles": [f"../../environments/{env}/values.yaml"]},
            "unexpected chart or values")
    chart = Path(src["path"]).resolve(strict=True)
    overlay = (chart / src["helm"]["valueFiles"][0]).resolve(strict=True)
    require(chart == Path.cwd() / "charts/demo-app" and
            overlay == Path.cwd() / "environments" / env / "values.yaml",
            "redirected chart or environment values")
    result = subprocess.run(["helm", "template", release, str(chart), "--namespace", ns,
                             "--include-crds", "-f", str(overlay)],
                            capture_output=True, text=True)
    require(result.returncode == 0, f"{release}: render failed")
    expected = {"Deployment", "Service", "ServiceAccount", "ConfigMap"}
    if env in ("staging", "prod"):
        expected.update({"HorizontalPodAutoscaler", "PodDisruptionBudget"})
    count = 0
    for obj in yaml.load_all(result.stdout, Loader=Unique):
        if obj is None:
            continue
        require(obj["kind"] in expected, "unexpected or repeated kind")
        expected.remove(obj["kind"])
        meta = obj["metadata"]
        suffix = "-config" if obj["kind"] == "ConfigMap" else ""
        require(meta["name"] == release + "-demo-app" + suffix and
                obj["apiVersion"] == versions[obj["kind"]], "unexpected name or API version")
        key = (spec["destination"]["server"], obj["apiVersion"].rpartition("/")[0],
               obj["kind"], meta.get("namespace"), meta["name"])
        if key in owners:
            raise SystemExit(f"duplicate {key} in {owners[key]} and {release}")
        require(meta.get("namespace") == ns, f"{release}: unexpected or missing namespace")
        owners[key] = release
        count += 1
    require(count == (4 if env in ("dev", "test") else 6), "unexpected resource count")
    print(release, ns, count)
```

```bash
bash tests/preflight.sh && python tests/ownership.py
```

Expect 20 identities. For this chart every resource must declare the expected namespace. This fixture requires exact names and API versions. Kubernetes resource identity uses the API group, resource type, namespace and name. An API version change alone does not create a second identity. General-purpose tooling also needs API discovery to identify cluster-scoped kinds and resolve effective namespaces. Neither check sees unmanaged live objects. Inspect the actual image, probes, security context, resource limits, scaling policy and checksum before deployment.

## 11. Lab B — Application validation

Use the verified `lab_kube` helper from [Chapter 038](../08-argocd-fundamentals-installation/038-argocd-cli-ui-authentication-repository-connectivity.md) with authorized inventory access. Inspect existing objects before considering creation.

```bash
lab_kube get namespace argocd demo-dev demo-test demo-staging demo-prod
lab_kube get appprojects.argoproj.io demo-platform -n argocd
lab_kube get applications.argoproj.io demo-app-dev -n argocd --ignore-not-found -o name
```

If the Project is absent, follow the bootstrap process in [Chapter 037](../08-argocd-fundamentals-installation/037-argocd-installation-namespaces-rbac-initial-configuration.md). If the Dev Application already exists, review its owner and configuration and skip creation. Only an authorized bootstrap operator may preview creation of a missing Dev Application after replacing the sample URL consistently.

```bash
lab_kube create --dry-run=server --validate=strict -n argocd -f apps/demo-app-dev.yaml
```

Server dry run exercises API validation and admission. It does not run the Argo CD reconciliation loop or check Git credentials and chart paths.

## 12. Lab C — Deploy Dev through manual sync

Use [Chapter 039](../08-argocd-fundamentals-installation/039-argocd-application-creation-synchronization-health-drift-detection.md) sections 7–10 for the single-source Dev Application. Check the approved SHA and real image digest. Inspect ownership, hook side effects, deletion candidates and the exact diff. Stop if another controller owns the Application, the branch advances during review or the operator lacks permission. Keep prune off.

After the approved sync, record the operation phase and applied revision, comparison revision, sync and health status, ready Pods, Service EndpointSlices and HTTP error rate and latency. Repeat the reviewed Git revert procedure from [Chapter 040](../08-argocd-fundamentals-installation/040-argocd-installation-application-operations-recovery-capstone.md) if recovery is necessary. No live deployment is required for the offline checks.

## 13. Multi-source Applications

This alternative is for design review only. The baseline Project permits neither of the sources below. Both require independent approval, registration as needed and access from repo-server. Use a separate reviewed Project for this variant. Replace the single `spec.source` with `spec.sources`. Preserve the approved Project and destination fields. The plural field takes precedence when configured.

```yaml
spec:
  sources:
    - repoURL: https://charts.example.com
      chart: demo-app
      targetRevision: 1.2.3
      helm:
        valueFiles:
          - $values/environments/dev/values.yaml
    - repoURL: https://gitlab.example.com/platform/demo-values.git
      targetRevision: main
      ref: values
```

The `$values` prefix must start the entry and correspond to `ref: values`. The remainder is relative to that Git repository's root. The reference source must not specify `chart`. Omitting its `path` keeps it values-only. Adding `path` requests manifest generation there too, while the prefix still resolves from the repository root.

Pin and verify the chart package and capture the resolved values commit independently. A single Git SHA does not identify this pair. The [Chapter 039](../08-argocd-fundamentals-installation/039-argocd-application-creation-synchronization-health-drift-detection.md) single-source guard intentionally rejects this design. Review every source revision and the combined output before any separately authorized deployment.

Use multiple sources sparingly; they are not a substitute for ApplicationSet generators when managing many Applications.

## 14. Ownership and collision prevention

Two Applications should not manage the same Kubernetes resource. Collision risks include:

- Same namespace, kind and name from two Helm charts.
- Shared ConfigMaps or Secrets rendered by multiple Applications.
- One Application prunes an object another depends on.
- Two controllers (Helm CLI and Argo CD) managing the same Deployment.
- Unintended namespace or cluster-scoped resources in a chart.

Within **one multi-source Application**, the last source producing the same group, kind, namespace and name wins. Argo CD emits `RepeatedResourceWarning` and can still sync. Reject unintended overrides during review.

**Between Applications**, `FailOnSharedResource=true` can stop a sync when a resource is already managed by another Argo CD Application. It cannot detect every external writer or prevent duplicate output within a single Application. For an approved variant, add the following under `spec` and update the strict Chapter 039–040 checks through review. Keep the exercise baseline unchanged.

```yaml
syncPolicy:
  syncOptions:
    - FailOnSharedResource=true
```

## 15. Resource tracking and deletion behavior

Argo CD 3.x defaults to annotation tracking using `argocd.argoproj.io/tracking-id`. Check the configured tracking method on upgraded installations. A workload label alone does not establish ownership. Choose a tracking strategy consistent with the installed version and avoid modifying tracking identifiers manually.

Be especially cautious with:

- Application deletion finalizers and cascading deletion.
- `prune` and `allowEmpty` settings.
- Namespace deletion.
- PersistentVolumeClaim retention.
- Shared CRDs and cluster-scoped resources.
- Orphaned resources and false ownership matches.

**Rule:** Do not use an Application deletion as an informal rollback. Revert the GitOps desired state and reconcile safely.

## 16. Sync and health are independent

| Sync | Health | Meaning |
| --- | --- | --- |
| Synced | Healthy | Desired/live agreement and healthy resource assessments |
| Synced | Degraded | Desired configuration applied, workload unhealthy |
| OutOfSync | Healthy | Live drift or pending desired change, workload still healthy |
| OutOfSync | Missing | Resource absent or pending creation |
| Unknown | Unknown | Comparison/health unavailable or indeterminate |

Argo CD health is not an application SLO. Verify HTTP error rate, latency, availability and dependency behavior after any promotion.

## 17. Troubleshooting matrix

| Symptom | Likely cause | First checks |
| --- | --- | --- |
| App cannot load source | Bad Git URL/ref/credentials | repo-server, auth, DNS, TLS |
| Helm render fails | Missing values/dependency/schema | `helm lint`, `helm template` |
| Destination denied | AppProject restrictions | allowed destinations |
| Kubernetes forbidden | Controller RBAC | ServiceAccount bindings |
| OutOfSync forever | Pending manual sync or drift | diff, revision, policy |
| Synced but Degraded | Runtime failure | Pods, probes, image pull, Service |
| Wrong environment config | Incorrect values file | Application source and render |
| Shared resource warning | Ownership collision | tracking and resource names |
| Unexpected deletion candidate | Prune/desired state | diff, finalizers, PVC policy |
| Multi-source values missing | Wrong `$values` path or ref | source refs and repo layout |

Do not grant cluster-admin or disable TLS as a shortcut.

## 18. Failure-injection lab (disposable only)

In a disposable copy, change one input at a time and repeat section 10. Confirm the expected rejection, restore the file and rerun both commands. Test at least three cases.

1. Set Dev's chart path to a nonexistent directory. Expect the saved Application check to reject it.
2. Remove the Dev values file. Expect Helm lint or rendering to fail.
3. Target `demo-prod` from Dev. The Project allows that namespace, but the environment mapping must reject it.
4. In the isolated checkout, duplicate the exact same rendered resource in a test fixture and run the ownership checker separately. Expect a duplicate identity. Never apply the duplicate.
5. Substitute a well-formed but unavailable image digest. Offline syntax checks may pass. Only an approved registry or runtime test establishes availability. Record the limitation if untested.

Capture the failure, root cause, recovery and absence of production impact. Never test pruning by deleting shared resources.

## 19. Incident runbook — Wrong environment values deployed

**Scenario:** A Dev Application unexpectedly renders production-sized replicas and a production-only setting.

1. Stop further promotions and confirm cluster context.
2. Inspect Application `source.path`, `helm.valueFiles`, Git commit and chart version.
3. Render the chart offline with the expected Dev values.
4. Compare Argo CD desired manifests and live resources.
5. Check whether the wrong values were merged or Application configuration was changed.
6. Revert the incorrect GitOps commit through an approved MR.
7. Reconcile Dev and verify expected replicas, endpoints and SLIs.
8. Add CI validation for environment-to-values mapping.
9. Document blast radius, detection, recovery time and preventive controls.

## 20. EKS, AKS and GKE alignment

The Application model is the same across EKS, AKS and GKE. Provider differences affect identity, registry credentials, networking, ingress, storage and admission. This chapter uses a **single cluster at a time**; later chapters cover provider-specific GitOps and multi-cluster fleets.

| Capability | EKS | AKS | GKE |
| --- | --- | --- | --- |
| Workload identity | Pod Identity/IRSA | Entra Workload ID | Workload Identity Federation |
| Image registry | ECR | ACR | Artifact Registry |
| Secrets | AWS Secrets Manager | Azure Key Vault | Google Secret Manager |
| Networking | VPC/CNI | VNet/CNI | VPC/CNI |

## 21. SRE readiness checklist

- [ ] Source and destination model documented.
- [ ] AppProject reviewed for least privilege.
- [ ] Four Applications target separate namespaces in one cluster.
- [ ] Chart-relative values paths validated.
- [ ] Image digest pinning enforced.
- [ ] All environment overlays render offline.
- [ ] Dev Application manually synced in approved lab.
- [ ] Sync, health and application SLIs recorded separately.
- [ ] Multi-source reference behavior understood.
- [ ] Resource ownership collisions prevented.
- [ ] Prune, deletion and PVC retention risks reviewed.
- [ ] Three failure scenarios tested or documented as not tested.
- [ ] GitOps rollback runbook validated.

## 22. Evidence worksheet

```text
CHAPTER 041 — ARGO CD APPLICATION ARCHITECTURE
Date:
Operator/reviewer:
Cluster/context:
GitLab GitOps repository:
Resolved Git commit:
Chart version and package digest if applicable:
Source-by-source revisions and combined manifest review:
Verified image digest:
AppProject:
Allowed source repositories:
Allowed destinations:
Application names:
Namespace mapping:
Values files:
Offline render results:
Dev sync/health:
Deployment readiness:
HTTP error/latency baseline:
Ownership review:
Multi-source compatibility:
Failure tests:
Git revert recovery:
Open risks:
Decision: PASS / NOT READY / NOT TESTED
```

## 23. Knowledge checks

1. How does an Application differ from an AppProject?
2. Why do four namespaces not mean four clusters?
3. How does `targetRevision` differ between Git and a Helm chart repository?
4. Why must chart-relative Helm values paths be validated?
5. When are multiple sources appropriate?
6. What does `ref: values` mean in a multi-source Application?
7. What happens when two Applications own the same Kubernetes object?
8. Why can an Application be Synced but Degraded?
9. Why is Git revert preferred to independent Helm rollback?
10. Which evidence proves a promotion is safe?

## 24. Completion

**Pass:** You can design four namespace-specific Applications, validate their Git/Helm sources and destinations, enforce AppProject restrictions, detect ownership collisions and recover safely through GitOps.

## Official references

- [Kubernetes object identity](https://kubernetes.io/docs/concepts/overview/working-with-objects/names/)

- [Multiple sources](https://argo-cd.readthedocs.io/en/stable/user-guide/multiple_sources/)
- [Application fields](https://argo-cd.readthedocs.io/en/stable/user-guide/application-specification/)
- [Shared resource checks](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-options/)
- [Resource tracking](https://argo-cd.readthedocs.io/en/stable/user-guide/resource_tracking/)
- [Projects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [Helm values and release names](https://argo-cd.readthedocs.io/en/stable/user-guide/helm/)
- [Native OCI sources](https://argo-cd.readthedocs.io/en/stable/user-guide/oci/)
- [Application deletion](https://argo-cd.readthedocs.io/en/stable/user-guide/app_deletion/)
- [Private repositories](https://argo-cd.readthedocs.io/en/stable/user-guide/private-repositories/)

---

[← Previous · 040](../08-argocd-fundamentals-installation/040-argocd-installation-application-operations-recovery-capstone.md) · [GitOps index](../README.md) · [Next · 042 →](042-argocd-applicationsets-generators-templates-automated-application-provisioning.md)
