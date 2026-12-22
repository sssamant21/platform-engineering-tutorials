# Lab 011 — Read-only OLM and MachineConfig Audit

**Duration:** 25–30 minutes. **Environment:** approved isolated non-production OCP 4.22 cluster and read-only account. **Execution status:** NOT RUN.

## Preconditions

Record the approved cluster identifier, OCP version, timestamp and account role in a private evidence system; do not commit identity tokens. Before any API-bearing query, complete the [local context, endpoint and identity gate](016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

## Procedure

1. After the target gate, use only the named ClusterVersion pair in [Lab 014 step 2](014-upgrade-read-only-preflight.md#procedure) and the relevant [Lab 016 named Operator evidence](016-incident-read-only-triage.md#platform-and-compute-follow-up) for the platform release and affected Operator conditions. Collection inventory is optional only when separately needed and authorized; use Lab 014 selected fields rather than default output.
2. Obtain the approved names from the Operator owner and change inventory, not arbitrary guesses. Determine v0 or v1. For classic OLM, first inspect the named Subscription; resolve the exact CSV(s), InstallPlan and catalog name/namespace from its fields; if the plan reference namespace is omitted, confirm the actual namespace with the owner. If list discovery is required, authorize the exact collection in the relevant namespace separately; do not broaden permissions merely to complete this exercise.
3. For v1, inspect the named extension and catalog identified by the installer owner. Do not assume the catalog is uniquely determined by the package name or expect a v0 approval object.
4. For MCO, obtain the approved pool and a relevant MCO-managed node from the platform owner. Confirm pool membership independently; do not equate a node's role label to actual selected pool membership.

## Selected-field evidence pairs

Run each permission check separately and its following query only on exact yes and exit 0. These are Bash templates, not a paste-and-run script. Replace all angle-bracket placeholders with independently approved names. The cluster-scoped entries have no namespace flags. A missing optional field is not zero, false or proof of failure. Use the applicable pairs only; if denied or inconclusive, record the gap. Condition records preserve type/status/reason together without collecting raw messages; owners may obtain narrowly scoped sanitized messages through separate approved reads. No PowerShell native argument execution is verified for these templates.

```bash
oc auth can-i get subscriptions.operators.coreos.com/<subscription-name> -n <operator-namespace>
oc get subscriptions.operators.coreos.com <subscription-name> -n <operator-namespace> -o 'jsonpath=PACKAGE={.spec.name} CHANNEL={.spec.channel} APPROVAL={.spec.installPlanApproval} CURRENT={.status.currentCSV} INSTALLED={.status.installedCSV} PLAN={.status.installPlanRef.name} PLAN_NS={.status.installPlanRef.namespace} CATALOG={.spec.source} CATALOG_NS={.spec.sourceNamespace}{"\n"}{range .status.conditions[*]}TYPE={.type} STATUS={.status} REASON={.reason}{"\n"}{end}'

oc auth can-i get clusterserviceversions.operators.coreos.com/<csv-name> -n <operator-namespace>
oc get clusterserviceversions.operators.coreos.com <csv-name> -n <operator-namespace> -o 'jsonpath=VERSION={.spec.version} PHASE={.status.phase} REASON={.status.reason} TARGETS={.metadata.annotations.olm\.targetNamespaces}{"\n"}'

oc auth can-i get installplans.operators.coreos.com/<installplan-name> -n <plan-namespace>
oc get installplans.operators.coreos.com <installplan-name> -n <plan-namespace> -o 'jsonpath=APPROVAL={.spec.approval} APPROVED={.spec.approved} CSV_NAMES={.spec.clusterServiceVersionNames} PHASE={.status.phase}{"\n"}{range .status.conditions[*]}TYPE={.type} STATUS={.status} REASON={.reason}{"\n"}{end}'

oc auth can-i get catalogsources.operators.coreos.com/<catalog-source-name> -n <catalog-namespace>
oc get catalogsources.operators.coreos.com <catalog-source-name> -n <catalog-namespace> -o 'jsonpath=CONNECTION={.status.connectionState.lastObservedState}{"\n"}'

oc auth can-i get clusterextensions.olm.operatorframework.io/<extension-name>
oc get clusterextensions.olm.operatorframework.io <extension-name> -o 'jsonpath=GEN={.metadata.generation} TARGET_NS={.spec.namespace} INSTALLER={.spec.serviceAccount.name} SOURCE_TYPE={.spec.source.sourceType} PACKAGE={.spec.source.catalog.packageName} CHANNELS={.spec.source.catalog.channels} VERSION_INTENT={.spec.source.catalog.version} UPGRADE_POLICY={.spec.source.catalog.upgradeConstraintPolicy} INSTALLED={.status.install.bundle.version}{"\n"}{range .status.conditions[*]}TYPE={.type} STATUS={.status} REASON={.reason} OBSERVED={.observedGeneration}{"\n"}{end}'

oc auth can-i get clustercatalogs.olm.operatorframework.io/<cluster-catalog-name>
oc get clustercatalogs.olm.operatorframework.io <cluster-catalog-name> -o 'jsonpath=GEN={.metadata.generation} AVAILABILITY={.spec.availabilityMode}{"\n"}{range .status.conditions[*]}TYPE={.type} STATUS={.status} REASON={.reason} OBSERVED={.observedGeneration}{"\n"}{end}'

oc auth can-i get machineconfigpools.machineconfiguration.openshift.io/<pool-name>
oc get machineconfigpools.machineconfiguration.openshift.io <pool-name> -o 'jsonpath=GEN={.metadata.generation} OBSERVED={.status.observedGeneration} PAUSED={.spec.paused} MAX_UNAVAILABLE={.spec.maxUnavailable} DESIRED={.spec.configuration.name} OBSERVED_CONFIG={.status.configuration.name} TOTAL={.status.machineCount} UPDATED={.status.updatedMachineCount} READY={.status.readyMachineCount} UNAVAILABLE={.status.unavailableMachineCount} DEGRADED={.status.degradedMachineCount}{"\n"}{range .status.conditions[*]}TYPE={.type} STATUS={.status} REASON={.reason}{"\n"}{end}'

oc auth can-i get nodes/<node-name>
oc get nodes <node-name> -o 'jsonpath=CURRENT={.metadata.annotations.machineconfiguration\.openshift\.io/currentConfig} DESIRED={.metadata.annotations.machineconfiguration\.openshift\.io/desiredConfig} MCO_STATE={.metadata.annotations.machineconfiguration\.openshift\.io/state} UNSCHEDULABLE={.spec.unschedulable}{"\n"}{range .status.conditions[*]}TYPE={.type} STATUS={.status} REASON={.reason}{"\n"}{end}'
```

## Expected observations (illustrative, not actual output)

- Classic OLM: CURRENT differs from INSTALLED, APPROVAL=Manual, APPROVED=false with a waiting approval phase can indicate an intentionally waiting upgrade. Confirm plan targets/dependencies and owner authorization, never approve in this exercise. CatalogSources may be in an independently authorized catalog namespace; a connection state READY does not prove a package or bundle is resolvable.
- A v1 extension reporting Installed=True/Succeeded for an older observed condition generation is not proof of convergence to the current desired version. A serving catalog may be retrying refresh; use both conditions, not just the serving state. Match desired version constraints and observed bundle and verify application/operand health with the owner. An omitted upgrade policy defaults to CatalogProvided; SelfCertified is an exceptional constraint bypass, not a safe upgrade or downgrade path.
- An MCP with TOTAL=5, UPDATED=4, READY=4, UNAVAILABLE=1 and MAX_UNAVAILABLE=1 may already have exhausted its concurrent disruption budget. The unavailable node need not be the node currently updating. Do not increase maxUnavailable, override PDBs or assume enough capacity for another node failure. Compare generation and desired/observed configuration with individual node annotations and Ready; counts can overlap and missing fields do not prove health.
- Forbidden, NotFound, an unavailable API and an authorized empty inventory are distinct findings. None is approval to add privileges, force a rollout or change management model.

## Evidence worksheet

| Check | Expected observation | Actual result |
| --- | --- | --- |
| Cluster identity/version | Approved target and version identified | Not run |
| Cluster Operators | Conditions visible or RBAC denial recorded | Not run |
| Classic OLM | Desired vs installed CSV, catalog namespace and plan reference (if applicable) | Not run |
| InstallPlan approval | Strategy, approved flag, phase and target CSVs (if applicable) | Not run |
| OLM v1 (if applicable) | Version intent, observed bundle, condition generations and catalog availability | Not run |
| MCP and node | Desired/observed config, generation, counts, conditions, budget and actual node readiness | Not run |
| Workload health/SLO and owner | Environment-specific targets, agreed threshold and evidence owner | Not run |
| Safety | No modifications, secrets or production disruption | Not run |

## Failure scenarios (interpretation only)

- `Forbidden`: request least-privilege read role; do not elevate yourself.
- `No resources found`: check namespace and installation model, not an automatic outage.
- CSV not Succeeded: inspect conditions and events, do not delete/reinstall.
- MCP Degraded: capture condition details and escalate to platform on-call; do not modify pool.

**Pass criteria:** evidence of correct resource relationships, safe failure interpretation, and no mutations. **Not certified:** runtime execution, independent review and production acceptance pending.
