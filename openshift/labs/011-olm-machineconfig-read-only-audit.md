# Lab 011 — Read-only OLM and MachineConfig Audit

**Duration:** 25–30 minutes. **Environment:** approved isolated non-production OCP 4.22 cluster and read-only account. **Execution status:** NOT RUN.

## Preconditions

Record the approved cluster identifier, OCP version, timestamp and account role in a private evidence system; do not commit identity tokens. Before any API-bearing query, complete the [local context, endpoint and identity gate](016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap. Check `oc auth can-i get clusterversions.config.openshift.io/version` then run `oc get clusterversion version` only when authorized. Confirm authorization with `oc auth can-i list subscriptions.operators.coreos.com -n <namespace>` and `oc auth can-i list machineconfigpools`; denied access is an expected safe outcome.

Run commands individually after confirming the approved API endpoint, current identity and target against inventory. Require `oc auth can-i` exit 0 and exact `yes` for every matching read: `list` for collections, `get resource/name` for named objects, and independent checks for extra namespaces or subresources. A `describe` may attempt additional related-object/event reads. Denied or inconclusive checks are evidence gaps; skip them. See [Chapter 001 authorization pattern](../chapters/001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

## Procedure

1. Inventory platform Operators: `oc get clusteroperators`.
2. Inventory add-ons: `oc get subscriptions.operators.coreos.com -n <namespace>`, `oc get clusterserviceversions.operators.coreos.com -n <namespace>`, `oc get installplans.operators.coreos.com -n <namespace>`.
3. Inventory catalog sources: `oc get catalogsources.operators.coreos.com -n <namespace>`.
4. Inventory node configuration: `oc get machineconfigpools`, `oc get nodes`.
5. Select one authorized add-on namespace; use `oc -n <namespace> describe subscription <name>` and inspect its status/conditions, then inspect the referenced CSV/InstallPlan if present.
6. For OLM v1 if APIs are present and independently authorized, inspect `oc get clusterextensions.olm.operatorframework.io` and `oc get clustercatalogs.olm.operatorframework.io`; identify conditions, source and version. Do not expect a Subscription or InstallPlan for this model.
7. Inspect `oc describe machineconfigpool <pool-name>` using the discovered name and a matching named-get check.

All commands are read-only. Replace placeholders after discovery; do not collect Secret objects or token-bearing logs.

## Evidence worksheet

| Check | Expected observation | Actual result |
| --- | --- | --- |
| Cluster identity/version | Approved target and version identified | Not run |
| Cluster Operators | Conditions visible or RBAC denial recorded | Not run |
| Subscriptions/CSVs | Inventory or no resources/permission denial | Not run |
| InstallPlan approval | Automatic/manual state captured when present | Not run |
| OLM v1 (if applicable) | Extension and catalog conditions; distinguish unavailable APIs/denied access | Not run |
| MCP conditions | Updated/Updating/Degraded interpreted | Not run |
| Safety | No modifications, secrets or production disruption | Not run |

## Failure scenarios (interpretation only)

- `Forbidden`: request least-privilege read role; do not elevate yourself.
- `No resources found`: check namespace and installation model, not an automatic outage.
- CSV not Succeeded: inspect conditions and events, do not delete/reinstall.
- MCP Degraded: capture condition details and escalate to platform on-call; do not modify pool.

**Pass criteria:** evidence of correct resource relationships, safe failure interpretation, and no mutations. **Not certified:** runtime execution, independent review and production acceptance pending.
