# Runbook — OVN, Service, Route, DNS and Ingress Triage

**Trigger:** HTTP 503/timeout, Service unreachable, DNS failure, degraded network/dns/ingress Operator.  
**Scope:** Read-only first response on OCP 4.x. **Status:** Draft; not runtime validated.  
**Ownership:** Application team owns workload readiness and Service/Route configuration; Platform/SRE owns cluster networking, Operators and ingress; infrastructure/network team owns external DNS, LB and firewalls; security owns TLS/policy requirements and DBRE owns database protocol, replication and client-failover validation. Ownership may vary by organization.

## 1. Declare impact and verify target

Record incident start, affected applications, user regions, recent deploy/upgrade/change, and on-call owners.

Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Production incident reads require separate approval. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap. Each pair below is an individual check followed by its conditionally authorized read.

Use only the named ClusterVersion pair in [Lab 014 step 2](../labs/014-upgrade-read-only-preflight.md#procedure) if release evidence is required.

Stop if cluster identity is uncertain. Do not print tokens or kubeconfig credentials.

Run commands individually after confirming the approved API endpoint, current identity and target against inventory. For each read, require `oc auth can-i` exit 0 and exact `yes`: `list` for collections, `get resource/name` for named objects, and independent checks for extra namespaces or subresources. A `describe` may attempt additional event or related-object reads. A denial, missing API or inconclusive check is an evidence gap; skip that operation. See [Chapter 001 authorization pattern](../chapters/001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

## 2. Follow the request path

Use the [Lab 009 selected-field evidence pairs](../labs/009-network-service-route-read-only-audit.md#selected-field-evidence-pairs) under the incident's approved read permissions; skip any unapproved probe. If Route is not used, begin with the Service and relevant client protocol. Trace each Service port and named/numeric target to the resolved endpoint port. Match Pod target-reference UID and approved project to the actual Pod before correlating readiness, serving, termination and publishNotReadyAddresses with workload health; never equate an advertised stateful endpoint with a healthy database. For weighted routes inspect every traffic-bearing backend, and correlate admission with the router actually serving the impacted client. Empty endpoints, a missing status, or a 503 are not independently proof of an OVN fault.

Inspect approved policy and event evidence as in Lab 009; ask the platform/security owner to evaluate ingress/egress across namespaces, administrative policy, and the reserved ingress namespace label. Never relax a policy or disable TLS checks just to make the symptom disappear. Separate DNS resolution, connection, TLS verification, HTTP status and application protocol errors; correlate with router and backend observations from the same approved time window and client region.

## 3. Inspect platform conditions (optional named platform permissions)

Follow [Chapter 009 cluster health evidence pairs](../chapters/009-ovn-kubernetes-services-routes-and-ingress.md#3-cluster-networking-and-operator-health-if-authorized), assessing network, DNS and ingress Operators separately. If more detail is necessary, obtain the exact authorized named Operator read and separately approved access for any additional resources or logs.

Interpret Available/Progressing/Degraded in the context of upgrades. For external DNS, compare the approved hostname against Route admission and the expected ingress endpoint; network-team DNS checks may be necessary. For logs use the bounded, individually authorized [Lab 012 evidence procedure](../labs/012-observability-read-only-evidence.md); redact payloads locally.

## 4. Decision and escalation

| Evidence | Primary escalation |
| --- | --- |
| Service selector mismatch, unready pods, bad targetPort | Application/deployment owner |
| Route admission or ingress router degradation | Platform/SRE Ingress owner + application owner for Route configuration |
| Weighted backend unavailable, or TLS hostname/trust mismatch | Application + platform + security (DBRE for database protocols) |
| DNS Operator unhealthy, internal DNS issue | Platform/SRE DNS owner |
| Network Operator/OVN unhealthy or policy issue | Platform/SRE network owner |
| External DNS/LB/firewall path failure | Infrastructure/network owner |
| Stateful application protocol/connectivity issue | Application + DBRE + platform jointly |

Collect exact time, sanitized context, object names, observed conditions, correlation to change, client error class and evidence. Avoid disclosing secrets, internal topology unnecessarily or private Route TLS keys. Use selected Route fields, not full objects; filtered output is not a field-level authorization boundary. Confirm edge, re-encrypt or passthrough expectations with security before changing TLS.

## 5. Change and rollback gate

This runbook **authorizes no mutations**. Do not restart OVN/router pods, edit cluster Network/DNS/IngressController configuration, remove NetworkPolicies, change Route TLS, drain nodes, or bypass security controls as an unreviewed mitigation. Before a separate approved fix, establish blast radius, maintenance/change owner, workload/DB impact, rollback feasibility, monitoring, success criteria and stop conditions. Cluster-wide networking edits can be disruptive and may not support simple rollback; follow Red Hat version-specific support procedures.

## 6. Closeout

Confirm service-level recovery against environment-specific success-rate/latency SLO and affected client regions with application owner, capture before/after observations, document root cause and change reference, and schedule follow-up preventive actions.

## Official documentation

- [OCP 4.22 OVN-Kubernetes](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/ovn-kubernetes_network_plugin/about-ovn-kubernetes)
- [OCP 4.22 Networking Operators](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html-single/networking_operators/index)
- [OCP 4.22 Networking overview](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/networking_overview/index)
