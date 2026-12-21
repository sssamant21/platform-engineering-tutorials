# Runbook — OLM Add-on Operator and MachineConfigPool Triage

**Status:** Draft, not production-certified. **Owner:** Platform Engineering on-call; involve Operator owner, DBRE and application team for stateful services.

## Trigger and severity

Trigger on CSV Failed/Pending, Subscription/InstallPlan stall, unhealthy CatalogSource, or MCP Degraded/Updating beyond an approved window. Assess user-facing impact separately from condition state; escalate immediately for unavailable critical workloads or multiple NotReady nodes.

Run commands individually after confirming the approved API endpoint, current identity and target against inventory. Require `oc auth can-i` exit 0 and exact `yes` for every matching read: `list` for collections, `get resource/name` for named objects, and independent checks for extra namespaces or subresources. A `describe` may attempt additional related-object/event reads. Denied or inconclusive checks are evidence gaps; skip them. See [Chapter 001 authorization pattern](../chapters/001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access). Prefer the affected Operator namespace; all-namespace inventory is a separate permission decision.

## Initial read-only checks

Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Production incident reads require separate approval. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

```sh
oc get clusterversion version
oc get clusteroperators
oc get subscriptions.operators.coreos.com -n <namespace>
oc get clusterserviceversions.operators.coreos.com -n <namespace>
oc get installplans.operators.coreos.com -n <namespace>
oc get catalogsources.operators.coreos.com -n <namespace>
oc get machineconfigpools
oc get nodes
```

Inspect the affected Subscription/CSV/InstallPlan with `oc -n <namespace> describe <resource> <name>`; inspect `oc describe mcp <pool>` for pool problems. Do not include Secret data or authentication tokens in incident tickets.

## Branching diagnosis

**Classic OLM (v0):** Is the Subscription on the intended channel? Is approval manual? Does an InstallPlan exist? Is the CSV blocked by requirements or deployment? Is the CatalogSource healthy? Capture status and event messages, then consult the Operator vendor's supported upgrade path.

**OLM v1:** If the extension model is in use and authorized, inspect `oc get clusterextensions.olm.operatorframework.io`, `oc get clustercatalogs.olm.operatorframework.io`, and the named extension's conditions. Investigate source resolution, version selection, installer permissions and operand health. Do not wait for v0 InstallPlan approval or assume catalog visibility implies extension readiness.

**MCP:** Is the pool actually Updating versus Degraded? Which nodes are affected? Is an authorized MachineConfig rollout ongoing? Correlate `oc get nodes` and `oc describe mcp <pool>` with the change calendar. A degraded pool can reflect configuration or daemon failure; avoid unsupported manual remediation.

## Safeguards, escalation and recovery

Never approve an InstallPlan, edit a Subscription, delete a CSV, force a ClusterExtension change, alter catalog priority/source, change MCP pause state, apply MachineConfig, reboot/drain nodes, or force a rollout without approved change and impact analysis. Preserve workload quorum, storage attachment and PDB protections. Involve security for SCC/RBAC requirements, network team for registry/catalog connectivity, and DBRE for stateful operands. Rollback of Operator upgrades and node configuration is version- and vendor-dependent; obtain a documented supported plan before change. For critical impact, follow incident command and approved recovery procedure rather than improvising.

## Closeout evidence

Record sanitized cluster/version, affected Operator/namespace or MCP, conditions and timeline, application impact, change correlation, owner decisions, recovery action, and post-checks. Verify the original alert clears and application health is independently restored. No live execution has been performed for this draft.

References: [Red Hat OCP 4.22 Operators](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/operators/understanding-operators), [Machine configuration](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/machine_configuration/index).
