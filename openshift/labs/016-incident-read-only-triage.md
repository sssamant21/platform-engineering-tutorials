# Lab 016 — Read-only Cluster Incident Triage

**Duration:** 30–40 minutes within Chapter 016. **Mode:** isolated, explicitly authorized non-production cluster or tabletop with fictional outputs. **Status:** Draft; no live execution or production approval.

## 1. Local target gate — before any API call

Use a stable, dedicated, trusted lab kubeconfig with approved TLS settings and authentication configuration. Obtain the expected HTTPS API URL, context, principal, permitted version and project independently from the lab owner, not from the current kubeconfig. Do not switch contexts, follow a supplied untrusted kubeconfig, bypass TLS validation, print credentials or export the kubeconfig. If no approved lab is available, do the tabletop only.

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

Check exit status and compare the principal to the independently approved identity before running the server version query. Stop if either query fails or the principal, connection or expected version is unexpected. Repeat the local gate after any approved context or credential change. See [Lab 015](015-recovery-read-only-readiness-audit.md) for a separately maintained guarded Bash/PowerShell readiness example. Never use real cluster credentials for mock testing.

## 2. Scoped reads (Bash or PowerShell)

The following pairs are individual manual steps, not executable batch automation. For **each pair**, run the authorization check first. Proceed with the adjacent read only if the check exits 0 **and** returns exactly `yes`. On `no`, ambiguity, nonzero exit, discovery/authentication/connection failure or subsequent denial, stop that query and request a scoped evidence handoff. A successful check is not a guarantee of access at read time.

Cluster-wide access is separate from project access: only an explicitly authorized platform identity may perform the cluster-scoped pairs. ClusterVersion is a named singleton; `get` of its named object is not `list` of the collection.

```sh
oc auth can-i get clusterversions.config.openshift.io/version
oc get clusterversions.config.openshift.io version

oc auth can-i list clusteroperators.config.openshift.io
oc get clusteroperators.config.openshift.io

oc auth can-i list nodes
oc get nodes

oc auth can-i list machineconfigpools.machineconfiguration.openshift.io
oc get machineconfigpools.machineconfiguration.openshift.io
```

Replace fictional `example-project`, `example-route` and `example-service` throughout the following examples with the same approved isolated project and resources. Do not run the examples against another project or use `-A`. Run only the relevant pair(s).

```sh
oc auth can-i list pods -n example-project
oc get pods -n example-project -o wide

oc auth can-i list events -n example-project
oc get events -n example-project --sort-by=.metadata.creationTimestamp

oc auth can-i get routes.route.openshift.io/example-route -n example-project
oc get routes.route.openshift.io example-route -n example-project -o 'custom-columns=NAME:.metadata.name,SERVICE:.spec.to.name,PORT:.spec.port.targetPort'

oc auth can-i get routes.route.openshift.io/example-route -n example-project
oc get routes.route.openshift.io example-route -n example-project -o 'jsonpath={.status.ingress}'

oc auth can-i get services/example-service -n example-project
oc get services example-service -n example-project

oc auth can-i list endpointslices.discovery.k8s.io -n example-project
oc get endpointslices.discovery.k8s.io -n example-project -l kubernetes.io/service-name=example-service -o 'custom-columns=NAME:.metadata.name,READY:.endpoints[*].conditions.ready,PORTS:.ports[*].port'

oc auth can-i list persistentvolumeclaims -n example-project
oc get persistentvolumeclaims -n example-project
```

For weighted Routes, confirm all backend references and ports using authorized, selected fields; the example above displays the primary backend only. The second Route pair displays only ingress status (never a raw Route dump); compare the router/controller and its Admitted condition and reason. Multiple EndpointSlices can represent a Service; readiness values are hints, not proof of application health or reachability, particularly with customized endpoint publishing. For an individual Operator/node/pod, use an exact named `get` check before a named read. For example, replace `example-node` with the approved node and run this pair separately, following the same gate:

```sh
oc auth can-i get nodes/example-node
oc get nodes example-node -o 'jsonpath={.status.conditions}'
```

 Avoid `describe` as an automatic next step because it may fetch related resources/events outside the checked permission; authorize those reads separately. Avoid cluster-wide event dumps.

## 3. Expected and failure patterns (illustrative, not observed)

| Observation | Interpretation / next step |
| --- | --- |
| `yes` and exit 0 | Authorized precheck; individual read may still fail. |
| Available=True, Progressing=False, Degraded=False | Example steady-state Operator; compare with actual baseline and component message. |
| Degraded=True or NotReady | Isolate affected component, failure domain and rollout/pressure signals; request scoped additional evidence. |
| Route admitted, but no ready endpoints | Investigate Service mapping, readiness, selectors and deployment/dependency events before blaming routing. |
| `Forbidden` / `Unauthorized` | Authorization or session issue; stop query and escalate to owner, never switch to cluster-admin. |
| `the server doesn't have a resource type` | Discovery/API availability or version mismatch; do not substitute random APIs. |
| `Unable to connect to the server` / TLS error | Verify independently approved endpoint, client/network/TLS path and external monitoring; do not infer etcd failure or skip TLS checks. |
| Empty event list | Could be clean or expired/unavailable evidence. Correlate time range and retained telemetry. |

## 4. Tabletop evidence and acceptance

Assume a fictional 503 incident in one project and the scenario from [Chapter 016](../chapters/016-incident-response-and-cluster-failure-triage.md). Record the Route/Service relation, all selected EndpointSlices, conflicting hypotheses, impact, missing permissions and owner. Explain what would change your hypothesis if endpoints were ready yet failures continued across multiple projects. Compare customer-facing errors and latency against approved environment goals; record observation period, traffic and metric freshness, and database consistency/replication evidence if applicable.

Record UTC, sanitized cluster alias, actual version (or clearly label fictional values), project, actual command/exit/result or tabletop status, skipped checks and escalation decision. No raw support output, customer data, Secrets or credentials in tickets or the repository. A reviewer must be able to trace symptom → evidence → hypothesis → owner → safe next action. No drains, restarts, rollout changes, failovers, updates or restores in this lab.

[Incident runbook](../runbooks/cluster-incident-response-triage.md). Reference: [OCP 4.22 networking APIs](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/network_apis/network-apis) and [support data collection](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/support/gathering-cluster-data). Static or tabletop review is not live lab validation.
