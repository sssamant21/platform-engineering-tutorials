# Chapter 064 — Node, Network, DNS and Control Plane Failures

**Track:** Kubernetes Administration · **Part 13 — Troubleshooting and Incident Response**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, platform engineers and Kubernetes administrators  
**Prerequisites:** Chapters 061–063; kubectl, Windows PowerShell; approved read-only access to a Kubernetes cluster; isolated staging namespace for optional diagnostics

## 1. Production scenario

A customer-facing API intermittently times out. Pods on one node fail readiness checks, DNS queries occasionally time out, and some Services have fewer Ready endpoints. Meanwhile, the API server responds slowly to `kubectl` requests. The incident could involve kubelet, CNI, CoreDNS, Service routing, an upstream dependency or the control plane.

**Goal:** isolate node, network, DNS and control-plane failure domains using time-correlated evidence, choose safe mitigation and verify customer recovery without disrupting stateful quorum or creating additional outages.

### Learning objectives

1. Distinguish node health, Pod networking, Service routing, DNS and API-server health.
2. Diagnose NotReady/Unknown nodes, kubelet and container runtime symptoms.
3. Investigate CNI, Pod IP, routing, NetworkPolicy, conntrack and MTU issues.
4. Trace DNS resolution through CoreDNS, Services and upstream resolvers.
5. Diagnose API-server latency, admission, etcd and controller-manager/scheduler symptoms.
6. Apply cloud-specific EKS/AKS checks without assuming node SSH or control-plane access.
7. Correlate logs, Events, metrics, traces and dependency evidence.
8. Build a safe production incident response runbook.

## 2. Failure-domain architecture

Follow four paths independently. A client can reuse cached DNS while a new connection fails. Existing application traffic can also continue during a control-plane outage.

| Path | Components involved | Evidence |
|---|---|---|
| Customer request | External DNS, load balancer, ingress or gateway, application backend | Request status, latency, backend selection and TLS errors |
| In-cluster request | Client resolver, Service address, data plane and selected backend | Resolved addresses, endpoint conditions, connection and response |
| Node heartbeat | Kubelet, network and API server | Node Ready condition, Lease renewal and provider health |
| Management request | kubectl, API endpoint, authentication, authorization and operation-specific processing | Response code, request verb, API latency, admission and storage metrics |

An EndpointSlice describes backends. Packets do not traverse the EndpointSlice object. A proxy or another data plane consumes that information. Some load balancers send traffic directly to Pod IPs. Establish the actual path before interpreting an outage.

## 3. Safety and evidence preservation

Default commands are read-only. Do not reboot, cordon, drain, restart CoreDNS, modify CNI, flush iptables/conntrack, alter cluster DNS or restart control-plane components without incident authorization and a validated rollback. For stateful workloads, check PDBs, quorum, volume attachment and data durability before node action.

Use one PowerShell session for observational commands. Replace the namespace, client Pod and destination Service with approved values. The example assumes that the client and Service share a namespace. For cross-namespace traffic, query each object in its own namespace. Verify the displayed cluster context before continuing.

```powershell
$ctx = kubectl config current-context
if ($LASTEXITCODE -ne 0 -or !$ctx) { throw "Missing context" }
$ctx
$ns = 'REPLACE_WITH_NAMESPACE'
$client = 'REPLACE_WITH_CLIENT_POD'
$svc = 'REPLACE_WITH_SERVICE'
[DateTime]::UtcNow.ToString('o')
```

Record access failures separately. Skip unauthorized cluster-level checks. Keep raw DNS names, addresses, user data and credentials out of shared tickets. Lab 6 uses a separate disposable environment.

## 4. Lab 1 — Establish scope and identify affected failure domains

```powershell
function Get-Ch064Object {
    param([string]$Kind, [string]$Name, [string]$Namespace)
    if (!$Kind -or !$Name) { throw "Supply the resource type and name" }
    $query = @('get', $Kind, $Name, '-o', 'json')
    if ($Namespace) { $query += @('-n', $Namespace) }
    $raw = kubectl --context $ctx '--request-timeout=10s' @query
    if ($LASTEXITCODE -ne 0) { throw "Cannot read $Kind/$Name" }
    $raw | ConvertFrom-Json
}
$p = Get-Ch064Object pod $client $ns
$nodeName = $p.spec.nodeName
$p.metadata | Select-Object -Property @('name','uid','creationTimestamp')
$p.status | Select-Object -Property @('phase','podIP','hostIP')
kubectl --context $ctx -n $ns get pods -o wide
kubectl --context $ctx -n $ns get events --field-selector "involvedObject.uid=$($p.metadata.uid)"
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
kubectl --context $ctx get nodes -L topology.kubernetes.io/zone
```

Compare the same operation, destination, protocol and time window from affected and healthy clients. Record their node, zone, DNS policy, workload revision and identity. Use Chapter 056 to interpret aggregated Events. If the API is inaccessible, begin with independent client telemetry and provider health instead.

### Scope classification

| Pattern | Priority investigation |
|---|---|
| One Pod only | Container, probes, Service selector |
| All Pods on one node | Kubelet, CNI, node resources |
| One subnet/zone | Routing, cloud network, storage topology |
| One namespace | NetworkPolicy, DNS config, quota |
| Multiple namespaces | CoreDNS, CNI, ingress, cluster services |
| `kubectl` fails broadly | API server, authentication, network |
| Only external requests fail | Ingress, LB, DNS, firewall |
| Only database calls fail | DB, pool, routing, TLS, DNS |

**Expected:** an evidence-backed blast-radius statement, not a single assumed root cause.

## 5. Lab 2 — Diagnose NotReady and Unknown nodes

Use an assigned client node. If the client is unscheduled, follow Chapter 063 first.

```powershell
$node = Get-Ch064Object node $nodeName
$node.status.conditions | Select-Object -Property @('type','status','reason','lastTransitionTime')
kubectl --context $ctx -n $ns get pods -o wide --field-selector "spec.nodeName=$nodeName"
kubectl --context $ctx top node $nodeName
$lease = Get-Ch064Object lease $nodeName 'kube-node-lease'
$owners = @($lease.metadata.ownerReferences | Where-Object { $_.kind -eq 'Node' })
if (!$lease.metadata.uid -or $lease.metadata.deletionTimestamp -or !$lease.spec.renewTime -or
    $lease.spec.holderIdentity -cne $nodeName -or
    !$node.metadata.uid -or $node.metadata.deletionTimestamp -or $owners.Count -ne 1 -or
    $owners[0].uid -ne $node.metadata.uid -or $owners[0].name -ne $nodeName) {
    throw "Lease sample incomplete. Check the holder, replacement history and platform conventions."
}
$lease.metadata.uid
$lease.spec | Select-Object -Property @('holderIdentity','renewTime')
[DateTime]::UtcNow.ToString('o')
```

Repeat both Node and Lease reads. Start a new history if either UID changes. Compare renewTime after the expected heartbeat interval. Compare renewals with a healthy peer using synchronized clocks. A condition transition timestamp marks a state change, not the latest heartbeat. A stale Lease can reflect a partition, a stalled kubelet or an API write problem. If the node is unreachable, verify fencing before moving a stateful writer.

### Node signals

| Condition | Interpretation |
|---|---|
| Ready=False | Kubelet reports node unhealthy/not ready |
| Ready=Unknown | Controller has not observed timely heartbeats |
| MemoryPressure | Node memory below configured threshold |
| DiskPressure | Filesystem or inode pressure |
| PIDPressure | Available process IDs below a configured threshold |
| NetworkUnavailable | May reflect CNI/network state; not uniformly set |

Check kubelet registration/certificates, runtime status, disk/inode pressure, node heartbeat, CNI readiness and cloud instance health. A node marked Unknown may be partitioned rather than powered off.

### Escalation

For EKS or AKS managed node pools, use approved cloud instance health, node logs and diagnostics. Do not assume direct SSH, host-level privileges or access to managed control-plane processes.

## 6. Lab 3 — Diagnose CNI and Pod networking

Identify the installed network plugin and its actual namespace with the platform owner. Compare an affected node and a healthy peer.

```powershell
$cniNs = 'REPLACE_WITH_CNI_NAMESPACE'
kubectl --context $ctx -n $cniNs get daemonsets
kubectl --context $ctx -n $cniNs get pods -o wide --field-selector "spec.nodeName=$nodeName"
kubectl --context $ctx -n $ns get networkpolicies
```

### Failure branches

| Pattern | Evidence to collect |
|---|---|
| FailedCreatePodSandBox | Kubelet and runtime errors, then plugin health and IP allocation logs |
| No Pod IP after assignment | IP address management pool, subnet or prefix exhaustion and sandbox Events |
| Only cross-node requests fail | Node routes, overlay health, security rules and return path |
| Small responses work, larger ones stall | Path MTU evidence, retransmissions and proxy limits |
| Intermittent failures at peak load | Connection tracking occupancy versus limits, insert failures, NAT capacity and packet drops |
| Only particular clients fail | Source egress and destination ingress policy, Pod and namespace labels and identity-based controls |

When network isolation applies, both applicable directions must permit the connection. Check whether the installed plugin enforces NetworkPolicy. A healthy agent Pod alone cannot prove that routes, policies or Service programming are correct.

## 7. Lab 4 — Trace Service routing and EndpointSlices

For a standard selector-backed Service, inspect the effective port mapping and each endpoint. Use DNS and the configured external destination for ExternalName Services. A selectorless Service may rely on manually managed EndpointSlices.

```powershell
$service = Get-Ch064Object service $svc $ns
$service.spec | Select-Object -Property @('type','clusterIPs','selector','publishNotReadyAddresses','internalTrafficPolicy')
$service.spec.ports | Select-Object -Property @('name','port','targetPort','protocol')
$raw = kubectl --context $ctx -n $ns get endpointslices -l "kubernetes.io/service-name=$svc" -o json
if ($LASTEXITCODE -ne 0) { throw "EndpointSlice lookup failed" }
foreach ($slice in ($raw | ConvertFrom-Json).items) {
    $slice.ports | Select-Object -Property @('name','port','protocol')
    foreach ($ep in $slice.endpoints) {
        [pscustomobject]@{
            Slice = $slice.metadata.name
            TargetUID = $ep.targetRef.uid
            Node = $ep.nodeName
            Ready = $ep.conditions.ready
            Serving = $ep.conditions.serving
            Terminating = $ep.conditions.terminating
        }
    }
}
```

Deduplicate by target Pod UID before counting replicas across slices or address families. Investigate absent target references separately. Unspecified readiness is generally treated as ready. With `publishNotReadyAddresses`, check Pod conditions directly. Terminating endpoints can still serve draining connections. With `internalTrafficPolicy: Local`, a client node without local eligible backends can lose Service connectivity even when other nodes have healthy replicas.

### Service routing checks

1. Service selector matches intended Pods.
2. Pods are Ready and present in EndpointSlices.
3. `port`, `targetPort` and protocol match the application.
4. kube-proxy or eBPF dataplane is healthy, depending on cluster implementation.
5. NetworkPolicy allows intended traffic.
6. Ingress/LB target health is valid.

**Important:** kube-proxy may not be deployed in clusters using a replacement eBPF dataplane. Avoid assuming iptables rules exist on every platform.

## 8. Lab 5 — Diagnose CoreDNS and cluster DNS

Inspect the affected Pod first. Its resolver may use NodeLocal DNSCache, custom nameservers or the host's resolver. The following system checks assume the conventional kube-system namespace and kube-dns Service. Verify names and permissions with the platform owner.

```powershell
$p.spec | Select-Object -Property @('dnsPolicy','hostNetwork','dnsConfig')
kubectl --context $ctx -n kube-system get service kube-dns -o wide
kubectl --context $ctx -n kube-system get endpointslices -l 'kubernetes.io/service-name=kube-dns' -o wide
kubectl --context $ctx -n kube-system get pods -l 'k8s-app=kube-dns' -o wide
```

For each approved DNS replica, compare restarts, error counters and latency. Inspect bounded logs only where authorized. A query may not be logged, and a cache hit might never reach CoreDNS.

```powershell
$dnsPod = 'REPLACE_WITH_VERIFIED_DNS_POD'
kubectl --context $ctx -n kube-system logs $dnsPod --timestamps '--since=15m' '--tail=100' '--limit-bytes=32768'
```

### DNS investigation sequence

1. Determine whether failures affect internal Service names, external names or both.
2. Check Pod `dnsPolicy`, `dnsConfig` and resolver search paths.
3. Confirm the kube-dns Service IP and CoreDNS Ready endpoints.
4. Inspect CoreDNS restarts, saturation and error metrics.
5. Distinguish `NXDOMAIN`, `SERVFAIL`, timeout and stale cache.
6. Validate upstream resolver reachability for external names.
7. Check network policy, UDP/TCP 53 and node DNS behavior.
8. Correlate DNS failures with node/zone and traffic load.

### Common DNS patterns

| Symptom | Likely direction |
|---|---|
| Internal names fail everywhere | CoreDNS or cluster DNS Service |
| External names fail, internal work | Upstream DNS/egress |
| Only one namespace fails | DNS config or NetworkPolicy |
| Only one node fails | Node resolver/CNI/dataplane |
| Timeouts under load | CoreDNS capacity, conntrack, upstream |
| NXDOMAIN | The queried name does not exist according to the responder. Check the exact suffix queried. |
| SERVFAIL | The resolver could not complete the query. Inspect forwarding and upstream errors. |
| Timeout | No timely reply. Check policy, transport, overload and return path. |
| NOERROR with no requested records | Check record type, address family and eligible headless endpoints. |

**Expected:** identify the failing DNS stage before scaling CoreDNS or changing upstream resolvers.

## 9. Lab 6 — Controlled staging DNS verification

Use a fresh staging session with an approved Linux cluster. The probe runs two name lookups through the Pod's system resolver. It does not require exec access. It assumes a ClusterFirst search list containing the namespace-specific Service suffix. Confirm the image source and use an approved digest for repeatability. The example tag can change.

Save `ch064-dns.yaml`.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: dns-debug
  namespace: ch064
spec:
  automountServiceAccountToken: false
  restartPolicy: Never
  activeDeadlineSeconds: 120
  dnsPolicy: ClusterFirst
  nodeSelector:
    kubernetes.io/os: linux
  containers:
    - name: toolbox
      image: python:3.12-alpine
      command: ["python", "-u", "-c"]
      args:
        - |
          import socket
          from pathlib import Path
          from time import monotonic

          def cluster_domain(config):
              prefix = "ch064.svc."
              for line in config.splitlines():
                  words = line.split("#", 1)[0].split()
                  if words[:1] == ["search"]:
                      for suffix in words[1:]:
                          value = suffix.lower().rstrip(".")
                          if value.startswith(prefix) and value[len(prefix):]:
                              return value[len(prefix):]
              raise ValueError("No ch064 Service search suffix. Check DNS policy.")

          def lookup(name):
              start = monotonic()
              try:
                  results = socket.getaddrinfo(name, 443, type=socket.SOCK_STREAM)
                  addresses = sorted({entry[4][0] for entry in results})
                  print(name, addresses, round((monotonic() - start) * 1000), "ms")
                  return addresses
              except socket.gaierror as error:
                  print(name, "resolver error", error.errno)
                  return []

          domain = cluster_domain(Path("/etc/resolv.conf").read_text())
          absolute = lookup(f"kubernetes.default.svc.{domain}.")
          relative = lookup("kubernetes.default")
          if not absolute or absolute != relative:
              raise SystemExit("Missing or inconsistent answers")
```

Verify the staging context and permission to create and delete the namespace, create and read the Pod and read logs. Stop on any unexpected context or prior namespace.

```powershell
$lab = 'REPLACE_WITH_VERIFIED_DISPOSABLE_CONTEXT'
$created = kubectl --context $lab create namespace ch064 -o json
if ($LASTEXITCODE -ne 0) { throw "Use a fresh namespace" }
$labUid = ($created | ConvertFrom-Json).metadata.uid
if (!$labUid) { throw "Missing namespace identity" }
$raw = kubectl --context $lab -n ch064 create -f .\ch064-dns.yaml -o json
if ($LASTEXITCODE -ne 0) { throw "Inspect admission and perform cleanup" }
$demoUid = ($raw | ConvertFrom-Json).metadata.uid
if (!$demoUid) { throw "Missing Pod identity" }
$clock = [Diagnostics.Stopwatch]::StartNew()
do {
    Start-Sleep -Seconds 3
    $raw = kubectl --context $lab -n ch064 '--request-timeout=10s' get pod dns-debug -o json
    if ($LASTEXITCODE -ne 0) { throw "Check staging access" }
    $demo = $raw | ConvertFrom-Json
    if ($demo.metadata.uid -ne $demoUid) { throw "Pod replaced" }
} until ($demo.status.phase -in @('Succeeded','Failed') -or $clock.Elapsed.TotalSeconds -ge 150)
$demo.status.phase
$demo.spec.nodeName
kubectl --context $lab -n ch064 get events --field-selector "involvedObject.uid=$demoUid"
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
kubectl --context $lab -n ch064 logs dns-debug -c toolbox '--tail=20'
if ($LASTEXITCODE -ne 0) { throw "Resolver evidence unavailable. Preserve Events and clean up." }
$loggedUid = kubectl --context $lab -n ch064 get pod dns-debug -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or $loggedUid -ne $demoUid) { throw "Resolver Pod changed" }
kubectl --context $lab -n default get service kubernetes -o 'jsonpath={.spec.clusterIPs}'
if ($LASTEXITCODE -ne 0) { throw 'Service IP comparison unavailable' }
$tool = @($demo.status.containerStatuses | Where-Object name -eq toolbox)
if ($demo.metadata.deletionTimestamp -or $demo.status.phase -ne 'Succeeded' -or $tool.Count -ne 1 -or
    $tool[0].state.terminated.exitCode -ne 0 -or $tool[0].restartCount -ne 0) {
    throw 'Resolver test incomplete or failed. Keep the diagnostic output and clean up.'
}
```

**Interpretation.** The trailing dot makes the first name absolute. The second relies on search expansion. Both lookups could agree on an unexpected address. Require Succeeded and compare both answers with the kubernetes Service IPs for the available address families. A successful absolute lookup and failed relative lookup points toward search paths or resolver behavior. A missing suffix, blocked image pull or scheduling failure leaves DNS untested. A resolver error code alone does not reveal the DNS response code. Use resolver telemetry to distinguish NXDOMAIN, SERVFAIL and timeouts.

The resolver script opens no application connection to the API. The kubectl commands do contact the API. It measures one Pod's resolver path, which can differ from the affected client's namespace, node, policy, runtime or cache. For a headless Service, expect endpoint addresses instead of a virtual IP. Clean up using Section 19.

### Optional failure simulation

In a tabletop, model a NetworkPolicy that blocks DNS and predict expected behavior. Do not deploy broad deny policies into shared namespaces as a training exercise.

## 10. Lab 7 — Investigate API server and control-plane health

Return to the original read-only session. Record each result independently, including the elapsed time and exit code.

```powershell
foreach ($path in '/livez','/readyz','/version') {
    $timer = [Diagnostics.Stopwatch]::StartNew()
    kubectl --context $ctx '--request-timeout=10s' get --raw $path
    $rc = $LASTEXITCODE
    $timer.Stop()
    [pscustomobject]@{ Path = $path; ExitCode = $rc; ClientMs = $timer.ElapsedMilliseconds }
}
kubectl --context $ctx get apiservices
```

Liveness concerns whether the responding API server is alive. Readiness concerns whether it can accept traffic. Version identifies the responding server. A single load-balanced request cannot verify every backend. Client time includes local process startup, credential retrieval and transport. Distinguish 401 authentication failures, 403 authorization failures, 429 throttling and server errors. When the API cannot be reached, use out-of-band monitoring and provider status.

### Control-plane failure domains

| Component | Symptom | Evidence |
|---|---|---|
| API server | Requests slow/5xx/unavailable | API latency, readiness, logs |
| etcd | Slow writes, unavailable quorum | Backend metrics/logs, managed provider status |
| Scheduler | New Pods stay unscheduled | FailedScheduling Events, scheduler metrics |
| Controller manager | Desired state not reconciled | Controller errors, stale replicas |
| Admission webhooks | CREATE/UPDATE hangs or fails | Webhook latency/errors, configuration |
| API aggregation | Metrics or custom APIs fail | APIService conditions |
| Cloud controller | LB/node reconciliation issues | Cloud-controller logs/provider events |

**Important:** `/livez` and `/readyz` endpoints may be accessible only with appropriate RBAC or networking. Failure to access them can be an authorization/connectivity issue.

### Managed control-plane nuance

EKS/AKS control-plane logs and metrics are exposed through cloud-specific observability and support interfaces. Do not assume access to etcd hosts or control-plane static Pods.

## 11. Lab 8 — Investigate API latency and admission failures

Use one cluster and a verified API server scrape job. Replace the example job label with the one in your data source. Check target coverage and request volume before interpreting a percentile.

### API server p99 latency in seconds

```promql
histogram_quantile(
  0.99,
  sum by (le, verb, resource) (
    rate(apiserver_request_duration_seconds_bucket{job="apiserver",resource="pods",subresource="",verb!~"WATCH|WATCHLIST|CONNECT"}[5m])
  )
)
```

### HTTP 5xx responses per second

```promql
sum by (code, verb) (
  rate(apiserver_request_total{job="apiserver",resource="pods",subresource="",code=~"5[0-9][0-9]"}[5m])
)
```

This is a rate, not a percentage. A missing error series can also mean missing telemetry. Requests that fail before reaching the server may be absent entirely.

### Webhook p99 latency in seconds

```promql
histogram_quantile(
  0.99,
  sum by (le, name, operation, type) (
    rate(apiserver_admission_webhook_admission_duration_seconds_bucket{job="apiserver"}[5m])
  )
)
```

GET, LIST and WATCH bypass admission. A matching webhook can delay CREATE, UPDATE, DELETE or CONNECT. API request verb labels and webhook operation labels differ. Verify observed values and webhook rules before comparing them. A slow webhook can contribute to shared resource contention, but cannot directly intercept an ordinary GET. Never subtract two population percentiles to estimate latency for one request.

```powershell
kubectl --context $ctx get validatingwebhookconfigurations
kubectl --context $ctx get mutatingwebhookconfigurations
$hookName = 'REPLACE_WITH_VALIDATING_CONFIGURATION'
$hook = Get-Ch064Object validatingwebhookconfiguration $hookName
$hook.webhooks | Select-Object -Property @('name','failurePolicy','timeoutSeconds','rules') | ConvertTo-Json -Depth 8
```

Inspect the matching selectors, operations, endpoint health, certificate validity and timeout evidence. With Fail, a call error can reject the request. Ignore permits processing to continue on a call error. An explicit webhook denial is different. Keep security controls in place and escalate to the webhook owner.

## 12. Lab 9 — EKS and AKS operational comparison

| Layer | EKS focus | AKS focus |
|---|---|---|
| Worker health | EC2, managed node groups, ASG, instance status | VMSS, node pools, instance health |
| Pod networking | VPC CNI, IP prefix/subnet capacity, security groups | Azure CNI/overlay, subnet/IP allocation, NSG |
| DNS | CoreDNS, VPC resolver | CoreDNS, Azure DNS/private DNS |
| Control plane | EKS control-plane logging/metrics | AKS diagnostic settings/control-plane logs |
| Load balancing | AWS Load Balancer Controller / cloud LB | Azure LB/Application Gateway integrations |
| Identity | IAM roles, node instance profile, workload identity | Managed identity, workload identity, Azure RBAC |

Verify installed components before applying the table. On EKS, check which control-plane log categories were enabled for CloudWatch during the incident. On AKS, inspect diagnostic settings and destinations for control-plane resource logs. Distinguish Azure CNI Overlay Pod address space from node subnet capacity. Enabling collection afterward cannot recover an unrecorded interval.

## 13. Lab 10 — Multi-layer incident tabletop

**Scenario:** an application API running on Kubernetes experiences 15% timeouts. One node becomes NotReady; DNS errors rise in one zone; a subset of Service EndpointSlices has fewer Ready addresses; API-server p99 also increases. A recent CNI upgrade and admission webhook rollout occurred within the same hour.

### Required investigation

1. Confirm customer impact, region/zone and affected request paths.
2. Compare failures by node, namespace, zone and Service.
3. Determine whether DNS fails only on affected nodes or cluster-wide.
4. Validate EndpointSlices, CNI health and node conditions.
5. Distinguish API latency from webhook latency and client-side timeouts.
6. Assess whether the CNI and webhook changes are causal or coincidental.
7. Preserve stateful quorum and avoid broad node drains.
8. Choose one controlled mitigation with approver and rollback.
9. Verify DNS, API responsiveness, Ready endpoints and customer SLIs.
10. Record independent contributing factors and monitoring gaps.

### Worked decision

Of 10,000 comparable requests, clients on node A report 1,440 timeouts in 2,000 attempts. Other clients report 60 in 8,000. The aggregate is 15%, but node A sees 72% compared with 0.75% elsewhere. Check the source node before attributing the failure to a whole zone.

- **Hypothesis 1 — Node-local DNS or network degradation.** Existing probes show DNS timeouts on A while identical lookups succeed on its peers. Compare NodeLocal DNSCache and CNI telemetry. If direct connections also fail, investigate the broader network path.
- **Hypothesis 2 — Admission slowdown.** Pod creation and webhook latency rose together while ordinary reads stayed stable. Check matching admission records. Slower creation could delay replacement capacity but cannot directly account for DNS lookups failing on A.

If surviving replicas have verified headroom, use approved traffic controls to move a small share of affected application work to healthy capacity. Reverse the shift if errors or saturation rise elsewhere. Preserve stateful quorum. For this exercise require two consecutive five-minute windows below 1% timeouts in each active client group, stable p95 under the service target and successful DNS checks on A before returning it to service. An idle or excluded client group still needs a canary test.

## 14. Production troubleshooting decision tree

Use existing authorized probes from the same client location. Keep protocol, port, request path, HTTP Host and TLS server name consistent. A Service can translate the port, so use the actual backend port for direct comparisons. A request to an IP with the wrong server name can fail certificate verification even when routing works.

| Observation | Next branch |
|---|---|
| Absolute name works, search-based name fails | Resolver suffix and search policy |
| Name fails, same application request succeeds using a known address | DNS path and cache |
| Service address fails, direct backend succeeds | Service ports, local traffic policy and proxy state |
| Both fail only from one node | Node routing, CNI, resource pressure and return path |
| Internal requests work, external requests fail | External DNS, ingress, load balancer and TLS |
| Management requests also slow | Compare read and write latency, admission and backend signals independently |

## 15. Production incident response runbook

### Detect and scope

1. Confirm service SLO impact, error rate, latency and incident window.
2. Classify by node, zone, namespace, Service and client network.
3. Identify recent node pool, CNI, DNS, ingress and admission changes.

### Diagnose

1. Capture node conditions and workload placement.
2. Inspect CNI, Pod IP allocation and EndpointSlices.
3. Check CoreDNS, resolver behavior and upstream connectivity.
4. Evaluate API readiness, admission and control-plane latency.
5. Correlate logs, Events, metrics and traces.

### Mitigate

1. Select a reversible, low-blast-radius action with owner and rollback.
2. Do not bypass security policies or disrupt database quorum without approval.
3. Preserve monitoring access and evidence.
4. Verify affected paths end-to-end after remediation.

### Close

Document customer impact, exact failure layer, causal evidence, telemetry gaps, follow-up ownership and regression tests.

## 16. Prevention controls

- Monitor node Ready/Unknown and pressure conditions by zone.
- Alert on CNI Pod failures, IP exhaustion and network errors.
- Monitor CoreDNS latency, errors, saturation and upstream availability.
- Monitor EndpointSlice readiness and ingress backend health.
- Track API-server request latency and admission webhook errors.
- Use staged node pool/CNI upgrades with rollback plans.
- Test DNS and Service routing during release acceptance.
- Validate control-plane dependency and admission failure behavior.
- Maintain capacity headroom and protect stateful quorum.
- Define cloud-provider escalation paths and diagnostic access.

## 17. Evidence template

```text
Incident ID:
Cluster / region / zone:
Time window (UTC):
Customer impact / SLIs:
Affected Services / namespaces:
Affected nodes / node conditions:
Pod IP / CNI health:
EndpointSlice and ingress state:
CoreDNS / upstream DNS findings:
NetworkPolicy / routing findings:
API readiness / latency:
Admission webhook findings:
Cloud provider events:
Recent changes:
Confirmed observations:
Hypotheses and contradictions:
Mitigation / approver / rollback:
Recovery verification:
Follow-up owners:
```

## 18. Acceptance checklist

- [ ] Failure domain scoped by node, zone, namespace and Service.
- [ ] Node Ready/Unknown and pressure signals interpreted.
- [ ] CNI, Pod IP and cross-node routing branches reviewed.
- [ ] Service selector, ports and EndpointSlices verified.
- [ ] CoreDNS and upstream DNS paths distinguished.
- [ ] Isolated DNS lab completed or marked not run.
- [ ] API server, admission, scheduler and controller symptoms reviewed.
- [ ] EKS/AKS managed control-plane access constraints documented.
- [ ] Metrics, logs, Events and traces correlated.
- [ ] Multi-layer incident tabletop completed.
- [ ] Safe mitigation, rollback and recovery SLIs defined.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

## 19. Cleanup

Only remove the isolated staging namespace after collecting approved evidence:

```powershell
kubectl --context $lab -n ch064 get pods
```

In the original staging session, confirm the namespace contains only disposable lab resources. Skip deletion if setup failed before the UID was recorded.

```powershell
$uid = kubectl --context $lab get namespace ch064 -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$labUid -or $uid -ne $labUid) { throw "Check namespace identity" }
kubectl --context $lab delete namespace ch064 '--timeout=120s'
```

Do not delete existing CoreDNS, CNI, kube-system or production resources.

**Status:** Draft — full runtime validation and independent review pending.

## 20. References

- [Kubernetes Cluster Troubleshooting](https://kubernetes.io/docs/tasks/debug/debug-cluster/)
- [Debug Services](https://kubernetes.io/docs/tasks/debug/debug-application/debug-service/)
- [DNS Debugging](https://kubernetes.io/docs/tasks/administer-cluster/dns-debugging-resolution/)
- [DNS for Services and Pods](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/)
- [Service](https://kubernetes.io/docs/concepts/services-networking/service/)
- [Network Policies](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Node Status](https://kubernetes.io/docs/reference/node/node-status/)
- [Kubernetes API Health Endpoints](https://kubernetes.io/docs/reference/using-api/health-checks/)
- [EndpointSlice semantics](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Admission control](https://kubernetes.io/docs/reference/access-authn-authz/admission-controllers/)
- [Dynamic admission webhooks](https://kubernetes.io/docs/reference/access-authn-authz/extensible-admission-controllers/)
- [Kubernetes metrics reference](https://kubernetes.io/docs/reference/instrumentation/metrics/)
- [NodeLocal DNSCache](https://kubernetes.io/docs/tasks/administer-cluster/nodelocaldns/)
- [Node heartbeat Leases](https://kubernetes.io/docs/concepts/architecture/leases/)
- [EKS control-plane logs](https://docs.aws.amazon.com/eks/latest/userguide/control-plane-logs.html)
- [AKS monitoring](https://learn.microsoft.com/en-us/azure/aks/monitor-aks)
- [Amazon VPC CNI](https://docs.aws.amazon.com/eks/latest/userguide/managing-vpc-cni.html)
- [Azure CNI Overlay](https://learn.microsoft.com/en-us/azure/aks/azure-cni-overlay)

---

[← Previous · 063](063-pending-evicted-oomkilled-and-crashloopbackoff-pods.md) · [Chapter index](../README.md) · [Next · Chapter 065 — Production Incident Investigation Project →](065-production-incident-investigation-project.md)
