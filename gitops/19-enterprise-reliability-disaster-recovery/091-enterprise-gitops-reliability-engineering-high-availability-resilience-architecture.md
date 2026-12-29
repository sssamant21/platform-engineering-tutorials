# Chapter 091 — Enterprise GitOps Reliability Engineering, High Availability and Resilience Architecture

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 19:** Enterprise Reliability, Disaster Recovery and Resilience  
**Chapter:** 091 / 100  
**Audience:** SRE, Platform Engineering, DBRE, Release Engineering and Incident Response

> **Safety:** Execute experiments only in approved isolated staging environments. Validate context, blast radius, rollback owner, and abort criteria before changes.

## 1. Objectives

Measure four outcomes separately. During an Argo CD outage a healthy service can keep serving while new releases stall. During an application regression Argo CD can report Synced while clients receive errors.

| Outcome | Measure | Accountable team |
| --- | --- | --- |
| Application availability | Good eligible requests divided by all eligible requests | Service owner |
| Delivery availability | Approved releases reaching the intended cohort by deadline divided by all eligible releases due | Release engineering |
| Reconciliation latency | Elapsed time from an approved desired revision becoming available to verified convergence on each target | Platform engineering |
| Recovery readiness | Scheduled drills meeting data, time and integrity criteria divided by all drills due | DBRE and service owner |

For example, use 99.9% request success over 30 days and 99% of approved changes converged within ten minutes. Obtain separate approval for release deadlines and recovery limits. Count missed deadlines even if work is still pending. Treat missing evidence as unknown and block promotion. Use [Chapter 087](../18-observability-slo-troubleshooting/087-gitops-slis-slos-error-budgets-reliability-alerting.md) for denominator and burn-rate rules.

## 2. Failure domains

Map each dependency to its actual account, zone, region, credentials and recovery owner. Record what breaks immediately and what breaks only during restart, scaling or credential renewal.

| Failure | Existing traffic | Change or recovery risk | Independent check |
| --- | --- | --- | --- |
| Git or runner unavailable | Usually continues | Builds or desired-state refresh stall | Uncached revision and queued test job |
| Registry unavailable | Running containers can continue | Replacement Pods may fail to pull | Signed test image on a fresh node |
| Shared identity outage | Cached sessions can mask impact | New tokens or operator access fail | Fresh synthetic authentication |
| Zone or network partition | Capacity and database paths may disappear | Scheduling, mounts or quorum can fail | Probe from outside the affected zone |
| Central monitoring unavailable | Requests may still succeed | Detection and release gates lose evidence | Local alert route and independent external probe |

Two regions using one DNS provider, identity tenant or decryption key can fail together. Specify a test for each shared dependency before claiming independence.

## 3. Reference architecture

~~~mermaid
flowchart TD
  CI[GitLab CI] --> Registry[Signed images]
  CI --> Git[Approved GitOps revision]
  Git --> Repo[Argo CD repo-server]
  Repo --> Controller[Application controller]
  Controller --> API[Workload cluster API]
  API --> Pods[Workloads across zones]
  Registry --> Pods
  Probe[Independent probe] --> Endpoint[Service endpoint]
  Endpoint --> Pods
  Pods --> DB[Authoritative database]
  DB --> Backup[Independent recovery copy]
~~~

Arrows show dependencies and delivery flow. The request path runs from the endpoint to the workload and database. Git tooling stays outside that path. Track the management cluster API, controller cache, identity, DNS and local monitoring separately.

Pin the Argo CD release and inspect rendered scheduling rules. The upstream HA installation requires at least three distinct nodes for anti-affinity. Three hosts can occupy one zone. Check actual Pod placement across zones, node pools and failure domains. Regional HA and recovery in another region require separate evidence.

## 4. Sizing and quorum

**Application controller.** Record the installed sharding mode, replica configuration, destination assignments, cluster cache memory, API throttling and oldest pending reconciliation per shard. With static sharding, align the configured shard count and actual replicas. Losing a replica can stall its assigned clusters until recovery. Extra shards cannot automatically divide one large destination across several controllers. Verify behavior under the installed mode.

**Repo-server and Redis.** Measure manifest generation time, temporary disk, memory and concurrency with cold and warm caches. Argo CD uses Redis as a rebuildable cache. Its loss can increase API and rendering load. Kubernetes objects hold Argo CD configuration. Protect that state and the original source separately.

**Quorum.** For a stable etcd voting membership of n, a majority is floor(n/2) + 1. Three voters tolerate one unavailable voter. Four still tolerate only one. Five tolerate two. Count only mutually communicating healthy voters. This calculation does not apply to repo-server replicas. Managed control-plane membership belongs to the provider. Do not change it for this lab.

**Worked zone-loss example.** A stateless API needs two ready replicas at peak. Three replicas on three nodes placed 2/1 across zones leave only one if the larger zone fails. Placement 1/1/1 leaves two after any one zone loss, with no further headroom. If each surviving replica sustains 60 requests/s at the latency objective, two can serve 120 requests/s. A 130 requests/s peak still fails.

This offline Python screen checks immediate surviving capacity before rescheduling. Supply measured safe per-replica throughput and the observed count of ready replicas by zone. Deduplicate Pods by UID and join each to a verified node and zone before counting. Use canonical zone IDs from one inventory. Reject whitespace and resolve aliases before aggregation so a single failure domain cannot appear twice. Stop on an unknown zone. Include zero-count zones in the inventory. An empty zone contributes no spare capacity.

~~~python
def zone_screen(ready, required, safe_rps, peak_rps):
    if type(ready) is not dict or any(type(z) is not str or not z or z != z.strip() for z in ready):
        raise ValueError("Missing zone identity")
    if len(ready) < 2 or any(type(v) is not int or v < 0 for v in ready.values()):
        raise ValueError("Supply counts for at least two zones")
    if any(type(v) is not int or v <= 0 for v in (required, safe_rps, peak_rps)):
        raise ValueError("Use positive integer targets")
    total = sum(ready.values())
    result = {}
    for zone, count in ready.items():
        left = total - count
        capacity = left * safe_rps
        result[zone] = (left, capacity, left >= required and capacity >= peak_rps)
    return result


print(zone_screen({"a": 1, "b": 1, "c": 1}, 2, 60, 100))
~~~

Each tuple gives surviving replicas, requests per second and whether both tests pass. The example returns (2, 120, True) for each loss. It assumes identical healthy replicas and linear scaling. Prove routing, affinity, data access, shared bottlenecks and latency independently under load.

## 5. Recovery objectives

Set separate recovery time objectives (RTO) and recovery point objectives (RPO) for each protected service. A stateless delivery path still needs recoverable configuration and artifact versions. Map the last trusted Git revision, Argo CD configuration, Kubernetes objects, database backup and any replay logs to specific owners.

For a stopped-write drill, a verified last contiguous commit at 09:48 UTC, disruption at 10:00 and validated client service at 10:52 give a 12-minute data gap and 52 minutes of downtime. Compare with the illustrative 15-minute RPO and 60-minute RTO from [Chapter 085](../17-multicloud-multicluster/085-multicloud-gitops-enterprise-operations-reliability-disaster-recovery-capstone.md). Track detection and declaration separately. Use an independent ledger and check all acknowledged writes if the source continued accepting traffic.

## 6. GitOps bootstrap

1. Verify the recovery account, quotas, network, IAM, keys and pinned IaC inputs. Keep production destinations unreachable from the lab.
2. Establish the API, networking, storage classes, CRDs, admission controls, secret delivery, monitoring and ingress prerequisites. Keep external traffic closed.
3. Recover a compatible Argo CD installation and reviewed AppProjects. Treat admin exports as sensitive. Inspect restored registrations, credentials and automated sync policies before connecting controllers to targets.
4. Block competing controllers, pruning, schedulers and migrations. Restore protected data to independent storage and compare ownership before application sync.
5. Render the approved revision, compare exact destinations and start a read-only canary. Validate client access and audit evidence before authorizing writes or traffic.

## 7. Safety

Use synthetic data and a separate test receiver. Record owner, baseline, time limit, cost limit, abort signal, rollback command or procedure and independent stop path for each drill. Stop immediately on unexpected impact, lost monitoring or uncertain writer ownership. Restore baseline between faults. Never delete live volumes, alter production credentials or inject faults into managed control planes.

## 8. Lab 1 — Baseline

Use [Chapter 088](../18-observability-slo-troubleshooting/088-gitops-incident-investigation-root-cause-analysis-advanced-troubleshooting.md) Section 5's incident-context.sh from a trusted directory. Set LAB_CONFIG, MGMT_CONTEXT, MGMT_SERVER, MGMT_UID, WORKLOAD_CONTEXT, WORKLOAD_SERVER and WORKLOAD_UID from verified staging inventory. Use a named user entry for each context. The helper requires jq and checks the selected HTTPS endpoint before reading each kube-system namespace UID. Run this Bash script once per workload cluster. Adjust the management namespace only after checking the installation.

~~~bash
source ./incident-context.sh || exit 1
select_plane management
"${k[@]}" -n argocd get deployments,statefulsets,pods,pdb -o wide
"${k[@]}" -n argocd get applications.argoproj.io \
  -o custom-columns='NAME:.metadata.name,SYNC:.status.sync.status,HEALTH:.status.health.status,REV:.status.sync.revision'
"${k[@]}" get nodes -L topology.kubernetes.io/zone
select_plane workload
"${k[@]}" get nodes -L topology.kubernetes.io/zone
"${k[@]}" -n demo-staging get pods -l app=demo-api -o wide
"${k[@]}" -n demo-staging get endpointslices.discovery.k8s.io -l kubernetes.io/service-name=demo-api
"${k[@]}" -n demo-staging get pdb \
  -o custom-columns='NAME:.metadata.name,GEN:.metadata.generation,SEEN:.status.observedGeneration,READY:.status.currentHealthy,NEEDED:.status.desiredHealthy,ALLOWED:.status.disruptionsAllowed'
~~~

Stop on access or identity mismatch. Record UTC time, intended revision, actual per-source revisions for multi-source Applications, image digest, client success and latency, ready backends and alert delivery. Pass only with a healthy, attributable baseline.

## 9. Lab 2 — Replica placement

Join each Pod's node name to the zone label in its own cluster. Flag missing labels. Count Ready, non-terminating replicas by component and zone. Run Section 4 for each stateless serving tier. For sharded controllers map destinations to their assigned replicas instead. Verify every eligible zone has suitable nodes, quota, IPs and volume access. Strict topology rules can leave replacements Pending when a zone is unavailable. Record the actual placement and any unmet capacity target.

## 10. Lab 3 — Disruption budgets

Review this example for a dedicated three-replica Deployment. Check the selector against the real Pod template and existing budgets before staging it through the platform owner.

~~~yaml
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: demo-api
  namespace: demo-staging
spec:
  minAvailable: 2
  selector:
    matchLabels:
      app: demo-api
~~~

An empty policy/v1 selector matches every Pod in the namespace. Verify the observed generation is current. With three healthy selected replicas, two required and no outstanding disruptions, expect one allowed eviction. With two healthy expect zero for another healthy Pod. Check unhealthyPodEvictionPolicy and actual status before maintenance.

Rehearse an eviction through the Eviction API on a disposable fixture. Verify two healthy backends continue serving and the budget replenishes after replacement. A PDB cannot prevent a node crash, direct deletion or controller-driven rollout. Check Deployment maxUnavailable and maxSurge separately. Do not bypass a blocked eviction.

## 11. Lab 4 — Repository outage

Use a disposable Git endpoint and request a previously uncached test revision. Check client probes and comparison errors separately. Time the interval from the approved change to verified sync after access returns. A cached render alone cannot prove fresh access.

## 12. Lab 5 — Registry outage

Verify a signed test artifact on a fresh eligible node. Interrupt only the disposable registry path and compare existing requests with replacement Pod events. Confirm a pull failure after admission. Restore access and prove a cold pull plus readiness. A cached start is inconclusive.

## 13. Lab 6 — Identity outage

Simulate SSO failure with a staging identity mock. Test new login and refresh separately from active sessions. Verify an approved time-limited recovery identity can perform its scoped task. Remove the grant, verify renewal denial and check existing sessions through expiry.

## 14. Lab 7 — Controller failure

Map a disposable controller replica to its target clusters. Use an approved bounded interruption. Compare queue age and convergence for affected and unaffected clusters. Measure replacement or reassignment and verify every target reaches its intended revision. Do not assume a standby takes over immediately.

## 15. Lab 8 — Repo-server failure

Confirm redundant ready repo-server endpoints. Interrupt one through approved test tooling, request a cold render and record latency, failures and retries. Restore redundancy and compare the generated desired state against the pinned revision.

## 16. Lab 9 — Node and AZ loss

Model loss of each zone separately using Lab 2. Then rehearse a bounded capacity reduction on disposable nodes. Measure surviving client throughput, readiness, latency, scheduler events and storage reachability. Label the result partial unless all relevant zonal dependencies were exercised.

## 17. Lab 10 — Restore from Git

Run Section 6 from a clean sandbox. Compare the actual inventory with the approved source, verify a denied unauthorized destination and confirm a signed release reaches a client. Record any hidden dependency on a previous cluster or local credential.

## 18. Lab 11 — Stateful fencing

Use an isolated synthetic database. Quiesce jobs, establish a database or storage fence and prove the former writer cannot commit after reconnection. Compare the restored ledger and checksum before any promotion. Remain read-only if evidence is missing. Rehearse reverse synchronization before permitting failback.

## 19. Lab 12 — Telemetry failure

Stop only a disposable exporter, leaving inventory and independent probes active. Distinguish failed scrape, absent target and flat counters. Confirm the no-data warning and a blocked release gate, then restore collection and verify fresh samples before retry.

## 20. Lab 13 — Regional recovery

Rebuild in an approved secondary region using Section 6. Validate TLS, private DNS, registry, keys, data and alternate routes with source dependencies unavailable. Use staging traffic only. Report rebuild duration alone unless a real test cutover and client validation were completed.

## 21. Lab 14 — CI runner loss

Take a disposable runner out of scheduling and submit a harmless job. Check whether a fallback has all required tags, protected-ref eligibility and capacity. Confirm restricted variables stay inaccessible to untrusted jobs. Restore the runner and prove retries do not duplicate side effects.

## 22. Lab 15 — Capacity pressure

Set maximum concurrency and a hard time limit. Increase synthetic changes in small steps. Record queue age, API throttling, CPU, memory, temporary disk and render latency per step. Stop at the approved threshold. Remove load and verify backlog drains within the agreed time.

## 23. Lab 16 — Backup validation

Restore configuration and data into a separate cluster with independent storage and no source write access. Verify the last contiguous commit, logical checksum, schema and business invariants. Record restore duration and any missing keys or artifacts. Protect the source copy.

## 24. Lab 17 — Resilience game day

Start with an incident-command tabletop. Test faults individually before combining only an explicitly approved pair. Use [Chapter 089](../18-observability-slo-troubleshooting/089-gitops-production-incident-response-oncall-operations-reliability-game-days.md) escalation, rollback and independent stop procedures. Verify actual human acknowledgement, client recovery, integrity and cleanup. Record simulations separately.

## 25. Lab 18 — Acceptance

Repeat critical paths from a clean baseline. Record impact start, detection, mitigation, verified recovery and recovery point in UTC. Compare measurements against the approved objectives. Assign corrective actions and require an independent reviewer to reproduce the evidence before sign-off.

## 26. Troubleshooting matrix

For every case preserve the UTC timeline, scope, evidence, decision owner and follow-up test.

| # | Symptom | Evidence to distinguish the cause | Containment and proof of recovery |
| --- | --- | --- | --- |
| 1 | Controller crash loop | Prior exit reason, shard size and memory | Pause new load. Restore capacity and verify assigned destinations converge. |
| 2 | Repo-server OOM | Termination reason and simultaneous renders | Bound concurrency. Retest the large chart cold. |
| 3 | Redis unavailable | Cache errors, DNS and endpoint health | Restore the supported cache path. Verify fresh comparisons and API load. |
| 4 | Git authentication failure | Repository scope and credential expiry | Restore scoped access. Fetch a new approved revision. |
| 5 | Git rate limit | Provider quota and retry headers | Respect backoff. Check request rate and backlog recovery. |
| 6 | Registry outage | Pull events and registry response | Use a trusted replica. Verify digest and cold pull. |
| 7 | DNS outage | Compare resolver and endpoint reachability | Repair the affected path. Repeat name lookup and TLS checks. |
| 8 | API throttling | HTTP 429s, client throttling and request volume | Reduce concurrency. Verify queue age and API latency. |
| 9 | Admission timeout | Webhook endpoints, certificates and latency | Restore webhook health. Verify allowed and denied test requests. |
| 10 | Node eviction | Node pressure, eviction reason and requests | Recover compatible capacity. Check stable replacements. |
| 11 | AZ loss | Zone membership, ready endpoints and disk locality | Route to tested capacity. Verify surviving dependencies under load. |
| 12 | Lost secret access | Version, caller, store and mount events | Restore scoped delivery. Verify reload and negative access. |
| 13 | Expired certificate | Chain, hostname, clock and expiry | Renew through approved issuer. Test all affected clients. |
| 14 | Stale ApplicationSet targets | Compare owners and destinations with inventory | Block sync, review finalizers and retire stale targets under approval. |
| 15 | Reconciliation backlog | Oldest pending change and shard distribution | Limit churn. Verify the oldest change converges. |
| 16 | SSO outage | New login versus cached session | Invoke audited emergency access. Test normal login and revoke temporary access. |
| 17 | Telemetry blind spot | Independent probes and missing expected series | Hold promotion. Verify ingestion and local notification. |
| 18 | Possible dual writers | Conflicting commits or leases | Stop writes, preserve both histories and involve the data lead before reconciliation. |
| 19 | Incomplete restore | Ledger gap or checksum mismatch | Isolate the copy. Retry from a verified point and compare invariants. |
| 20 | Regional cutover fails | DNS caches, sessions and write ownership | Halt traffic movement. Reconcile new writes before reversing direction. |

## 27. Production runbooks

Use these decision steps with the approved platform-specific procedures. Record the incident ID, UTC start, affected scope, executor, approver and next update. At each change report impact and results. Stop on expanding scope or missing integrity evidence. Exercise the procedures only in staging.

### RB-01 — Argo CD component degradation

The platform lead identifies the failing component, checks shard ownership and freezes affected promotions. With healthy dependencies, restore the last compatible configuration or capacity for that component. Verify cold rendering, queue drain and client probes. Reverse the change if errors increase and escalate persistent shard loss.

### RB-02 — Git source outage

The repository owner checks authentication, DNS and provider status. Hold releases until an approved mirror has the exact trusted commit and dependencies. Validate with a read-only fetch and canary render. Revert the source change on mismatch and keep promotions blocked until fresh comparison succeeds.

### RB-03 — Registry outage

The release lead checks whether replacements can pull and preserves serving capacity. Switch one canary to an approved replica only after checking signatures, index and platform digest. Verify a cold pull and client health before expanding. Restore the previous reference if the source is healthy, otherwise hold the rollout.

### RB-04 — Cluster control-plane impairment

The cluster lead compares independent client checks with API latency, authentication and provider events. Reduce optional reconciliation load if throttling is confirmed. Escalate managed control-plane faults to the provider. Restore traffic to the API gradually after reads and authorized test writes succeed. Reapply limits if latency rises.

### RB-05 — AZ failure

The infrastructure lead confirms zonal scope, surviving capacity and storage access. Freeze voluntary disruptions. Shift stateless traffic only to tested healthy backends. Stop the shift on overload and restore the last safe distribution among healthy zones. Consult RB-07 before any database role change.

### RB-06 — Bootstrap restoration

The platform lead verifies the backup, isolated destination and pinned versions. Follow Section 6 with remote writes held. Compare rendered scope, identity denials, data and client probes. On mismatch isolate the rebuild, preserve evidence and retry from a verified baseline without overwriting the source.

### RB-07 — Stateful failover and fencing

The data lead stops competing writers and verifies the fence using Lab 11. Check the final data gap and obtain explicit approval before enabling one recovery writer. Verify a synthetic write and read plus downstream replay. After any new writes, synchronize back to the isolated former site, quiesce and fence the recovery writer and validate final catch-up before reversing roles.

### RB-08 — Region recovery

The incident commander confirms regional scope and authorizes RB-06 and RB-07 as applicable. Validate the recovery endpoint privately, then shift staging traffic in steps. Watch persistent connections, DNS, latency, errors and data integrity. Halt on regression. Revert routing only when write ownership and consistency permit. Report observed gap and downtime against the objectives.

## 28. Acceptance scorecard

| Domain | Maximum | Evidence |
| --- | ---: | --- |
| Architecture and ownership | 15 | Dependency graph and named owners |
| HA and placement | 15 | Actual zone inventory and surviving capacity |
| Dependency resilience | 15 | Outage tests and restoration checks |
| Recovery objectives | 10 | Approved limits and UTC measurements |
| Bootstrap and backup restore | 15 | Clean rebuild and verified logical restore |
| Stateful safety | 10 | Fence and reconciliation evidence |
| Observability | 10 | Independent detection and human acknowledgement |
| Game-day evidence | 10 | Timeline, rollback, cleanup and retest |
| **Total** | **100** | |

Agree on scoring criteria before the drill. Apply the [Chapter 090](../18-observability-slo-troubleshooting/090-enterprise-gitops-observability-incident-response-reliability-acceptance-capstone.md) convention of 85/100 as an illustrative threshold. Require all mandatory gates regardless of points. Scope must stay approved, the old writer must be fenced, restore and client availability must be verified and recovery measurements must meet approved limits. Missing evidence means pending. A simulation cannot certify an untested live path.

## 29. Definition of done

Deliver the architecture and dependency inventory, versioned lab results, alert and recovery measurements, signed assessment and corrective action register. Label each result live, simulated or pending. Record owner, deadline and regression test for each finding. Remove temporary access and verify resource cleanup before closing the exercise.

## Official references

- [Argo CD high availability](https://argo-cd.readthedocs.io/en/stable/operator-manual/high_availability/)
- [Argo CD backup and recovery](https://argo-cd.readthedocs.io/en/stable/operator-manual/disaster_recovery/)
- [Kubernetes disruption behavior](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Pod disruption budget configuration](https://kubernetes.io/docs/tasks/run-application/configure-pdb/)
- [Topology spread constraints](https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/)
- [etcd quorum](https://etcd.io/docs/v3.5/faq/)
- [GitLab runner eligibility](https://docs.gitlab.com/ci/runners/configure_runners/)
- [Disaster recovery planning](https://docs.cloud.google.com/architecture/dr-scenarios-planning-guide)

---

[← Previous · 090](../18-observability-slo-troubleshooting/090-enterprise-gitops-observability-incident-response-reliability-acceptance-capstone.md) · [GitOps index](../README.md) · [Next · 092 →](092-enterprise-gitops-disaster-recovery-backup-restore-cross-region-failover.md)
