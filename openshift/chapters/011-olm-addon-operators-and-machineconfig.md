# Chapter 011 — Operator Lifecycle Manager, Add-on Operators and MachineConfig

**Audience:** OpenShift platform administrators, SREs and DBREs  
**Duration:** Approximately 60 minutes  
**Baseline:** Red Hat OpenShift Container Platform 4.22; verify the exact deployed release, topology and support.  
**Status:** Educational release; authorized for documentation publication only. Scoped source/static review complete; real-cluster validation, independent review and production approval pending. Live cluster testing and independent review are deferred for educational publication only; not production-certified.

[Lab 011](../labs/011-olm-machineconfig-read-only-audit.md) · [Runbook](../runbooks/olm-machineconfig-triage.md) · [Learning path](../README.md)

## Learning objectives and prerequisites

Distinguish cluster-managed Operators from OLM-managed add-ons; trace classic OLM (OLM v0) CatalogSource → Subscription → InstallPlan → ClusterServiceVersion (CSV) → deployed Operator; diagnose an unhealthy Operator without forcing an upgrade; identify MachineConfig and MachineConfigPool (MCP) rollout state.

Prerequisites: authenticated `oc` CLI, approved read-only access to namespaces containing OLM resources, and cluster-scope read permissions where granted. Use the approved target gate below; do not expose kubeconfig contents or tokens.

## Lifecycle models and failure domains

| Model | Desired state and reconciliation | Failure boundary |
| --- | --- | --- |
| Cluster Operators | CVO-managed release and platform Operators | Cluster-wide platform component; see [Chapter 004](004-cluster-operators-cvo-and-update-state.md) |
| Classic OLM (v0) | CatalogSource, OperatorGroup, Subscription, InstallPlan, CSV | Operator installation namespace, catalog namespace and target namespaces; some Operators have cluster-wide rights |
| OLM v1 | ClusterCatalog and ClusterExtension; Operator Controller and catalogd | Cluster-scoped lifecycle objects, installer identity and target namespace(s) |
| MachineConfig Operator (MCO) | MachineConfig rendering and node convergence in MachineConfigPools (MCPs) | Pool and node failure domains, with workload disruption across pools possible |

A CSV phase or installed extension bundle alone does not establish application health; inspect the Operator deployment and its managed operands through their supported diagnostics. Determine the actual installation model and vendor-supported upgrade path; missing v0 objects are not evidence of an outage for a v1 extension. Do not convert an installation or manage the same Operator with two lifecycle systems during incident response.

### Classic OLM: resolve before approval

Use Subscription `spec.source` and `spec.sourceNamespace` to identify the catalog; the catalog may live outside the installation namespace. `status.currentCSV` identifies the CSV being pursued; `status.installedCSV` identifies the installed one. Inspect `status.installPlanRef` rather than guessing an InstallPlan name, and confirm its namespace and intended CSV set (which can include dependency changes). A manual plan awaiting approval can be expected; a previously approved plan may fail, and a completed plan is not an operand health test.

Manual approval is a review gate, not a version pin. Automatic approval can install newly resolved updates; changing a channel or setting startingCSV is not a reliable rollback strategy. Review resolved artifacts, dependencies, CRD/API compatibility, supported upgrade sequence, catalog trust, RBAC and OperatorGroup target scope before approval. Red Hat warns against placing cluster-privileged Operators in namespaces where non-admin users can create workloads or service account tokens, or exercise default edit privileges. Keep the privileged installation boundary separate from tenants.

### OLM v1: declare version intent

Operator Controller reconciles cluster-scoped ClusterExtension resources; catalogd serves cluster-scoped ClusterCatalog content. An exact version pins selection; a range or a channel can automatically select a compatible newer bundle. When both channel and version are specified, both constrain the resolver. There is no classic Subscription/InstallPlan/CSV approval chain for a v1 extension. A reviewed change to the declarative version constraint is the change control, not a bypass of vendor-defined upgrade edges. The default CatalogProvided policy enforces catalog upgrade edges. SelfCertified ignores those constraints and can cause irreversible data loss; never select it as an exploratory workaround or interpret it as a vendor-supported downgrade. Inspect the current policy and escalate unexpected exceptions. The installer service account in the target namespace requires appropriately scoped permissions; do not extract its credentials or grant cluster-admin to clear a resolution/install error.

Compare `metadata.generation` with each condition's `observedGeneration`, and desired version/channel with `status.install.bundle.version`. A stale condition may describe the prior spec. `Installed=True/Succeeded` is evidence of bundle installation, not workload health. `Progressing=True/Retrying` indicates reconciliation is encountering a retryable error; `Progressing=False/Blocked` requires owner investigation rather than a blind retry. Catalog `Serving=True/Available` confirms served content; it can coexist with `Progressing=True/Retrying` while refreshing newer content. Check condition reason and timestamps rather than treating every True/False value as healthy/unhealthy.

### MachineConfig: desired state versus safe capacity

MachineConfig changes reconcile through rendered configs to MCO-managed nodes. Inspect pool desired and observed rendered names, generation, conditions and separate counts for total, updated, ready, unavailable and degraded machines. A matching rendered name or updated count does not prove readiness or operand availability. Compare node current/desired annotations and state where present, and Node Ready independently. Missing annotations or a node outside the pool require owner confirmation; do not infer pool membership from a name or assume every node uses the same backend.

`spec.maxUnavailable` limits concurrent disruption in each pool and accounts for already unavailable nodes (including existing failures/cordons). The default is one; zero falls back to one rather than stopping updates. Separate pools can update concurrently, so it is not a cluster-global failure budget. Do not increase the control-plane disruption budget to accelerate a rollout. A paused pool stops further configuration convergence and may leave versions/configuration pending; it is not a universal stop or rollback mechanism. Changing pause or unavailable settings is outside this lab.

A MachineConfig change can trigger cordon/drain/reboot; supported node disruption policies can change actions for eligible files, systemd units and related settings (for example reload or restart without reboot). Verify the effective policy and change type; do not assume there is no disruption or that every change reboots. Never edit rendered configurations, node files or MCO state annotations by hand. PDBs guard voluntary eviction but do not guarantee workload recovery or quorum. For stateful workloads check replica placement, existing failures, rescheduling capacity, storage topology/attachment, lag and application SLOs. Use environment-specific stop thresholds and failure-domain headroom, not a universal timeout. See [Chapter 005](005-machine-api-machinesets-and-node-operations.md) for node maintenance.

## Read-only investigation (Bash templates)

Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target.

Use [Lab 011 — selected-field evidence pairs](../labs/011-olm-machineconfig-read-only-audit.md#selected-field-evidence-pairs) for precisely scoped checks. Inspect only applicable model resources, and authorize each named read or collection separately. A catalog can require a different namespace grant; the v1 resources, MCP and nodes are cluster-scoped. A denied or inconclusive check is an evidence gap; no privilege escalation. Avoid full CR YAML, embedded InstallPlan manifests, MachineConfig file contents and token-bearing logs. Selected output is not field-level RBAC.

## Diagnostic decision points

| Observation | Interpretation | Next safe check |
| --- | --- | --- |
| Subscription missing | Operator may not be OLM-managed or may live elsewhere | Confirm installation model and namespace |
| InstallPlan requires approval | Manual approval policy may intentionally block change | Obtain owner/change approval; do not approve during diagnosis |
| CSV Pending/Failed | Requirements, permissions, image retrieval or deployment may be blocking | Named CSV phase/reason; owner-approved event evidence |
| CatalogSource unhealthy | Catalog connectivity, image or pod issues | Check CatalogSource status and related pods |
| ClusterExtension retrying/blocked or stale status | Catalog resolution, install permissions or reconciliation may be blocking | Compare generation, installed bundle, desired constraints and catalog conditions |
| MCP Updating | Configuration rollout may be underway or blocked by existing unavailability | Check pause, unavailable budget, node conditions, workload capacity and approved window |
| MCP Degraded | Reconciliation or node configuration problem | Compare selected condition reasons and affected nodes; owner reviews details privately and uses [bounded log evidence](../labs/012-observability-read-only-evidence.md) when needed |

**Expected results:** Selected reads show applicable fields, or a documented `Forbidden` if RBAC is insufficient. Some clusters have no tenant add-on Subscriptions. Do not assume all healthy CSVs are `Succeeded` without checking the Operator's documented version-specific lifecycle.

## Production safety and change control

Read-only inspection is the default. Never approve InstallPlans, change Subscription channels, remove finalizers, delete CSVs, patch MachineConfigs/MCPs, pause pools, drain nodes, or restart Operators as an exploratory fix. A change requires the Operator/application owner, platform change owner, security review for installer privileges and catalog trust, DBRE review for stateful impact, compatibility matrix, approved maintenance window, backups and tested recovery plan. Stop expansion of the change if any agreed failure-domain, replication lag, quorum, availability or latency threshold is breached; do not improvise pause/reboot commands. **Rollback is not automatically supported** for Operator upgrades or node OS/config transitions; verify vendor-supported recovery rather than promising a downgrade. A failed cluster release update is not an Operator uninstall/reinstall procedure; supported update recovery is distinct from unsupported ordinary OCP version downgrade. etcd backup captures cluster objects and does not restore persistent volume contents or application database state. For PostgreSQL/Kafka/Redis Operators, check application quorum, PDBs, PVC topology and reconciliation behavior before any upgrade.

## Exercise and assessment

Complete [Lab 011](../labs/011-olm-machineconfig-read-only-audit.md), then use the [OLM/MCP triage runbook](../runbooks/olm-machineconfig-triage.md). Explain why a ClusterOperator is different from a CSV, and why a manual InstallPlan is not automatically an incident.

## References

- [OCP 4.22 Subscription API (localized navigation)](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/operatorhub_apis/subscription-operators-coreos-com-v1alpha1)
- [OCP 4.22 ClusterExtension API (localized navigation)](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/operatorhub_apis/clusterextension-olm-operatorframework-io-v1)
- [OCP 4.22 ClusterCatalog API (localized navigation)](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/operatorhub_apis/clustercatalog-olm-operatorframework-io-v1)
- [OCP 4.22 MachineConfigPool API (localized navigation)](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/machine_apis/machineconfigpool-machineconfiguration-openshift-io-v1)
- [OCP 4.22 Node disruption policies](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/machine_configuration/machine-config-node-disruption_machine-configs-configure)

- [Red Hat OCP 4.22 documentation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22)
- [OLM concepts and workflows](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/operators/understanding-operators)
- [Machine configuration](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/machine_configuration/machine-config-index)

- [OCP 4.22 OLM v1 extension architecture](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/extensions/architecture)
