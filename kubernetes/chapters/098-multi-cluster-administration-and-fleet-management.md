# Chapter 098 — Multi-Cluster Administration and Fleet Management

**Track:** Kubernetes Administration · **Part 20 — Advanced Platform Engineering and Production Operations**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** Kubernetes administrators, SREs, platform engineers, cloud architects  
**Prerequisites:** Chapters 006–010, 041–050, 071–090, 091–097; kubectl, PowerShell 7.4 or newer, Git, read access to cloud cluster inventories, and at least two disposable clusters for the labs.

## Learning outcomes

Verify two independently identified clusters, compare their configuration, route a test request to a known backend and rehearse recovery. Distinguish management access, application availability and data recovery using separate evidence.

**Scenario.** A regional rollout reaches staging A. The dashboard loses contact with A, but clients still receive HTTP 200. The recovery target B reports a healthy deployment. Determine whether to pause changes, restore management access or shift test traffic. Neither a missing dashboard nor a healthy deployment establishes that failover is safe.

## 1. Multi-cluster architecture

| Plane | What it controls | Independent evidence |
|---|---|---|
| Fleet management | Inventory, registration, policy distribution and rollout waves | Registration identity, last successful reconciliation and desired revision |
| Cluster control | Local API, authorization, admission, scheduling and controllers | Authenticated API checks and workload state |
| Application traffic | DNS, global routing, regional frontends and backends | TLS-verified client response identifying the serving site |
| Data | Replication, backups, keys, promotion and writer authority | Recoverable transaction, fencing record and consistency checks |

Each conventional cluster has its own API state and scheduling decisions. A fleet manager coordinates those decisions. It does not automatically provide a shared scheduler, a cross-cluster network or application failover. Clusters can still share a failure domain through identity, DNS, Git, artifact registries, cloud quotas, encryption keys or a management hub.

Choose multiple clusters when isolation, regional latency, capacity or change containment justify the additional security, upgrade and recovery work.

## 2. Fleet topology and tenancy decisions

| Pattern | Benefit | Risk/tradeoff |
|---|---|---|
| Separate staging and production clusters | Stronger change isolation | Environment drift |
| Regional active/passive | Recovery site available | Replication lag, standby cost |
| Regional active/active | Better locality and resilience | Data consistency, traffic control |
| Dedicated tenant clusters | Stronger tenant boundary | High operational cost |
| Multi-cloud fleet | Provider diversification | Identity/network/operations complexity |
| Hub-and-spoke management | Central governance | Management-plane dependency |

Document where applications, data, secrets and DNS live. Do not assume that deploying identical manifests into two clusters automatically creates a disaster recovery capability.

For each dependency identify the failure that would affect both sites, the independent recovery path and the person authorized to use it. An active/passive web tier can still depend on one regional database. Active/active HTTP traffic does not imply that simultaneous database writes are safe.

## 3. Lab 01 — Safe fleet inventory

Use two approved disposable clusters in separate trusted kubeconfig files. Use TLS verification. Obtain the expected API URLs, usernames, fleet IDs and kube-system namespace UIDs from independently verified enrollment records before the exercise. Do not populate the expected values from the session being checked. This example requires distinct direct endpoints and does not cover a shared API proxy.

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
function Read-Ch098Site($site) {
    $entry = [pscustomobject]@{
        Site = $site
        Id = Read-Host "$site approved fleet ID"
        File = Read-Host "$site absolute kubeconfig path"
        Context = Read-Host "$site context name"
        Server = Read-Host "$site approved HTTPS API URL"
        Subject = Read-Host "$site expected Kubernetes username"
        Marker = Read-Host "$site enrolled kube-system UID"
    }
    if (!$entry.Id -or !$entry.Context -or !$entry.Subject -or !$entry.Marker -or
        $entry.Server -notlike 'https://*' -or !(Test-Path -LiteralPath $entry.File -PathType Leaf)) {
        throw 'Incomplete target record'
    }
    $entry.File = (Resolve-Path -LiteralPath $entry.File).Path
    return $entry
}
function Invoke-Ch098Kube($target) {
    kubectl --kubeconfig $target.File --context $target.Context '--request-timeout=15s' @args
    if ($LASTEXITCODE -ne 0) { throw "kubectl failed at $($target.Site)" }
}
function Confirm-Ch098Site($target) {
    $config = Invoke-Ch098Kube $target config view --minify -o json | ConvertFrom-Json
    $cluster = $config.clusters[0].cluster
    if ($cluster.server -cne $target.Server -or $cluster.'insecure-skip-tls-verify') { throw 'Check endpoint and TLS' }
    $who = Invoke-Ch098Kube $target auth whoami -o 'jsonpath={.status.userInfo.username}'
    if ($who -cne $target.Subject) { throw 'Unexpected principal' }
    $uid = Invoke-Ch098Kube $target get namespace kube-system -o 'jsonpath={.metadata.uid}'
    if ($uid -cne $target.Marker) { throw 'Cluster marker changed' }
}
function Confirm-Ch098Pair($left,$right) {
    foreach ($key in @('Site','Id','File','Server','Marker')) {
        if ($left.$key -eq $right.$key) { throw "Duplicate $key" }
    }
    Confirm-Ch098Site $left
    Confirm-Ch098Site $right
}
$a = Read-Ch098Site 'A'
$b = Read-Ch098Site 'B'
$fleet = @($a,$b)
Confirm-Ch098Pair $a $b
foreach ($site in $fleet) {
    $site.Id
    Invoke-Ch098Kube $site version
    Invoke-Ch098Kube $site get nodes -o wide
}
```

Keep this session for all labs. Do not mutate the records or kubeconfig files. The kube-system UID is an additional change detector, not a universal cluster identifier. Restores can preserve it. Check the provider resource ID and account boundary independently. Stop on mismatches, repeated identities, unavailable inventory or insufficient access. Investigate replacements before re-enrollment.

## 4. Lab 02 — Kubeconfig and identity separation

A context selects a cluster, credential configuration and optional default namespace. Context names are local aliases and may be identical in different files. The helpers always pass the file and context explicitly. Avoid ambient context switching, merged credential files and raw kubeconfig exports. Inspect credential plugins and file references before trusting a new configuration.

```powershell
Confirm-Ch098Pair $a $b
foreach ($site in $fleet) {
    $site.Site
    Invoke-Ch098Kube $site auth can-i list pods '--all-namespaces'
    Invoke-Ch098Kube $site auth can-i list deployments.apps '--all-namespaces'
}
```

These are optional inventory permissions for a fleet reader. A negative answer stops the wrapper. Record missing scope and use an approved scoped report if necessary. Do not grant broader rights merely to complete the lab. Listing all Pods is distinct from getting one named Pod. Verify the controller's effective access separately from the operator's. Review short-lived federation, provider account, subscription or project, break-glass expiry and independent audit access.

## 5. Lab 03 — Fleet metadata and ownership

Keep one controlled record per deployment of a cluster. This YAML is a CMDB example and should never be submitted to the Kubernetes API.

```yaml
clusters:
  - id: lab-east-01
    site: A
    environment: staging
    region: east
    ownerTeam: platform
    costCenter: engineering
    accessRecord: inventory/cluster-a
    desiredPath: clusters/a
    recoveryPeer: lab-west-01
  - id: lab-west-01
    site: B
    environment: recovery-test
    region: west
    ownerTeam: platform
    costCenter: engineering
    accessRecord: inventory/cluster-b
    desiredPath: clusters/b
    recoveryPeer: lab-east-01
```

Resolve each accessRecord to protected enrollment data. Record provider resource identity, lifecycle state, creation time, actual region, Kubernetes version, CNI, node pools, maintenance window, backup tier, review expiry, compliance obligations, dependencies and on-call owner. Never store credentials here. Join the fleet registry to provider inventory in both directions to find unmanaged clusters and stale registrations. A decommissioned ID must not silently follow a reused display name.

## 6. Lab 04 — Fleet GitOps repository layout

Use [Chapter 091](091-gitops-with-argo-cd-and-flux.md) to establish one owner per object. Separate cluster registration from application delivery. An editor of a generator's selection labels may influence which clusters receive a change.

| Protected path | Contents |
|---|---|
| base/demo/ | Stateless Deployment and Service from section 13 |
| clusters/a/ and clusters/b/ | Site-specific Kustomize overlays with separate approved pins |
| platform/ | Controllers, admission, namespaces and baseline configuration |
| tests/ | Render, comparison and failure fixtures outside watched paths |

With Argo CD ApplicationSet, review the generated Applications and exact destination list before sync, including whether the local cluster is selected. With Flux, verify each Kustomization's source, target, impersonated identity and remote kubeconfig reference if used. Protect registration secrets, restrict privileges by site and review pruning before removing a target.

Render both overlays for any shared base change. Deliver to A first, verify the applied revision and client response, then approve B independently. A moving shared branch can update both immediately. Use independent revision pins or release gates to preserve the wave boundary.

## 7. Lab 05 — Configuration and drift detection

Compare like-for-like fields against the approved baseline for each site. This read-only example normalizes CRD and StorageClass summaries. Both collections can legitimately be empty.

```powershell
function Get-Ch098Baseline($target) {
    Confirm-Ch098Site $target
    $version = Invoke-Ch098Kube $target version -o json | ConvertFrom-Json
    "version=$($version.serverVersion.gitVersion)"
    $crds = Invoke-Ch098Kube $target get crds -o json | ConvertFrom-Json
    foreach ($crd in $crds.items) {
        foreach ($v in $crd.spec.versions) {
            "crd=$($crd.metadata.name)|$($v.name)|served=$($v.served)|storage=$($v.storage)"
        }
    }
    $classes = Invoke-Ch098Kube $target get storageclasses -o json | ConvertFrom-Json
    foreach ($sc in $classes.items) {
        "storage=$($sc.metadata.name)|$($sc.provisioner)|$($sc.reclaimPolicy)|$($sc.volumeBindingMode)"
    }
}
Confirm-Ch098Pair $a $b
$left = @(Get-Ch098Baseline $a | Sort-Object)
$right = @(Get-Ch098Baseline $b | Sort-Object)
Compare-Object -ReferenceObject $left -DifferenceObject $right -CaseSensitive
```

The marker `<=` means A only and `=>` means B only. A changed value appears as two rows. No output means these fields agree. Check schemas, conversion, default class annotations, zone constraints, encryption, CNI and webhook behavior separately. For each difference record its approving revision or classify it as unexpected or unknown. Never copy region-specific networking or storage settings across sites automatically.

## 8. Lab 06 — Policy consistency and security posture

```powershell
Confirm-Ch098Pair $a $b
foreach ($site in $fleet) {
    $site.Id
    Invoke-Ch098Kube $site get namespace ch098 --show-labels
    Invoke-Ch098Kube $site get 'networkpolicy,rolebinding' -n ch098
}
```

Compare Pod Security Admission enforce, audit and warn labels and versions, cluster defaults, exemptions, Kyverno or Gatekeeper actions and webhook failure settings. Resolve bindings to roles, groups and cloud identities. Include cluster-wide grants, audit retention, image provenance, secrets, key rotation and API exposure in the review.

Run the same permitted and prohibited workload fixtures in each disposable namespace. Record the admitting identity and policy decision. A warning or audit finding still allows admission. A denial from RBAC alone leaves the admission test inconclusive. Check network enforcement separately.

## 9. Lab 07 — Cross-cluster networking and DNS

Evaluate three separate concerns:
1. **User traffic routing:** DNS, global load balancing, CDN or traffic manager.
2. **Service-to-service connectivity:** private network, gateways or multi-cluster service discovery.
3. **Data replication:** database-specific mechanisms and recovery consistency.

A Kubernetes ClusterIP Service is not automatically reachable from another cluster. Multi-Cluster Services, service mesh or provider-specific integrations require supported implementations and explicit network/security setup. Document CIDR overlap, firewall rules, egress, certificates, health checks and regional failure behavior.

With a supported Multi-Cluster Services implementation, check the source ServiceExport, destination ServiceImport, DNS answer and actual endpoint connectivity separately. Discovery alone cannot establish a working route.

**Exercise.** demonstrate that an application in cluster A can reach a deliberately exposed and authorized endpoint in cluster B, with TLS verification and negative access control tests. Repeat from a denied identity with the same destination and confirm the expected policy denial in logs. DNS failure or an expired certificate makes that test inconclusive. Verify that the allowed request still succeeds. Do not expose internal Services to the public internet merely to pass the lab.

## 10. Lab 08 — Fleet observability and alert routing

```powershell
Confirm-Ch098Pair $a $b
foreach ($site in $fleet) {
    $site.Id
    Invoke-Ch098Kube $site get pods -A
    Invoke-Ch098Kube $site get events -A --sort-by=.metadata.creationTimestamp
}
```

Event creation order can differ from the latest occurrence of a repeated event. Save timestamps in UTC and redact sensitive values. Monitor each exporter’s last successful observation independently. Mark stale series unknown and test alert delivery to a sandbox receiver.

Central telemetry should include cluster identity, provider, region, environment, namespace and workload. Alert on control-plane reachability, node readiness, workload SLOs, GitOps drift, admission failures, certificate expiry, storage pressure and backup freshness. Avoid duplicating identical alerts from every cluster without ownership and routing.

**Acceptance:** a test incident is attributed to the correct cluster and reaches the correct on-call owner.

## 11. Lab 09 — Upgrade waves and compatibility

Establish version policy, supported skew, add-on compatibility and maintenance windows. Upgrade in waves:
1. Disposable test.
2. Noncritical staging.
3. DR or canary production cluster (as appropriate).
4. Remaining production fleet.

For managed EKS/AKS/GKE, provider support windows, node images and control-plane sequencing differ. Validate CNI, CSI, DNS, admission webhooks, CRDs, GitOps agents and workload disruption budgets before each wave.

Use kubectl within one minor version of every API server it contacts. Mixed API server versions narrow the supported range. Check provider and component requirements separately.

```powershell
Confirm-Ch098Pair $a $b
foreach ($site in $fleet) {
    $site.Id
    Invoke-Ch098Kube $site get pdb -A
    Invoke-Ch098Kube $site get nodes -o wide
    Invoke-Ch098Kube $site get apiservices
}
```

Check spare capacity and allowed disruptions before eviction. A PDB constrains voluntary evictions through the eviction API. It cannot prevent node failure or govern Deployment rolling updates. Preserve an available recovery peer. Hold the next wave until admission, networking, storage, reconciliation and client SLOs pass for the agreed observation window.

Do not infer fleet compatibility from one healthy control plane. Preserve a documented rollback or forward-fix plan. Managed control-plane downgrades are often unsupported.

## 12. Lab 10 — Backup and recovery boundaries

Backups must cover more than Kubernetes object manifests when applications have durable state. Inventory:
- etcd/control-plane backup responsibility (provider-managed vs self-managed).
- Persistent volume snapshots and cross-region availability.
- Database-native backups, replication and restore tests.
- Secrets and encryption key recovery.
- GitOps repositories, controller bootstrap and external dependencies.
- DNS, ingress and traffic-routing failover.

Define RPO/RTO per application. **A secondary cluster without current recoverable data does not meet a meaningful DR objective.** Use Chapters 071–075 and cloud-specific chapters for platform backup procedures.

The recovery point objective (RPO) limits acceptable data loss in time. The recovery time objective (RTO) limits time to restore the agreed service. For an outage at 10:00 UTC, a verified last consistent point at 09:56 and validated service at 10:18 imply four minutes of exposure and 18 minutes of recovery. Against a five-minute RPO and 15-minute RTO, recovery misses the time target by three minutes. Include detection, decisions, routing and verification in elapsed time. Restore into isolation and validate transactions before claiming a pass.

## 13. Lab 11 — Controlled cross-cluster failover rehearsal

Use a private test route and two dedicated, empty `ch098` namespaces provisioned by the platform owner. Work in an unwatched directory. Replace the all-zero digest with a reviewed BusyBox digest supporting sh and httpd before delivery. Verify the image on each target architecture.

Save `base/demo/workload.yaml`.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo
spec:
  replicas: 2
  selector:
    matchLabels: {app: ch098-demo}
  template:
    metadata:
      labels: {app: ch098-demo}
    spec:
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: web
          image: busybox@sha256:0000000000000000000000000000000000000000000000000000000000000000
          command: ["sh", "-ec", "echo $SITE > /tmp/index.html && exec httpd -f -p 8080 -h /tmp"]
          env:
            - name: SITE
              valueFrom:
                fieldRef:
                  fieldPath: "metadata.labels['site']"
          securityContext:
            allowPrivilegeEscalation: false
            capabilities: {drop: ["ALL"]}
          resources:
            requests: {cpu: 10m, memory: 16Mi}
            limits: {cpu: 100m, memory: 64Mi}
          readinessProbe:
            httpGet: {path: /, port: 8080}
---
apiVersion: v1
kind: Service
metadata:
  name: demo
spec:
  selector: {app: ch098-demo}
  ports:
    - port: 80
      targetPort: 8080
```

Save `base/demo/kustomization.yaml`.

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources: [workload.yaml]
```

Save `clusters/a/kustomization.yaml`. Copy to `clusters/b/kustomization.yaml` and change `site: a` to `site: b`.

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
namespace: ch098
resources: [../../base/demo]
labels:
  - pairs: {site: a}
    includeTemplates: true
    includeSelectors: false
```

From the repository root, inspect both rendered Pod templates and selectors. Server dry-run requires create permission and fresh object names. Stop on conflicts or denied access. This checks admission of the submitted objects only.

```powershell
Confirm-Ch098Pair $a $b
foreach ($site in $fleet) {
    $path = 'clusters/' + $site.Site.ToLowerInvariant()
    kubectl kustomize $path
    if ($LASTEXITCODE -ne 0) { throw 'Render failed' }
    Invoke-Ch098Kube $site -n ch098 create --dry-run=server -k $path
}
```

Use the approved GitOps waves in section 6. Run this check after each sync, first for A, then for B after approval.

This exercise fixes the desired count at two. During a surge, two available replicas can include an old Pod. Require two total nonterminating replicas, both updated, Ready and available. When terminatingReplicas is absent, inspect the Pod list for deletion timestamps before proceeding. Hold on any remaining terminating Pod.

```powershell
function Test-Ch098Rollout($target) {
    Confirm-Ch098Site $target
    $revision = Read-Host 'Approved positive Deployment revision for this site'
    if ($revision -notmatch '^[1-9][0-9]*$') { throw 'Invalid revision' }
    $before = Invoke-Ch098Kube $target -n ch098 get deployment/demo -o json | ConvertFrom-Json
    if (!$before.metadata.uid -or !$before.metadata.generation -or $before.metadata.deletionTimestamp -or
        $before.spec.paused -or $before.spec.replicas -ne 2 -or
        $before.metadata.annotations.'deployment.kubernetes.io/revision' -cne [string]$revision) { throw 'Check selected revision' }
    kubectl --kubeconfig $target.File --context $target.Context -n ch098 rollout status deployment/demo "--revision=$revision" --timeout=180s
    if ($LASTEXITCODE -ne 0) { throw 'Hold the wave' }
    Confirm-Ch098Site $target
    $after = Invoke-Ch098Kube $target -n ch098 get deployment/demo -o json | ConvertFrom-Json
    if ($after.metadata.uid -cne $before.metadata.uid -or $after.metadata.deletionTimestamp -or
        $after.metadata.generation -ne $before.metadata.generation -or
        $after.status.observedGeneration -ne $after.metadata.generation -or
        $after.metadata.annotations.'deployment.kubernetes.io/revision' -cne [string]$revision -or
        $after.spec.paused -or $after.spec.replicas -ne 2 -or $after.status.replicas -ne 2 -or
        $after.status.readyReplicas -ne 2 -or $after.status.updatedReplicas -ne 2 -or
        $after.status.terminatingReplicas -gt 0 -or $after.status.unavailableReplicas -gt 0 -or
        $after.status.availableReplicas -ne 2) { throw 'Hold for stable two-replica rollout evidence' }
    Invoke-Ch098Kube $target -n ch098 get endpointslices -l kubernetes.io/service-name=demo -o yaml
}
Test-Ch098Rollout $a
```

1. The requested Deployment revision is a per-cluster rollout number. Verify the pinned Git revision separately, ready endpoints and TLS response `a` from the private A frontend. Repeat with `Test-Ch098Rollout $b` and expect `b` from B. Correlate request IDs with frontend logs and the actual backend Pods.
2. Record original routing weights, DNS TTL, error and latency limits, rollback owner and start time. Confirm a fresh client reaches A through the test name. Shift only test traffic to B.
3. Check fresh and persistent connections through the test name. Account for DNS caching and connection draining. Stop on mixed responses beyond the agreed window, unhealthy endpoints or SLO breach. Restore the recorded route to healthy A if safe, otherwise isolate the test and escalate.
4. Record the first sustained healthy B interval. Return traffic to A and verify responses and routing logs again.

This measures stateless routing. Stateful promotion additionally requires verified replication position, accepted loss, proof the old writer is fenced and explicit authority to promote. Resynchronize before reversing roles. Never infer writer safety from a DNS switch.

## 14. Lab 12 — Fleet incident: lost API connectivity

First isolate a local selection error. This deliberately looks up a missing context without contacting the API.

```powershell
Confirm-Ch098Pair $a $b
$missing = 'missing-' + [guid]::NewGuid().ToString()
kubectl --kubeconfig $a.File --context $missing config view --minify -o name
if ($LASTEXITCODE -eq 0) { throw 'Unexpected context match' }
Confirm-Ch098Pair $a $b
```

Confirm the error names the missing context. A different error is inconclusive. Expect no controller outage or fleet page from this exercise.

For a separate monitored exercise, use an approved expiring fault limited to a disposable probe’s connection to A. Keep an independent observer and recovery channel. Record the last good sample, first failure, alert destination, concurrent B readings, client responses and controller freshness. Restore the probe path and confirm authenticated reads and alert resolution. A controller with independent connectivity may reconcile throughout. Only claim reconciliation recovery if a controller actually lost access and subsequently reached the desired revision.

During genuine control-plane loss, existing Pods may continue serving while scheduling and replacement stall. Pause changes and verify reachability from independent locations before escalating or shifting traffic.

## 15. Lab 13 — Fleet incident: configuration drift

Test the comparison without changing either cluster. Use an identical baseline copy so only the injected difference can appear.

```powershell
$fixture = @($left) + 'storage=fixture-only|example.invalid/test|Retain|Immediate'
$delta = @(Compare-Object $left $fixture -CaseSensitive)
if ($delta.Count -ne 1 -or $delta[0].SideIndicator -ne '=>') { throw 'Unexpected drift result' }
$delta
```

For a live test, use a dedicated GitOps-managed ConfigMap in B with an explicitly managed, harmless annotation. Record both sites’ revisions and values. With approval, change only that annotation in B. Observe the controller diff or audit event and reconcile the approved value using the owning controller. Verify A stayed unchanged and B converged. If the field is ignored or unmanaged, document the coverage gap. Never disable fleet-wide reconciliation to prolong the test.

## 16. Lab 14 — Capacity and FinOps across clusters

```powershell
Confirm-Ch098Pair $a $b
foreach ($site in $fleet) {
    $site.Id
    Invoke-Ch098Kube $site get nodes -L topology.kubernetes.io/zone
}
```

Optionally run `Invoke-Ch098Kube $a top nodes` and repeat for B where the resource metrics API is available, commonly through Metrics Server. A recent usage sample cannot establish billed capacity or recovery headroom.

At an effective $0.25 per node-hour, four continuously running standby nodes cost $720 over 720 hours. Add disks, load balancers, control planes, replication traffic, egress and shared services. Reconcile discounts and commitments against invoices. Before reducing standby capacity, demonstrate that quota, provisioning time, zone distribution, storage attachment and application warm-up still meet the recovery objective.

## 17. Lab 15 — Fleet governance acceptance

- [ ] Every cluster has a unique identity, owner, environment and inventory record.
- [ ] Cloud accounts/projects/subscriptions and credentials are segregated.
- [ ] GitOps scopes, production approvals and exception process tested.
- [ ] Security baselines and justified differences documented.
- [ ] Network and DNS paths validated with negative security controls.
- [ ] Telemetry and alerts include correct cluster attribution.
- [ ] Upgrade waves and add-on compatibility reviewed.
- [ ] Backups, keys and data restoration paths verified.
- [ ] Cross-cluster failover measured against stated RPO/RTO.
- [ ] API connectivity loss and drift recovery rehearsed.
- [ ] Shared and per-cluster costs reconciled.
- [ ] Runtime evidence and independent technical review recorded.

For each item retain the site IDs, UTC window, expected and actual results, sanitized evidence, owner and unresolved risk. Leave untested items open.

## 18. Fleet operations runbook

| Symptom | First checks | Recovery approach |
|---|---|---|
| Wrong cluster modified | Explicit target, user, audit events, Git revision | Stop changes, assess impact, restore intended state |
| One cluster unreachable | Identity, DNS, network, provider status | Restore access and avoid blind changes |
| GitOps fleet drift | Source revision, controller logs, permissions | Reconcile scoped approved changes |
| Regional application outage | Health, traffic manager, data replication | Execute application-specific DR runbook |
| Upgrade fails on one cluster | API compatibility, CNI/CSI, webhooks | Halt rollout wave, forward-fix or supported rollback |
| Cross-cluster traffic fails | DNS, TLS, routes, firewall, service health | Restore approved network path |
| Cost anomaly | Node-hours, egress, idle pools, storage | Identify billed driver and owner |

## 19. Cleanup and production guardrails

Restore original test routing and remove temporary faults first. Confirm clients have drained. Review the exact GitOps deletion plan for the two demo workloads, Services, test ConfigMap and private frontends. Reconcile one site at a time and verify resource removal, unchanged shared objects, healthy alerts and billing cleanup. Retire only dedicated resources under the owner’s lifecycle process. Keep registrations, backups and shared infrastructure intact.

## References

- [Kubeconfig](https://kubernetes.io/docs/concepts/configuration/organize-cluster-access-kubeconfig/)
- [kubectl auth whoami](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_whoami/)
- [kubectl auth can-i](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)
- [Version skew policy](https://kubernetes.io/releases/version-skew-policy/)
- [Services](https://kubernetes.io/docs/concepts/services-networking/service/)
- [NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [EndpointSlices](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Kustomize](https://kubernetes.io/docs/tasks/manage-kubernetes-objects/kustomization/)
- [Disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [kubectl top](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_top/)
- [Argo CD cluster generator](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators-Cluster/)
- [Flux Kustomizations](https://fluxcd.io/flux/components/kustomize/kustomizations/)
- [Multi-Cluster Services API](https://multicluster.sigs.k8s.io/concepts/multicluster-services-api/)

**Draft.** Local API checks cover a subset of these exercises. Full fleet execution and independent review remain pending.

---

[← Previous · 097](097-gpu-scheduling-and-ai-workloads.md) · [Chapter index](../README.md) · [Next · Chapter 099 — Production Change Management and SRE Runbooks →](099-production-change-management-and-sre-runbooks.md)
