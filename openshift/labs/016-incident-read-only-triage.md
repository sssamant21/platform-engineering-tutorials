# Lab 016 — Read-only Cluster Incident Triage

**Duration:** 30–40 minutes within Chapter 016. **Mode:** isolated, explicitly authorized non-production cluster or tabletop with fictional outputs. **Status:** Draft; no live execution or production approval.

## 1. Local target gate — before any API call

Use a stable, dedicated, trusted lab kubeconfig with approved TLS settings and authentication configuration. Obtain the expected HTTPS API URL (no userinfo, credential/query string or fragment), context, principal, permitted exact OCP release and project independently from the lab owner, not from the current kubeconfig. Verify the approved local client executable and supported version before running it; do not use untrusted shell aliases/wrappers or authentication plugins. Do not switch contexts, follow a supplied untrusted kubeconfig, bypass TLS validation, print credentials or export the kubeconfig. If no approved lab is available, do the tabletop only.

The two local inspection commands below are common to Bash and PowerShell. Run each separately; check its exit status immediately (`$?` in Bash, `$LASTEXITCODE` in PowerShell for the native `oc` process; zero means success). Do not run further commands on failure.

```sh
oc config current-context
oc config view --minify -o 'jsonpath={.clusters[0].cluster.server}'
```

Compare each result privately: exactly one nonempty context and exactly one HTTPS endpoint matching the independently approved values. Stop on mismatch, ambiguity or failure. This manual gate does not itself verify a certificate, principal, or atomic kubeconfig binding; do not change the kubeconfig during the session. Only after the match, run and verify identity and server version separately:

```sh
oc whoami
oc version
```

Check exit status and compare the principal to the independently approved identity before running the server version query. Stop if either query fails or the principal, connection or expected version is unexpected. Read the client's reported OpenShift server version, not just the client or Kubernetes version; if the installed OpenShift release is unavailable or ambiguous, stop and obtain independently authorized release evidence. A successful identity or version query does not establish current platform health. Repeat the local gate after any approved context or credential change. See [Lab 015](015-recovery-read-only-readiness-audit.md) for a separately maintained guarded Bash/PowerShell readiness example. Never use real cluster credentials for mock testing.

## 2. Scoped reads (Bash or PowerShell)

The following pairs are individual manual steps, not executable batch automation. For **each pair**, run the authorization check first. Proceed with the adjacent read only if the check exits 0 **and** returns exactly `yes`. On `no`, ambiguity, nonzero exit, discovery/authentication/connection failure or subsequent denial, stop that query and request a scoped evidence handoff. A successful check is not a guarantee of access at read time.

Cluster-wide access is separate from project access. When investigating a suspected cluster-wide symptom, use the cluster-scoped pairs in [Lab 014, procedure step 2](014-upgrade-read-only-preflight.md#procedure) for ClusterVersion, Operators, MachineConfigPools and nodes, including freshness, latest attempted release state, rollout counts and conditions. Do not list all nodes or pools when a named resource is sufficient. The named follow-ups below require only the matching get; they are not authorized by a collection list or project role. Replace `example-operator`, `example-pool`, `example-node`, `example-project` and `example-pod` with approved resource names; do not infer resource names or broaden project scope. Run only the pairs needed for the hypothesis.

### Platform and compute follow-up

```sh
oc auth can-i get clusteroperators.config.openshift.io/example-operator
oc get clusteroperators.config.openshift.io example-operator -o 'jsonpath={.metadata.name}{"\n"}{range .status.conditions[*]}{.type}{" "}{.status}{" "}{.reason}{" "}{.lastTransitionTime}{"\n"}{end}'

oc auth can-i get machineconfigpools.machineconfiguration.openshift.io/example-pool
oc get machineconfigpools.machineconfiguration.openshift.io example-pool -o 'custom-columns=GEN:.metadata.generation,OBSERVED:.status.observedGeneration,PAUSED:.spec.paused,DESIRED:.spec.configuration.name,CURRENT:.status.configuration.name,TOTAL:.status.machineCount,READY:.status.readyMachineCount,UPDATED:.status.updatedMachineCount,DEGRADED:.status.degradedMachineCount,UNAVAILABLE:.status.unavailableMachineCount'

oc auth can-i get nodes/example-node
oc get nodes example-node -o 'jsonpath={.metadata.name}{" unschedulable="}{.spec.unschedulable}{"\n"}{range .status.conditions[*]}{.type}{" "}{.status}{" "}{.reason}{" heartbeat="}{.lastHeartbeatTime}{" transition="}{.lastTransitionTime}{"\n"}{end}'

oc auth can-i get leases.coordination.k8s.io/example-node -n kube-node-lease
oc get leases.coordination.k8s.io example-node -n kube-node-lease -o 'custom-columns=NAME:.metadata.name,RENEWED:.spec.renewTime,DURATION_SECONDS:.spec.leaseDurationSeconds'
```

Node conditions distinguish health from reachability; compare the same node's latest condition observation, separate heartbeat lease renewal time and infrastructure evidence with the incident clock. Node status and Lease update at different cadences. A stale or missing Lease is a signal to investigate, not fencing proof or authorization to evict, drain, reboot, or fail over. A fresh Lease alone is not Ready or an application health guarantee. Do not use the lease duration as a universal outage/eviction threshold; compare configured node monitoring behavior, timestamps and clock skew. The Lease is namespaced in `kube-node-lease` and requires its own named permission; do not list that namespace as a substitute. If inaccessible or not applicable to the topology, record the gap.

### Project workload and event follow-up

```sh
oc auth can-i list pods -n example-project
oc get pods -n example-project -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,NODE:.spec.nodeName,PHASE:.status.phase,READY:.status.containerStatuses[*].ready,RESTARTS:.status.containerStatuses[*].restartCount'

oc auth can-i get pods/example-pod -n example-project
oc get pods example-pod -n example-project -o 'jsonpath={.metadata.uid}{" node="}{.spec.nodeName}{" phase="}{.status.phase}{"\n"}{range .status.conditions[*]}{.type}{" "}{.status}{" "}{.reason}{" "}{.lastTransitionTime}{"\n"}{end}{range .status.initContainerStatuses[*]}{"init "}{.name}{" ready="}{.ready}{" restart="}{.restartCount}{" waiting="}{.state.waiting.reason}{" terminated="}{.state.terminated.reason}{"\n"}{end}{range .status.containerStatuses[*]}{"container "}{.name}{" ready="}{.ready}{" restart="}{.restartCount}{" waiting="}{.state.waiting.reason}{" lastExit="}{.lastState.terminated.exitCode}{" lastReason="}{.lastState.terminated.reason}{"\n"}{end}'

oc auth can-i list events.events.k8s.io -n example-project
oc get events.events.k8s.io -n example-project -o 'custom-columns=OBJECT_UID:.regarding.uid,OBJECT_KIND:.regarding.kind,EVENT:.eventTime,LAST:.series.lastObservedTime,COUNT:.series.count,LEGACY_LAST:.deprecatedLastTimestamp,LEGACY_COUNT:.deprecatedCount,REASON:.reason,TYPE:.type'
```

Match events to the actual resource UID rather than only its reusable name. Event creation time is not necessarily the last occurrence; use the event, series and legacy timestamp fields where present. The absence of a message or field in a projection is not evidence of a healthy resource. A Pending pod that exists was admitted; a rejected create might have no Pod object to query, so ask the app/security owner for the authorized API response or controller event instead. Pod phase Running is not equivalent to Ready; check Pod Ready and the individual container rows (including init containers). Restart count alone does not identify a crash cause; compare current waiting reason, prior termination reason, timestamps and permitted targeted logs. Fields can be omitted or stale; retain unknowns rather than coercing missing counts to zero.

### Request-path and storage evidence

For the same approved project, Route and all traffic-bearing Services, follow only the [selected-field pairs in Lab 009](009-network-service-route-read-only-audit.md#selected-field-evidence-pairs); do not run its other optional queries by default. Use the names returned by the authorized Route, repeat the Service and EndpointSlice pairs separately for each nonzero-weight backend (including alternates), and trace the selected router's admission condition to the intended host/port and TLS termination. The Route can be admitted on one router but not another. A named Route target port resolves against endpoint ports, not automatically the Service's front-end port. A zero-weight backend should not receive new routed requests based solely on its configuration. Compare actual metrics to configured weights; existing connections and router behavior can affect observations.

Do not interpret an EndpointSlice's ready flag alone as a successful transaction: examine serving and terminating together and check the Service's publishNotReadyAddresses setting. The API defines nil ready/serving as true and nil terminating as false, **when confirmed absent on an actual endpoint object**; a blank projection, missing slice, unauthorized read or incomplete capture is not proof of that state. Inspect all selected slices, their ports, and actual workload/dependency readiness. The label filter reduces returned data, not namespace list privileges. For storage use the [named selected-field evidence in Lab 008](008-persistent-storage-read-only-audit.md#named-selected-field-evidence-optional-by-authorization) starting with the approved claim and consumer; PVC Bound alone is not proof of a successful mount or data recovery.

When further log evidence is necessary, use the bounded, named pod-log gate in [Lab 012](012-observability-read-only-evidence.md), not unsanitized all-project logs. A projection limits displayed fields, **not** API privileges. Resource identifiers, condition reasons and timestamps may remain sensitive. Keep raw outputs private; sanitize conclusions; avoid raw object dumps, full Route TLS material, event free text, Secrets and environment variables. If native PowerShell JSONPath quoting or a selected-field read fails, stop that query and obtain a scoped evidence handoff rather than replacing it with raw JSON/YAML. Avoid `describe` as an automatic next step because it may issue secondary reads outside the checked permission.

## 3. Expected and failure patterns (illustrative, not observed)

| Observation | Interpretation / next step |
| --- | --- |
| `yes` and exit 0 | Authorized precheck; individual read may still fail. |
| Available=True, Progressing=False, Degraded=False | Example steady-state Operator; compare with actual baseline and component message. |
| Degraded=True or NotReady | Isolate affected component, failure domain and rollout/pressure signals; request scoped additional evidence. |
| Route admitted, primary healthy, alternate with positive weight has no suitable serving endpoints | Trace the actual failing backend and router; evaluate selector, port, readiness and dependency evidence rather than declaring all ingress healthy. |
| Node Ready=Unknown and stale lease | Investigate reachability and independent VM/network/host telemetry; this alone does not establish fencing or safe failover. |
| `Forbidden` / `Unauthorized` | Authorization or session issue; stop query and escalate to owner, never switch to cluster-admin. |
| `the server doesn't have a resource type` | Discovery/API availability or version mismatch; do not substitute random APIs. |
| `Unable to connect to the server` / TLS error | Verify independently approved endpoint, client/network/TLS path and external monitoring; do not infer etcd failure or skip TLS checks. |
| Empty event list | Could be clean or expired/unavailable evidence. Correlate time range and retained telemetry. |

## 4. Tabletop evidence and acceptance

Assume a fictional 503 incident in one project and the scenario from [Chapter 016](../chapters/016-incident-response-and-cluster-failure-triage.md). Record the Route/Service relation, all selected EndpointSlices, conflicting hypotheses, impact, missing permissions and owner. Explain what would change your hypothesis if endpoints were ready yet failures continued across multiple projects. For a second fictional scenario, a Route sends traffic to two Services, one with no suitable endpoints; document the affected backend and alternate hypotheses. Do not calculate observed errors from configured weights without traffic telemetry. Compare customer-facing errors and latency against approved environment goals; record observation period, traffic and metric freshness, and database consistency/replication evidence if applicable.

Record UTC, sanitized cluster alias, actual version (or clearly label fictional values), project, actual command/exit/result or tabletop status, skipped checks and escalation decision. Include evidence freshness, resource UID correlation, hypothesized cause versus confirmed cause, independently approved next action plus stop/escalation criteria. No raw support output, customer data, Secrets or credentials in tickets or the repository. A reviewer must be able to trace symptom → evidence → hypothesis → owner → safe next action. No drains, restarts, rollout changes, failovers, updates or restores in this lab.

[Incident runbook](../runbooks/cluster-incident-response-triage.md). Reference: [OCP 4.22 networking APIs](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/network_apis/network-apis), [Lease API](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/metadata_apis/lease-coordination-k8s-io-v1) and [support data collection](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/support/gathering-cluster-data). Static or tabletop review is not live lab validation.
