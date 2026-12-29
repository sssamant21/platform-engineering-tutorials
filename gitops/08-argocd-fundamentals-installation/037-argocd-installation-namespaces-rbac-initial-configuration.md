# Chapter 037 — Argo CD Installation, Namespaces, RBAC and Initial Configuration

**Part 08 — Argo CD Fundamentals and Installation** | **Chapter 037 / 100**  
**Audience:** Kubernetes administrators, platform engineers and SREs  
**Reference architecture:** One cluster with four application namespaces (`demo-dev`, `demo-test`, `demo-staging`, `demo-prod`) and the Argo CD control-plane namespace (`argocd`).  
**Prerequisite:** [Chapter 036](036-argocd-architecture-gitops-reconciliation-core-components.md) and authorization to inspect or change a disposable Kubernetes cluster.

> **Safety:** Installing Argo CD typically creates cluster-scoped CRDs and RBAC. Use a pinned, reviewed release on an approved cluster only. Never install a second Argo CD instance over an existing deployment, use unpinned `latest` manifests, expose an admin UI publicly, or commit Git/SSO credentials. Use read-only inspection by default.

## 1. Learning objectives

- Plan a supported, secure Argo CD installation.
- Identify control-plane components, CRDs and Kubernetes permissions.
- Understand cluster-scoped versus namespace-scoped installation boundaries.
- Validate API/UI access, SSO, Argo CD RBAC and Kubernetes RBAC.
- Define a restricted AppProject and connect an approved GitLab repository.
- Prepare four namespace-specific Applications with manual synchronization.
- Troubleshoot install, auth, repository and manifest-generation failures.
- Produce installation, monitoring, backup and rollback evidence.

## 2. Architecture

```text
GitLab CI -> build/test/scan/sign -> OCI image@sha256:<digest>
                  |
         Reviewed GitOps repo
                  |
             Argo CD
       namespace: argocd
   argocd-server / repo-server
   application-controller / Redis
   ApplicationSet controller
                  |
           Kubernetes API
                  |
           ONE cluster
   demo-dev | demo-test | demo-staging | demo-prod
```

Argo CD is the authoritative deployment reconciler for the four applications. GitLab CI does not need broad production kubeconfig permissions merely to update GitOps desired state. The Argo CD control plane itself can be installed with reviewed manifests or managed through a separate Helm release, but do not mix those installation methods.

## 3. Installation choices

| Method | Benefits | SRE caveats |
| --- | --- | --- |
| Pinned official release manifests | Explicit review of all objects | Own upgrade/patch process |
| Pinned community-maintained argo-helm chart | Repeatable configuration and upgrades | Bootstrap release ownership |
| Approved platform distribution | Vendor lifecycle support | Check compatibility and governance |

Use a **specific, approved Argo CD release tag**, matched to the Kubernetes version and security policy. The release tag is deliberately a placeholder here; do not guess what is approved.

The standard `install.yaml` grants broad cluster access. The alternative `namespace-install.yaml` omits CRDs and cluster roles. A platform administrator must arrange the CRDs separately and provide scoped target-cluster access. A namespace-only installation cannot automatically manage the four workload namespaces. This walkthrough uses the standard manifest in a disposable cluster. The examples target the v3.6.7 API and CLI. Check support and release advisories before choosing your own pin.

## 4. Preflight and change control

For read-only inspection use sections 4, 9 and 16 in one Bash session. Offline readers can review the versioned bundle and test the file-based RBAC examples without a cluster. Skip all live operations unless authorized. Use a stable kubeconfig and compare the server URL with your approved inventory.

```bash
set -eu -o pipefail
umask 077
read -r -p "Approved context: " ctx
kubectl --context="${ctx:?}" config view --minify -o jsonpath='{.clusters[0].cluster.server}{"\n"}'
read -r -p "Retype verified context: " confirm
[[ "$ctx" == "$confirm" ]] || exit 1
readonly ctx
lab_kube() { kubectl --context="$ctx" "$@"; }
lab_kube cluster-info
lab_kube version
lab_kube get namespaces
lab_kube get crd
lab_kube get deployments,statefulsets -A
lab_kube get clusterroles,clusterrolebindings -o name
```

Check for existing `applications.argoproj.io`, `appprojects.argoproj.io`, `applicationsets.argoproj.io`, and an existing Argo CD control plane. If present, **stop and inspect** rather than reinstall.

An incomplete inventory cannot establish that installation is safe. Stop on permission errors. For a new installation, separately review permissions to create namespaces, establish CRDs and bind roles. Record the cluster, owner, change ID, approved release, manifest checksum, installation method, maintenance window, access model and backup/rollback procedure.

## 5. Namespace plan

```text
argocd          Argo CD control plane
demo-dev        Development workload
demo-test       Test workload
demo-staging    Staging workload
demo-prod       Production workload
```

For a new approved installation only, first complete the download and review in section 6. Create only the missing namespaces after checking ownership. The example assumes all five are absent.

```bash
lab_kube create namespace argocd
lab_kube create namespace demo-dev
lab_kube create namespace demo-test
lab_kube create namespace demo-staging
lab_kube create namespace demo-prod
```

Skip creation for namespaces that already exist. Namespace separation does not equal independent clusters or strong security isolation. Production-critical workloads may require separate clusters.

## 6. Download and verify a pinned installation manifest

Use a real, reviewed release tag in the official versioned path:

```text
https://raw.githubusercontent.com/argoproj/argo-cd/<APPROVED_VERSION>/manifests/install.yaml
```

Set `ARGOCD_VERSION` and `INSTALL_SHA256` from an independently reviewed release record. Use a private working directory. The remaining live commands use Bash and GNU coreutils. PowerShell below covers download verification only.

**Bash**

```bash
set -eu -o pipefail
: "${ARGOCD_VERSION:?approved tag required}" "${INSTALL_SHA256:?trusted hash required}"
[[ "$ARGOCD_VERSION" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || exit 1
[[ "$INSTALL_SHA256" =~ ^[0-9a-f]{64}$ ]] || exit 1
curl --fail --location --proto '=https' --proto-redir '=https' \
  --output argocd-install.yaml \
  "https://raw.githubusercontent.com/argoproj/argo-cd/$ARGOCD_VERSION/manifests/install.yaml"
verify_bundle() {
  printf '%s  argocd-install.yaml\n' "$INSTALL_SHA256" | sha256sum --check -
}
verify_bundle
```

**PowerShell**

```powershell
$ErrorActionPreference = 'Stop'
$ArgoCDVersion = $env:ARGOCD_VERSION
if ($ArgoCDVersion -cnotmatch '^v[0-9]+\.[0-9]+\.[0-9]+$' -or
    $env:INSTALL_SHA256 -notmatch '^[0-9a-f]{64}$') { throw 'Missing or invalid approval inputs' }
Invoke-WebRequest -Uri "https://raw.githubusercontent.com/argoproj/argo-cd/$ArgoCDVersion/manifests/install.yaml" -OutFile argocd-install.yaml
if ((Get-FileHash .\argocd-install.yaml -Algorithm SHA256).Hash -ne $env:INSTALL_SHA256) {
    throw 'Manifest checksum mismatch'
}
```

Compare the downloaded artifact against a trusted release checksum/signature or internal approved mirror. A checksum calculated after downloading is useful for recording integrity but **does not by itself authenticate the publisher**. Review CRDs, ClusterRoles, ClusterRoleBindings, ServiceAccounts and Secrets before applying. Check that all names and bindings target the approved installation.

## 7. Install in an authorized disposable cluster

After verifying the bundle and creating the namespaces, use server-side apply. Large CRDs can exceed the client-side last-applied annotation limit. Stop on a field ownership conflict. Do not take ownership from another installer. Server dry run exercises admission but does not establish CRDs or start controllers.

```bash
verify_bundle
lab_kube apply --server-side --dry-run=server -n argocd -f argocd-install.yaml
read -r -p "Confirm approved fresh install by typing the context: " install_ctx
[[ "$ctx" == "$install_ctx" ]] || exit 1
verify_bundle
lab_kube apply --server-side -n argocd -f argocd-install.yaml
lab_kube wait --for=condition=Established --timeout=120s \
  crd/applications.argoproj.io crd/appprojects.argoproj.io crd/applicationsets.argoproj.io
lab_kube get crd
lab_kube get deployments,statefulsets,services -n argocd
lab_kube get pods -n argocd -o wide
```

Inspect actual workload kinds before waiting. Common deployments include:

```bash
lab_kube rollout status deployment/argocd-server -n argocd --timeout=5m
lab_kube rollout status deployment/argocd-repo-server -n argocd --timeout=5m
```

The application controller can be a StatefulSet or Deployment depending on installation topology. Use the live inventory to determine its kind. Validate the repo-server, controller, API server, cache and ApplicationSet controller, where installed. API server readiness alone does not establish a healthy GitOps system.

## 8. Helm-based installation alternative

If your organization uses the argo-helm chart, pin and verify the **chart version** separately from the Argo CD application version:

```bash
: "${CHART_REF:?approved chart reference}" "${CHART_VERSION:?exact version}"
helm show chart "$CHART_REF" --version "$CHART_VERSION"
helm template argocd "$CHART_REF" --include-crds \
  --version "$CHART_VERSION" \
  --namespace argocd -f argocd-platform-values.yaml > rendered-argocd.yaml
```

Use the approved chart repository and validate provenance before rendering. Treat the rendered file as sensitive. Review the rendered cluster-scoped resources and CRD lifecycle. Do not apply upstream install manifests and install the Helm chart over the same resources.

**Ownership distinction:** A Helm-managed Argo CD **control plane** can manage Argo CD-rendered Helm **applications**; application rollbacks should still use reviewed GitOps desired state.

## 9. Audit Kubernetes RBAC and CRDs

```bash
lab_kube get crd applications.argoproj.io
lab_kube get crd appprojects.argoproj.io
lab_kube get crd applicationsets.argoproj.io
lab_kube get serviceaccounts,roles,rolebindings -n argocd
lab_kube get clusterroles,clusterrolebindings
```

Review which Argo CD ServiceAccounts have cluster-wide permissions. AppProject policy restricts Argo CD's sync decisions, but does **not** reduce underlying Kubernetes credentials. Use restricted control-plane access, admission policies and namespace-scoped installation patterns where appropriate.

## 10. Private API/UI access and bootstrap identity

For an authorized lab, keep the UI private. Use a separate terminal with the verified context helper from section 4.

```bash
lab_kube port-forward --address 127.0.0.1 -n argocd svc/argocd-server 8080:443
```

Use `https://localhost:8080` only after verifying the server identity and certificate trust. Stop on certificate errors and arrange trusted TLS. Stop forwarding with Ctrl+C in the dedicated terminal. Handle bootstrap admin credentials only through the approved secret-access process. Never paste them into Git, chat, CI output or incident tickets. Configure SSO/OIDC, verify least-privilege access and a break-glass account, rotate the initial password and delete the bootstrap Secret through the approved procedure. After verifying a separate recovery path, disable local admin using `admin.enabled: "false"` in the managed `argocd-cm` configuration.

Do not add a public LoadBalancer or ingress as part of this introductory lab.

## 11. Argo CD RBAC example

Save as `argocd-rbac-cm.yaml` for offline tests. This example assumes Applications live in `argocd` and the identity provider supplies the exact group names below. The default role has no policy grants.

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: argocd-rbac-cm
  namespace: argocd
data:
  policy.default: role:authenticated
  scopes: '[groups]'
  policy.csv: |
    p, role:dev-operator, applications, get, demo-platform/demo-app-dev, allow
    p, role:dev-operator, applications, sync, demo-platform/demo-app-dev, allow
    p, role:release-approver, applications, get, demo-platform/demo-app-prod, allow
    p, role:release-approver, applications, sync, demo-platform/demo-app-prod, allow
    g, platform-dev-operators, role:dev-operator
    g, platform-release-approvers, role:release-approver
```

Check cross-project and Test access for both groups. Test the file before proposing a managed configuration change. The v3.6.7 CLI initializes a Kubernetes client even with a local policy file. This Bash fixture supplies a loopback address and a literal dummy token without reading your kubeconfig. Never substitute a real token. Check both output and exit status because a CLI error can also return nonzero.

```bash
set -eu
flags=(--policy-file argocd-rbac-cm.yaml --kubeconfig /dev/null
       --server https://127.0.0.1:1 --token offline-placeholder)
argocd admin settings rbac validate "${flags[@]}"
check_access() {
  local expected=$1 subject=$2 action=$3 resource=$4 object=$5 result rc=0
  result=$(argocd admin settings rbac can "$subject" "$action" "$resource" \
           "$object" "${flags[@]}") || rc=$?
  case "$expected:$result:$rc" in
    Yes:Yes:0|No:No:1) printf '%s %s %s %s\n' "$subject" "$action" "$object" "$result" ;;
    *) echo "Unexpected RBAC result for $subject $action $object" >&2; return 1 ;;
  esac
}
dev=platform-dev-operators
prod=platform-release-approvers
for action in get sync; do
  check_access Yes "$dev" "$action" applications demo-platform/demo-app-dev
  check_access No "$dev" "$action" applications demo-platform/demo-app-prod
  check_access Yes "$prod" "$action" applications demo-platform/demo-app-prod
  check_access No "$prod" "$action" applications demo-platform/demo-app-dev
done
check_access No unmapped-user get applications demo-platform/demo-app-dev
check_access No "$dev" update projects demo-platform
check_access No "$dev" sync applications demo-platform/demo-app-staging
check_access No "$prod" sync applications other/demo-app-dev
for group in "$dev" "$prod"; do
  for action in create update override delete; do
    check_access No "$group" "$action" applications demo-platform/demo-app-dev
    check_access No "$group" "$action" applications demo-platform/demo-app-prod
  done
  check_access No "$group" get applications other/demo-app-dev
  check_access No "$group" sync applications other/demo-app-prod
  check_access No "$group" get applications demo-platform/demo-app-test
  check_access No "$group" sync applications demo-platform/demo-app-test
  check_access No "$group" create repositories demo-platform/demo-gitops
  check_access No "$group" update projects demo-platform
done
```

Merge only through the installation owner's configuration process. Check all policy fragments, effective default grants, project roles and actual SSO claims. Default grants cannot be revoked by a later deny. A user in both groups inherits both grants. This policy assumes separate identities. A sync permission authorizes a deployment action and does not enforce independent approval. Protect changes to source revisions and verify the approved revision before sync. Test with real non-admin accounts before retiring bootstrap access.

## 12. Restricted AppProject

`demo-platform-project.yaml`:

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

This matches Chapter 036. NetworkPolicy is outside the baseline and needs explicit review. The shared Project permits all four destinations. It cannot enforce that Dev goes only to `demo-dev`. Validate each Application mapping in review and CI. Separate the production Project when different authorization boundaries are required.

Review source URLs, namespaces and required resource kinds before creating:

```bash
lab_kube create --dry-run=server --validate=strict -n argocd -f demo-platform-project.yaml
# Run only after reviewing the result and authorizing a new Project.
read -r -p "Type demo-platform-project.yaml after review to create it: " approved_file
[[ "$approved_file" == "demo-platform-project.yaml" ]] || exit 1
lab_kube create -n argocd -f demo-platform-project.yaml
lab_kube get appprojects.argoproj.io demo-platform -n argocd
```

Restrict Project mutation permissions; otherwise users could modify the policy boundary itself.

## 13. GitLab repository connectivity

Use an approved repository URL and **read-only** access for the repo-server wherever possible. For private repositories, use narrowly scoped deploy tokens or approved short-lived credentials from the enterprise secret store. Avoid embedding tokens in URLs, Helm values or Application manifests.

Check repository authentication, TLS trust, DNS, proxy/egress and the actual source path when manifest generation fails. GitLab CI should promote through reviewed GitOps MRs, not through Argo CD admin credentials.

## 14. First manual-sync Application

Use the Chapter 036 layout with `charts/demo-app`, the reviewed `platform-common` dependency and `environments/dev/values.yaml` in the same checkout. Resolve the path from the chart directory. Omit `releaseName` so the Application name supplies the Helm release name and matches the instance label. Replace the example repository in both resources before any live creation.

`demo-app-dev.yaml`:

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
  syncPolicy: {}
```

Only after repository and Project approval:

```bash
lab_kube create --dry-run=server --validate=strict -n argocd -f demo-app-dev.yaml
# Confirm no prior Application exists and the repository is approved.
read -r -p "Type demo-app-dev.yaml after review to create it: " approved_file
[[ "$approved_file" == "demo-app-dev.yaml" ]] || exit 1
lab_kube create -n argocd -f demo-app-dev.yaml
lab_kube get applications.argoproj.io demo-app-dev -n argocd
```

This defines an Application but does not enable automated sync, self-heal or prune. Perform a separately authorized manual sync only after reviewing the diff and verifying the image digest.

For each remaining environment, use `demo-app-ENV`, `../../environments/ENV/values.yaml` and `demo-ENV`, replacing `ENV` consistently with `test`, `staging` or `prod`. Review the resolved commit because `main` can advance after the diff. Keep the image digest identical across a single promotion wave.

## 15. Initial sync policy and deletion safeguards

Under `spec`, leave `automated` absent. Namespace creation is off by default. An empty `automated` map would enable automatic sync.

```yaml
syncPolicy: {}
```

Before enabling automated sync, document who can approve GitOps changes, how drift is handled, which resources can be pruned, what happens when desired state becomes empty, and who authorizes emergency rollback. Review finalizers, PVC retention and cluster-scoped objects.

Do not turn on prune or self-heal just to make a lab appear automatic.

## 16. Read-only validation

```bash
lab_kube get deployments,statefulsets,pods,services -n argocd
lab_kube get applications.argoproj.io -n argocd
lab_kube get appprojects.argoproj.io -n argocd
lab_kube get events -n argocd --sort-by=.metadata.creationTimestamp -o custom-columns=TYPE:.type,REASON:.reason
lab_kube get applications.argoproj.io demo-app-dev -n argocd \
  -o custom-columns='REV:.status.sync.revision,SYNC:.status.sync.status,HEALTH:.status.health.status,OP:.status.operationState.phase,CONDITIONS:.status.conditions[*].type'
```

Record sync status and health **separately**. An Application can be Synced but Degraded. Check actual Deployment availability, Service EndpointSlices and application error/latency SLIs.

## 17. Failure injection and troubleshooting

Use disposable Applications only:

| Scenario | Expected symptom | First check | Recovery |
| --- | --- | --- | --- |
| Invalid GitLab URL | Repository fetch error | Repo-server logs and DNS | Restore approved URL |
| Expired deploy token | Authentication error | Credential expiry/scopes | Rotate token |
| Wrong Helm values path | Manifest generation error | Chart source layout | Correct the chart-relative path |
| Destination outside the allowed list | Project denies deployment | Project destinations | Restore approved namespace |
| Missing CRD | API resource unavailable | Installed CRD inventory | Correct approved installation |
| RBAC denied | Kubernetes forbidden | ServiceAccount bindings | Review scoped permission |
| SSO group mismatch | Unauthorized UI/API | Group claims and policy | Fix approved mapping |
| ImagePullBackOff | Pods unready, rollout may degrade | Pod events and digest | Restore verified image |
| Repo-server resource pressure | Slow renders/timeouts | CPU/memory and logs | Rightsize/scale safely |
| Controller backlog | Delayed reconciliation | Controller metrics and API throttling | Capacity review |

Never simulate controller outages by deleting shared Argo CD Pods.

## 18. SRE incident runbook

**Scenario:** Argo CD is installed, but the Dev Application cannot generate manifests.

1. Confirm cluster context, Application, Project, source URL and target revision.
2. Check repo-server readiness, network/DNS, TLS trust and GitLab authentication.
3. Verify chart path, Helm values path and locked dependencies.
4. Reproduce offline with `helm dependency build`, `helm lint` and `helm template`.
5. Inspect Application conditions and sanitized repo-server logs.
6. Correct the reviewed GitOps source or credential configuration.
7. Reconcile only after approval; verify sync, health, Pods and Service endpoints.
8. Record root cause, timeline, recovery and preventive CI checks.

For a production control-plane incident, preserve existing workload availability and avoid uncontrolled resource pruning.

## 19. HA, backup, monitoring and upgrade readiness

Before production adoption, assign owners for:
- Backups of declarative Applications, AppProjects, RBAC, SSO and repository configuration.
- Secure recovery of credentials through the enterprise secret store.
- CRD compatibility and supported Argo CD/Kubernetes upgrade order.
- HA design for server, controller, repo-server and cache.
- Controller reconciliation latency, queue depth, manifest generation failures and component saturation.
- API/SSO availability and audit logs.
- Restore drills that do not accidentally prune application resources.

Do not assume downgrading the Argo CD binary also safely downgrades CRDs.

## 20. EKS, AKS and GKE operational considerations

| Concern | EKS | AKS | GKE |
| --- | --- | --- | --- |
| Workload identity | EKS Pod Identity / IRSA | Microsoft Entra Workload ID | Workload Identity Federation |
| Approved OCI registry | ECR | ACR | Artifact Registry |
| Secret source | AWS Secrets Manager | Azure Key Vault | Google Secret Manager |
| Private networking | VPC endpoints, DNS, egress | VNet, DNS, egress | VPC, DNS, egress |
| Audit/monitoring | CloudWatch / managed Prometheus | Azure Monitor / managed Prometheus | Cloud Monitoring / managed Prometheus |

Cloud identity grants must be scoped to actual Argo CD needs; avoid broad cloud-admin roles.

## 21. Acceptance checklist

- [ ] Cluster context and change approval recorded.
- [ ] Existing Argo CD deployment checked before installation.
- [ ] Approved version and artifact integrity documented.
- [ ] CRDs and cluster-scoped RBAC reviewed.
- [ ] Control-plane components healthy.
- [ ] UI/API access private and TLS protected.
- [ ] SSO, least privilege and break-glass documented.
- [ ] GitLab repository access uses scoped credentials.
- [ ] AppProject restricts repositories and destinations.
- [ ] Dev Application resolves the reviewed values file inside the repository.
- [ ] Four namespace-specific Application design reviewed.
- [ ] Manual sync policy and deletion safeguards documented.
- [ ] Read-only validation and failure tests captured.
- [ ] Monitoring, backup and upgrade owners assigned.

## 22. Evidence worksheet

```text
CHAPTER 037 — ARGO CD INSTALLATION
Date:
Operator/reviewer:
Cluster/context:
Kubernetes version:
Approved Argo CD version:
Installation method:
Manifest/chart integrity evidence:
Change ID:
Namespace inventory:
CRD inventory:
RBAC and ClusterRoleBinding review:
Component readiness:
SSO group mapping:
Unauthorized-access test:
GitLab repository authentication:
AppProject policy:
Dev Application sync/health:
Image digest:
Prune/self-heal policy:
Monitoring and backup owner:
Failure tests:
Recovery evidence:
Decision: PASS / NOT READY / NOT TESTED
```

## 23. Knowledge checks

1. Why can an Argo CD installation affect cluster-scoped resources?
2. What is the difference between Argo CD RBAC and Kubernetes RBAC?
3. Why is a pinned release preferable to a `latest` manifest?
4. Why should bootstrap access use a private route?
5. What does an AppProject restrict?
6. Why is a read-only GitLab token preferred for repository fetching?
7. Why does defining an Application not necessarily deploy it?
8. Why start with manual sync and pruning disabled?
9. How would you diagnose a manifest-generation error?
10. What must be backed up before an Argo CD upgrade?

## 24. Completion

**Pass:** The operator can inspect or safely install an approved pinned Argo CD release, audit RBAC/CRDs, define a restricted AppProject, connect a trusted GitLab source, and prepare a manual-sync Dev Application with evidence and recovery procedures.

## Official references

- [Getting started and server-side apply](https://argo-cd.readthedocs.io/en/stable/getting_started/)
- [Installation choices](https://argo-cd.readthedocs.io/en/stable/operator-manual/installation/)
- [Argo CD RBAC](https://argo-cd.readthedocs.io/en/stable/operator-manual/rbac/)
- [RBAC permission checks](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_admin_settings_rbac_can/)
- [RBAC validation](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_admin_settings_rbac_validate/)
- [Projects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [Helm rendering and release names](https://argo-cd.readthedocs.io/en/stable/user-guide/helm/)
- [User management](https://argo-cd.readthedocs.io/en/stable/operator-manual/user-management/)

---

[← Previous · 036](036-argocd-architecture-gitops-reconciliation-core-components.md) · [GitOps index](../README.md) · [Next · 038 →](038-argocd-cli-ui-authentication-repository-connectivity.md)
