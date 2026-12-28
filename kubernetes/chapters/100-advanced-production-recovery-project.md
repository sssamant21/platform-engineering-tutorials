# Chapter 100 — Advanced Production Recovery Project

**Track:** Kubernetes Administration · **Part 20 — Advanced Platform Engineering and Production Operations (Final Capstone)**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** Kubernetes SREs, incident commanders, platform engineers, on-call operators  
**Prerequisites:** Chapters 071–099, two disposable nonproduction clusters for cross-cluster drills, GitOps, monitoring, kubectl, PowerShell 7.4 or newer, Python 3.11+ with sqlite3 for the local exercise, a test workload and a documented backup/restore mechanism.

## Mission and learning objectives

Lead a realistic, controlled Kubernetes recovery exercise spanning workload failure, policy regression, operator/controller degradation, GPU scheduling, persistent data recovery and regional failover. Practice command, evidence collection, decision-making, safe rollback, recovery verification and post-incident improvements.

**Important:** This is a lab project, not authorization to cause production outages. All fault injection must be scoped to disposable environments, with a named owner, rollback path and spending limits. Production recovery procedures must follow approved change and incident processes.

## 1. Recovery architecture and dependencies

A user request crosses the traffic router, a regional frontend, a Service and an application Pod. Recovery also depends on the ability to change that path and recover its data. Trace these dependencies separately.

| Path | Question during a failure | Evidence |
|---|---|---|
| Client | Which site served the request? | TLS result, fresh response body and matching regional logs |
| Workload | Can the Service reach the intended release? | Selector, ready EndpointSlices, Pod labels and container image IDs |
| Management | Can responders and controllers apply a repair? | Authenticated reads, effective permissions and reconciled revision |
| Data | Which transactions can safely be served? | Verified restore point, writer authority and consistency checks |
| Observation | Can responders trust the dashboard? | Last sample time and an independent synthetic check |

Mark dependencies shared by both sites, including identity, DNS, Git, registry, keys and telemetry. A second cluster cannot protect against every shared dependency failure.

## 2. Lab environment and guardrails

Use two disposable clusters in different failure domains. Record any shared infrastructure. Establish a private test route, sandbox alert receiver, separate least-privilege identities and a tested emergency access path. Use synthetic data only. Set an expiry and spending limit for temporary resources.

1. In a fresh PowerShell session run section 3 of [Chapter 098](098-multi-cluster-administration-and-fleet-management.md). Keep `$a`, `$b`, `$fleet` and the Ch098 helpers. They check independently enrolled endpoints, principals and cluster markers. Do not run Chapter 098’s application overlay.
2. Provision an empty, dedicated `ch099` namespace in each cluster. Reuse only the Deployment and Service YAML in section 6 of [Chapter 099](099-production-change-management-and-sre-runbooks.md). Replace the placeholder digest with a reviewed compatible digest. Change the response text `release-a` to `site-a` on A and `site-b` on B. Keep `demo-api` and `app: ch099-demo` unchanged.
3. Validate each manifest under its delivery identity. Sync independently pinned revisions through a dedicated GitOps application per site. For the suspension labs use a separate Flux Kustomization for A, with its management definition outside the suspended path. Keep policy, routing and monitoring under separate ownership.
4. Prepare the test database and an isolated restore destination for section 12. Arrange a dedicated test controller and optional GPU pool. Record missing prerequisites as blocked or unexecuted.

Start each drill from a verified baseline. End it with section 17 before proceeding. Only section 16 combines faults. Stop immediately on target uncertainty, production impact, lost recovery access, data risk, budget breach or expired authorization. Never destroy control planes, exhaust quotas or delete source data.

## 3. Lab 01 — Create incident charter and roles

Assign incident commander, technical lead, communications lead, scribe and independent verifier. Record start/stop time, cluster identities, owner approval, escalation path, test data scope and rollback authorization.

```text
Exercise ID:
Environment / cluster IDs:
Business service:
Incident commander:
Technical operators:
Safety officer / verifier:
RTO / RPO targets:
SLO and abort thresholds:
Approved failure injections:
Rollback and escalation:
Evidence location:
```

**Acceptance:** every participant understands stop conditions and can identify the correct cluster.

**Example charter.** For a private test route require a successful request every five seconds for two minutes after repair, with p95 below 300 ms and fresh telemetry. Allow 15 minutes from first impact through completed verification (RTO) and at most five minutes of data loss (RPO) for the database exercise. Reserve five minutes for mitigation and two for verification. Escalate by minute eight if still impaired. Assign the verifier authority to stop earlier. Replace these illustrative targets with approved values before starting.

## 4. Lab 02 — Establish a healthy baseline

Obtain both namespace UIDs from the approved provisioning record. The helpers below accept only the two enrolled objects and keep namespaced reads explicit. Inspect the results before any injection.

```powershell
$ns100 = 'ch099'
$markers100 = @{
    A = Read-Host 'Approved ch099 UID on A'
    B = Read-Host 'Approved ch099 UID on B'
}
function Confirm-Ch100($target) {
    if (![object]::ReferenceEquals($target,$a) -and ![object]::ReferenceEquals($target,$b)) {
        throw 'Unknown target'
    }
    Confirm-Ch098Site $target
    $expected = $markers100[$target.Site]
    $actual = Invoke-Ch098Kube $target get namespace $ns100 -o 'jsonpath={.metadata.uid}'
    if (!$expected -or $actual -cne $expected) { throw 'Namespace identity mismatch' }
}
function Show-Ch100($target) {
    Confirm-Ch100 $target
    $target.Id
    Invoke-Ch098Kube $target get 'deployment,statefulset,svc,ingress,pdb,pvc,pods' -n $ns100 -o wide
    Invoke-Ch098Kube $target get endpointslices -n $ns100 -l kubernetes.io/service-name=demo-api -o yaml
    Invoke-Ch098Kube $target get events -n $ns100 --sort-by=.metadata.creationTimestamp
}
Confirm-Ch098Pair $a $b
foreach ($site in $fleet) { Show-Ch100 $site }
```

Expect two available replicas per site, ready backend addresses and the corresponding site body from a fresh request through each private frontend. Verify the shared test route points to A. Record UTC timestamps, replica and image identities, error rate, p95, throughput, resource headroom, revision, controller health, backup age and cost. Event creation time can precede repeated occurrences. Missing evidence blocks the affected drill. Redact identifiers, credentials and sensitive payloads before sharing.

## 5. Lab 03 — Observability and alert acceptance

Configure a synthetic request probe and dashboards for service availability, latency, errors, restarts, Pending Pods, GitOps drift, operator reconciliation and backup freshness.

Inject a **non-destructive** test alert using an approved synthetic condition. Verify alert delivery, on-call ownership, timestamps, runbook link and acknowledgement. An alert rule that exists but was never triggered is not a validated alert.

**Evidence:** alert fired, notification received, incident opened and baseline captured.

Record the receiver’s UTC timestamp, acknowledgement and resolution. Test missing telemetry separately. A quiet dashboard with stale data is inconclusive. Keep test alerts off production paging routes.

## 6. Lab 04 — Application configuration outage

On A confirm no Pod has `app: ch100-no-match`. Change only `Service.spec.selector.app` to `ch100-no-match` through a reviewed staging commit. Keep the Deployment selector and Pod labels intact.

```powershell
Show-Ch100 $a
Invoke-Ch098Kube $a get service/demo-api -n $ns100 -o yaml
Invoke-Ch098Kube $a get pods -n $ns100 --show-labels
```

After reconciliation inspect all matching EndpointSlices. Expect no ready backend addresses and failed fresh requests while the Pods remain healthy. An empty slice and no slices can both represent zero backends. Check B independently. If A still responds, inspect route, connection reuse and applied revision.

Revert the Service-only change through Git. Verify the correct selector, ready addresses, fresh `site-a` responses and alert clearance. Deployment rollback cannot change a Service selector. Record first impact, detection and verified recovery separately.

## 7. Lab 05 — Deployment failure and rollback

Change only the new Pod template’s readiness probe port to unused port 18081 on A. Keep the startup probe on 8080. With the example’s zero unavailable replicas and one surge slot, healthy old Pods can keep serving. Check capacity first. Confirm the new ReplicaSet belongs to the expected Deployment UID and matches the fault commit before entering its revision.

```powershell
Confirm-Ch100 $a
$revision100 = Read-Host 'Verified fault revision'
if ($revision100 -notmatch '^[1-9][0-9]*$') { throw 'Invalid revision' }
kubectl --kubeconfig $a.File --context $a.Context -n $ns100 rollout status deployment/demo-api "--revision=$revision100" --timeout=60s
$watch100 = $LASTEXITCODE
if ($watch100 -eq 0) { Write-Warning 'Unexpected completion. Verify the fault and target.' }
Show-Ch100 $a
Invoke-Ch098Kube $a describe deployment demo-api -n $ns100
```

Stop promotion regardless of the watch result. Distinguish timeout, superseded revision and API failure from a confirmed readiness failure using Pod events and probe configuration. A watch timeout does not roll back the Deployment. Record a stalled change separately from a customer outage if service stayed healthy. Revert through GitOps and verify the recovery revision, image IDs, ready counts and sustained client health.

## 8. Lab 06 — Node disruption and workload rescheduling

Follow the gated procedure in Chapter 099 section 11 on one dedicated disposable worker. Use a separate session for that chapter’s commands, with A’s verified identity. In this session collect the preflight inventory.

```powershell
Confirm-Ch100 $a
Invoke-Ch098Kube $a get nodes -L topology.kubernetes.io/zone
Invoke-Ch098Kube $a get pdb -A
Invoke-Ch098Kube $a get pods -A -o wide
```

Record original scheduling state, UID, requests, zone constraints, allowed disruptions, quorum and local data. Require approval and spare placement capacity. A cordon alone leaves existing Pods in place. A blocked drain may have already evicted some Pods. Stop on partial failure, inspect replacements and budgets, and preserve local data. Never force eviction to pass the drill. Uncordon only a healthy worker cordoned by this exercise after owner release. Verify replacement readiness and zone spread. Uncordoning alone does not rebalance Pods.

## 9. Lab 07 — Admission-policy regression

Use a dedicated lab policy binding limited to A’s `ch099` namespace and CREATE requests for test ConfigMaps only. Use a reviewed ValidatingAdmissionPolicy with a Deny binding on a supported cluster, or the approved equivalent. Begin with a rule requiring `metadata.labels.team` to equal `lab`. Verify no existing objects use the fixture names.

```powershell
Confirm-Ch100 $a
Invoke-Ch098Kube $a auth can-i create configmaps -n $ns100
foreach ($team in @('lab','other')) {
    $name = "ch100-policy-$team"
    $obj = @{apiVersion='v1';kind='ConfigMap';metadata=@{name=$name;namespace=$ns100;labels=@{team=$team}}}
    $obj | ConvertTo-Json -Depth 5 | kubectl --kubeconfig $a.File --context $a.Context -n $ns100 '--request-timeout=15s' create --dry-run=server -f -
    "$team exit=$LASTEXITCODE"
}
```

Expect lab admitted and other denied by the named rule. Confirm the exact denial message. Two admissions indicate missing enforcement. A permission, schema, transport or webhook failure cannot prove enforcement. Capture results before proceeding.

Through the separate policy owner’s Git path, temporarily change the required value to `lab-typo`. Repeat the pair and expect both denied by that rule. Revert the policy, repeat the original positive and negative checks and confirm B is unchanged. Never disable admission globally.

## 10. Lab 08 — Operator and CRD reconciliation failure

Use the disposable controller from Chapter 096. Record its actual resource name, scope, namespace, status contract and supported dependency fields. Confirm healthy reconciliation first. Change one reference to a missing test dependency that passes schema and admission checks. If admission rejects the change, the controller failure has not been exercised.

```powershell
Confirm-Ch100 $a
Invoke-Ch098Kube $a get crds
Invoke-Ch098Kube $a get deployments -A
Invoke-Ch098Kube $a get events -n $ns100 --sort-by=.metadata.creationTimestamp
```

Inspect the named custom resource, owned children, controller logs and conditions. Check observedGeneration where implemented. Matching generations show observation alone. Require evidence of the dependency error. Restore the reference through Git and verify a fresh successful reconciliation and functional children. If status stays stale, check controller availability, RBAC and webhook reachability. Preserve CRDs and finalizers.

## 11. Lab 09 — GPU workload recovery (optional hardware track)

With approved hardware and a spending cap, verify the advertised GPU resource, device plugin, driver, node labels, taints and quota. Run a short, bounded test Job with a compatible image and one GPU limit. Use a fresh Job name and a deliberately unmatched node selector for the negative case.

```powershell
Confirm-Ch100 $a
Invoke-Ch098Kube $a get nodes -L 'node-pool,gpu_type'
Invoke-Ch098Kube $a get daemonsets -A
Invoke-Ch098Kube $a get pods -n $ns100 -o wide
```

Inspect the named Pod’s scheduling events. Require an unsatisfied selector as the cause. Quota rejection, insufficient devices and image pull failures are different incidents. Retire the negative fixture through its owner and submit a new Job with the verified placement. Check in-container device visibility, framework GPU detection and a small successful computation. Release allocated capacity. Without hardware mark the exercise **Not executed**.

## 12. Lab 10 — Stateful recovery and data integrity

A backup defines a recovery boundary. Commit a known marker before capture and a second marker after it. For a backup-only restore expect the first marker and exclude the second. When replaying transaction logs, declare the target point first and adjust the expected markers accordingly.

Run this local rehearsal with Python. It creates three independent files inside a temporary directory and removes them on exit. Keep the printed evidence. No live cluster or existing database is accessed.

```python
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3

with TemporaryDirectory() as root:
    def connect(name):
        return closing(sqlite3.connect(Path(root) / name))

    with connect("source.db") as source, connect("backup.db") as backup:
        source.execute("CREATE TABLE markers (id INTEGER PRIMARY KEY, value TEXT)")
        source.execute("INSERT INTO markers VALUES (1, 'before')")
        source.commit()
        source.backup(backup)
        source.execute("INSERT INTO markers VALUES (2, 'after')")
        source.commit()
        with connect("restored.db") as restored:
            backup.backup(restored)
            query = "SELECT id, value FROM markers ORDER BY id"
            original = source.execute(query).fetchall()
            recovered = restored.execute(query).fetchall()
            check = restored.execute("PRAGMA integrity_check").fetchall()
            if original != [(1, "before"), (2, "after")]:
                raise RuntimeError("Source markers changed")
            if recovered != [(1, "before")] or check != [("ok",)]:
                raise RuntimeError("Recovery boundary or integrity check failed")
            print("Source", original, "Restored", recovered, "Integrity", check)
```

For the mandatory staging exercise use the actual database’s supported backup and consistency procedure. Verify encryption keys and restore permissions. Record backup ID, consistent transaction position, UTC timestamps and evidence of completed capture. Restore to a new isolated instance with separate storage, blocked outbound side effects and no production clients. A storage snapshot alone may require application coordination or log replay.

Verify both marker expectations, native integrity checks, application invariants and read-only transactions. Confirm source data remains unchanged. Compare the last recoverable committed point with the simulated loss time. Report unknown if timestamps cannot establish a reliable bound. A passing local exercise cannot qualify the database, CSI driver or regional recovery plan.

## 13. Lab 11 — GitOps reconciliation delay

Use only A’s dedicated Flux Kustomization. Confirm the separate management path can resume it. Record the source revision, last applied revision and reconciliation interval. Set `spec.suspend: true` through the owning management path and confirm the live value. Commit a harmless annotation change on the test Service through the suspended workload path.

Observe the source artifact advance while the live annotation stays unchanged. Check whether independent monitoring detects lag. A suspended reconciler may report no fresh drift. This models delayed application of desired state. Disconnecting a workstation from Git cannot reproduce a controller outage.

Resume by restoring the approved suspension setting through the management path. Verify the intended revision, annotation, conditions and client response. Revert the test annotation and verify convergence again. Record emergency access and any out-of-band actions. Leave shared controllers running.

## 14. Lab 12 — Cluster API connectivity incident

Use a nonexistent context to demonstrate a local configuration fault.

```powershell
Confirm-Ch100 $a
$missing100 = 'missing-' + [guid]::NewGuid().ToString()
kubectl --kubeconfig $a.File --context $missing100 config view --minify -o name
if ($LASTEXITCODE -eq 0) { throw 'Unexpected context match' }
Confirm-Ch100 $a
Confirm-Ch100 $b
```

Confirm the diagnostic names that missing context. This local lookup sends no API request. For the connectivity drill, arrange an expiring restriction only on a disposable probe’s API path to A. Keep independent recovery access. Compare DNS, TCP, TLS, authentication and authorization failures. A forbidden response generally shows that a server responded. A timeout alone cannot identify the failed component.

Verify client requests, B access and controller freshness independently. Remove the probe restriction, verify authenticated reads and any actual backlog. Record which path failed. Do not report a control-plane outage from the probe failure.

## 15. Lab 13 — Multi-cluster service recovery

Verify the applied commits and private frontends separately. Keep the test route on A until B passes the baseline.

```powershell
Confirm-Ch098Pair $a $b
foreach ($site in $fleet) { Show-Ch100 $site }
```

Record original weights, TTL, TLS names, client caches and rollback owner. Confirm a fresh request via the test hostname returns `site-a`. Shift only the private test route to B. Check repeated fresh and long-lived connections, response body `site-b` and correlated frontend logs. Record the first sustained healthy window. Stop on wrong-site responses beyond the agreed drain window, certificate errors or SLO breaches. Restore the saved route to verified healthy A or isolate the test if neither site is safe.

Measure failback separately and confirm caches and alerts recover. For a planned shift without interruption report transition duration. Data RPO is inapplicable to this stateless route. Stateful promotion requires verified replication position, accepted loss, positive fencing of the old writer and authorized promotion. Resynchronize before reversing roles.

## 16. Lab 14 — Compound incident simulation

First prove both single-fault recoveries. Apply the bad selector on A and confirm the live fault before suspending A’s workload reconciliation. Suspending first would prevent the fault commit from taking effect. Keep B healthy and a separate management path available.

Commit the selector repair while suspended. Verify the source artifact contains the fix before resuming. If the ordinary path can meet the deadline, resume and verify section 6. Otherwise the incident commander may authorize the preapproved, time-limited emergency procedure for the affected Service only. Confirm the Git repair, live selector and reconciler agree before relinquishing emergency access. Stop the exercise if no safe path exists.

Capture the hypotheses, sequence, authority, mitigation time, remaining risk and final client result. Verify no stale revision reapplies the fault.

## 17. Lab 15 — Recovery verification and acceptance gates

For every scenario, check:

| Gate | Verification |
|---|---|
| User-visible health | Synthetic requests succeed |
| Application reliability | Latency, error rate and throughput within agreed targets |
| Kubernetes state | Desired/ready replicas, no unexplained Pending Pods |
| GitOps consistency | Intended commit reconciled, no unresolved drift |
| Security | RBAC, admission and network boundaries preserved |
| Data integrity | Restore/replication consistency verified where applicable |
| Capacity | Redundancy and scheduling headroom restored |
| Observability | Alerts clear for the right reasons |
| Cost | Temporary cloud resources identified and cleaned |
| Evidence | Timeline, logs, commands, approvals and reviewer captured |

Do not declare success solely because all Pods are Running. If a gate fails, mark recovery incomplete and record the remaining risk.

Use one row per scenario with target ID, expected result, actual result, UTC times, evidence link, owner and status. Use Pass, Fail, Blocked or Not executed. Mark individual irrelevant gates N/A with a reason. Missing evidence never counts as a pass.

## 18. Lab 16 — Incident timeline and blameless review

Log injection, first observed impact, detection, declaration, mitigation, initial service return, completed verification and closure separately. Use UTC with dates and synchronized clocks.

| Example UTC on the same day | Observation |
|---|---|
| 09:56 | Last verified recoverable commit |
| 10:00 | Service impact begins |
| 10:02 | Monitor detects the failure |
| 10:03 | Commander accepts ownership |
| 10:08 | Mitigation begins |
| 10:12 | Service returns |
| 10:14 | Two-minute verification passes |
| 10:20 | Incident closes |

Detection took two minutes. With section 3’s boundaries, verified recovery took 14 minutes against a 15-minute objective. The four-minute recovery point gap meets a five-minute objective if the 09:56 point is consistent and there is no subsequent divergence. Closure time is separate. MTTD and MTTR are means across incidents with consistent definitions. State what “R” measures in your report.

Record contributing conditions, detection gaps, mitigations and decisions without blame. Assign a named owner, due date and retest for each corrective action.

## 19. Lab 17 — Recovery automation and guardrails

This read-only check targets the simple IPv4 or IPv6 demo Service with one address family. It requires exactly two distinct Ready Pod UIDs for this fixed-size demo. It checks the selector, Service ownership, port mapping and current Pod IPs. Hold during surge or stale observations. Count matching Pods independently of EndpointSlices. A third Pending Pod may have no endpoint. Require one TCP port and a single address per endpoint for this fixture. Use a different replica gate for a scaled workload. It deliberately treats absent readiness evidence as unknown. Run it on the healthy baseline, during the selector drill and after repair.

```powershell
function Test-Ch100Backends($target) {
    Confirm-Ch100 $target
    $svc = Invoke-Ch098Kube $target get service/demo-api -n $ns100 -o json | ConvertFrom-Json
    $slices = Invoke-Ch098Kube $target get endpointslices -n $ns100 -l kubernetes.io/service-name=demo-api -o json | ConvertFrom-Json
    $valid = $svc.spec.type -ceq 'ClusterIP' -and $svc.spec.clusterIP -and $svc.spec.clusterIP -cne 'None' -and
        $svc.spec.ports[0].protocol -ceq 'TCP' -and $svc.metadata.uid -and !$svc.metadata.deletionTimestamp -and !$svc.spec.publishNotReadyAddresses -and
        $svc.spec.ipFamilies -and @($svc.spec.ipFamilies).Count -eq 1 -and @($svc.spec.ports).Count -eq 1 -and
        $svc.spec.ports[0].port -eq 80 -and $svc.spec.ports[0].targetPort -eq 8080
    $pods = Invoke-Ch098Kube $target get pods -n $ns100 -l app=ch099-demo -o json | ConvertFrom-Json
    if ($pods.items.Count -ne 2 -or @($pods.items.status.podIP | Sort-Object -Unique).Count -ne 2) {
        $valid = $false
    }
    $ids = foreach ($slice in $slices.items) {
        $owner = @($slice.metadata.ownerReferences | Where-Object { $_.kind -eq 'Service' -and $_.uid -ceq $svc.metadata.uid })
        if ($owner.Count -ne 1 -or $slice.metadata.deletionTimestamp -or
            $slice.addressType -cne $svc.spec.ipFamilies[0] -or @($slice.ports).Count -ne 1 -or
            $slice.ports[0].protocol -cne 'TCP' -or $slice.ports[0].port -ne 8080) {
            $valid = $false
            continue
        }
        foreach ($ep in $slice.endpoints) {
            if ($ep.conditions.ready -eq $true -and $ep.conditions.terminating -ne $true -and
                $ep.targetRef.kind -ceq 'Pod' -and $ep.targetRef.namespace -ceq $ns100 -and
                @($ep.addresses).Count -eq 1 -and $ep.targetRef.uid) {
                $match = @($pods.items | Where-Object {
                    $_.metadata.name -ceq $ep.targetRef.name -and
                    $_.metadata.uid -ceq $ep.targetRef.uid -and !$_.metadata.deletionTimestamp -and
                    $_.status.podIP -and $ep.addresses -contains $_.status.podIP -and
                    @($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' }).Count -eq 1
                })
                if ($match.Count -eq 1) { $ep.targetRef.uid } else { $valid = $false }
            } elseif ($ep.conditions.ready -eq $true -and $ep.conditions.terminating -ne $true) {
                $valid = $false
            }
        }
    }
    $latest = Invoke-Ch098Kube $target get service/demo-api -n $ns100 -o json | ConvertFrom-Json
    if (!$svc.metadata.resourceVersion -or $latest.metadata.uid -cne $svc.metadata.uid -or
        $latest.metadata.resourceVersion -cne $svc.metadata.resourceVersion) { throw 'Service changed during sampling' }
    $count = @($ids | Sort-Object -Unique).Count
    $selectorOK = $svc.spec.selector.app -ceq 'ch099-demo' -and
        @($svc.spec.selector.psobject.Properties).Count -eq 1
    [pscustomobject]@{
        Site = $target.Site
        ObservedUTC = [DateTimeOffset]::UtcNow.ToString('o')
        ReadyPods = $count
        SelectorOK = $selectorOK
        Hold = (!$valid -or !$selectorOK -or $count -ne 2)
    }
}
Confirm-Ch098Pair $a $b
foreach ($site in $fleet) { Test-Ch100Backends $site }
```

A read failure stops collection. A Hold result blocks promotion. A clear result only passes this narrow check. Recheck after convergence, verify endpoint ownership and actual traffic separately, and apply all section 17 gates. Never automate destructive cleanup or database promotion from this signal.

## 20. Lab 18 — Final capstone review

**Required deliverables:**
1. Incident charter and safety approvals.
2. Architecture and dependency diagram.
3. Baseline dashboards and test evidence.
4. Fault-injection plan with stop conditions.
5. Scenario-by-scenario runbooks and results.
6. Git revisions and change/rollback history.
7. Recovery time and data integrity evidence.
8. Multi-cluster failover/failback record.
9. Cost and cleanup verification.
10. Blameless review with owned corrective actions.

**Acceptance checklist:**
- [ ] All mandatory exercises executed in authorized nonproduction environments.
- [ ] Optional GPU track accurately marked Pass/Fail/Not executed.
- [ ] Monitoring detected application-impacting failures.
- [ ] Incident roles, communications and escalation rehearsed.
- [ ] GitOps rollback and recovery verified.
- [ ] Operator, policy and node recovery controls tested.
- [ ] Backup restore and data consistency independently verified.
- [ ] Routing transition measured and database recovery compared with RTO and RPO.
- [ ] No unresolved security bypasses or unsafe resource deletions.
- [ ] Service-level recovery confirmed by application metrics.
- [ ] Evidence reviewed and signed off by an independent engineer.

## 21. Cleanup and handoff

Restore the reviewed baseline without replaying earlier faults, remove only owned fixtures, confirm node scheduling matches its original state, restore normal GitOps reconciliation and policy settings, and verify no test-only traffic routing remains. Check provider billing for temporary clusters, disks, load balancers and GPU nodes. Preserve required logs and evidence according to retention policy.

Never delete a production CRD, PVC, namespace, node pool, snapshot or backup to complete this project.

## 22. Part 20 summary

Chapters 096–100 cover Kubernetes API extensions, GPU platforms, multi-cluster fleets, change management and recovery engineering. The capstone integrates these topics into measurable operational practice.

**Part 20 writing milestone:** all five chapters are drafted. Publication does not imply execution, acceptance or independent technical review.

## References

- [EndpointSlice conditions](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Safely drain a node](https://kubernetes.io/docs/tasks/administer-cluster/safely-drain-node/)
- [ValidatingAdmissionPolicy](https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/)
- [GPU scheduling](https://kubernetes.io/docs/tasks/manage-gpus/scheduling-gpus/)
- [Flux Kustomizations](https://fluxcd.io/flux/components/kustomize/kustomizations/)
- [Python sqlite3 backup](https://docs.python.org/3/library/sqlite3.html)
- [SQLite integrity checks](https://www.sqlite.org/pragma.html#pragma_integrity_check)
- [Google SRE Workbook — Incident Response](https://sre.google/workbook/incident-response/)
- [kubectl rollout status](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_rollout/kubectl_rollout_status/)
- [Volume snapshots](https://kubernetes.io/docs/concepts/storage/volume-snapshots/)
- [AWS Well-Architected — Recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_planning_for_recovery_objective_defined_recovery.html)

---

[← Previous · 099](099-production-change-management-and-sre-runbooks.md) · [Chapter index](../README.md) · [Next · Chapter 101 — Build a Production-Ready Kubernetes Cluster →](101-build-a-production-ready-kubernetes-cluster.md)
