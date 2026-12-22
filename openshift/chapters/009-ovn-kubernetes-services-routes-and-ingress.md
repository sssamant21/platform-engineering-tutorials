# Chapter 009 — OVN-Kubernetes, Services, Routes, DNS and Ingress

**Audience:** OpenShift platform administrators, network engineers, SREs and DBREs  
**Duration:** Approximately 60 minutes  
**Baseline:** Red Hat OpenShift Container Platform 4.22; verify the exact deployed release, topology and support.  
**Status:** Educational release; authorized for documentation publication only. Scoped source/static review complete; real-cluster validation, independent review and production approval pending. Live cluster testing and independent review are deferred for educational publication only; not production-certified.

[Lab 009](../labs/009-network-service-route-read-only-audit.md) · [Runbook](../runbooks/ovn-service-route-dns-ingress-triage.md) · [Learning path](../README.md)

## Learning objectives and prerequisites

Prerequisites: Chapters 001–008, an authorized `oc` login, and read permissions for the chosen project. Cluster-wide inventory requires additional RBAC. No changes are required.

Explain the OpenShift network request path; distinguish OVN-Kubernetes, Service/EndpointSlice, DNS, Route and Ingress Controller failures; collect evidence without altering cluster networking; identify when application, platform or network teams own remediation.

## 1. Architecture and traffic flow

For an externally exposed HTTP application, the common path is:

```text
Client -> external DNS -> load balancer / ingress VIP
       -> OpenShift router (Ingress Controller)
       -> router selects backend endpoint for Route's target Service -> application pod
          (Route, Service and endpoint objects inform configuration; not packet hops)
```

For in-cluster traffic, pods typically resolve a Service name using cluster DNS and reach a Service VIP or endpoints through the configured network implementation. Router backend traffic need not traverse the Service ClusterIP; the Service/EndpointSlice relationship is diagnostic control-plane evidence, not a mandatory packet-forwarding sequence. A **Route** is an OpenShift API object for exposing supported HTTP(S)/TLS applications; it is not a general-purpose TCP load balancer. An **IngressController** is managed by the OpenShift Ingress Operator and runs router workloads. OVN-Kubernetes provides the cluster pod/service network and policy enforcement, using OVN/OVS; it does not itself own external DNS records or the external load balancer.

Before assuming OVN-Kubernetes is in use, inspect the configured provider. The OCP 4.22 Network configuration API lists OVNKubernetes as the only supported primary network type; the field is immutable after installation. Additional network attachments are a separate design concern. Verify the observed deployed configuration; do not attempt a plugin migration as incident remediation. The Cluster Network Operator reconciles networking; its status and network configuration must be interpreted separately from the DNS and Ingress Operators.

## 2. Confirm cluster and authorization

Run commands individually after confirming the approved API endpoint, current identity and target against inventory. For each read, require `oc auth can-i` exit 0 and exact `yes`: `list` for collections, `get resource/name` for named objects, and independent checks for extra namespaces or subresources. A `describe` may attempt additional event or related-object reads. A denial, missing API or inconclusive check is an evidence gap; skip that operation. See [Chapter 001 authorization pattern](001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

Use the paired project queries in Lab 009 for named Service/Route and EndpointSlice inspection. No broader list of Routes or Services is required. A tenant RBAC denial is a finding, not permission to grant elevated rights.

## 3. Cluster networking and Operator health (if authorized)

Run only the optional named pairs required by the hypothesis, after exact authorization and independent target verification. Use the approved controller name; the IngressController API objects are in the `openshift-ingress-operator` namespace.

```bash
oc auth can-i get network.config.openshift.io/cluster
oc get network.config.openshift.io cluster -o custom-columns='CONFIGURED:.spec.networkType,OBSERVED:.status.networkType'

oc auth can-i get ingresscontrollers.operator.openshift.io/<controller-name> -n openshift-ingress-operator
oc get ingresscontrollers.operator.openshift.io <controller-name> -n openshift-ingress-operator -o 'jsonpath=NAME={.metadata.name} GEN={.metadata.generation} OBSERVED_GEN={.status.observedGeneration} DESIRED={.spec.replicas} AVAILABLE={.status.availableReplicas} REQUESTED_DOMAIN={.spec.domain} OBSERVED_DOMAIN={.status.domain} REQUESTED_PUBLISHING={.spec.endpointPublishingStrategy.type} OBSERVED_PUBLISHING={.status.endpointPublishingStrategy.type}{"\n"}{range .status.conditions[*]}TYPE={.type} STATUS={.status} REASON={.reason} TRANSITION={.lastTransitionTime}{"\n"}{end}'
```

Use [Lab 016 named Operator evidence](../labs/016-incident-read-only-triage.md#platform-and-compute-follow-up) for network, dns and ingress separately. If operator-managed pods or events are needed, reuse its [project evidence pairs](../labs/016-incident-read-only-triage.md#project-workload-and-event-follow-up) only for the specific platform namespace and resource approved by its owner; otherwise request sanitized evidence. Do not collect all system namespaces by default.

Compare configured and observed network type, then reconcile the affected controller's desired and available replicas and conditions. Check observed generation against current generation before treating conditions as current. Unset spec fields can be defaulted; compare the observed publishing strategy and relevant management conditions, then confirm load balancer and DNS ownership with the platform owner. Available replicas do not establish reachability, Route admission or backend health. Do not alter configuration when observed and desired state differ. Missing permission or evidence is not an outage. Redact domains, resource names and infrastructure details; field projection minimizes disclosure but is not field-level RBAC.

## 4. Follow a Service and Route through to a workload

Use the [selected-field evidence pairs in Lab 009](../labs/009-network-service-route-read-only-audit.md#selected-field-evidence-pairs) to inspect the Service, EndpointSlices and Route. Start with a named Service/Route from the application owner; a tenant does not need collection-wide Route access for a named audit.

- **Service:** match the Service selector to intended pod labels (selectorless Services may use separately managed endpoints). Trace each protocol and Service port to its numerical or named targetPort and the resolved EndpointSlice port. A Route's targetPort selects a backend endpoint port; do not assume it equals the Service's client-facing port.
- **EndpointSlice:** examine every slice selected by the Service-name label, including its ports and individual endpoint conditions. The API treats an omitted ready or serving condition as true and an omitted terminating condition as false; preserve raw missing fields rather than requiring literal true everywhere. A Service with publishNotReadyAddresses can advertise endpoints despite pod readiness, which is common in stateful discovery. For Pod-backed endpoints, use the target reference kind, namespace, name and UID to correlate actual workload readiness and termination state; a reused name alone is insufficient. Missing, external or non-Pod references require application-owner evidence, not guessing a Pod or expanding namespace access. These API conditions do not establish application-level or consumer-specific forwarding behavior.
- **Route:** inspect the primary and any alternate backend Services, weights, target port and admission per router. A zero weight disables traffic to that backend; the API default is 100 when omitted. All zero weights can produce a router 503 even with healthy pods. For a weighted deployment, compare endpoint health for every traffic-bearing Service, not only the primary. Correlate the affected hostname and ingress endpoint to the intended router (its optional canonical hostname is a useful DNS clue, not proof of reachability); one router's admission does not prove another router serves the Route. Missing admission, false, or unknown is not positive evidence.

**TLS termination:** edge terminates TLS at the router (backend typically plaintext); re-encrypt terminates and establishes a second TLS connection with the backend (validate destination trust); passthrough preserves TLS to the backend and uses SNI rather than HTTP path routing. Verify the intended hostname, certificate chain and expiry, client trust, and HTTP redirect/allow policy where applicable. Re-encryption does not remove the need to verify the client-facing certificate. For passthrough the application owns the presented certificate and TLS handshake. Never bypass certificate verification to establish health. Inspect only selected Route fields, not key material or TLS Secrets; filtered output is not field-level RBAC.

**Policy and failure domains:** network policy may isolate the destination pod and the source's egress independently; assess both relevant namespaces and any applicable administrative network policies through the platform/security owner. A project-local policy list alone cannot establish end-to-end reachability. For router traffic verify the actual ingress topology and applicable policy; never copy or modify the operator-managed `network.openshift.io/policy-group: ingress` label on custom or system namespaces. For multi-zone ingress/worker placement, compare router replicas, backend distribution and affected client regions; a healthy router or endpoint in one zone does not prove all paths work.

## 5. Failure patterns and evidence

| Symptom | Possible layer | Read-only evidence |
| --- | --- | --- |
| DNS name does not resolve externally | External DNS or route host record | Approved DNS lookup from a trusted client; Route host and ingress domain |
| Internal Service name fails | Cluster DNS, search path or NetworkPolicy | DNS Operator, DNS pods, approved application logs |
| Service has no ready backends | Selector, readiness or pod scheduling | Service, EndpointSlice and matching pods |
| Route returns 503 | Router cannot reach a healthy backend, route/service mismatch or policy | Route conditions, endpoints, router health and application logs |
| Connection times out | LB/firewall, network policy, OVN path, node issue | Operator conditions, policies, event timeline and approved network telemetry |
| TLS failure | Route termination, certificate, SNI or client trust | Route TLS configuration (do not disclose private keys), certificate metadata, client error |

A 503 is not proof of an OVN failure. A DNS resolution problem is not necessarily a CoreDNS/OpenShift DNS problem; determine whether the failing lookup is external or internal first.

## 6. Windows PowerShell and Linux examples

The examples use Bash-style quoting; use approved concrete names, and validate native argument handling on Windows before relying on the JSONPath projections. PowerShell execution of these examples is not verified. For separately approved external DNS verification use `Resolve-DnsName -Name <approved-hostname> -Server <approved-resolver>` in PowerShell or `dig @<approved-resolver> <approved-hostname>` on Linux where available. Do not run unapproved active network probes against production applications.

## 7. Incident exercise (read-only)

A production application reports intermittent HTTP 503 responses. First verify cluster context and business impact; capture the Route host/admission, Service selector, EndpointSlices, ready pod count, recent rollout, ingress Operator status and events. Classify whether evidence points to a backend deployment, platform ingress, or external networking. Recommend no changes until ownership and rollback gates are agreed.

For databases and Kafka, ordinary HTTP Routes are not appropriate for arbitrary native TCP traffic; any vendor-supported TLS/SNI passthrough or other exposure mechanism must be validated individually. Evaluate supported internal Services, network policies, client connection behavior and platform-specific exposure instead.

## 8. Acceptance and safety

Complete [Lab 009](../labs/009-network-service-route-read-only-audit.md). Use the [Network/Route triage runbook](../runbooks/ovn-service-route-dns-ingress-triage.md) for incidents. Record environment-specific SLO measurements (success rate, latency, affected clients and probe interval), distinguish router/backend failures using correlated timestamps, and record sanitized cluster/version, exact commands, permissions, observations and escalation. **Drafting is not live validation.** Any edit to Network/IngressController/DNS, Route TLS, NetworkPolicy, firewall, load balancer or node configuration requires impact assessment, approved change window, staged test and explicit rollback or recovery plan.

## References

- [OCP 4.22 — IngressController API (English API text, localized navigation)](https://docs.redhat.com/pt-br/documentation/openshift_container_platform/4.22/html/operator_apis/ingresscontroller-operator-openshift-io-v1)

- [OCP 4.22 — Network configuration API (English API text, localized navigation)](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/config_apis/network-config-openshift-io-v1)

- [OCP 4.22 — EndpointSlice API (English API text, localized navigation)](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/network_apis/endpointslice-discovery-k8s-io-v1)
- [OCP 4.22 — Route API (English API text, localized navigation)](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/network_apis/route-route-openshift-io-v1)
- [OCP 4.22 — Network policy (English topic, localized navigation)](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/network_security/network-policy)
- [OCP 4.22 — Weighted deployments](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/building_applications/deployments)

- [Red Hat OCP 4.22 — OVN-Kubernetes network plugin](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/ovn-kubernetes_network_plugin/about-ovn-kubernetes)
- [Red Hat OCP 4.22 — Networking Operators](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html-single/networking_operators/index)
- [Red Hat OCP 4.22 — Networking overview](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/networking_overview/index)
- [Kubernetes networking fundamentals](../../kubernetes/README.md)

- [OCP 4.22 Routes and TLS termination](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/ingress_and_load_balancing/routes)
