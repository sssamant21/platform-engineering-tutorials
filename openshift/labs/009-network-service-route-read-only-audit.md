# Lab 009 — Read-only Service, Route and DNS Audit

**Duration:** 30–40 minutes within Chapter 009. **Status:** Not executed.  
**Access:** Authorized OCP 4.x cluster; read-only project permissions; optional cluster-wide Operator read access.  
**Safety:** No `oc create`, `oc patch`, `oc edit`, `oc delete`, `oc debug`, or `oc exec` in this lab.

## Setup and identity gate

Run commands individually after confirming the approved API endpoint, current identity and target against inventory. For each read, require `oc auth can-i` exit 0 and exact `yes`: `list` for collections, `get resource/name` for named objects, and independent checks for extra namespaces or subresources. A `describe` may attempt additional event or related-object reads. A denial, missing API or inconclusive check is an evidence gap; skip that operation. See [Chapter 001 authorization pattern](../chapters/001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

Before any API-bearing query, complete the [local context, endpoint and identity gate](016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

```bash
oc version
oc auth can-i list services -n <project>
oc auth can-i get services/<service-name> -n <project>
oc auth can-i get routes.route.openshift.io/<route-name> -n <project>
oc auth can-i list routes.route.openshift.io -n <project>
oc auth can-i list endpointslices.discovery.k8s.io -n <project>
```

If any permission is denied, record it and omit that step; do not elevate privileges.

## Procedure

1. Obtain an **approved project** and one Service name from the application owner. If no Route exists, record 'not applicable' rather than creating one.
2. Inspect Service and backends:
   ```bash
   oc describe service <service-name> -n <project>
   oc get endpointslices.discovery.k8s.io -n <project> -l kubernetes.io/service-name=<service-name> -o wide
   oc get pods -n <project> -o wide --show-labels
   ```
3. Inspect route admission and TLS metadata only, if applicable:
   ```bash
   oc get route <route-name> -n <project> -o custom-columns='HOST:.spec.host,SERVICE:.spec.to.name,PORT:.spec.port.targetPort,TLS:.spec.tls.termination'
   oc get route <route-name> -n <project> -o jsonpath='{.status.ingress}{"\n"}'
   ```
   **Do not copy full Route YAML into public evidence:** it can contain sensitive TLS material including private keys. Filter output locally, never retrieve TLS Secrets for this exercise. Route `get` permission itself can expose the whole object, so use a designated authorized reader.
4. Inspect policies and events:
   ```bash
   oc get networkpolicies.networking.k8s.io -n <project>
   oc get events -n <project> --sort-by=.lastTimestamp
   ```
5. If explicitly authorized for cluster-scoped resources:
   ```bash
   oc get clusteroperator network dns ingress
   oc get network.config.openshift.io cluster
   oc get ingresscontrollers.operator.openshift.io -n openshift-ingress-operator
   ```
6. For an approved public hostname, inspect DNS using `dig <hostname>` (Linux) or `Resolve-DnsName <hostname>` (PowerShell). Do not perform active traffic tests unless approved.

## Expected interpretation

- Service selector labels match the intended pods, unless the Service is deliberately selectorless.
- EndpointSlices have expected endpoint addresses and ready conditions for available workloads.
- A Route, when used, points to the expected Service, uses the intended TLS mode, and has appropriate admission conditions. Admission is not end-to-end reachability.
- Network, DNS and Ingress Operators are assessed in the context of maintenance/upgrade activity.
- Any failure is attributed to a layer only when evidence supports that conclusion.

## Evidence template

| Item | Actual evidence |
| --- | --- |
| UTC timestamp and sanitized cluster | Not executed |
| OCP version and user context verified | Not executed |
| Project and Service | Not executed |
| Service selector and targetPort | Not executed |
| EndpointSlice readiness | Not executed |
| Route admission/TLS metadata, if applicable | Not executed |
| NetworkPolicies and events | Not executed |
| Network/DNS/Ingress Operator conditions, if authorized | Not executed |
| DNS observations, if authorized | Not executed |
| Root-cause hypothesis / escalation owner | Not executed |
| Independent reviewer | Pending |

**Pass gate:** Read-only audit evidence, clear differentiation of backend vs DNS vs ingress vs OVN hypotheses, and no secrets. **Current result: NOT RUN.**

[Return to Chapter 009](../chapters/009-ovn-kubernetes-services-routes-and-ingress.md)
