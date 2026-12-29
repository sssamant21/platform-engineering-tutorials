# Chapter 044 — Argo CD Multi-Source Applications, Helm Values Repositories and ApplicationSet Governance

**Part 09 — Argo CD Applications and ApplicationSets** | **Chapter 044 of 100**  
**Audience:** SRE, infrastructure, security and platform operations engineers  
**Prerequisites:** Chapters 036–043, Helm chart engineering and approved GitLab CI/CD practices  
**Reference topology:** ONE Kubernetes cluster with `demo-dev`, `demo-test`, `demo-staging`, `demo-prod` namespaces; Argo CD control plane in `argocd`.

> **Safety:** Multi-source Applications combine trust from more than one repository. Only use approved chart and values repositories, protected branches, read-only credentials and narrowly scoped AppProjects. Default to manual sync without automated prune or self-heal. Run writes and failure injection only in an authorized disposable environment.

## 1. Objectives

After completing this chapter, you can:

1. Explain the operational purpose of Argo CD `spec.sources`.
2. Separate an approved Helm chart source from environment values stored in GitLab.
3. Use `$values` references correctly and diagnose broken source paths.
4. Distinguish Git `targetRevision` from Helm chart version pinning.
5. Apply source repository allowlists, least-privilege credentials and provenance checks.
6. Generate multi-source Applications with a controlled ApplicationSet List generator.
7. Understand repeated-resource warnings and source precedence.
8. Prevent source drift, unexpected privilege changes and deletion risks.
9. Troubleshoot manifest generation, repo-server failures and source mismatches.
10. Execute a safe GitOps recovery and produce SRE acceptance evidence.

## 2. Why multi-source Applications?

A platform team may publish a versioned, signed Helm chart in an approved registry while application teams maintain environment-specific values in a protected GitLab repository. Argo CD can combine those sources at manifest generation time.

```text
          Approved Helm chart source
           chart: demo-app / version 0.1.0
                       |
                       v
                 Argo CD repo-server
                       ^
                       |
        GitLab environment values repo
       environments/dev/values.yaml
       environments/test/values.yaml
       environments/staging/values.yaml
       environments/prod/values.yaml
                       |
            rendered Kubernetes manifests
                       |
              Application controller
                       |
              Kubernetes API
                       |
                 ONE cluster
         dev / test / staging / prod
```

The chart and values sources are independent inputs. Their versions must be recorded together for reproducibility. The Application controller still manages the deployed Kubernetes resources; Helm CLI does not become a second deployment owner.

## 3. Source types and revision semantics

| Source | Typical `repoURL` | `targetRevision` | Additional field |
| --- | --- | --- | --- |
| Git-hosted chart | GitLab repository URL | Git branch, tag or commit | `path` |
| Helm chart repository | Helm repository URL | Exact chart version | `chart` |
| OCI Helm chart | OCI-supported registry repository | Chart version supported by registry/Argo CD | `chart` |
| Git values repository | GitLab repository URL | Git commit or reviewed branch | `ref` |
| Kustomize directory | GitLab repository URL | Git commit or reviewed branch | `path` |

For production, prefer immutable chart artifacts and capture the exact Git values commit. A mutable branch like `main` can be appropriate for reviewed GitOps reconciliation, but it is not an immutable release identifier.

## 4. Repository layout

Use three sibling directories in a disposable workspace. Keep release definitions separate so a values commit can be recorded after it exists.

- `platform-helm-charts/` contains the reviewed `charts/demo-app/` and its sibling `charts/platform-common/` from Chapter 043. The chart has a local file dependency. Preserve the lock, schema and templates.
- `demo-gitops-values/` contains the four reviewed `environments/<name>/values.yaml` files. Store no plaintext secrets.
- `release/` contains the platform-controlled `argocd/` files shown below. Run commands from this directory.

For offline work, copy the chart tree and overlays from the earlier checkout. The example domains, all-zero Git revision and synthetic image digest are fixtures. Before live use substitute approved URLs, an immutable published package with verified provenance, the exact 40-character values commit and a verified image in the overlays. Update all matching manifests and checks. Use a fresh lab with a separately provisioned Project. Never replace the earlier Project or overlap its Applications.

## 5. Single-source versus multi-source

A single-source Git-hosted chart uses chart-relative values:

```yaml
source:
  repoURL: https://gitlab.example.com/platform/demo-gitops.git
  targetRevision: main
  path: charts/demo-app
  helm:
    valueFiles:
      - ../../environments/dev/values.yaml
```

A multi-source Application can load a chart from a Helm repository and values from a separate Git repository:

```yaml
sources:
  - repoURL: https://charts.example.com
    chart: demo-app
    targetRevision: 0.1.0
    helm:
      valueFiles:
        - $values/environments/dev/values.yaml
  - repoURL: https://gitlab.example.com/platform/demo-gitops-values.git
    targetRevision: '0000000000000000000000000000000000000000'
    ref: values
```

When `sources` is present Argo CD ignores singular `source`. Use only the plural field here. The `$values` prefix must come first and refers to the source with `ref: values`. The remainder of the path is resolved relative to that Git repository's root. A source with `ref` cannot also specify `chart`. Omit `path` to keep this source values-only. Adding `path` enables manifest generation there without moving the `$values` root.

## 6. Full Dev Application example

`argocd/applications/demo-app-dev.yaml`:

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: demo-app-dev
  namespace: argocd
spec:
  project: demo-platform
  sources:
    - repoURL: https://charts.example.com
      chart: demo-app
      targetRevision: 0.1.0
      helm:
        valueFiles:
          - $values/environments/dev/values.yaml
    - repoURL: https://gitlab.example.com/platform/demo-gitops-values.git
      targetRevision: '0000000000000000000000000000000000000000'
      ref: values
  destination:
    server: https://kubernetes.default.svc
    namespace: demo-dev
```

This is the standalone alternative to section 14. The default Helm release name follows the Application name, preserving the Chapter 043 resource identities. It does not enable automated sync, pruning or self-heal. Use `sources`, not `source`, for this multi-source design.

## 7. Values overlay and image digest

Use the existing Dev overlay at `../demo-gitops-values/environments/dev/values.yaml`.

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

This inherits a deliberately synthetic image from chart defaults. Keep it offline. For a live release set `image.repository` and `image.digest` in each approved overlay. Verify the rendered `repository@sha256:…` against signed build evidence. Schema checks alone cannot establish provenance. Promote the same verified build without rebuilding it. Later files in Helm's values list override earlier ones. Avoid extra inline values or parameters that can override the reviewed files.

## 8. AppProject restrictions for both sources

`argocd/projects/demo-platform.yaml`:

```yaml
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: demo-platform
  namespace: argocd
spec:
  sourceRepos:
    - https://charts.example.com
    - https://gitlab.example.com/platform/demo-gitops-values.git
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

AppProjects restrict allowed source repositories and destinations but do not replace Kubernetes RBAC or admission. Protect Project changes separately from application values changes.

## 9. Lab A — Preflight and repository inspection

Use the verified Bash helpers from [Chapter 038](../08-argocd-fundamentals-installation/038-argocd-cli-ui-authentication-repository-connectivity.md) with an authorized identity and jq. Confirm the two contexts target the same lab. Inspect the Project and ensure no conflicting parents, Applications or workloads exist. Skip live sections when offline.

```bash
lab_kube get pods,deployments -n argocd
lab_kube get appprojects.argoproj.io -n argocd
lab_kube get applications.argoproj.io -n argocd
lab_argo version
lab_argo repo list
```

Record:

- Argo CD server/CLI version and multi-source compatibility.
- Approved chart repository URL, chart name and exact version.
- Approved GitLab values repository URL and resolved commit.
- Chart signing/provenance and image digest verification.
- AppProject source allowlist.
- TLS certificate trust and scoped repository credentials.

Do not print Kubernetes Secret data or use inline password flags.

## 10. Lab B — Validate the Helm chart and values offline

Run in a private disposable Bash session with Helm and the local dependency available. This packages the training chart once and renders that archive four times. For a live review use the actual verified release archive instead of rebuilding it.

```bash
set -eu -o pipefail
umask 077
out=$(mktemp -d)
chart=../platform-helm-charts/charts/demo-app
test -s "$chart/Chart.lock"
helm dependency build "$chart" --skip-refresh
helm package "$chart" --destination "$out"
package="$out/demo-app-0.1.0.tgz"
test -s "$package"
for env in dev test staging prod; do
  overlay="../demo-gitops-values/environments/$env/values.yaml"
  test -s "$overlay"
  helm lint "$chart" --strict --namespace "demo-$env" -f "$overlay"
  helm template "demo-app-$env" "$package" --namespace "demo-$env" \
    --include-crds -f "$overlay" > "$out/$env.yaml"
done
```

Compare the objects with the [Chapter 043](043-argocd-applicationset-git-cluster-generators-multi-environment-operations.md) baseline. Expect four resources each for Dev and Test and six each for Staging and Prod. Check namespace, release identity, selectors, probes, image, security context and resource limits. Block unexpected hooks, Secrets, cluster resources or duplicate ownership. Keep renders private and dispose of them according to policy. This test cannot verify the remote package, Git checkout, repo-server path resolution or cluster admission.

## 11. Lab C — Validate the standalone Application

Choose either this standalone exercise or the ApplicationSet exercise in sections 14–15. In the latter case skip standalone creation and use section 12 only after verifying the generated children. Confirm both repositories, Project permissions, existing namespaces and the absence of conflicting owners first.

```bash
file=argocd/applications/demo-app-dev.yaml
lab_kube create --dry-run=server --validate=strict -n argocd -f "$file"
```

Server dry run checks admission without fetching either source. After explicit disposable-lab approval create this standalone Application once.

```bash
lab_kube create -n argocd -f "$file"
```

## 12. Lab D — Manual Dev sync

Use the same verified Bash session. Enter the independently approved values commit. The chart is source position 1 and Git is position 2. Compare the entire ordered source list, including the absence of inline overrides. Adjust the approved URLs in this check alongside the manifests. Fail closed on unexpected defaults and investigate any mismatch.

Each lookup must return exactly one Application. The jq filter rejects combined responses and unexpected spec fields before comparing the two source positions.

```bash
set -eu -o pipefail
app=demo-app-dev
read -r -p "Approved values commit: " rev
[[ "$rev" =~ ^[0-9a-f]{40}$ && ! "$rev" =~ ^0{40}$ ]] || exit 1
pins=(--source-positions 1 --revisions 0.1.0 --source-positions 2 --revisions "$rev")
read -r -p "Enter standalone or the recorded demo-multisource parent UID: " owner
[[ -n "$owner" ]] || exit 1
verify_pair() {
  lab_argo app get "$app" --app-namespace argocd --refresh -o json |
    jq -se --arg rev "$rev" --arg owner "$owner" '
      select(length == 1) | .[0] |
      ((.spec | keys) - ["project","destination","source","sources","syncPolicy","ignoreDifferences"] == []) and
      .metadata.name == "demo-app-dev" and .metadata.namespace == "argocd" and
      (if $owner == "standalone" then (.metadata.ownerReferences // []) == []
       else (.metadata.ownerReferences | length) == 1 and
         (.metadata.ownerReferences[0] | .apiVersion == "argoproj.io/v1alpha1" and .kind == "ApplicationSet" and .controller == true and
           .name == "demo-multisource" and .uid == $owner) end) and
      (.metadata.finalizers // []) == [] and
      .spec.project == "demo-platform" and .spec.source == null and
      .spec.destination == {server:"https://kubernetes.default.svc",namespace:"demo-dev"} and
      .spec.sources == [
        {repoURL:"https://charts.example.com",chart:"demo-app",targetRevision:"0.1.0",
         helm:{valueFiles:["$values/environments/dev/values.yaml"]}},
        {repoURL:"https://gitlab.example.com/platform/demo-gitops-values.git",
         targetRevision:$rev,ref:"values"}] and
      (.spec.syncPolicy // {}) == {} and (.spec.ignoreDifferences // []) == [] and
      .operation == null and
      (.status.operationState.phase != "Running" and .status.operationState.phase != "Terminating") and .metadata.deletionTimestamp == null and
      .status.sync.revisions == ["0.1.0",$rev] and
      (.status.sync.status == "Synced" or .status.sync.status == "OutOfSync") and
      ([.status.conditions[]? | select(.type | test("Error$|Warning$"))] | length) == 0
    ' >/dev/null
}
verify_pair || exit 1
rc=0
lab_argo app diff "$app" --app-namespace argocd "${pins[@]}" --diff-exit-code 42 || rc=$?
case "$rc" in
  0) echo "No reported changes. Skip sync." ;;
  42) echo "Review the complete diff before approval." ;;
  *) exit "$rc" ;;
esac
```

Compare the live object and owner with the approved definition, examine desired manifests and verify package immutability and the image digest. A version string cannot prevent package replacement. Stop on drift, unexpected resources, deletion candidates or denied revision overrides. Obtain approval for the exact Dev diff. Leave the other environments unsynchronized.

```bash
[[ "$rc" == 42 ]] || exit 1
read -r -p "Retype approved values commit for Dev sync: " confirm
[[ "$confirm" == "$rev" ]] || exit 1
verify_pair || exit 1
lab_argo app sync "$app" --app-namespace argocd "${pins[@]}" --timeout 300
lab_argo app wait "$app" --app-namespace argocd --operation --sync --health --timeout 300
verify_pair || exit 1
lab_argo app get "$app" --app-namespace argocd -o json |
  jq -se --arg rev "$rev" '
    select(length == 1) | .[0] |
    .status.operationState.phase == "Succeeded" and
    .status.operationState.syncResult.revisions == ["0.1.0",$rev] and
    .status.sync.status == "Synced" and .status.health.status == "Healthy"'
lab_kube get deployments,pods,services,endpointslices -n demo-dev
```

Record both applied revisions, workload endpoints and HTTP SLIs. Inspect operation history before retrying a timeout. Sync and runtime health are independent.

## 13. Four-environment source mapping

| Application | Destination | Values repository path | Promotion |
| --- | --- | --- | --- |
| `demo-app-dev` | `demo-dev` | `environments/dev/values.yaml` | First |
| `demo-app-test` | `demo-test` | `environments/test/values.yaml` | After Dev |
| `demo-app-staging` | `demo-staging` | `environments/staging/values.yaml` | After Test |
| `demo-app-prod` | `demo-prod` | `environments/prod/values.yaml` | After Staging |

All four Applications target **one cluster**. Promotion changes approved GitOps values to reference the same verified image digest; do not rebuild a different image for each environment.

## 14. ApplicationSet for multi-source Applications

Save as `argocd/applicationsets/demo-multisource.yaml`. The List generator uses a single name for each environment. The shared commit advances the desired values snapshot for all four children. Review all four diffs even when only Dev is scheduled for sync. For independent pins use reviewed per-environment revisions and check each mapping.

```yaml
apiVersion: argoproj.io/v1alpha1
kind: ApplicationSet
metadata:
  name: demo-multisource
  namespace: argocd
spec:
  goTemplate: true
  goTemplateOptions:
    - missingkey=error
  generators:
    - list:
        elements:
          - name: dev
          - name: test
          - name: staging
          - name: prod
  template:
    metadata:
      name: 'demo-app-{{ .name }}'
      namespace: argocd
    spec:
      project: demo-platform
      sources:
        - repoURL: https://charts.example.com
          chart: demo-app
          targetRevision: 0.1.0
          helm:
            valueFiles:
              - '$values/environments/{{ .name }}/values.yaml'
        - repoURL: https://gitlab.example.com/platform/demo-gitops-values.git
          targetRevision: '0000000000000000000000000000000000000000'
          ref: values
      destination:
        server: https://kubernetes.default.svc
        namespace: 'demo-{{ .name }}'
  syncPolicy:
    applicationsSync: create-update
    preserveResourcesOnDeletion: true
```

Check the effective controller policy and whether per-set overrides are enabled. Under effective `create-update`, removing an environment can leave its Application behind. Parent deletion can still garbage-collect children. For new children, `preserveResourcesOnDeletion: true` suppresses the workload deletion finalizer. Verify actual finalizers and plan for unmanaged resources.

## 15. Lab E — Preview generated Application inventory

Use a fresh lab without the standalone Dev Application or any prior owners. Server preview sends the definition to Argo CD. Use only the verified endpoint.

```bash
parent=argocd/applicationsets/demo-multisource.yaml
lab_kube get applicationsets.argoproj.io,applications.argoproj.io -n argocd
lab_kube create --dry-run=server --validate=strict -n argocd -f "$parent"
lab_argo appset generate "$parent" --appset-namespace argocd -o yaml
```

Require exactly the four section 13 identities. Compare Dev with section 6, then verify the other three differ only in name, destination namespace and overlay path. Confirm both sources in order, the fixed Project and manual sync. Stop on any discrepancy. After separate approval create once.

```bash
created_uid=$(lab_kube create -n argocd -f "$parent" -o jsonpath='{.metadata.uid}')
printf 'Record parent UID: %s\n' "${created_uid:?missing parent UID}"
lab_kube get applicationsets.argoproj.io demo-multisource -n argocd \
  -o jsonpath='{.metadata.uid}{"\n"}{.status.conditions[*].type}{"\n"}'
lab_kube get applications.argoproj.io -n argocd -o json |
  jq '[.items[] | {name:.metadata.name,owners:.metadata.ownerReferences,
                   finalizers:.metadata.finalizers,project:.spec.project,
                   destination:.spec.destination,revisions:.status.sync.revisions}]'
```

Wait for reconciliation. Verify exactly four children with the parent UID and controller flag, no unexpected finalizers and no errors. Compare actual specs with the preview before considering section 12.

## 16. Source precedence and repeated resources

Argo CD combines rendered manifests from multiple sources. If multiple sources produce the same resource identity (group, kind, name, namespace), the last matching source wins. Argo CD reports `RepeatedResourceWarning` and can still sync.

**Operational risk:** Source ordering becomes behavior. Adding a manifest to the values-only repository does not make it a rendered resource. Adding `path` to that source can enable a collision. Changing values alone can still alter what the chart renders.

Controls:

- Use the values repository as values-only where possible.
- Review each source's generated manifests.
- Treat repeated-resource warnings as release-blocking unless explicitly approved.
- Record source order and revision.
- Do not use multi-source Applications as a general-purpose Application grouping mechanism; use ApplicationSets for grouping many Applications.

## 17. Source revision locking and release evidence

A reproducible release record must include:

```text
Application:
Destination namespace:
Helm repository URL:
Chart name/version:
Chart package digest/provenance:
GitLab values repository URL:
Resolved values Git commit:
Image repository@sha256 digest:
AppProject:
Approver and change ID:
Argo CD sync revision(s):
Runtime health/SLO evidence:
```

Multi-source Applications can have more than one resolved source revision. Capture all of them; a single branch name or chart version is insufficient to reproduce the full desired state.

## 18. Secrets, credentials and trust

- Use read-only repository/registry credentials scoped to each source.
- Store credentials in approved external secret management.
- Verify GitLab HTTPS CA or SSH host keys.
- Restrict repo-server egress and DNS resolution to approved endpoints.
- Protect Helm repository access and chart provenance.
- Rotate credentials with tested recovery.
- Avoid broad repository credential templates that match unintended URLs.
- Audit who can edit Application `sources`, AppProjects and ApplicationSets.

Never use `--insecure-skip-server-verification` as a normal production workaround.

## 19. Common failure modes

| Symptom | Likely cause | Diagnostic action |
| --- | --- | --- |
| `$values` path not found | Wrong `ref` or path | Check ref name and Git root path |
| Chart fetch fails | Helm repo URL, auth or TLS | Repo-server logs, registry trust |
| Values repo fetch fails | GitLab auth/DNS/proxy | Repository connection and token scope |
| Helm render fails | Schema, values or dependencies | Offline lint/template |
| AppProject denies source | Chart or values repo not allowlisted | Review `sourceRepos` |
| Unexpected repeated resource | Two sources render same object | Compare source output and order |
| ApplicationSet creates extras | Generator/template mistake | Inventory count and Git diff |
| Sync succeeds but app Degraded | Probe, image, capacity or dependency | Pods/events/SLIs |
| Drift persists | Manual change or compare rule | Diff, resource tracking, HPA |
| Unexpected prune candidate | Desired state removed | Halt sync, inspect finalizers/PVC |

Do not grant cluster-admin, bypass TLS or force sync to conceal a comparison failure.

## 20. Failure injection lab (disposable only)

| Test | Injection | Expected signal | Recovery |
| --- | --- | --- | --- |
| 1 | Wrong `$values` ref | Manifest-generation error | Restore matching `ref` |
| 2 | Missing values file | Helm render error | Restore reviewed path |
| 3 | Wrong chart version | Chart unavailable/incompatible | Restore pinned approved version |
| 4 | Invalid Git revision | Values fetch failure | Restore valid commit/branch |
| 5 | Unauthorized chart source | AppProject source denial | Restore approved repository |
| 6 | Duplicate resource output | Repeated-resource warning | Remove collision |
| 7 | Missing generator parameter | Template failure | Restore validated inventory |
| 8 | Bad image digest | Malformed digest rejected by schema or unavailable image fails to pull | Git revert to verified digest |

Do not inject faults into production or shared repositories. Record what was actually tested versus tabletop-simulated.

## 21. SRE incident runbook — Multi-source manifest generation failure

**Scenario:** An ApplicationSet change renamed `ref: values` to `ref: settings` without updating `$values`. All four Applications report comparison errors. A Git branch rename alone does not change this alias.

1. Confirm affected Applications, chart version, values source URL and Git revision.
2. Stop promotion and prevent unreviewed synchronization.
3. Inspect Application `spec.sources`, ApplicationSet template and repo-server errors.
4. Verify GitLab branch/commit exists and credentials/TLS remain valid.
5. Confirm `ref: values` matches the `$values` prefix.
6. Validate values paths and Helm rendering offline.
7. Revert the offending GitOps change or restore the approved revision.
8. Reconcile ApplicationSet and Application comparisons.
9. Verify generated Application count, sync/health and runtime SLIs.
10. Record detection, blast radius, recovery duration and preventive checks.

Existing Kubernetes Pods may continue running while Argo CD cannot generate new manifests. Avoid emergency actions that destabilize healthy workloads.

## 22. Observability

Monitor:

| Signal | Operational value |
| --- | --- |
| Repo-server fetch/render failures by source | Identify chart versus values outages |
| Manifest-generation duration | Detect dependency latency |
| Application comparison errors | Reconciliation health |
| ApplicationSet expected/actual count | Inventory drift |
| Repeated-resource warnings | Ownership/source collision |
| AppProject source denial | Security enforcement |
| Sync failures | API/admission/hook issues |
| Application Degraded duration | Runtime availability |
| GitLab token/CA expiration | Preventable outages |
| HTTP error rate, p95/p99 latency | User-facing SLO |

Set alerts using actual baselines; an intentionally pending manual sync is not necessarily an incident.

## 23. EKS, AKS and GKE notes

The Argo CD multi-source model is cloud-independent. EKS, AKS and GKE differ in registry authentication, workload identity, private DNS/egress and admission policy. This lab remains one cluster with four namespaces; multi-cluster deployment is covered in later parts.

## 24. Acceptance checklist

- [ ] Argo CD release supports multi-source Applications.
- [ ] Chart and values repositories are approved and independently governed.
- [ ] AppProject allowlists both source URLs.
- [ ] Chart version and values Git commit captured.
- [ ] `$values` prefix and `ref` resolve correctly.
- [ ] Chart and four values overlays render offline.
- [ ] Immutable image digest verified.
- [ ] Dev Application manually synced in approved lab.
- [ ] Four generated Applications have unique names and destinations.
- [ ] ApplicationSet ownership and deletion behavior reviewed.
- [ ] Repeated-resource warnings investigated.
- [ ] GitLab MR/CODEOWNERS and secrets controls verified.
- [ ] At least three failure scenarios tested or marked not tested.
- [ ] GitOps revert and SLO recovery documented.

## 25. Evidence worksheet

```text
CHAPTER 044 — MULTI-SOURCE APPLICATIONS
Date:
Operator/reviewer:
Cluster/context:
Argo CD version:
Application/AppProject:
Helm repository URL:
Chart name/version:
Chart package digest/provenance:
Values repository URL:
Resolved values Git commit:
$values ref and file path:
Image@sha256:
Manual sync policy:
ApplicationSet expected/actual count:
Source collision review:
Offline render:
Dev sync/health:
Deployment/Service endpoints:
HTTP SLO baseline/after:
Failure tests:
Recovery Git commit:
Open risks:
Decision: PASS / NOT READY / NOT TESTED
```

## 26. Knowledge checks

1. Why use multi-source Applications instead of copying values into a chart repository?
2. How is `targetRevision` interpreted for a Helm chart versus a Git source?
3. What does `$values` reference and where is its path rooted?
4. Why should a values-only source have `ref` but no `chart`?
5. What happens if two sources render the same Kubernetes object?
6. Why must AppProjects allowlist both chart and values repositories?
7. Why are chart version and values Git commit both required for reproducibility?
8. Why should generated Applications remain manual-sync during initial rollout?
9. What does ApplicationSet `create-update` not protect against?
10. How does an SRE recover from a broken values repository revision?

## 27. Completion

**Pass:** You can securely combine approved Helm charts and GitLab values, generate four controlled Applications, troubleshoot multi-source failures, and recover through GitOps with SLO evidence.

## Official references

- [jq input streams, slurp and exit status](https://jqlang.org/manual/)

- [Multiple sources](https://argo-cd.readthedocs.io/en/stable/user-guide/multiple_sources/)
- [Helm integration](https://argo-cd.readthedocs.io/en/stable/user-guide/helm/)
- [Sync command](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_app_sync/)
- [Diff command](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_app_diff/)
- [Projects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [Controller policies](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Controlling-Resource-Modification/)
- [Deletion and retention](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Application-Deletion/)
- [List generator](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators-List/)

---

[← Previous · 043](043-argocd-applicationset-git-cluster-generators-multi-environment-operations.md) · [GitOps index](../README.md) · [Next · 045 →](045-argocd-applications-applicationsets-production-operations-capstone.md)
