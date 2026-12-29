# Chapter 047 — Argo CD High Availability, Scaling and Production Resilience

**Track:** GitLab CI/CD, Helm, GitOps & Argo CD — Enterprise Tutorial Series  
**Part 10:** Argo CD Security, Multi-Tenancy and High Availability  
**Chapter:** 047 / 100  
**Audience:** Platform Engineers, Kubernetes Administrators, SREs, DevSecOps Engineers

> **Safety:** Run failure injection only in a disposable staging cluster with a tested recovery path. Never delete production Redis, Argo CD application state, or cluster credentials as a resilience experiment.

## 1. Learning objectives

By the end of this chapter, you can:

1. Explain the availability boundaries of the Argo CD API server, application controller, repository server, Redis, ApplicationSet controller, and Dex or external OIDC.
2. Render a versioned HA configuration and verify replica placement, readiness, disruption budgets and dependencies.
3. Capacity-plan reconciliation and manifest generation without indiscriminately raising concurrency.
4. Troubleshoot repository timeouts, controller backlog, API failures, OOMKills, and Redis outages.
5. Perform controlled staging failure tests and validate recovery using measurable acceptance criteria.
6. Design GitOps recovery so that cluster workloads continue serving while the control plane is unavailable.

## 2. Reference architecture and availability model

The ApplicationSet controller generates Applications. The application controller compares desired manifests from repo-server with live state from the Kubernetes API. The API server serves the UI and CLI. Authentication can use an external provider directly or through Dex. Monitor those paths separately from the HTTP requests reaching your application.

Argo CD is a **reconciliation control plane**, not an application data plane. If Argo CD is unavailable, already-running workloads generally keep serving traffic; new GitOps changes, drift correction and sync operations may be delayed. This is not a guarantee of application availability: workloads can still fail independently, and Argo CD-managed automation may be required to repair them.

| Component | Availability concern | Primary operational signal |
| --- | --- | --- |
| `argocd-server` | API/UI access, authentication, CLI operations | API success rate, latency, ready replicas |
| `argocd-repo-server` | Git/Helm/Kustomize manifest generation | Generation latency/errors, CPU, memory |
| `argocd-application-controller` | Cluster reconciliation and application state | Queue backlog, reconciliation duration, errors |
| Redis | Transient cache/coordination dependency | Availability, failover, connection errors |
| ApplicationSet controller | Application generation and lifecycle | Generator errors, controller availability |
| Dex / external OIDC | User authentication | Login failures, provider reachability |
| Kubernetes API / etcd | Cluster state and deployment operations | API latency, 429/5xx, connectivity |

**Critical distinction:** Multiple controller pods do not automatically mean all replicas actively reconcile every application. HA sharding, leadership and behavior depend on the installed Argo CD version and configuration. Validate effective distribution in metrics and logs.

## 3. Prerequisites and baseline capture

Use a disposable non-production cluster and a dedicated change record. Use Bash, jq, Helm, kubectl, the Argo CD CLI and a metrics stack. For live commands use the verified `lab_kube` and `lab_argo` helpers from [Chapter 038](../08-argocd-fundamentals-installation/038-argocd-cli-ui-authentication-repository-connectivity.md). Confirm the CLI endpoint and Kubernetes context identify the same authorized installation. Use a private terminal. Do not export raw values, ConfigMaps, rendered Secrets or unsanitized logs.

```bash
lab_kube get nodes -L topology.kubernetes.io/zone
lab_kube -n argocd get deploy,sts,pods -o wide
lab_kube -n argocd get pdb,svc,ingress
lab_kube -n argocd get applications.argoproj.io,applicationsets.argoproj.io
lab_argo version
helm --kube-context "$ctx" -n argocd list
```

Record the authoritative installation owner, release and image versions, replica counts, resource requests/limits, node and zone placement, restarts, utilization, Application count and reconcile latency. Record time, baseline duration, expected traffic, acceptable errors, recovery deadline and abort conditions before any drill. A missing Helm release can mean a different deployment owner.

## 4. Render a versioned HA baseline

Use the community Argo Helm chart `argo-cd` **10.20.14**, which declares Argo CD **v3.6.7** and Redis HA subchart **4.38.0**. These versions identify the exercise. Review support and security advisories before adoption. Use a private workspace. The digest below comes from the chart index. It checks downloaded bytes against this example and does not independently authenticate the publisher.

```bash
set -eu -o pipefail
umask 077
work=$(mktemp -d)
cd "$work"
chart=argo-cd-10.20.14.tgz
curl -fsSL "https://github.com/argoproj/argo-helm/releases/download/argo-cd-10.20.14/$chart" -o "$chart"
echo "7968492da54e6185dfcdb87d51b15cea29b8a07025e263111d20bc77a2e5fb43  $chart" | sha256sum -c -
helm show chart "$chart"
helm show values "$chart" > upstream-values.yaml
```

Save as `argocd-ha-values.yaml` in that directory. Keep the existing secure installation and its ownership separate from this render exercise.

```yaml
global:
  affinity:
    podAntiAffinity: hard
configs:
  params:
    applicationsetcontroller.enable.leader.election: "true"
server:
  replicas: 2
  pdb: {enabled: true, minAvailable: 1}
repoServer:
  replicas: 2
  pdb: {enabled: true, minAvailable: 1}
controller:
  replicas: 1
applicationSet:
  replicas: 2
  pdb: {enabled: true, minAvailable: 1}
redis-ha:
  enabled: true
  replicas: 3
  podDisruptionBudget: {minAvailable: 2}
  haproxy:
    enabled: true
    replicas: 3
    podDisruptionBudget: {minAvailable: 2}
```

```bash
helm template argocd "$chart" --namespace argocd --kube-version 1.34.1 \
  -f argocd-ha-values.yaml > rendered-argocd.yaml
```

The Kubernetes version here selects Helm rendering capabilities. Render again for the actual target. Inspect the following resources and confirm each budget matches only its intended Pod labels.

| Component | Replicas | PDB minimum available |
| --- | ---: | ---: |
| API server | 2 | 1 |
| Repo-server | 2 | 1 |
| ApplicationSet controller | 2 | 1 |
| Redis HA server with Sentinel | 3 | 2 |
| HAProxy | 3 | 2 |

Verify the ApplicationSet leader-election key in `argocd-cmd-params-cm` and the corresponding container environment reference. Check the live Lease and leader transitions separately. The application controller, Dex and notifications controller each remain singletons in this render. Expect a reconciliation gap during application-controller replacement. A Dex outage can affect logins when Dex is used. This baseline only adds redundancy to the listed components.

The required hostname anti-affinity needs at least three eligible nodes for the three-member groups. Plan for a fourth eligible node or equivalent capacity to restore all three replicas during a drain. Verify zone spread separately. Review rollout surge capacity, resource settings, ingress, TLS, SSO, RBAC, NetworkPolicies, CRDs, secret delivery and bootstrap recovery before deployment. Keep renders private.

For a new approved installation have the platform owner merge the reviewed overlay into the complete site values and render again. Follow that owner's installation process. Never use this partial overlay as the entire configuration for an existing instance. For an existing GitOps-managed installation change its authoritative repository. Confirm admission, readiness, recovery access and actual placement before proceeding.

## 5. Replica placement, disruption budgets and capacity

A PodDisruptionBudget limits voluntary disruptions through the Eviction API. It cannot prevent node failure, direct Pod deletion or a workload controller rolling its own update. A budget allowing one eviction does not certify service availability.

- Spread replicas across nodes and, where possible, availability zones using topology spread constraints or pod anti-affinity.
- Set realistic CPU/memory requests to prevent resource starvation; avoid limits that cause repeated OOMKills during manifest generation.
- Add PodDisruptionBudgets for components with safe redundant replicas; verify PDB selectors match the actual chart labels.
- Keep sufficient spare node capacity to survive one node/zone failure.
- Ensure ingress/load balancers, DNS, external identity, Git providers and Kubernetes API access do not remain single points of failure.
- For controllers, confirm sharding is working before assuming a two-pod installation doubles throughput.

```bash
lab_kube -n argocd get pods -o wide
lab_kube -n argocd get pdb -o wide
lab_kube -n argocd describe pdb
lab_kube -n argocd top pods
lab_kube top nodes
lab_kube -n argocd get events --sort-by=.lastTimestamp | tail -30
```

The top commands need the metrics API. Compare time series over the full exercise because snapshots can miss peaks.

**Sizing approach:** measure application count, resource count, average manifest generation duration, Git refresh rate, reconciliation duration and peak bursts. Scale one bottleneck at a time and compare pre/post metrics. Avoid unbounded parallelism, which can overload Git servers and Kubernetes API servers.

## 6. Controller sharding and reconciliation performance

The application controller can become constrained by cluster/API latency, large application resource trees, expensive diff operations or an uneven workload distribution.

The standard StatefulSet distributes destination **clusters** across shards. The four training namespaces use a single destination cluster. Raising replicas to two will not divide those four Applications evenly. In static mode verify `ARGOCD_CONTROLLER_REPLICAS` matches the StatefulSet replica count. Shards are not interchangeable hot standbys. Do not infer automatic redistribution from the replica count. Check the exact distribution mode, algorithm and cluster assignments.

```bash
lab_kube -n argocd get sts,deploy
lab_kube -n argocd get pods -l app.kubernetes.io/name=argocd-application-controller -o wide
lab_kube -n argocd logs -l app.kubernetes.io/name=argocd-application-controller \
  --prefix --since=30m --tail=100
lab_argo app list
```

These selectors assume the rendered chart labels. Check Pod count, permissions and ownership before interpreting empty results. Collect bounded logs from each replica privately. Compare queue age and throughput with Kubernetes API throttling, resource-tree size, Git latency and credential failures. A rough capacity estimate is arrival rate times mean active processing time. For example, 12 comparisons per second at 0.5 worker-seconds each consume six workers on average before bursts or retries. Measure status and sync operations separately.

Tune reconciliation intervals and parallelism only with measured evidence and version-specific documentation. Back off aggressively if the Kubernetes API returns 429 responses or latency rises.

## 7. Repository server scaling and manifest generation

The repository server is sensitive to Helm dependency resolution, Kustomize processing, plugins, large repositories and concurrent generation requests.

```bash
lab_kube -n argocd get deploy argocd-repo-server
lab_kube -n argocd top pods -l app.kubernetes.io/name=argocd-repo-server
lab_kube -n argocd logs -l app.kubernetes.io/name=argocd-repo-server --prefix --since=30m --tail=300
lab_argo repo list
```

When generation slows, compare request rate, p95/p99 latency, pod CPU/memory, OOM events and upstream Git response times. Avoid unsafe plugin execution and ensure custom plugins are sandboxed and resource-limited. Prefer immutable revisions and cached dependencies where appropriate. Scale repo-server replicas only after validating memory headroom and upstream rate limits.

## 8. Redis, authentication and dependency resilience

Redis HA requires a supported topology and a verified failover process. A Redis HA deployment is not equivalent to a zero-interruption guarantee: transient connection failures may occur during failover.

```bash
lab_kube -n argocd get pods | grep -E 'redis|dex|server'
lab_kube -n argocd get endpointslices
lab_kube -n argocd logs -l app.kubernetes.io/name=argocd-server --prefix --since=20m --tail=200
```

Avoid destructive Redis tests in production. During a Redis incident, first confirm endpoint readiness, DNS, authentication configuration and network policies. For SSO incidents, isolate external IdP failures from Argo CD server failures; verify token lifetimes and clock synchronization without exposing secrets.

## 9. Hands-on lab A — Measure a single API server eviction

Use an approved disposable installation with the exact section 4 release names. A planned eviction tests graceful disruption. Abrupt loss of a node requires separate evidence. Start continuous independent probes before the change. Exercise the normal authenticated ingress route, not a port-forward to the selected Pod. Separately monitor workload HTTP success and latency. Record UTC times, interval, request deadline, sample counts, failures and longest consecutive failure interval. A sampling gap is unknown availability.

Check that both server and repo-server replicas are Ready on different nodes within each pair, the server budget selects both, the Deployment is stable, and there are no concurrent disruptions. Require spare capacity and a tested recovery route. Use a dedicated Bash session with the verified helpers.

Require a single Pod list with two distinct Pod UIDs and two nonempty node names. Stop if the budget lookup produces zero or multiple documents.

```bash
set -eu -o pipefail
selector='app.kubernetes.io/name=argocd-server,app.kubernetes.io/instance=argocd'
lab_kube -n argocd get pods -l "$selector" -o wide
lab_kube -n argocd get pdb argocd-server
lab_kube -n argocd get endpointslices -l kubernetes.io/service-name=argocd-server
read -r -p "Reviewed server Pod name: " pod
[[ "$pod" =~ ^argocd-server-[a-z0-9]+-[a-z0-9]+$ ]] || exit 1
server_uid() {
  lab_kube -n argocd get pods -l "$selector" -o json |
    jq -ser --arg pod "$pod" '
      select(length == 1) | .[0] |
      .items | select(length == 2) |
      select(all(.[]; .metadata.deletionTimestamp == null and
        (.spec.nodeName | type == "string" and length > 0) and
        (.metadata.uid | type == "string" and length > 0) and
        any(.status.conditions[]?; .type == "Ready" and .status == "True"))) |
      select((map(.metadata.uid) | unique | length) == 2) |
      select((map(.spec.nodeName) | unique | length) == 2) |
      .[] | select(.metadata.name == $pod) | .metadata.uid | select(length > 0)'
}
uid=$(server_uid)
lab_kube -n argocd get pod "$pod" -o jsonpath='{.metadata.ownerReferences}{"\n"}'
```

Verify the Pod's controller is a ReplicaSet owned by the approved server Deployment. Stop on mismatch. Only after approval for this specific Pod, submit one UID-guarded eviction through the Eviction API. The budget can change between checks. Never substitute a direct delete if refused.

```bash
read -r -p "Retype the approved Pod name to evict: " confirm
[[ "$confirm" == "$pod" && -n "$uid" ]] || exit 1
current=$(server_uid)
[[ "$current" == "$uid" ]] || exit 1
lab_kube -n argocd get pdb argocd-server -o json |
  jq -se '
    select(length == 1) | .[0] | .metadata.deletionTimestamp == null and
         .spec.selector == {matchLabels:{"app.kubernetes.io/name":"argocd-server",
                                        "app.kubernetes.io/instance":"argocd"}} and
         .spec.minAvailable == 1 and .metadata.generation != null and
         .status.observedGeneration == .metadata.generation and
         .status.expectedPods == 2 and .status.currentHealthy == 2 and
         (.status.disruptionsAllowed | type == "number" and . >= 1)' >/dev/null || exit 1
jq -n --arg name "$pod" --arg uid "$uid" '
  {apiVersion:"policy/v1",kind:"Eviction",
   metadata:{name:$name,namespace:"argocd"},deleteOptions:{preconditions:{uid:$uid}}}' |
  lab_kube create --raw "/api/v1/namespaces/argocd/pods/$pod/eviction" -f -
```

On rejection or timeout inspect actual state before any further action. Wait for the old UID to disappear and verify two non-terminating Ready replicas on distinct nodes, including a new UID. Check ready Service endpoints and PDB recovery. Deployment rollout status alone can return before replacement. Stop on any missed objective. Do not proceed to another component until the agreed observation window has passed. Record API and workload results separately. This drill does not exercise Redis or repo-server failover.

## 10. Hands-on lab B — Reconciliation backlog and recovery

Use the [Chapter 045](../09-argocd-applications-applicationsets/045-argocd-applications-applicationsets-production-operations-capstone.md) multi-source lab only after an independently approved Staging deployment. The Application is `demo-app-staging`. Its namespace is `demo-staging`. Require a healthy, synchronized baseline and a dedicated dependency endpoint with no shared consumers. If the values repository is shared across environments, use an isolated copy of the lab or keep the exercise tabletop.

```bash
set -eu -o pipefail
app=demo-app-staging
read -r -p "Recorded demo-multisource parent UID: " expected_uid
[[ -n "$expected_uid" ]] || exit 1
read -r -p "Approved values commit: " rev
[[ "$rev" =~ ^[0-9a-f]{40}$ && ! "$rev" =~ ^0{40}$ ]] || exit 1
check_staging() {
  lab_argo app get "$app" --app-namespace argocd --hard-refresh --timeout 60 -o json |
    jq -se --arg rev "$rev" --arg uid "$expected_uid" '
      select(length == 1) | .[0] |
      ((.spec | keys) - ["project","destination","source","sources","syncPolicy","ignoreDifferences"] == []) and
      .metadata.name == "demo-app-staging" and .metadata.namespace == "argocd" and
      .spec.project == "demo-platform" and
      .spec.destination == {server:"https://kubernetes.default.svc",namespace:"demo-staging"} and
      .metadata.deletionTimestamp == null and (.metadata.finalizers // []) == [] and .spec.source == null and
      (.metadata.ownerReferences | length) == 1 and
      (.metadata.ownerReferences[0] | .name == "demo-multisource" and
       .apiVersion == "argoproj.io/v1alpha1" and .kind == "ApplicationSet" and .controller == true and .uid == $uid) and
      .spec.sources == [
        {repoURL:"https://charts.example.com",chart:"demo-app",targetRevision:"0.1.0",
         helm:{valueFiles:["$values/environments/staging/values.yaml"]}},
        {repoURL:"https://gitlab.example.com/platform/demo-gitops-values.git",
         targetRevision:$rev,ref:"values"}] and
      (.spec.ignoreDifferences // []) == [] and
      (.spec.syncPolicy // {}) == {} and .operation == null and
      .status.sync.revisions == ["0.1.0",$rev] and
      .status.sync.status == "Synced" and .status.health.status == "Healthy" and
      .status.operationState.phase == "Succeeded" and
      .status.operationState.syncResult.revisions == ["0.1.0",$rev] and
      ([.status.conditions[]? | select(.type | test("Error$|Warning$"))] | length) == 0'
}
check_staging
```

Verify the full sources, owner, deployed image, endpoints and HTTP behavior against the release evidence. The check assumes the last successful operation deployed this exact pair. Later comparisons can advance without a deployment. Investigate discrepancies instead of syncing merely to satisfy the test.

1. Record the last comparison timestamp, queue depth, oldest pending item, error rate and usable throughput.
2. Have the lab owner briefly interrupt only the dedicated endpoint with a prearranged automatic restoration deadline and independent recovery access. Keep the revision pair unchanged. Never alter shared credentials or deny all repo-server egress.
3. Request one controlled refresh and verify a new fetch attempt and corresponding comparison error. Cached success or an unrelated failure leaves fault coverage unproven. Do not loop hard refreshes.
4. Restore access immediately at the abort threshold or planned deadline, even if observation fails. Confirm restoration independently. Re-run `check_staging` after reconciliation and verify a fresh comparison after restoration, healthy workload traffic and return to the measured queue baseline.
5. Record time from restoration to sustained recovery. One Application can illustrate dependency recovery. Only claim backlog recovery if a measured queue actually grew and drained.

## 11. Hands-on lab C — Safe node drain

A drain affects every namespace on the node. Require an exclusively disposable node, approval from affected owners, spare capacity, healthy dependencies and an independent recovery operator. Review disruption budgets, local storage, singleton controllers, scheduling constraints and the original schedulability state. Stop if the node was already cordoned.

```bash
set -eu -o pipefail
read -r -p "Approved disposable node: " node
[[ "$node" =~ ^[a-z0-9][a-z0-9.-]*$ ]] || exit 1
node_uid=$(lab_kube get node "$node" -o json |
  jq -er 'select(.spec.unschedulable != true) | .metadata.uid')
lab_kube get pods -A --field-selector "spec.nodeName=$node" -o wide
lab_kube get pdb -A
lab_kube drain "$node" --ignore-daemonsets --dry-run=server --timeout=10m
```

Dry run cannot prove rescheduling. The conservative command may refuse Pods with `emptyDir`, including Argo CD caches. Treat refusal as a stop. Have the owner assess data loss and recovery separately. Do not force deletion, bypass budgets or automatically consent to local data loss.

After an independent go decision and a fresh placement check, keep a separate management session available. Run only on the reviewed node.

```bash
read -r -p "Retype approved node to drain: " confirm
[[ "$confirm" == "$node" && -n "$node_uid" ]] || exit 1
current=$(lab_kube get node "$node" -o json |
  jq -er 'select(.spec.unschedulable != true) | .metadata.uid')
[[ "$current" == "$node_uid" ]] || exit 1
lab_kube drain "$node" --ignore-daemonsets --timeout=10m
```

Even a failed or interrupted drain can leave a node cordoned and some Pods evicted. Inspect Pod placement, API availability, controller recovery, quorum and workloads on every exit path. Once the node is healthy and the owner authorizes return to service, confirm the UID and that this drill owns the cordon. Restore only the originally schedulable node.

```bash
current=$(lab_kube get node "$node" -o json |
  jq -er 'select(.spec.unschedulable == true and
    any(.status.conditions[]?; .type == "Ready" and .status == "True")) | .metadata.uid')
[[ -n "$node_uid" && "$current" == "$node_uid" ]] || exit 1
lab_kube uncordon "$node"
lab_kube get node "$node"
```

Confirm no unresolved Pending Pods and reassess spread and disruption allowances. Uncordoning does not move existing Pods back. Hand off any unresolved cordon explicitly.

## 12. Observability, dashboards and alerts

Collect component metrics using the pinned release's ServiceMonitor or scrape configuration. Verify actual metric names from `/metrics` before deploying rules, since metric availability varies by release.

Suggested dashboard panels:

- Ready vs desired replicas by component and node/zone.
- Application sync/health state, reconcile duration and reconcile error rate.
- Repo-server manifest generation latency and errors.
- API request latency and 5xx rate.
- Pod CPU, memory, OOMKills, restarts and throttling.
- Redis health and failover events.
- Git provider and Kubernetes API availability, latency and throttling.

**Illustrative alert conditions (calibrate against baseline):**

| Condition | Suggested severity | First response |
| --- | --- | --- |
| No ready Argo CD API server for 5 min | Critical | Check ingress, pods, DNS and authentication |
| Controller reconciliation backlog persistently increasing | Warning | Check API throttling, Git and controller load |
| Repo-server generation errors above baseline for 10 min | Warning | Inspect Git connectivity, memory and plugins |
| All replicas scheduled on one node or zone | Warning | Review topology spread and capacity |
| Sustained application OutOfSync after approved release | Warning | Verify revision, sync policy and deployment errors |

Avoid paging solely because an intentionally paused or manually synced application is OutOfSync. Scope alerts to production-critical applications and agreed SLOs.

## 13. Troubleshooting matrix — ten production scenarios

| # | Symptom | Likely causes | Checks | Recovery |
| --- | --- | --- | --- | --- |
| 1 | Argo CD UI returns 502/503 | Ingress, service endpoints, server pods | `get ingress,svc,endpointslices,pods` | Restore server readiness/ingress |
| 2 | Login loops or OIDC errors | IdP outage, callback mismatch, clock skew | Server/Dex logs, redirect configuration | Restore IdP path/config; never disable auth as workaround |
| 3 | Apps remain Unknown | Controller unavailable, cluster credential/API issue | Controller logs, cluster status | Repair controller or API connectivity |
| 4 | Sync takes unusually long | API throttling, large diff, hooks | Events, controller metrics, app operations | Reduce load, fix blocking hooks |
| 5 | Repo-server OOMKilled | Large Helm/Kustomize renders, insufficient memory | `describe pod`, prior logs, metrics | Right-size and optimize manifests |
| 6 | Manifest generation timeout | Git latency, DNS, plugin hang | Repo-server logs, DNS/network checks | Restore dependency or fix plugin |
| 7 | Reconciliation uneven across controllers | Shard imbalance/misconfiguration | Pod logs, per-shard app counts | Review version-supported sharding |
| 8 | Redis connection errors | Failover, endpoint/DNS issue, auth | Redis health, endpoints, server logs | Restore supported Redis HA path |
| 9 | Pod evictions during node maintenance | PDB mismatch, no spare capacity | PDB, scheduling events | Restore headroom and replica spread |
| 10 | ApplicationSet apps stop updating | Generator API errors, controller outage | ApplicationSet status, logs | Repair generator dependency/controller |

For every incident, record detection time, customer impact, first failing dependency, mitigating action, recovery verification and prevention owner.

## 14. Production runbook — Argo CD control-plane degradation

**Trigger:** Argo CD UI/API errors, widespread Unknown applications, failed manifest generation or sustained reconciliation backlog.

**Triage (first 10 minutes)**

```bash
lab_kube -n argocd get pods -o wide
lab_kube -n argocd get deploy,sts,pdb
lab_kube -n argocd get events --sort-by=.lastTimestamp | tail -40
lab_kube -n argocd top pods
lab_kube -n argocd logs -l app.kubernetes.io/name=argocd-server --prefix --since=15m --tail=200
lab_kube -n argocd logs -l app.kubernetes.io/name=argocd-repo-server --prefix --since=15m --tail=200
```

**Containment:** pause nonessential GitOps promotions and avoid repeated manual sync attempts that increase load. Preserve currently healthy workloads. Do not delete Application CRs, credentials or Redis state to force recovery.

**Diagnosis:** separate API access, manifest generation, reconciliation, identity, Redis, Git provider and Kubernetes API faults. Confirm whether customer-serving workloads are actually impacted.

**Recovery:** restore the failed dependency, roll back the last reviewed configuration change, or restore capacity. Prefer the deployment's authoritative GitOps/Helm process. If Argo CD cannot manage itself, follow the documented bootstrap break-glass procedure with approval and audit logging.

**Validation:** check ready replicas, component error rate, application revision/sync/health, controller backlog and a separately authorized canary sync. Close only after stable observation over the incident's agreed monitoring window.

## 15. Rollback, disaster recovery and configuration protection

Back up and version **declarative configuration**, including external dependencies.

- Argo CD Helm values or installation manifests and exact chart version.
- AppProjects, Applications and ApplicationSets.
- RBAC/SSO configuration, repository/cluster registration process and secret references.
- External secret recovery procedures and credential rotation.
- Bootstrap repository and instructions for re-establishing Argo CD without relying on Argo CD itself.

For a Helm-owned release only, confirm the context and release name before inspecting history. Keep full release values in the approved protected backup system.

```bash
helm --kube-context "$ctx" -n argocd history argocd
lab_kube -n argocd get deploy,sts -o wide
```

Have the release owner select a known-good revision, verify image availability and review CRD compatibility, migrations, Redis topology and credentials. Follow the version-specific rollback procedure. Helm history cannot reverse every external change. For GitOps ownership use an approved revert in the authoritative repository and verify the resulting live revision. A Helm rollback of the control plane does not roll back its managed Applications.

Test restoration in an isolated environment with no access to production targets. Restore bootstrap identities, compatible CRDs, controllers, configuration and Project restrictions before allowing application reconciliation. Review automatic sync and pruning before restoring parents. Verify generated inventory, source access, comparisons and an approved canary. Record recovery time and the age of the newest recoverable configuration against the agreed RTO and RPO.

## 16. Acceptance checklist

- [ ] Argo CD components and dependency inventory documented.
- [ ] Version-pinned installation and upgrade/rollback procedure tested.
- [ ] Replica placement survives the agreed node failure scenario.
- [ ] PDBs and capacity allow safe planned maintenance.
- [ ] Controller sharding behavior verified for the installed release.
- [ ] Repo-server performance baseline and alert thresholds established.
- [ ] Git, Kubernetes API, Redis and IdP dependencies monitored.
- [ ] Staging pod-failure and node-drain exercises completed with timings.
- [ ] GitOps reconciliation recovers after dependency restoration.
- [ ] Application-serving impact distinguished from control-plane impact.
- [ ] Break-glass bootstrap and credential recovery runbook reviewed.
- [ ] Evidence, change ticket, owners and follow-up actions recorded.

Record each drill as **PASS**, **FAIL** or **NOT TESTED**, with the actual observation window, success counts, failed requests, longest gap, recovery duration and remaining risks. Configuration rendering alone cannot pass a live drill.

## 17. Knowledge check

1. Why do healthy Kubernetes workloads usually continue serving during an Argo CD outage?
2. Why can adding application-controller replicas fail to improve reconciliation throughput?
3. What signals distinguish repo-server saturation from Git provider latency?
4. Why is replica count alone insufficient to guarantee high availability?
5. What must be verified before a node-drain experiment?
6. Why should Argo CD bootstrap recovery not depend solely on the same Argo CD instance?
7. What is the difference between application health and successful synchronization to the intended Git revision?
8. Which risks remain after a Helm rollback?

## 18. References

- [jq input streams, slurp and exit status](https://jqlang.org/manual/)

- [Argo CD operator manual](https://argo-cd.readthedocs.io/en/stable/operator-manual/)
- [Argo CD high availability](https://argo-cd.readthedocs.io/en/stable/operator-manual/high_availability/)
- [Argo CD metrics](https://argo-cd.readthedocs.io/en/stable/operator-manual/metrics/)
- [Argo Helm chart repository](https://github.com/argoproj/argo-helm)
- [Kubernetes disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Chart 10.20.14 source and values](https://github.com/argoproj/argo-helm/tree/argo-cd-10.20.14/charts/argo-cd)
- [Kubernetes Eviction API](https://kubernetes.io/docs/concepts/scheduling-eviction/api-eviction/)
- [Safely drain a node](https://kubernetes.io/docs/tasks/administer-cluster/safely-drain-node/)

---

[← Previous · 046](046-argocd-enterprise-rbac-sso-appproject-security-multitenancy.md) · [GitOps index](../README.md) · [Next · 048 →](048-argocd-security-hardening-auditability-operational-governance.md)
