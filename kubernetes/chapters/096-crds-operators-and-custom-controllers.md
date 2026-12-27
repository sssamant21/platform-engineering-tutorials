# Chapter 096 — CRDs, Operators and Custom Controllers

**Track:** Kubernetes Administration · **Part 20 — Advanced Platform Engineering and Production Operations**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** Kubernetes administrators, SREs, platform engineers, operator developers  
**Prerequisites:** Chapters 011–015, 036–045, 091–095; kubectl, PowerShell 7.4 or newer, Git, a disposable Kubernetes cluster; optional Go/Operator SDK or Kubebuilder environment.

## Learning outcomes

Register and validate an API, distinguish persistence from reconciliation, and diagnose a stale Ready condition. Review controller permissions, deletion behavior, conversion and recovery before operating a production extension.

**Two separate exercises.** Sections 3–10 use a dedicated disposable cluster and an AppConfig API without a controller. Section 7 also runs offline. Sections 11–17 use a separately approved operator and its own resource type where live behavior is required. Record unexecuted work as Not run. Never install an operator to watch the teaching API.

## 1. Architecture: desired state and reconciliation

A team commits an AppConfig requesting two replicas. The API returns success, but no Pods appear. Which component was supposed to create them?

| Layer | Responsibility | Evidence |
|---|---|---|
| CustomResourceDefinition (CRD) | Registers a resource type and describes its scope, versions, schema and subresources | Established condition and API discovery |
| Custom resource (CR) | Records an instance of the desired configuration | Object UID, spec and generation |
| Controller | Reads current state and converges on the desired result through repeated reconciliation | Child ownership, applied changes and fresh status |
| Operator | Encodes domain procedures such as database bootstrap, backups, upgrades or failover | Domain checks, recovery evidence and service health |

A CRD provides an API without requiring a separate API server. An APIService can register an aggregated API backed by another server. Admission webhooks evaluate requests before persistence. They do not continuously repair drift. For the controller-free AppConfig, a stored object with no children is the expected result.

## 2. Key API design principles

- Use a stable API group, meaningful plural/singular/kind names and a versioning plan.
- Define structural OpenAPI v3 schemas with validation and clear defaults.
- Keep `spec` as user intent and `status` as controller-observed state.
- Use `status.observedGeneration` and conditions to distinguish current from stale status.
- Reconcile idempotently and tolerate repeated events and partial failures.
- Use exponential retry/backoff, avoid hot loops and expose controller health metrics.
- Grant only required RBAC verbs and scopes.
- Plan deletion, finalizer behavior and data retention before deployment.
- Use a ConfigMap for simple configuration or an existing workload API when its lifecycle already fits. Reserve new API types for a stable domain contract.

## 3. Lab 01 — Discover installed API extensions

Use a fresh PowerShell 7 session, a trusted dedicated kubeconfig with TLS verification and an independent record of the approved endpoint and username. Keep this session through cleanup. Abort on a mismatch, missing access or concurrent management.

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$kube = Read-Host 'Absolute path to disposable kubeconfig'
$ctx = Read-Host 'Approved context'
$server = Read-Host 'Expected API URL'
$subject = Read-Host 'Expected Kubernetes username'
if (!(Test-Path -LiteralPath $kube -PathType Leaf) -or !$ctx -or !$subject -or $server -notlike 'https://*') { throw 'Check target inputs' }
$ns = 'ch096'
$type = 'appconfigs.platform.example.com'
$crd = "crd/$type"
function Invoke-Ch096Kube {
    kubectl --kubeconfig $kube --context $ctx @args
    if ($LASTEXITCODE -ne 0) { throw 'kubectl failed' }
}
function Confirm-Ch096Target {
    $view = Invoke-Ch096Kube config view --minify -o json | ConvertFrom-Json
    $remote = $view.clusters[0].cluster
    if ($remote.'insecure-skip-tls-verify') { throw 'TLS certificate verification is disabled' }
    $url = $remote.server
    if ($url -cne $server) { throw 'Unexpected endpoint' }
    $who = Invoke-Ch096Kube auth whoami -o 'jsonpath={.status.userInfo.username}'
    if ($who -cne $subject) { throw 'Unexpected principal' }
}
Confirm-Ch096Target
Invoke-Ch096Kube version
Invoke-Ch096Kube get crds
Invoke-Ch096Kube get apiservices
Invoke-Ch096Kube get 'validatingwebhookconfigurations,mutatingwebhookconfigurations'
Invoke-Ch096Kube get deployments -A
```

Record the serving and storage versions of an existing extension if available. Confirm with the owner that no controller, webhook or GitOps application claims the teaching group. Reserve the namespace and API exclusively. A namespaced CR still requires a cluster-wide CRD. Deleting the definition can delete every instance across all namespaces.

## 4. Lab 02 — Define a safe sample CRD

Save `appconfig-crd.yaml`. Requiring spec at the root closes a validation gap. Requiring replicas and image inside spec alone would allow the entire parent to be absent. The pattern rejects whitespace in the image field. It cannot verify provenance, registry authorization or pullability. The list map key identifies one condition per type.

```yaml
apiVersion: apiextensions.k8s.io/v1
kind: CustomResourceDefinition
metadata:
  name: appconfigs.platform.example.com
spec:
  group: platform.example.com
  scope: Namespaced
  names:
    plural: appconfigs
    singular: appconfig
    kind: AppConfig
    shortNames: [acfg]
  versions:
  - name: v1alpha1
    served: true
    storage: true
    schema:
      openAPIV3Schema:
        type: object
        required: [spec]
        properties:
          spec:
            type: object
            required: [replicas, image]
            properties:
              replicas:
                type: integer
                minimum: 0
                maximum: 5
              image:
                type: string
                minLength: 1
                pattern: '^[^[:space:]]+$'
          status:
            type: object
            properties:
              observedGeneration:
                type: integer
                format: int64
              readyReplicas:
                type: integer
                minimum: 0
              conditions:
                type: array
                x-kubernetes-list-type: map
                x-kubernetes-list-map-keys: [type]
                items:
                  type: object
                  required: [type, status, lastTransitionTime, reason, message]
                  properties:
                    type:
                      type: string
                    status:
                      type: string
                      enum: ["True", "False", "Unknown"]
                    observedGeneration:
                      type: integer
                      format: int64
                      minimum: 1
                    lastTransitionTime:
                      type: string
                      format: date-time
                    reason:
                      type: string
                    message:
                      type: string
    subresources:
      status: {}
```

**Approved staging creation.** Use create so an existing object cannot be adopted. Stop if either name exists. A server preview does not persist the API. Wait for establishment and discovery before submitting instances. Reconcile a partial run with the owner before retrying.

```powershell
Confirm-Ch096Target
Invoke-Ch096Kube auth can-i create customresourcedefinitions.apiextensions.k8s.io
Invoke-Ch096Kube auth can-i create namespaces
Invoke-Ch096Kube create '--dry-run=server' -f './appconfig-crd.yaml'
$nsUid = Invoke-Ch096Kube create namespace $ns -o 'jsonpath={.metadata.uid}'
$crdUid = Invoke-Ch096Kube create -f './appconfig-crd.yaml' -o 'jsonpath={.metadata.uid}'
function Confirm-Ch096Lab {
    Confirm-Ch096Target
    $currentNs = Invoke-Ch096Kube get namespace $ns -o 'jsonpath={.metadata.uid}'
    $currentCrd = Invoke-Ch096Kube get $crd -o 'jsonpath={.metadata.uid}'
    if (!$nsUid -or !$crdUid -or $currentNs -cne $nsUid -or $currentCrd -cne $crdUid) { throw 'Lab identity changed' }
}
Confirm-Ch096Lab
Invoke-Ch096Kube wait '--for=condition=Established' $crd '--timeout=90s'
Invoke-Ch096Kube api-resources '--api-group=platform.example.com'
$schemaReady = $false
foreach ($attempt in 1..15) {
    $description = kubectl --kubeconfig $kube --context $ctx explain appconfigs.spec '--api-version=platform.example.com/v1alpha1' 2>&1
    if ($LASTEXITCODE -eq 0) {
        $schemaReady = $true
        $description
        break
    }
    if (($description | Out-String) -notmatch "couldn't find resource|not found|not yet available") { throw "Schema lookup failed: $description" }
    Start-Sleep -Seconds 2
}
if (!$schemaReady) { throw 'Review OpenAPI publication and access' }
```

Expect the namespaced AppConfig API with v1alpha1 served and selected for storage. OpenAPI publication can lag behind Established. Retry only temporary schema lookup failures. Investigate other errors immediately. If discovery lags, check NamesAccepted, Established and the published schema before continuing.

## 5. Lab 03 — Create and validate a custom resource

Save `appconfig-sample.yaml`. The reserved example image is inert data. No workload will pull it in this exercise.

```yaml
apiVersion: platform.example.com/v1alpha1
kind: AppConfig
metadata:
  name: demo
  namespace: ch096
spec:
  replicas: 2
  image: registry.example.com/lab/demo:v1
```

Before persisting demo, create independent copies for the following tests. Keep the original name and namespace. A new name is unnecessary because every preview is nonpersistent.

| File | Change | Expected result |
|---|---|---|
| zero.yaml | replicas set to 0 | Accepted |
| five.yaml | replicas set to 5 | Accepted |
| missing.yaml | Remove the entire spec | Rejected for missing spec |
| high.yaml | replicas set to 6 | Rejected at spec.replicas |
| blank.yaml | image set to a quoted space | Rejected at spec.image |

```powershell
Confirm-Ch096Lab
foreach ($file in @('appconfig-sample.yaml','zero.yaml','five.yaml')) {
    Invoke-Ch096Kube -n $ns create '--dry-run=server' '--validate=strict' -f $file
}
foreach ($file in @('missing.yaml','high.yaml','blank.yaml')) {
    kubectl --kubeconfig $kube --context $ctx -n $ns create '--dry-run=server' '--validate=strict' -f $file
    $code = $LASTEXITCODE
    if ($code -eq 0) { throw "Unexpected admission of $file" }
    "$file returned $code. Verify the field and reason."
}
```

Require the intended field error for each case. A transport, authorization or unrelated admission failure is inconclusive. Unknown fields may be rejected by strict validation or pruned under other validation modes. Inspect the stored result.

**Approved staging creation.** Record the instance UID, initial generation and absence of generated Deployments.

```powershell
Confirm-Ch096Lab
$demoUid = Invoke-Ch096Kube -n $ns create -f './appconfig-sample.yaml' -o 'jsonpath={.metadata.uid}'
function Get-Ch096Demo {
    Confirm-Ch096Lab
    $item = Invoke-Ch096Kube -n $ns get $type demo -o json | ConvertFrom-Json
    if (!$demoUid -or $item.metadata.uid -cne $demoUid) { throw 'Instance changed' }
    return $item
}
$initial = Get-Ch096Demo
$initial.spec
$initial.metadata.generation
Invoke-Ch096Kube -n $ns get deployments
```

## 6. Lab 04 — Understand spec, status and generations

With the status subresource enabled, the main resource endpoint ignores status writes. The status endpoint isolates controller reporting from desired state. For this schema, changing spec increments generation. Metadata-only and status-only changes do not. resourceVersion is an opaque concurrency token and can change on either kind of write.

**Approved staging change.** Change the replica intent once with an optimistic concurrency check. Use a merge patch file named `replicas.json` generated from the current object. Run in a clean working directory. Include the original UID and resourceVersion. If the server reports a conflict, read the object again, compare identity and intent and obtain a fresh review before retrying. Never increment the token yourself.

```powershell
$before = Get-Ch096Demo
if ($before.spec.replicas -ne 2 -or $before.metadata.deletionTimestamp) { throw 'Review current state' }
if (!$before.metadata.generation -or !$before.metadata.resourceVersion) { throw 'Missing concurrency token' }
$patch = @{ metadata = @{ uid = $demoUid; resourceVersion = $before.metadata.resourceVersion }; spec = @{ replicas = 3 } }
$patch | ConvertTo-Json -Depth 4 | Out-File -LiteralPath './replicas.json' -Encoding utf8NoBOM -NoClobber
Confirm-Ch096Lab
Invoke-Ch096Kube -n $ns patch $type demo '--type=merge' '--patch-file=replicas.json'
$after = Get-Ch096Demo
if ($after.metadata.deletionTimestamp -or !$after.metadata.resourceVersion -or
    $after.metadata.resourceVersion -ceq $before.metadata.resourceVersion -or
    $after.spec.replicas -ne 3 -or $after.metadata.generation -ne ($before.metadata.generation + 1)) { throw 'Unexpected generation' }
$after.status
```

Expect no controller-written status. On conflict, inspect the live object and writer before preparing a new patch. In a controller-backed API, compare observedGeneration with the generation just read. A current generation means the controller observed that intent. Require a current Ready condition and domain checks before declaring success. Preserve lastTransitionTime when the condition status has not changed.

## 7. Lab 05 — Reconciliation algorithm walkthrough

Watches normally enqueue a namespace and name. The worker reads current state because events can repeat, coalesce or arrive after a newer update. An object with the same name but a new UID is a different owner.

1. Fetch the current CR. Stop on NotFound. Retry transient failures with rate limiting.
2. Handle deletion first. If this controller owns a finalizer, complete idempotent cleanup before removing only its own entry. Otherwise return without provisioning.
3. For external lifecycle obligations, persist the finalizer before provisioning and re-read. Key external operations by UID and use provider idempotency or lookup to survive a crash after creation.
4. Validate the current intent. Create a missing child or patch only owned differences. Refuse a same-name child owned by someone else. On conflict re-fetch and recompute.
5. Read child readiness, publish changed conditions for the generation actually processed and avoid unconditional writes. Watch owned children and dependencies. Use bounded requeues for external state changes.

**Offline decision exercise.** This pure function models a single child and one external cleanup obligation. It returns the next action without calling Kubernetes. It assumes the desired child spec is valid and the observation is current.

```powershell
function Get-Ch096Action {
    param([bool]$Deleting,[bool]$OwnFinalizer,[bool]$Clean,
          [ValidateSet('Missing','Foreign','Drift','Pending','Ready')][string]$Child,
          [bool]$StatusCurrent)
    if ($Deleting) {
        if (!$OwnFinalizer) { return 'Stop' }
        if (!$Clean) { return 'CleanExternal' }
        return 'RemoveOwnFinalizer'
    }
    if (!$OwnFinalizer) { return 'PersistFinalizer' }
    if ($Child -eq 'Foreign') {
        if ($StatusCurrent) { return 'AwaitOwnershipChange' }
        return 'ReportConflict'
    }
    if ($Child -eq 'Missing') { return 'CreateChild' }
    if ($Child -eq 'Drift') { return 'PatchOwnedFields' }
    if (!$StatusCurrent) { return 'PublishStatus' }
    if ($Child -eq 'Pending') { return 'AwaitChild' }
    return 'NoWrite'
}
Get-Ch096Action $false $true $false Ready $true
Get-Ch096Action $true $true $false Missing $false
```

Expect NoWrite and CleanExternal. StatusCurrent means the entire desired status already matches, including readiness. When an ownership conflict is already reported, await an ownership event or bounded recheck. Never adopt a foreign child automatically. The model does not run a controller or guarantee exactly-once effects.

## 8. Lab 06 — Owner references and garbage collection

A namespaced dependent can reference a namespaced owner in the same namespace or a cluster-scoped owner. A cluster-scoped dependent can reference only a cluster-scoped owner. Cross-namespace owner references are invalid. Inspect UIDs, not just names.

```powershell
Confirm-Ch096Lab
Invoke-Ch096Kube get 'deployments,replicasets,pods' -A -o 'custom-columns=NS:.metadata.namespace,NAME:.metadata.name,UID:.metadata.uid,OWNER:.metadata.ownerReferences[*].kind,OWNERUID:.metadata.ownerReferences[*].uid'
Invoke-Ch096Kube get events -A '--sort-by=.metadata.creationTimestamp'
```

On an existing approved workload trace a Pod to its ReplicaSet and then to the Deployment by owner UID. If none exist, mark the exercise Not run. Background deletion allows dependents to be collected later. Foreground deletion retains the owner while blocking dependents are processed. Orphaning leaves dependents behind. Confirm retention requirements before assigning ownership to durable resources. Kubernetes garbage collection cannot by itself retire an external database.

## 9. Lab 07 — Finalizers and deletion lifecycle

A delete request for an object with finalizers sets deletionTimestamp while the object remains visible. After deletion begins, new finalizers cannot be added. Existing entries can be removed. Do not assume ordering among controllers.

```powershell
$demo = Get-Ch096Demo
$demo.metadata.finalizers
$demo.metadata.deletionTimestamp
```

Expect neither field to be populated in this lab. Do not add a finalizer to this controller-free CR. For a stuck deletion, map each key to its responsible controller, inspect retries and permissions, check external state and verify backup or retention obligations. Restore the cleanup path and observe completion. Removing an entry manually can abandon live resources.

## 10. Lab 08 — Controller deployment and RBAC

Separate read access to the CR, permission to update status and writes to child resources. Save `observer-role.yaml` for review only. This namespaced Role describes a status reporter. It grants no access until bound and cannot create Deployments, edit spec, manage finalizers or acquire a Lease.

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: appconfig-reporter
  namespace: ch096
rules:
  - apiGroups: ["platform.example.com"]
    resources: ["appconfigs"]
    verbs: ["get", "list", "watch"]
  - apiGroups: ["platform.example.com"]
    resources: ["appconfigs/status"]
    verbs: ["get", "patch", "update"]
```

```powershell
Confirm-Ch096Lab
Invoke-Ch096Kube -n $ns create '--dry-run=server' -f './observer-role.yaml'
Invoke-Ch096Kube -n $ns auth can-i update $type '--subresource=status'
Invoke-Ch096Kube -n $ns get 'serviceaccounts,roles,rolebindings'
```

The access check tests the current operator of kubectl. A negative result stops the wrapper and can be appropriate for a restricted user. In a real controller audit use the actual group-qualified resource, namespace and identity. With approved impersonation include the ServiceAccount groups as in [Chapter 093](093-multi-tenancy-and-namespace-governance.md). A Forbidden impersonation request is inconclusive. A status grant cannot authorize general metadata patches. Review the actual finalizer write path and child permissions separately.

For replicated controllers using leader election inspect Lease permissions in the election namespace, holder identity and renewal times. Leadership coordinates workers but does not fence external writes. Preserve idempotency and domain-specific fencing.

## 11. Lab 09 — Operator installation and lifecycle

Choose a disposable, noncritical operator from your organization's approved catalog, or use a local Kubebuilder/Operator SDK example with pinned versions. Keep it separate from AppConfig. Record the approved operator namespace, Deployment and resource kind. Before installation review the following items.

- CRDs and their schema/versions.
- Controller Deployments and ServiceAccounts.
- ClusterRoles, Roles and bindings.
- Admission/conversion webhooks and certificates.
- Required metrics, health probes and leader election.
- Supported Kubernetes versions and upgrade paths.
- Data ownership and uninstall behavior.

```powershell
Confirm-Ch096Target
$opNs = Read-Host 'Approved operator namespace'
$opName = Read-Host 'Approved controller Deployment'
if ($opNs -cnotmatch '^[a-z0-9][a-z0-9-]*$' -or $opName -cnotmatch '^[a-z0-9][a-z0-9.-]*$') { throw 'Check names' }
Invoke-Ch096Kube -n $opNs get 'deployments,pods,serviceaccounts,leases'
Invoke-Ch096Kube -n $opNs rollout status "deployment/$opName" '--timeout=180s'
```

**Acceptance:** the operator becomes healthy and reconciles one approved disposable custom resource. Installation alone does not demonstrate correct reconciliation.

## 12. Lab 10 — Controller observability

Continue only for the approved Deployment from section 11. For other packaging use its actual workload and container names.

```powershell
Confirm-Ch096Target
Invoke-Ch096Kube -n $opNs get "deployment/$opName" -o wide
Invoke-Ch096Kube -n $opNs logs "deployment/$opName" '--all-containers=true' '--since=15m' '--tail=100'
Invoke-Ch096Kube -n $opNs get events '--sort-by=.metadata.creationTimestamp'
```

A Deployment log query may select a single Pod. Inspect the elected leader, other replicas and previous crashed containers as needed. Keep logs restricted and redact identifiers or credentials. Check the managed resource namespace too.

Track reconciliation errors and duration, queue depth and retries, leadership changes and time since the latest desired generation was observed. Verify metric names and labels against the installed version. A rising queue with low error counts can indicate slow dependencies or stalled workers. Page on sustained impact and avoid unbounded per-object labels.

## 13. Lab 11 — Failure injection and recovery

Use the approved operator from section 11. The AppConfig schema has no controller that can detect a failed pull. Never induce failure by stopping a shared operator or revoking its permissions.

**Tabletop example.** At 12:00 UTC a new desired image creates generation 8. The last successful Ready condition still reports generation 7. At 12:02 a child Pod reports ImagePullBackOff. The controller records generation 8 and Ready=False. A corrected Git revision at 12:05 creates generation 9. At 12:09 the operator reports generation 9 and Ready=True, and a client check succeeds. Time to first observed failure was two minutes and verified recovery took nine. These are synthetic times.

For a separately approved rehearsal, select one reversible dependency fault supported by the operator. Capture the CR UID, desired revision, child event, first alert receipt, corrective commit, current condition, client result and any leaked external resources. Use a predefined stop time and rollback owner. A controller outage can strand future recovery even while existing workloads serve traffic.

## 14. Lab 12 — CRD versioning and conversion

Inspect the teaching API while it still exists.

```powershell
Confirm-Ch096Lab
$definition = Invoke-Ch096Kube get $crd -o json | ConvertFrom-Json
$definition.spec.versions | Select-Object -Property @('name','served','storage')
$definition.status.storedVersions
```

Expect v1alpha1 served and selected for storage. A CRD can serve several versions but must have exactly one storage version. The storage flag selects the encoding for new writes. Reading an older object through another served version does not rewrite it. The storedVersions list tracks possible storage versions and is not a per-object inventory.

### Migration rehearsal for a separate test API

1. Back up objects, external state and the definition. Identify API clients, manifests, controllers and original stored versions. Test a restore.
2. Add the new served version while keeping the old one usable. None conversion changes the API version without translating fields. Renaming spec.image to spec.containerImage requires explicit translation or another compatible migration strategy.
3. For webhook conversion test both directions, defaulting, field preservation, certificate trust, availability and read/write failures. Verify round trips with realistic data. Webhook unavailability can break reads and lists that require conversion.
4. Upgrade clients and controller compatibility in the supported order. Select the new storage version and migrate existing records with a supported storage migrator or controlled rewrite. Track failures, retries and concurrent writers.
5. Verify migration independently before retiring the old entry from status.storedVersions through the supported procedure. Never edit that list to simulate migration. Confirm no client requires the old endpoint before disabling serving and removing the old version.

Record the last reversible step. If old clients cannot represent new fields, a binary downgrade can lose data. Prefer a tested forward fix or restore plan.

## 15. Lab 13 — GitOps and operator interactions

Operators and GitOps controllers are **both** reconcilers. Prevent competing ownership.

- GitOps typically owns the CRD/operator installation and declarative custom-resource `spec`.
- The operator owns generated child objects and custom-resource `status`.
- GitOps diff configuration may need to ignore operator-managed fields, with narrowly scoped justification.
- Avoid GitOps pruning a CRD while live CRs remain.
- Sequence CRD upgrades, controller upgrades and CR schema changes carefully.

**Exercise.** make an approved custom-resource spec change through Git and observe operator reconciliation. Record the delivered commit, new CR generation, operator observation, child revision and client response. Confirm GitOps does not continually revert operator-written status or child-object defaults.

## 16. Lab 14 — Security and supply-chain review

Check controller image provenance, digest pinning, RBAC least privilege, network egress, ServiceAccount tokens, webhook certificates, pod security, admission failure policies, vulnerability scanning and release support.

Review these questions with both platform and tenant owners.

- Can the operator read Secrets across namespaces?
- Does it create cluster-wide roles or webhooks?
- Does it require privileged containers or host access?
- Can a tenant's custom resource cause actions in another namespace?
- Are externally managed cloud resources created or deleted?
- Are status messages safe from credential leakage?

Test a permitted request and a prohibited cross-tenant reference using a safe preview or disposable fixture. A tenant able to write CRs may induce actions using the controller’s broader permissions. Enforce destination and identity restrictions in admission and in the controller before side effects. Never include credentials in status or events.

## 17. Lab 15 — Upgrade and rollback rehearsal

Record the following before a separately approved upgrade.

1. Installed operator and CRD versions.
2. Supported Kubernetes compatibility.
3. CRD schema and storage-version changes.
4. Controller Deployment rollout strategy.
5. Backup/restore of CRs and external state.
6. Webhook availability and certificate rotation.
7. Forward and backward compatibility limits.
8. Recovery path if the old controller cannot read new CRs.

For CRDs supplied in a Helm chart’s crds directory, plan a separate lifecycle. Helm skips existing CRDs and does not upgrade or delete them through that mechanism. Check whether the vendor manages CRDs differently.

Run the vendor-supported upgrade path and validate existing CRs, controller health and child resources. **Helm rollback alone may not revert CRDs or persisted custom-resource schema/data.** Treat rollback as a separately tested plan.

## 18. Lab 16 — Production-style troubleshooting runbook

| Symptom | Inspect | Typical root cause | Safe response |
|---|---|---|---|
| `no matches for kind` | CRD existence, served versions, API discovery | CRD missing/version mismatch | Verify the intended cluster and refresh discovery before installation |
| CR exists but nothing happens | Controller Pods, watches, logs, RBAC | Controller absent/unhealthy | Restore controller and permissions |
| CR `Ready` stale | Condition generation, CR generation and controller health | Reconcile stalled | Investigate queue/errors |
| Object stuck Terminating | Finalizers, deletionTimestamp, logs | Cleanup blocked | Repair cleanup dependency |
| API request hangs/rejects | Operation, version, endpoints and TLS | Admission or conversion failure | Check failurePolicy for admission and restore conversion availability for affected versions |
| Operator upgrade breaks CRs | Storage versions, schemas, release notes | Incompatible version transition | Use tested migration/rollback |
| Reconcile loop high CPU | Logs, events, write frequency | Unconditional writes/hot retry | Fix controller logic/backoff |
| Child objects unexpectedly change | ownerRefs, managedFields, GitOps | Competing reconcilers | Clarify field ownership |

## 19. Operational acceptance

Record Pass, Fail or Not run with API server and controller versions, UTC time, evidence and owner. Distinguish API-only checks, decision simulations and actual operator execution.

- [ ] CRD group, scope, kind, schema and versions reviewed.
- [ ] Valid CR accepted and invalid CR rejected by schema.
- [ ] Controller-free CR does not falsely appear reconciled.
- [ ] Real controller reconciliation observed with current status.
- [ ] RBAC, ServiceAccount and cluster-scoped permissions reviewed.
- [ ] Owner references, garbage collection and finalizers understood.
- [ ] Controller logs, metrics and actionable alerts verified.
- [ ] Failure and recovery simulation completed in staging.
- [ ] CRD upgrade/conversion and rollback risks documented.
- [ ] GitOps ownership conflicts tested.
- [ ] Supply-chain and tenant isolation review completed.
- [ ] Runtime evidence and independent technical review recorded.

## 20. Cleanup

**Approved teardown of the teaching instance only.** Require exclusive ownership throughout cleanup. Stop after partial runs, name reuse, unexpected finalizers, dependencies or concurrent changes. Check that no GitOps parent can recreate the objects. The UID checks cannot prevent a simultaneous replacement. Preserve the evidence first.

```powershell
$final = Get-Ch096Demo
if ($final.metadata.finalizers -or $final.metadata.deletionTimestamp) { throw 'Review deletion dependencies' }
$inventory = Invoke-Ch096Kube get $type -A -o json | ConvertFrom-Json
if ($inventory.items.Count -ne 1 -or $inventory.items[0].metadata.uid -cne $demoUid) { throw 'Unexpected inventory' }
Invoke-Ch096Kube -n $ns delete $type demo '--timeout=90s'
Confirm-Ch096Lab
$remaining = Invoke-Ch096Kube get $type -A -o json | ConvertFrom-Json
if ($remaining.items.Count -ne 0) { throw 'Instances remain' }
```

**Separate CRD retirement approval.** Only for this freshly created teaching API on the disposable cluster, verify the definition UID again, freeze writes and confirm a successful empty inventory across all namespaces. An authorization failure cannot establish emptiness.

```powershell
Confirm-Ch096Lab
if ((Read-Host 'Enter approved teaching CRD UID') -cne $crdUid) { throw 'Cancelled' }
$remaining = Invoke-Ch096Kube get $type -A -o json | ConvertFrom-Json
if ($null -eq $remaining.items -or $remaining.items.Count -ne 0) { throw 'Review inventory' }
Invoke-Ch096Kube delete $crd '--timeout=90s'
Invoke-Ch096Kube get $crd '--ignore-not-found'
```

Leave namespace retirement to its owner after a complete inventory and UID check. The unrelated operator, its resources, its CRDs and its data require their own vendor-approved lifecycle. Never delete a shared definition to fix a single instance.

## References

- [Custom resources](https://kubernetes.io/docs/concepts/extend-kubernetes/api-extension/custom-resources/)
- [CRD schemas and subresources](https://kubernetes.io/docs/tasks/extend-kubernetes/custom-resources/custom-resource-definitions/)
- [CRD versioning and migration](https://kubernetes.io/docs/tasks/extend-kubernetes/custom-resources/custom-resource-definition-versioning/)
- [Controller pattern](https://kubernetes.io/docs/concepts/architecture/controller/)
- [Operator pattern](https://kubernetes.io/docs/concepts/extend-kubernetes/operator/)
- [Owners and dependents](https://kubernetes.io/docs/concepts/overview/working-with-objects/owners-dependents/)
- [Finalizers](https://kubernetes.io/docs/concepts/overview/working-with-objects/finalizers/)
- [kubectl auth can-i](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)
- [Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [Leases](https://kubernetes.io/docs/concepts/architecture/leases/)
- [Helm CRD lifecycle](https://helm.sh/docs/chart_best_practices/custom_resource_definitions/)
- [Kubebuilder envtest](https://book.kubebuilder.io/reference/envtest)
- [Controller metrics](https://book.kubebuilder.io/reference/metrics-reference)

**Status — Draft.** Full operator execution, upgrade and recovery rehearsals and independent technical review remain pending.

---

[← Previous · 095](095-gitops-and-governance-project.md) · [Chapter index](../README.md) · [Next · Chapter 097 — GPU Scheduling and AI Workloads →](097-gpu-scheduling-and-ai-workloads.md)
