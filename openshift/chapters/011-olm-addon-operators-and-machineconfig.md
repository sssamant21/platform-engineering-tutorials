# Chapter 011 — Operator Lifecycle Manager, Add-on Operators and MachineConfig

**Audience:** OCP administrators, SREs, DBREs. **Duration:** ~60 minutes. **Baseline:** Red Hat OCP 4.22; verify the actual cluster version before applying guidance. **Status:** Documentation draft; no cluster execution.

## Objectives and prerequisites

Distinguish cluster-managed Operators from OLM-managed add-ons; trace classic OLM (OLM v0) CatalogSource → Subscription → InstallPlan → ClusterServiceVersion (CSV) → deployed Operator; diagnose an unhealthy Operator without forcing an upgrade; identify MachineConfig and MachineConfigPool (MCP) rollout state.

Prerequisites: authenticated `oc` CLI, approved read-only access to namespaces containing OLM resources, and cluster-scope read permissions where granted. Use the approved target gate below; do not expose kubeconfig contents or tokens.

## Concepts

**Cluster Operators** are OpenShift platform components reconciled by platform management; they are not interchangeable with user-installed OLM add-ons. **Classic OLM (v0)** manages installation and lifecycle of supported add-on Operators through catalogs, subscriptions, install plans and CSVs. Subscription channels and approval strategy influence upgrades. A CSV phase alone does not prove application health; also inspect deployments and Operator-specific operands.

**OLM v1 (extensions)** is a distinct lifecycle model available in OCP 4.22. Operator Controller reconciles cluster-scoped ClusterExtension resources; Catalogd makes ClusterCatalog content available. A specified version pins selection while a channel can permit automatic movement to resolvable newer versions. There is no v0 Subscription/InstallPlan/CSV approval chain to inspect for a v1 extension. Determine the actual installation model and supported Operator before interpreting missing objects; check installed capabilities and vendor guidance. The extension installer service account and its granted rights are relevant, not credentials to extract.

**MachineConfig Operator (MCO)** reconciles node-level configuration using MachineConfig and MCP resources. MachineConfig changes may cause node drain, disruption and reboot depending on change and configuration; use supported node configuration APIs and never edit rendered MachineConfigs or node files by hand. MCP machine counts and condition messages must be correlated with the approved rollout's expected duration and failure-domain capacity, not a universal timeout. Therefore do not treat them as harmless YAML changes. MCP `UPDATED`, `UPDATING` and `DEGRADED` must be interpreted alongside node state and active rollout.

## Read-only investigation (Linux shell or PowerShell)

Run commands individually after confirming the approved API endpoint, current identity and target against inventory. Require `oc auth can-i` exit 0 and exact `yes` for every matching read: `list` for collections, `get resource/name` for named objects, and independent checks for extra namespaces or subresources. A `describe` may attempt additional related-object/event reads. Denied or inconclusive checks are evidence gaps; skip them. See [Chapter 001 authorization pattern](001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

Prefer inventory in the approved Operator namespace over all namespaces. All-namespace requests require separate cluster-wide list permission for each resource; no access is not an outage.

Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

```sh
oc auth can-i get clusterversions.config.openshift.io/version
oc auth can-i list clusteroperators.config.openshift.io
oc auth can-i list subscriptions.operators.coreos.com -n <operator-namespace>
oc auth can-i list clusterserviceversions.operators.coreos.com -n <operator-namespace>
oc auth can-i list installplans.operators.coreos.com -n <operator-namespace>
oc auth can-i list catalogsources.operators.coreos.com -n <operator-namespace>
oc auth can-i list machineconfigpools.machineconfiguration.openshift.io
oc auth can-i list nodes
oc get clusterversion version
oc get clusteroperators
oc get subscriptions.operators.coreos.com -n <operator-namespace>
oc get clusterserviceversions.operators.coreos.com -n <operator-namespace>
oc get installplans.operators.coreos.com -n <operator-namespace>
oc get catalogsources.operators.coreos.com -n <operator-namespace>
oc get machineconfigpools
oc get nodes
```

If permissions allow, choose a specific Operator namespace and name from the inventory (never assume the namespace):

```sh
oc -n <operator-namespace> describe subscription <subscription-name>
oc -n <operator-namespace> describe csv <csv-name>
oc -n <operator-namespace> describe installplan <installplan-name>
oc describe machineconfigpool <pool-name>
```

Replace angle-bracket placeholders with validated resource names. The commands are illustrative and must not be pasted with placeholders intact. Avoid `oc get ... -o yaml` on arbitrary resources when capturing evidence; redact sensitive annotations and identifiers.

If OLM v1 APIs are available and independently authorized, inspect the cluster-scoped resources; absence/Forbidden requires distinguishing capabilities from permissions:

```sh
oc auth can-i list clusterextensions.olm.operatorframework.io
oc auth can-i list clustercatalogs.olm.operatorframework.io
oc get clusterextensions.olm.operatorframework.io
oc get clustercatalogs.olm.operatorframework.io
oc auth can-i get clusterextensions.olm.operatorframework.io/<extension-name>
oc describe clusterextensions.olm.operatorframework.io <extension-name>
```

Read the extension's reported conditions, selected version, source and installer service account; inspect catalog status and workload readiness separately. Do not edit CRs to force an upgrade.

## Diagnostic decision points

| Observation | Interpretation | Next safe check |
| --- | --- | --- |
| Subscription missing | Operator may not be OLM-managed or may live elsewhere | Confirm installation model and namespace |
| InstallPlan requires approval | Manual approval policy may intentionally block change | Obtain owner/change approval; do not approve during diagnosis |
| CSV Pending/Failed | Requirements, permissions, image retrieval or deployment may be blocking | Describe CSV and check namespace events |
| CatalogSource unhealthy | Catalog connectivity, image or pod issues | Check CatalogSource status and related pods |
| ClusterExtension not progressing or installed | OLM v1 catalog resolution, install permissions or reconcile failure | Check extension conditions, catalog status and intended version |
| MCP Updating | Configuration rollout may be underway | Check nodes, pool conditions and change window |
| MCP Degraded | Reconciliation or node configuration problem | Capture condition message, affected nodes, MCO logs through approved access |

**Expected results:** Lists show available resources, or a documented `Forbidden` if RBAC is insufficient. Some clusters have no tenant add-on Subscriptions. Do not assume all healthy CSVs are `Succeeded` without checking the Operator's documented version-specific lifecycle.

## Production safety and change control

Read-only inspection is the default. Never approve InstallPlans, change Subscription channels, remove finalizers, delete CSVs, patch MachineConfigs/MCPs, pause pools, drain nodes, or restart Operators as an exploratory fix. A change requires named service owner, platform/DBRE reviewer for stateful impact, change record, compatibility matrix, maintenance window, backups and tested recovery plan. **Rollback is not automatically supported** for Operator upgrades or node OS/config transitions; verify vendor-supported recovery rather than promising a downgrade. A failed cluster release update is not an Operator uninstall/reinstall procedure; supported update recovery is distinct from unsupported ordinary OCP version downgrade. etcd backup captures cluster objects and does not restore persistent volume contents or application database state. For PostgreSQL/Kafka/Redis Operators, check application quorum, PDBs, PVC topology and reconciliation behavior before any upgrade.

## Exercise and assessment

Complete [Lab 011](../labs/011-olm-machineconfig-read-only-audit.md), then use the [OLM/MCP triage runbook](../runbooks/olm-machineconfig-triage.md). Explain why a ClusterOperator is different from a CSV, and why a manual InstallPlan is not automatically an incident.

## References

- [Red Hat OCP 4.22 documentation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22)
- [OLM concepts and workflows](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/operators/understanding-operators)
- [Machine configuration](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/machine_configuration/index)

- [OCP 4.22 OLM v1 extension architecture](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/extensions/architecture)
