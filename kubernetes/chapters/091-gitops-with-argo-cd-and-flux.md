# Chapter 091 — GitOps with Argo CD and Flux

**Track:** Kubernetes Administration · **Part 19 — GitOps and Platform Automation**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** SRE, platform engineers, Kubernetes administrators and application delivery teams  
**Prerequisites:** Kubernetes workloads, Services, RBAC, Kustomize, Helm, Git and GitHub; Windows PowerShell, kubectl, Git CLI; approved disposable staging cluster

## 1. Production scenario and mission

A team deploys workloads to Kubernetes using manual `kubectl apply` and ad hoc CI scripts. Staging and production diverge, an emergency patch is overwritten by a later release, and no one can identify which Git commit corresponds to the running application. The team must introduce GitOps without granting broad cluster-admin permissions to every deployment pipeline.

**Mission:** understand GitOps reconciliation, evaluate Argo CD and Flux, create a safe repository structure, validate drift detection and recovery, design promotion/rollback controls, and produce production-ready operational runbooks.

**Safety:** installing controllers, enabling automated sync or pruning, changing cluster RBAC and rotating repository credentials can affect many workloads. Run labs only in approved staging namespaces/clusters. Never enable cluster-wide automated prune without a scoped impact review.

Choose one controller for this namespace. Sections 5–6 work locally. Section 7 is the only direct cluster change shown. Sections 8–13 separate server previews from observations of an independently approved rollout. Without a controller, complete the tabletop and mark runtime checks Not run.

### Learning outcomes

1. Explain Git as the desired-state source and reconciliation.
2. Compare Argo CD and Flux architectures and operating models.
3. Build a multi-environment GitOps repository structure.
4. Separate application manifests from cluster/platform configuration.
5. Create an Argo CD Application with scoped destination.
6. Define Flux GitRepository and Kustomization resources.
7. Validate drift detection, health and reconciliation.
8. Design secure Git credentials and controller RBAC.
9. Implement promotion, approvals and rollback procedures.
10. Troubleshoot sync failures and GitOps incidents.

## 2. GitOps architecture

GitOps keeps desired state declarative, versioned and immutable by revision. Agents pull that state and reconcile it continuously. CI can test a proposed change without holding deployment credentials. Write access to a watched path is still deployment authority.

| Stage | Argo CD | Flux | Evidence |
|---|---|---|---|
| Resolve | Repo server retrieves the Application source | Source controller publishes a GitRepository artifact | Approved Git commit and resolved revision |
| Render | Repo server builds the selected path | Kustomize controller builds the artifact path | Exact objects, image digest and destination |
| Compare and apply | Application controller compares state and syncs according to policy | Kustomize controller applies owned fields while active | Diff, operation result and inventory |
| Verify | Sync and health are separate signals | Ready depends on configured reconciliation and health checks | Current generation, rollout and client response |

A fetch failure can leave a healthy old release serving traffic. A successful apply can leave a broken release. Capture both delivery state and user-visible behavior.

## 3. Argo CD versus Flux

| Dimension | Argo CD | Flux |
|---|---|---|
| Primary abstraction | Application | Source + Kustomization/HelmRelease |
| User interface | Built-in UI/API | CLI and ecosystem integrations |
| Reconciliation | Application controller | Specialized controllers |
| Multi-cluster | Registered cluster name or API server | Per-cluster or remote reconciliation patterns |
| Helm | Renders chart templates and manages the resulting objects | HelmRelease drives Helm actions through helm-controller |
| Drift | OutOfSync and sync status | Reconciliation status/conditions |
| Access control | Argo CD RBAC plus Kubernetes RBAC | Kubernetes RBAC and controller permissions |
| Best fit | Application-centric UI workflows | Kubernetes-native composable controllers |

Both can manage production workloads. Select based on operating model, security, tenancy, controller lifecycle and team familiarity. Do not install both against the same resources without clear ownership boundaries.

## 4. Lab 1 — Verify Git, kubectl and cluster context

```powershell
$ErrorActionPreference = 'Stop'
git --version
if ($LASTEXITCODE -ne 0) { throw 'Git unavailable' }
kubectl version --client
if ($LASTEXITCODE -ne 0) { throw 'kubectl unavailable' }
$kube = Read-Host 'Absolute path to approved dedicated kubeconfig'
$ctx = Read-Host 'Approved staging context'
$server = Read-Host 'Expected API URL from staging inventory'
$subject = Read-Host 'Expected Kubernetes username'
if (!(Test-Path -LiteralPath $kube -PathType Leaf) -or !$ctx -or !$subject -or $server -notlike 'https://*') { throw 'Check target' }
function Invoke-Ch091Kube {
    kubectl --kubeconfig $kube --context $ctx @args
    if ($LASTEXITCODE -ne 0) { throw 'kubectl failed' }
}
function Confirm-Ch091Target {
    $view = Invoke-Ch091Kube config view --minify -o json | ConvertFrom-Json
    $remote = $view.clusters[0].cluster
    if ($remote.'insecure-skip-tls-verify') { throw 'TLS certificate verification is disabled' }
    $url = $remote.server
    if ($url -cne $server) { throw 'Unexpected endpoint' }
    $userNameLive = Invoke-Ch091Kube auth whoami -o 'jsonpath={.status.userInfo.username}'
    if ($userNameLive -cne $subject) { throw 'Unexpected principal' }
}
Confirm-Ch091Target
$apis = Invoke-Ch091Kube api-resources -o name
```

Use a trusted kubeconfig with certificate verification enabled. For offline work stop after the client version checks. Keep the session and inputs fixed. Treat missing discovery, denied requests and failed connections as inconclusive. **Stop** if the active context is not the approved staging cluster. Controller installation requires separate permissions and approval.

**Expected:** tool versions, cluster identity and permissions recorded.

## 5. Lab 2 — Create a GitOps repository layout

Work from the root of a dedicated configuration repository. Keep controller definitions outside the deployment path to avoid recursively managing the delivery system.

| Path | Owner and review scope |
|---|---|
| apps/demo/base/ | Application team maintains Deployment, Service and kustomization.yaml |
| apps/demo/overlays/staging/ | Staging approvers select namespace and immutable artifact |
| apps/demo/overlays/production/ | Release owners promote the tested digest through a separate PR |
| clusters/staging/argocd/ or clusters/staging/flux/ | Platform team controls the selected reconciler |
| platform/ | Platform team reviews RBAC, policy, ingress and observability separately |

Protect the shared base too. A change there can affect every overlay that references it. Commit the application input first, record its full SHA, then reference that SHA in a separate controller configuration change. A commit cannot contain its own final hash.

Separate cluster bootstrap from application manifests. Use independent Git paths, namespaces and approval rules for staging and production. Avoid committing Secrets, kubeconfig credentials or private keys.

## 6. Lab 3 — Build a minimal Kustomize application

`apps/demo/base/deployment.yaml`:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo
spec:
  replicas: 2
  selector:
    matchLabels:
      app: demo
  template:
    metadata:
      labels:
        app: demo
    spec:
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: web
          image: busybox:1.36
          command: ["sh", "-ec", "mkdir -p /tmp/site && echo ch091-ok > /tmp/site/index.html && exec httpd -f -p 8080 -h /tmp/site"]
          securityContext:
            allowPrivilegeEscalation: false
            capabilities: {drop: ["ALL"]}
          ports:
            - containerPort: 8080
          readinessProbe:
            httpGet:
              path: /
              port: 8080
          resources:
            requests:
              cpu: 50m
              memory: 64Mi
            limits:
              cpu: 250m
              memory: 128Mi
```

`apps/demo/base/service.yaml`:

```yaml
apiVersion: v1
kind: Service
metadata:
  name: demo
spec:
  selector:
    app: demo
  ports:
    - port: 80
      targetPort: 8080
```

`apps/demo/base/kustomization.yaml`:

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - deployment.yaml
  - service.yaml
```

`apps/demo/overlays/staging/kustomization.yaml`:

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
namespace: ch091
resources:
  - ../../base
labels:
  - pairs:
      environment: staging
    includeSelectors: false
images:
  - name: busybox
    digest: sha256:0000000000000000000000000000000000000000000000000000000000000000
```

The all-zero digest is a deliberately unusable rendering fixture. Before committing, substitute the approved BusyBox digest with sh, mkdir and httpd available for the target architecture. The overlay replaces the base tag. Never deploy the base directly. Use a compatible Kustomize version and compare its output with the controller renderer. The labels transformer leaves existing selectors unchanged.

```powershell
kubectl kustomize .\apps\demo\overlays\staging
if ($LASTEXITCODE -ne 0) { throw 'Overlay failed to render' }
```

Stop on a nonzero exit. Expect only a Deployment and a ClusterIP Service in ch091, both labeled environment=staging. Both selectors must match app=demo on the Pod template. Verify the resolved image digest and the mapping from Service port 80 to the readiness listener on 8080. Rendering creates no resources.

## 7. Lab 4 — Prepare a disposable namespace

```yaml
apiVersion: v1
kind: Namespace
metadata:
  name: ch091
  labels:
    environment: staging
```

Verify the reviewed checkout contains the approved digest and no placeholders in the staging build before continuing. Save the namespace as `ch091-namespace.yaml` outside the reconciled tree. **Optional approved staging change.** Reserve an exclusive namespace with no parent controller. Stop if it exists. Never adopt a pre-existing namespace.

```powershell
Confirm-Ch091Target
Invoke-Ch091Kube auth can-i create namespaces
Invoke-Ch091Kube create '--dry-run=server' -f '.\ch091-namespace.yaml'
$nsUid = Invoke-Ch091Kube create -f '.\ch091-namespace.yaml' -o 'jsonpath={.metadata.uid}'
function Confirm-Ch091Lab {
    Confirm-Ch091Target
    $actual = Invoke-Ch091Kube get namespace ch091 -o 'jsonpath={.metadata.uid}'
    if (!$nsUid -or $actual -cne $nsUid) { throw 'Namespace identity changed' }
}
Confirm-Ch091Lab
Invoke-Ch091Kube -n ch091 create '--dry-run=server' -k '.\apps\demo\overlays\staging'
```

The final dry run checks admission with the operator identity. It persists neither workload and cannot prove the controller has access. Record the namespace UID for teardown. Consider ResourceQuota and LimitRange before enabling automation.

## 8. Lab 5 — Inspect an existing Argo CD installation

```powershell
Confirm-Ch091Target
if ($apis -contains 'applications.argoproj.io' -and $apis -contains 'appprojects.argoproj.io') {
    Invoke-Ch091Kube -n argocd get 'deployments,statefulsets,pods,services'
} else { 'Argo CD APIs unavailable in discovery' }
```

Argo CD might be installed under a different namespace or not installed. Use the actual controller namespace consistently. Record Not installed only after the platform owner confirms absence. CRDs can outlive controllers. Skip sections 9–10 live checks unless this installation owns the lab.

### Components to understand

- Application controller: compares and reconciles desired/live state.
- Repo server: fetches and renders sources.
- API server: API/UI and auth.
- ApplicationSet controller: generates Applications from templates.
- Notifications/Dex/Redis: optional or deployment-specific components.

**Expected:** controller inventory, version, resource scope and ownership.

## 9. Lab 6 — Define an Argo CD Application

**Review-only until the repository URL, namespace and project are approved.**

Save the following platform-owned example as `clusters/staging/argocd/demo-project.yaml`. Replace both repository URLs with the identical approved URL. Replace the all-zero revision with the reviewed application commit. Keep project administration separate from app editing.

```yaml
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: ch091-staging
  namespace: argocd
spec:
  sourceRepos:
    - https://github.com/REPLACE_ORG/REPLACE_REPO.git
  destinations:
    - server: https://kubernetes.default.svc
      namespace: ch091
  clusterResourceWhitelist: []
  namespaceResourceWhitelist:
    - group: apps
      kind: Deployment
    - group: ""
      kind: Service
```

Save the Application as `clusters/staging/argocd/demo-application.yaml`.

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: ch091-demo
  namespace: argocd
spec:
  project: ch091-staging
  source:
    repoURL: https://github.com/REPLACE_ORG/REPLACE_REPO.git
    targetRevision: "0000000000000000000000000000000000000000"
    path: apps/demo/overlays/staging
  destination:
    server: https://kubernetes.default.svc
    namespace: ch091
  syncPolicy:
    syncOptions:
      - FailOnSharedResource=true
```

The destination is the controller's own cluster. Confirm this is the verified staging cluster. Automated sync is omitted. The shared-resource check detects another Argo CD Application's ownership and cannot exclude Flux or manual writers. Review explicit namespaces, resource types and destination credentials independently.

```powershell
Confirm-Ch091Lab
Invoke-Ch091Kube -n argocd create '--dry-run=server' -f '.\clusters\staging\argocd\demo-project.yaml'
Invoke-Ch091Kube -n argocd create '--dry-run=server' -f '.\clusters\staging\argocd\demo-application.yaml'
```

Preview only for absent objects. No project or Application is stored. A validating webhook may require a real project before accepting the Application. Record that dependency. Under separate approval the platform owner provisions the restricted project first, registers read-only repository access, creates the Application, reviews the exact diff and manually syncs the approved revision with pruning off. Stop on unexpected resources or deletions.

## 10. Lab 7 — Argo CD reconciliation and drift review

Run only after the approved live Argo CD path in this lab session. Skip after preview alone.

```powershell
Confirm-Ch091Lab
$app = Invoke-Ch091Kube -n argocd get applications.argoproj.io ch091-demo -o json | ConvertFrom-Json
$approvedRepo = Read-Host 'Exact approved HTTPS repository URL from the change record'
if ($approvedRepo -cnotmatch '^https://[^/@ ]+/.+' -or $approvedRepo -match 'REPLACE_') { throw 'Check repository URL' }
if ($app.spec.sources -or $app.spec.project -cne 'ch091-staging' -or
    $app.spec.source.repoURL -cne $approvedRepo -or $app.spec.source.path -cne 'apps/demo/overlays/staging' -or
    $app.spec.destination.server -cne 'https://kubernetes.default.svc' -or $app.spec.destination.name -or
    $app.spec.destination.namespace -cne 'ch091' -or $app.spec.syncPolicy.automated -or
    @($app.status.conditions | Where-Object { $_.type -match 'Error$' }).Count -gt 0) {
    throw 'Review Argo CD source, project, manual sync, destination and errors'
}
$app.spec.source.targetRevision
$app.status.sync.revision
$app.status.sync.status
$app.status.health.status
$app.status.operationState.phase
$app.status.operationState.syncResult.revision
$app.status.reconciledAt
$pin = Read-Host 'Approved full application commit from the change record'
if ($pin -cnotmatch '^[a-f0-9]{40}$' -or $pin -match '^0+$' -or
    $app.spec.source.targetRevision -cne $pin -or $app.status.sync.revision -cne $pin -or
    $app.status.operationState.syncResult.revision -cne $pin -or $app.status.operationState.phase -cne 'Succeeded' -or
    $app.status.sync.status -cne 'Synced' -or $app.status.health.status -cne 'Healthy' -or
    $app.metadata.deletionTimestamp -or $app.operation) { throw 'Hold for fresh successful sync evidence' }
Invoke-Ch091Kube -n ch091 get 'deployments,services,pods'
```

The sync revision identifies the comparison target. An OutOfSync comparison can already show the new revision while workloads still run the old one. Correlate the last successful operation or history entry with the desired SHA, Synced, Healthy and the live image. Check freshness and error conditions. A successful operation against an earlier destination can cite the same commit. Verify the operation time follows the approved configuration change and inspect live resources in the intended cluster.

### Drift acceptance

1. Compare Git revision to observed Application sync revision.
2. Confirm Application health and sync status.
3. Review diffs before any manual sync.
4. Understand ignoreDifferences and server-side apply.
5. Confirm ownership and avoid competing controllers.
6. Record expected reconciliation interval and alert thresholds.

**Tabletop.** A user changes replicas from two to three. Assume no HPA, ignore rule or competing manager. This manual-sync Application should report OutOfSync after refresh and leave three replicas until an approved sync. Automated sync with self-heal can correct live-only drift. Enabling automatic pruning is a separate decision. For HPA-managed replicas agree on field ownership and review both comparison and apply behavior.

## 11. Lab 8 — Inspect an existing Flux installation

```powershell
Confirm-Ch091Target
if ($apis -contains 'gitrepositories.source.toolkit.fluxcd.io' -and $apis -contains 'kustomizations.kustomize.toolkit.fluxcd.io') {
    Invoke-Ch091Kube -n flux-system get 'deployments,pods'
} else { 'Flux APIs unavailable in discovery' }
```

Flux controllers may be installed in another namespace or absent. Avoid installing controllers solely to satisfy the tutorial without change approval.

Verify that both v1 APIs are served and the installed CRDs support the fields below. The controllers can run in flux-system while watching objects in ch091. Verify their watch scope. Skip the Flux live path if Argo CD owns the demo.

### Core controllers

- source-controller: Git/Helm/OCI sources.
- kustomize-controller: applies Kustomize resources.
- helm-controller: manages Helm releases.
- notification-controller: event/notification integrations.

## 12. Lab 9 — Define Flux GitRepository and Kustomization

**Review-only until source URL and controller permissions are approved.**

Save this manifest under the platform-owned clusters/staging/flux path. Replace the URL and placeholder commit as in section 9. The file in the overlay is Kustomize build input. The Flux Kustomization below is a Kubernetes API object that tells a controller where and how to apply that build.

```yaml
apiVersion: source.toolkit.fluxcd.io/v1
kind: GitRepository
metadata:
  name: ch091-demo
  namespace: ch091
spec:
  interval: 5m
  url: https://github.com/REPLACE_ORG/REPLACE_REPO.git
  ref:
    commit: "0000000000000000000000000000000000000000"
---
apiVersion: kustomize.toolkit.fluxcd.io/v1
kind: Kustomization
metadata:
  name: ch091-demo
  namespace: ch091
spec:
  interval: 5m
  path: ./apps/demo/overlays/staging
  serviceAccountName: ch091-reconciler
  suspend: true
  prune: false
  deletionPolicy: Orphan
  wait: true
  timeout: 3m
  sourceRef:
    kind: GitRepository
    name: ch091-demo
  targetNamespace: ch091
```

Save as `clusters/staging/flux/demo-kustomization.yaml`.

```powershell
Confirm-Ch091Lab
Invoke-Ch091Kube -n ch091 create '--dry-run=server' -f '.\clusters\staging\flux\demo-kustomization.yaml'
```

Preview persists neither object. Under separate approval, provision the ch091-reconciler ServiceAccount in ch091 and bind only the required namespaced workload permissions. For a private repository configure an approved same-namespace source secret reference. A live GitRepository fetches independently even when the Kustomization is suspended.

Verify the source artifact, rendered inventory, target namespace and impersonation rights first. The platform owner then approves a configuration change to set suspend to false. Active reconciliation can create, update and correct owned fields. Prune false leaves resources removed from the source behind. Orphan leaves managed resources when the Kustomization is deleted. Neither setting prevents an external namespace deletion.

## 13. Lab 10 — Flux reconciliation and drift review

Only after the separately approved live Flux rollout and resume, inspect both objects. A suspended object may retain a prior Ready condition.

```powershell
Confirm-Ch091Lab
$src = Invoke-Ch091Kube -n ch091 get gitrepositories.source.toolkit.fluxcd.io ch091-demo -o json | ConvertFrom-Json
$ks = Invoke-Ch091Kube -n ch091 get kustomizations.kustomize.toolkit.fluxcd.io ch091-demo -o json | ConvertFrom-Json
$src.spec.ref.commit
$src.status.artifact.revision
$approvedRepo = Read-Host 'Exact approved HTTPS repository URL from the change record'
if ($approvedRepo -cnotmatch '^https://[^/@ ]+/.+' -or $approvedRepo -match 'REPLACE_') { throw 'Check repository URL' }
if ($src.spec.url -cne $approvedRepo -or $ks.spec.path -cne './apps/demo/overlays/staging' -or
    $ks.spec.kubeConfig -or $ks.spec.targetNamespace -cne 'ch091' -or
    $ks.spec.serviceAccountName -cne 'ch091-reconciler' -or $ks.spec.prune -ne $false -or
    $ks.spec.deletionPolicy -cne 'Orphan' -or $ks.spec.wait -ne $true) {
    throw 'Review Flux repository, local target, reconciler and deletion settings'
}
$ks.spec.suspend
$ks.status.lastAttemptedRevision
$ks.status.lastAppliedRevision
$pin = Read-Host 'Approved full application commit from the change record'
$artifact = $src.status.artifact.revision
if ($pin -cnotmatch '^[a-f0-9]{40}$' -or $pin -match '^0+$' -or $src.spec.ref.commit -cne $pin -or
    !$artifact -or $artifact -cnotmatch "(^|@)sha1:$pin$" -or $src.spec.suspend -or $ks.spec.suspend -or
    $ks.spec.sourceRef.kind -cne 'GitRepository' -or $ks.spec.sourceRef.name -cne $src.metadata.name -or
    ($ks.spec.sourceRef.namespace -and $ks.spec.sourceRef.namespace -cne 'ch091') -or
    $ks.status.lastAppliedRevision -cne $artifact -or $ks.status.lastAttemptedRevision -cne $artifact) {
    throw 'Review Flux source, suspension or revision mismatch'
}
foreach ($item in @($src,$ks)) {
    $ready = @($item.status.conditions | Where-Object { $_.type -ceq 'Ready' })
    if ($item.metadata.deletionTimestamp -or !$item.metadata.generation -or
        $item.status.observedGeneration -ne $item.metadata.generation -or $ready.Count -ne 1 -or
        $ready[0].status -cne 'True' -or $ready[0].observedGeneration -ne $item.metadata.generation) {
        throw 'Missing or stale readiness evidence'
    }
    $item.metadata.generation
    $item.status.observedGeneration
    $item.status.conditions | Select-Object -Property @('type','status','reason','observedGeneration')
}
Invoke-Ch091Kube -n ch091 get 'deployments,services,pods'
```

This check assumes a SHA-1 Git artifact revision and controllers that report condition generations. Verify the configured repository, path and destination independently. Match the SHA portion of the artifact revision to the approved commit. Require current observed generations, Ready=True on both objects, an active Kustomization and its last applied revision matching the source artifact. A newer attempted revision can represent a failed change. With the same replica drift as section 10, active Flux normally restores its declared field on reconciliation even with pruning disabled.

### Flux acceptance

- Git source fetch status is Ready.
- Kustomization reconciliation status is Ready.
- Last applied revision is recorded.
- Reconciliation errors are observable.
- Prune, suspend and health check policies are explicit.
- Controller permissions match intended namespace/resource scope.

## 14. Lab 11 — Secure Git credentials and controller access

### Access controls

1. Prefer read-only deploy keys, GitHub Apps or short-lived credentials.
2. Rotate tokens and avoid personal access tokens with broad scopes.
3. Keep repository secrets out of manifests and logs.
4. Use SOPS/approved external secrets for encrypted or referenced secrets.
5. Restrict Argo CD AppProjects and repository/destination access.
6. Scope Flux reconciliation service accounts where possible.
7. Separate platform bootstrap from application namespaces.
8. Audit controller changes and repository access.

For the live lab only, review these bindings alongside the controller owner. Never return raw credentials or decoded Secrets as evidence.

```powershell
Confirm-Ch091Lab
Invoke-Ch091Kube -n ch091 get 'serviceaccounts,roles,rolebindings'
Invoke-Ch091Kube get clusterrolebindings
```

Follow binding subjects and role references, including inherited group grants. For Argo CD verify who may edit projects, update sources and sync, plus what the destination identity can write. For Flux verify impersonation and the reconciler's get, list, watch, create and patch permissions for the required resources. Check health-read rights and deny unnecessary Secret reads and cluster writes. Restrict edits to reconciliation objects, especially the selected ServiceAccount and source. Target namespace alone cannot confine cluster-scoped manifests. If inventory access is denied, seek an owner review and record the gap.

## 15. Lab 12 — Environment promotion and rollback

### Promotion flow

1. Protect application and controller paths with required owners. Render all affected overlays, validate schemas and policy, and compare inventories.
2. Record application commit A and image digest D. Change the staging controller pin to A in configuration commit B. Ensure its bootstrap owner actually delivers B.
3. Manually sync Argo CD or verify active Flux reconciliation. Check the live workload using the common procedure below.
4. Review a separate production overlay and promotion change using the same tested D. Compare environment-specific settings and repeat acceptance from production clients. Never point production to the staging namespace.

For either live lab path, verify both replicas and their image references. A controller may report success before a client has tested the Service.

```powershell
Confirm-Ch091Lab
Invoke-Ch091Kube -n ch091 rollout status deployment/demo '--timeout=180s'
Invoke-Ch091Kube -n ch091 get pods -l 'app=demo' -o 'custom-columns=NAME:.metadata.name,READY:.status.containerStatuses[*].ready,IMAGE:.spec.containers[*].image,ID:.status.containerStatuses[*].imageID'
Invoke-Ch091Kube -n ch091 get endpointslices -l 'kubernetes.io/service-name=demo' -o yaml
```

Expect two ready backend IPs on port 8080. From an authorized in-cluster test client in ch091, request `http://demo:80/` and require HTTP 200 with body ch091-ok. If the client is unavailable, record the request as Not run. For a multi-platform image, map the runtime platform digest to the approved index before concluding that a difference is drift.

Use immutable image digests or approved version pinning rather than floating tags for production. Promotion should preserve provenance, review, test evidence and change approvals.

With a fixed controller pin, reverting application files on a branch alone leaves the selected revision unchanged. Restore the previous known-good pin through the configuration owner, inspect the reverse diff and repeat the appropriate sync and verification steps. Check database migration compatibility first.

### Rollback choices

- Git revert of a bad desired-state commit.
- Restore previous known-good image digest.
- Suspend reconciliation only with an incident command decision.
- Restore external state separately; Git rollback does not roll back databases.
- Validate controller status, application health and data compatibility.

**Expected:** a named owner, recovery time objective and elapsed time to a verified client response.

## 16. Lab 13 — Drift and outage incident tabletop

**Scenario:** a GitOps controller detects an out-of-band hotfix, a repository credential expires, and a CRD upgrade causes reconciliation to fail. A second controller also attempts to manage the same Deployment.

**Worked timeline.** At 10:00 UTC the approved pin changes from A to B. At 10:03 the source fetch fails and the last applied revision remains A. Restore read access and verify the artifact before touching workloads. At 10:08 B is fetched but admission rejects an obsolete API. Check for partial changes, correct the manifest or restore the compatible pin, and stop the second owner through its parent configuration. If the client check recovers at 10:16, report the delivery delay separately from any measured customer outage.

### Incident response

1. Confirm cluster and controller ownership.
2. Inspect desired Git revision and live resource.
3. Review Application/Kustomization conditions.
4. Separate Git fetch/auth failure from Kubernetes apply failure.
5. Check CRD/API version and admission errors.
6. Detect duplicate resource ownership.
7. Decide whether to pause reconciliation under change control.
8. Restore Git credentials or revert desired state safely.
9. Validate application SLIs and data integrity.
10. Document preventive alerts and ownership controls.

**Expected:** fault tree and incident timeline with reversible remediation decisions.

## 17. Lab 14 — GitOps monitoring and SLO acceptance

| Domain | Signal | Owner |
|---|---|---|
| Git source | Fetch failures, auth errors | Platform |
| Reconciliation | Ready/OutOfSync and duration | Platform |
| Drift | Unexpected live-state divergence | SRE |
| Application | Availability, latency and errors | Application |
| Security | Repository and RBAC changes | Security |
| Delivery | Failed promotions and rollback time | Release |
| Cost | Controller footprint and CI usage | FinOps |

Measure lag from approval of the configuration change to observed application of that revision, then to the first successful client check. For example, an approval at 10:00, apply at 10:12 and validated response at 10:16 give 12 minutes to apply and 16 minutes end to end. Track stale observations separately. Set thresholds from measured intervals, retries and service impact.

### Acceptance gates

- Alerts link to runbooks and Git revisions.
- Reconciliation lag and failures are measured.
- Deployment health is independent of controller status.
- Production sync/prune policies are reviewed.
- Git source outage does not imply immediate workload outage.
- Recovery includes both desired-state and application validation.

## 18. Production operations runbooks

### A. Argo CD Application OutOfSync

1. Verify Git source and target revision.
2. Inspect Application diff and health.
3. Check destination namespace and AppProject permissions.
4. Review hooks, sync waves and CRD dependencies.
5. Confirm drift is intentional or unauthorized.
6. Sync only after approval and observe application health.

### B. Flux Kustomization NotReady

1. Check GitRepository Ready condition and revision.
2. Inspect Kustomization status and Events.
3. Verify source path and rendered YAML.
4. Review Kubernetes RBAC, CRDs and admission policies.
5. Check dependency ordering and health checks.
6. Reconcile under change control and validate workloads.

### C. Accidental deletion or prune risk

1. Pause further sync/prune changes.
2. Confirm controller and resource ownership.
3. Inspect Git commit, live inventory, parent resources, deletion timestamps and finalizers. Pausing new changes cannot cancel a deletion already in progress.
4. Protect PVC/PV and external data independently.
5. Restore manifests and data using approved procedures.
6. Re-enable reconciliation only after validation.

## 19. Troubleshooting matrix

| Symptom | Likely cause | Investigation |
|---|---|---|
| Argo CD OutOfSync | Git/live drift | Application diff |
| Argo CD Degraded | Unhealthy resources | Pod Events/readiness |
| Flux GitRepository NotReady | Auth/network/source | Source condition |
| Flux Kustomization NotReady | Invalid YAML/RBAC | Controller Events |
| Repeated apply failure | Immutable field/CRD | API errors |
| Unexpected deletion | Prune, cascade or namespace removal | Commit, owner references, audit and inventory |
| Old Ready status | Suspended or stale reconciliation | Generation, timestamp and source revision |
| Credential expired | Repository auth | Sanitized controller events |
| Reconciliation loop | Competing controllers | Resource ownership |
| Secret leaked | Git/CI controls | Security incident |
| Rollback fails | Stateful incompatibility | App/DB recovery |

## 20. Cleanup and safeguards

A local render and server preview create nothing to remove. If section 7 created the namespace, retain its original UID. Stop if the session or ownership evidence is lost. For a live path, have the platform owner first review parent automation, workload inventory and any dependencies. A parent ApplicationSet or bootstrap Kustomization may recreate a child after manual changes.

```powershell
Confirm-Ch091Lab
Invoke-Ch091Kube -n ch091 get 'deployments,services,pods,pvc,roles,rolebindings,serviceaccounts'
```

This list is partial. Inspect all namespaced kinds, external resources and data dependencies before authorizing removal.

| Owner | Required teardown review |
|---|---|
| Argo CD | Inspect the live Application finalizers and parent deletion behavior. A resources finalizer can cascade deletion even with automated pruning off. For preservation use an approved non-cascading retirement and verify retained objects. |
| Flux | Stop parent reconciliation, confirm the live deletionPolicy and inventory, then retire the child through its owner. Suspension alone does not guarantee preservation on deletion. Verify orphaned workloads before retiring the source and scoped access. |
| Namespace owner | Confirm no active writer or unrelated resource remains. Remove only verified disposable objects under approval. Retire the namespace separately after full inventory and UID recheck. |

Record residual resources and verify absence of recreation after the parent and child reconciliation windows. Preserve shared controllers, CRDs and credentials. Never strip finalizers to force cleanup.

## 21. Acceptance checklist

- [ ] Cluster and Git tooling verified.
- [ ] Argo CD versus Flux decision documented.
- [ ] Repository layout and environment separation designed.
- [ ] Kustomize base/overlay rendered.
- [ ] Disposable namespace created or marked Not run.
- [ ] Argo CD components inventoried or marked Not installed.
- [ ] Argo CD project and Application review, preview and live results recorded separately.
- [ ] Flux controllers inventoried or marked Not installed.
- [ ] Flux source, reconciliation identity, preview and live results recorded separately.
- [ ] Drift, sync and prune behavior understood.
- [ ] Controller RBAC and repository credentials reviewed.
- [ ] Promotion and rollback procedure documented.
- [ ] Drift/outage tabletop completed.
- [ ] Monitoring, alerts and operational ownership defined.
- [ ] Approved pin, applied revision, image and client result recorded or marked Not run.
- [ ] Parent ownership, cleanup and residual resources reviewed.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Status:** Draft — runtime validation and independent technical review pending.

## 22. References

- [Argo CD Documentation](https://argo-cd.readthedocs.io/en/stable/)
- [Argo CD Applications](https://argo-cd.readthedocs.io/en/stable/user-guide/application-specification/)
- [Argo CD AppProjects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [Argo CD Sync Options](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-options/)
- [Flux Documentation](https://fluxcd.io/flux/)
- [Flux GitRepository](https://fluxcd.io/flux/components/source/gitrepositories/)
- [Flux Kustomization](https://fluxcd.io/flux/components/kustomize/kustomizations/)
- [Flux Security](https://fluxcd.io/flux/security/)
- [Kubernetes Kustomize](https://kubernetes.io/docs/tasks/manage-kubernetes-objects/kustomization/)
- [OpenGitOps Principles](https://opengitops.dev/)
- [Argo CD automated sync and self-healing](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Argo CD deletion and finalizers](https://argo-cd.readthedocs.io/en/stable/user-guide/app_deletion/)
- [Argo CD project specification](https://argo-cd.readthedocs.io/en/stable/operator-manual/project-specification/)
- [Flux security best practices](https://fluxcd.io/flux/security/best-practices/)

---

[← Previous · 090](090-gke-production-administration-troubleshooting-and-recovery-project.md) · [Chapter index](../README.md) · [Next · Chapter 092 — Policy as Code with Kyverno and Gatekeeper →](092-policy-as-code-with-kyverno-and-gatekeeper.md)
