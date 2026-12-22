# Chapter 016 — Incident Response and Cluster Failure Triage

**Audience:** OpenShift platform administrators, SREs and DBREs  
**Duration:** Approximately 60 minutes  
**Baseline:** Red Hat OpenShift Container Platform 4.22; verify the exact deployed release, topology and support.  
**Status:** Educational release; authorized for documentation publication only. Scoped source/static review complete; real-cluster validation, independent review and production approval pending. Live cluster testing and independent review are deferred for educational publication only; not production-certified.

[Lab 016](../labs/016-incident-read-only-triage.md) · [Runbook](../runbooks/cluster-incident-response-triage.md) · [Learning path](../README.md)

## Learning objectives and prerequisites

Identify the blast radius, establish incident command, preserve evidence, separate failures by layer and choose an authorized escalation/recovery path. Prerequisites: approved incident ticket, known cluster endpoint and identity, compatible `oc`, access to approved monitoring, and scoped diagnostic permissions. Kubernetes fundamentals: [existing track](../../kubernetes/README.md).

## 60-minute agenda
- 0–10 min: incident command, severity and failure domains
- 10–25 min: API, ClusterVersion and Operator health
- 25–40 min: nodes, MachineConfigPools, storage and request paths
- 40–50 min: hypotheses, evidence and handoffs
- 50–60 min: tabletop recovery gates and debrief

## First response: establish impact before action

Start a UTC timeline and assign an incident commander (IC), platform lead and communications lead. Identify the customer journeys impaired, affected projects, regions/zones, node pools, ingress shards and shared dependencies. Compare a failing request with an unaffected control from the same client path; correlate with recent deployment, certificate, network, cloud, storage and upgrade changes. A single project failure is not evidence of a cluster outage; simultaneous failures across failure domains suggest a common dependency, not proof of one.

Use the service's approved availability, latency and correctness SLIs and error-budget policy to set severity. Record the numerator, denominator, time window and data freshness. A quiet dashboard is not evidence of recovery if collection stopped. For example, in a fictional 15-minute window, 24 failed eligible requests out of 1,200 means 2% errors; against an illustrative 99.9% availability objective (0.1% allowed errors, same SLI definition), the window-specific burn rate is 20×. This alone is not a page threshold or a monthly SLO breach; apply the environment's approved multi-window burn/impact rules, minimum traffic, response and escalation targets. Do not impose these illustrative thresholds on production.

## Fault-isolation model

| Layer | Evidence and interpretation | Lead owner |
| --- | --- | --- |
| API/client | Validate local target before contacting the API. Distinguish DNS resolution, TCP connectivity, TLS trust/expiry, HTTP authentication and RBAC denial. Compare independently authorized clients and API monitoring. A timeout alone does not establish etcd failure. | Platform control-plane |
| ClusterVersion and ClusterOperators | CVO reconciles release payload; each Operator reports its component conditions. Evaluate Available, Progressing, Degraded and messages with timestamps and update history. Progressing can be expected during rollout; Degraded or prolonged non-convergence requires investigation, not deletion/restart. | Platform lifecycle / component owner |
| Node and machine configuration | Ready=False signals a reported not-ready condition; Ready=Unknown can reflect missed node contact. Compare selected conditions/transition times, the independently authorized named Lease heartbeat and approved infrastructure telemetry; stale lease or unknown Ready is not proof of node power-off or storage fencing. Inspect pressure conditions, MCP desired/observed generation and current/desired configuration, counts and rollout history. A node row does not establish VM failure; correlate Machine mapping where Machine API is supported and infrastructure telemetry. Never infer etcd quorum from node readiness alone. | Compute / platform; DBRE for impacted stateful pods |
| Route / ingress / Service | Trace client DNS, load balancer, TLS termination, Route admission and target port, Service selectors and ports, EndpointSlices, endpoint readiness, network policy and application response. A 503 can originate at different layers; identify the actual response source via authorized router/app telemetry. Check all traffic-bearing weighted backends and the router serving the affected hostname, not only the primary route or one admitted condition. A Service publishing not-ready addresses can report ready endpoints that are not serving. | Networking + application |
| Workload admission / scheduling | Distinguish a rejected API create (RBAC, SCC, policy, quota) from an admitted Pending pod (scheduler, affinity, taints, resources or storage). Pod Ready differs from phase Running and container-level readiness; a failed admission might leave no Pod object. Correlate UID, init/container waiting or prior termination reasons and bounded targeted log evidence. Obtain authorized controller events and security decisions; never relax SCC or quota to make symptoms disappear. | Application + platform; Security for policy/identity |
| PVC / stateful service | Compare claim/binding and mount events, CSI health, topology, replication lag, quorum and leader status with the database's own approved diagnostics. Pod readiness is not a database consistency or durability check. | Storage + DBRE + application |

Use the [Lab 016 diagnostic sequence](../labs/016-incident-read-only-triage.md) for scoped CLI queries and permission checks. An authorized console can also show project workloads, events, cluster conditions and monitoring; available views depend on privileges. Compare the same cluster, time range and resource scope in both interfaces. Do not request cluster-admin merely because a view is hidden.

## Evidence, communications and security

Collect only the fields needed for each hypothesis and document actual errors, skipped queries and alternative evidence. Events are best-effort, expire and may aggregate repeated occurrences: match the affected object UID and first/last observation evidence rather than inferring event order from object creation time. Correlate with retained monitoring, audit and application logs when authorized. An empty authorized result is different from an authorization/connection failure; neither establishes service health. Avoid dumping all namespaces, Secrets, environment variables, raw Route objects (which can contain TLS material), or credentials. Record redacted evidence references, collection UTC, source identity/role, data freshness and custody in the approved incident system. Do not commit raw production diagnostics.

Red Hat support collection is a separate operation: `oc adm must-gather` can create diagnostic pods and resources; `oc adm inspect` can collect sensitive data. Neither belongs in the routine project-read-only sequence. A platform owner must approve scope, resource impact, destination, access, retention and secure transfer, with Security review as required. The versioned support guide describes default must-gather creating a diagnostic pod/project and collecting output locally; resource-targeted collection through inspect can still collect related resources or logs. Choose the smallest Support-requested resource/time scope; check disk/storage/CPU availability, image availability and collection completion/errors, track partial output and do not automatically retry or broaden collection during an outage. If the API is unavailable, ask Support for the applicable out-of-band collection procedure; do not infer that an in-cluster collector can run.

## Tabletop: unavailable application

Fictional evidence: other apps on the same serving ingress controller are healthy; one Route is admitted; its selected Service exists; its EndpointSlices have no suitable serving endpoints, and a recent deployment introduced readiness failures. Hypothesis: the application backend is unavailable; corroborate selector/port mapping, rollout events and app metrics. Alternative hypotheses include a selector mismatch or dependency failure. Assign the application owner; involve DBRE if readiness depends on a database. If several unrelated Routes fail together or the ingress Operator is degraded, broaden to shared ingress/network failure. If an alternate Service has positive routing weight and no suitable endpoints while the primary remains healthy, isolate actual backend-specific errors; do not infer the observed failure proportion from weights. Conversely, if all candidate endpoints appear healthy, investigate transport/TLS, policy, actual application responses and dependency metrics. Record the observation as evidence, the explanation as a hypothesis, and what evidence would falsify it. No restart or rollback is authorized by this exercise.

## Change control and recovery

Freeze unrelated changes; require a reviewed incident change, blast-radius analysis, owner, success/stop criteria, supported remediation path and monitoring before a mutation. Coordinate platform, application, Security and DBRE owners when their dependencies or boundaries are affected. An OpenShift version downgrade is unsupported; use supported update-blocker/forward recovery and Red Hat Support for failed updates ([Chapter 014](014-upgrade-planning-gates-and-post-checks.md)). Exceptional etcd restoration is disaster recovery, not routine update rollback; verify exact release and support constraints. Etcd protects cluster object state, not application volumes, external services or database records. Obtain a separately verified application/database backup and recovery strategy, with DBRE-defined RPO/RTO ([Chapter 015](015-etcd-backup-platform-and-application-recovery.md)).

## Completion criteria

Produce a sanitized timeline, failure-domain map, impact/SLO evidence, competing hypotheses, ownership, approved next action and explicit recovery decision. Demonstrate why a healthy Operator or Ready node alone is insufficient for closure. See [Incident runbook](../runbooks/cluster-incident-response-triage.md).

## References
- [OCP 4.22 support data collection](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/support/gathering-cluster-data)
- [OCP 4.22 architecture and release reconciliation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/architecture/architecture)
- [OCP 4.22 node conditions and scheduling](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/nodes/controlling-pod-placement-onto-nodes-scheduling)
- [OCP 4.22 Routes](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/ingress_and_load_balancing/routes)
- [OCP 4.22 network APIs](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/network_apis/network-apis)
- [OCP 4.22 Route API](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/network_apis/route-route-openshift-io-v1)
- [OCP 4.22 EndpointSlice API](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/network_apis/endpointslice-discovery-k8s-io-v1)
- [OCP 4.22 Lease API](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/metadata_apis/lease-coordination-k8s-io-v1)
- [OCP 4.22 update preparation](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/updating_clusters/preparing-to-update-a-cluster)
- [OCP 4.22 control-plane backup and restore](https://docs.redhat.com/de/documentation/openshift_container_platform/4.22/html/backup_and_restore/control-plane-backup-and-restore)

**Version gate:** Recheck supported client, installed API resources and precise release-specific recovery guidance before operational use.
