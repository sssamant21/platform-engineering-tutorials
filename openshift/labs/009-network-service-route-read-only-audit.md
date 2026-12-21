# Lab 009 — Read-only Service, Route and DNS Audit

**Duration:** 30–40 minutes within Chapter 009. **Status:** Not executed.  
**Access:** Authorized OCP 4.x cluster; read-only project permissions; optional cluster-wide Operator read access.  
**Safety:** No `oc create`, `oc patch`, `oc edit`, `oc delete`, `oc debug`, or `oc exec` in this lab.

## Setup and identity gate

Run commands individually after confirming the approved API endpoint, current identity and target against inventory. For each read, require `oc auth can-i` exit 0 and exact `yes`: `list` for collections, `get resource/name` for named objects, and independent checks for extra namespaces or subresources. A `describe` may attempt additional event or related-object reads. A denial, missing API or inconclusive check is an evidence gap; skip that operation. See [Chapter 001 authorization pattern](../chapters/001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

Before any API-bearing query, complete the [local context, endpoint and identity gate](016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

Use the following individual read-only steps; the examples are Bash templates, not a paste-and-run script. Substitute approved names without angle brackets.

## Procedure

1. Obtain an approved project and named Service/Route from the application owner. If a Route is not applicable, omit that step instead of creating one.
2. Run the selected-field pairs below. Repeat the Service and EndpointSlice inspection for each traffic-bearing Route backend. If separately authorized, run `oc auth can-i list pods -n <project>` before `oc get pods -n <project> -o wide --show-labels`; compare workload readiness and selector.
3. For policy evidence, require `oc auth can-i list networkpolicies.networking.k8s.io -n <project>` before `oc get networkpolicies.networking.k8s.io -n <project>`. The list is inventory only; an approved security/network owner must assess relevant source and destination policy rules (including administrative policy, if applicable). For events, independently check `oc auth can-i list events -n <project>` before `oc get events -n <project> --sort-by=.lastTimestamp`.
4. Optional cluster evidence: independently check `oc auth can-i get clusteroperators.config.openshift.io/<operator-name>` before `oc get clusteroperator <operator-name>`, substituting network, dns or ingress one at a time. Check `oc auth can-i get network.config.openshift.io/cluster` before `oc get network.config.openshift.io cluster`. For controller inventory, check `oc auth can-i list ingresscontrollers.operator.openshift.io -n openshift-ingress-operator` before `oc get ingresscontrollers.operator.openshift.io -n openshift-ingress-operator`.
5. For an explicitly approved hostname and resolver, inspect DNS using `dig <hostname>` (Linux) or `Resolve-DnsName <hostname>` (PowerShell). Do not perform active traffic tests unless separately approved. Do not use unapproved public resolvers for internal names.

## Selected-field evidence pairs

Run each permission check first; only on affirmative exit 0 and exact yes run the paired query. Denial, ambiguity, a failed read, or an unknown name is an evidence gap. The EndpointSlice collection is namespace-scoped; a label filter reduces the returned results but does not grant label-scoped list authorization. Route read permission exposes the whole object even when the projected output hides TLS private keys.

```bash
oc auth can-i get services/<service-name> -n <project>
oc get service <service-name> -n <project> -o 'jsonpath=SELECTOR={.spec.selector}{"\n"}PUBLISH_NOT_READY={.spec.publishNotReadyAddresses}{"\n"}{range .spec.ports[*]}NAME={.name} PROTOCOL={.protocol} PORT={.port} TARGET={.targetPort}{"\n"}{end}'

oc auth can-i list endpointslices.discovery.k8s.io -n <project>
oc get endpointslices.discovery.k8s.io -n <project> -l kubernetes.io/service-name=<service-name> -o 'jsonpath={range .items[*]}SLICE={.metadata.name}{"\n"}{range .ports[*]}NAME={.name} PROTOCOL={.protocol} PORT={.port}{"\n"}{end}{range .endpoints[*]}ADDRESSES={.addresses} READY={.conditions.ready} SERVING={.conditions.serving} TERMINATING={.conditions.terminating}{"\n"}{end}{end}'

oc auth can-i get routes.route.openshift.io/<route-name> -n <project>
oc get routes.route.openshift.io <route-name> -n <project> -o 'jsonpath=HOST={.spec.host} TARGET={.spec.port.targetPort} TLS={.spec.tls.termination} HTTP_POLICY={.spec.tls.insecureEdgeTerminationPolicy}{"\n"}PRIMARY={.spec.to.name} WEIGHT={.spec.to.weight}{"\n"}{range .spec.alternateBackends[*]}ALTERNATE={.name} WEIGHT={.weight}{"\n"}{end}{range .status.ingress[*]}ROUTER={.routerName} HOST={.host} ROUTER_DNS={.routerCanonicalHostname}{"\n"}{range .conditions[*]}TYPE={.type} STATUS={.status} REASON={.reason}{"\n"}{end}{end}'
```

Blank projected fields can mean absence, not false or zero. Interpret them using [Chapter 009](../chapters/009-ovn-kubernetes-services-routes-and-ingress.md#4-follow-a-service-and-route-through-to-a-workload). Record the query exit status separately from output; a successful empty slice list differs from a forbidden query. Redact host/IP, label and topology details as required; do not include full Route YAML, keys or secrets.

## Expected interpretation (illustrative, not actual output)

- A Service port 443 targeting named port https can resolve to endpoint port 8443; the Route target must match its intended backend port, not necessarily 443.
- Endpoint output `READY=true SERVING=false TERMINATING=false` with publishNotReadyAddresses enabled is not proof that a pod accepts application requests.
- Router A may report `TYPE=Admitted STATUS=True` while router B reports `TYPE=Admitted STATUS=False`. Determine which router serves the affected hostname; authorization or admission alone cannot prove reachability.
- An alternate backend with nonzero weight and no suitable endpoint is a distinct hypothesis for intermittent request failures even when the primary is healthy.
- Forbidden, missing optional objects/APIs, an empty authorized result, and absent status fields are different findings. Do not self-elevate to resolve them.
- Diagnose Network, DNS and Ingress Operator status in the context of maintenance/updates. Use owner-approved, environment-specific success-rate and latency targets, not a universal timeout or replica count.

## Evidence template

| Item | Actual evidence |
| --- | --- |
| UTC timestamp and sanitized cluster | Not executed |
| OCP version and user context verified | Not executed |
| Project and Service | Not executed |
| Service selector and targetPort | Not executed |
| EndpointSlice ports, individual conditions and workload readiness | Not executed |
| Route weights, per-router admission and TLS metadata, if applicable | Not executed |
| NetworkPolicies and events | Not executed |
| Network/DNS/Ingress Operator conditions, if authorized | Not executed |
| DNS observations, if authorized | Not executed |
| Root-cause hypothesis / escalation owner | Not executed |
| Independent reviewer | Pending |

**Pass gate:** Read-only audit evidence, clear differentiation of backend vs DNS vs ingress vs OVN hypotheses, and no secrets. **Current result: NOT RUN.**

[Return to Chapter 009](../chapters/009-ovn-kubernetes-services-routes-and-ingress.md)
