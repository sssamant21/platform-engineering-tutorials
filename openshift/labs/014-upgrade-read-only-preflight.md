# Lab 014 — Read-only Upgrade Preflight and Go/No-Go

**Environment:** authorized isolated non-production OCP 4.22 cluster only. **No upgrade performed.** Time: 25–30 minutes. **Status:** Draft only.

## Preconditions
A least-privilege cluster reader with `get` on the named `clusterversion/version` object and `list` on ClusterOperators, MachineConfigPools and nodes; approved cluster identifier; compatible `oc`; ticket/reference; no secrets in evidence. If a check is forbidden, record the missing permission and ask a designated administrator to collect only that output. Do not grant cluster-admin for the lab.

## Procedure
1. Before any API-bearing query, complete the [local context, endpoint and identity gate](016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.
2. Check each authorization separately before making its corresponding read. The following are manual gates for Bash/PowerShell, not a script: run each check and then its paired read one at a time, only on exact `yes` with exit status 0. Check immediately with `echo $?` (Bash) or `$LASTEXITCODE` (PowerShell). Skip denied, malformed or failed checks; they are not authorization. A later read can still be denied.
   ```sh
   oc auth can-i get clusterversions.config.openshift.io/version
   oc get clusterversions.config.openshift.io version -o jsonpath='{"generation="}{.metadata.generation}{" observed="}{.status.observedGeneration}{" channel="}{.spec.channel}{" requested="}{.spec.desiredUpdate.version}{" requestedImage="}{.spec.desiredUpdate.image}{" target="}{.status.desired.version}{" targetImage="}{.status.desired.image}{"\n"}{range .status.history[*]}{"history "}{.version}{" "}{.image}{" "}{.state}{" verified="}{.verified}{" started="}{.startedTime}{" completed="}{.completionTime}{"\n"}{end}{range .status.conditions[*]}{"CVO "}{.type}{" "}{.status}{" "}{.reason}{" "}{.lastTransitionTime}{"\n"}{end}{range .status.availableUpdates[*]}{"recommended "}{.version}{" "}{.image}{"\n"}{end}{range .status.conditionalUpdates[*]}{"conditional "}{.release.version}{" "}{.release.image}{"\n"}{range .conditions[*]}{"  condition "}{.type}{" "}{.status}{" "}{.reason}{" "}{.lastTransitionTime}{"\n"}{end}{range .risks[*]}{"  risk "}{.name}{"\n"}{end}{end}'
   oc auth can-i list clusteroperators.config.openshift.io
   oc get clusteroperators.config.openshift.io -o jsonpath='{range .items[*]}{.metadata.name}{"\n"}{range .status.conditions[*]}{"  "}{.type}{" "}{.status}{" "}{.reason}{" "}{.lastTransitionTime}{"\n"}{end}{end}'
   oc auth can-i list machineconfigpools.machineconfiguration.openshift.io
   oc get machineconfigpools.machineconfiguration.openshift.io -o jsonpath='{range .items[*]}{.metadata.name}{" generation="}{.metadata.generation}{" observed="}{.status.observedGeneration}{" paused="}{.spec.paused}{" desired="}{.spec.configuration.name}{" current="}{.status.configuration.name}{" total="}{.status.machineCount}{" ready="}{.status.readyMachineCount}{" updated="}{.status.updatedMachineCount}{" degraded="}{.status.degradedMachineCount}{" unavailable="}{.status.unavailableMachineCount}{"\n"}{range .status.conditions[*]}{"  "}{.type}{" "}{.status}{" "}{.reason}{"\n"}{end}{end}'
   oc auth can-i list nodes
   oc get nodes -o jsonpath='{range .items[*]}{.metadata.name}{" kubelet="}{.status.nodeInfo.kubeletVersion}{" unschedulable="}{.spec.unschedulable}{"\n"}{range .status.conditions[*]}{"  "}{.type}{" "}{.status}{" "}{.reason}{"\n"}{end}{end}'
   ```
   The named-object `get` does not grant collection `list`. An unset requested update may be normal; distinguish optional fields from required decision evidence. Each JSONPath read selects individual fields, not raw objects; the API authorization still permits the resource read, not field-level access control. Use the report locally: release image locations, infrastructure identifiers and condition reasons can still be sensitive. Do not publish unredacted output. Empty/missing fields are unknown; explicit false and zero are meaningful. Do not treat an empty history or unavailable recommendation list as evidence of success. In PowerShell, verify native argument handling with the approved CLI; if JSONPath quoting fails, stop and request scoped evidence rather than replacing it with a raw JSON export. No command here needs write privileges.
3. Where authorized, compare the requested and reconciliation release version/image, current generation and **first** history row (newest attempted update). Preserve the version/image grouping for each conditional target; match an exact target to the recommended list rather than accepting a matching version string alone. The projection reports condition reasons and risk names, not messages or risk URLs. Have the authorized owner review the official risk details, condition messages and any accepted risk locally; record only sanitized conclusions. A history entry with `verified=false` or missing verification, a conflicting image, missing recommendation condition or incomplete risk evidence requires a hold. Verify the exact live path against Red Hat's update advice. Optional: an authorized platform collector may run only the read-only `oc adm upgrade recommend` invocation with the matching CLI and appropriate session/monitoring access. If its alert checks are skipped or fail, record incomplete risk evidence; never export bearer tokens or grant extra privilege. Console alternative: observe Administration → Cluster Settings without editing controls.
4. Compare MCP conditions and counts (including paused state and unavailable members), nodes and Operator state. For service evidence, use an approved namespace and individually gate reads below; never list every tenant's workloads just for the lab. Follow [Lab 013](013-capacity-pressure-read-only-audit.md) for scheduling/metrics and [Lab 008](008-persistent-storage-read-only-audit.md) for storage. For DB-native health/backup evidence use approved owner records, not credentials or ad hoc database operations.
   ```sh
   oc auth can-i list pods -n <project>
   oc get pods -n <project> -o custom-columns='NAME:.metadata.name,NODE:.spec.nodeName,PHASE:.status.phase,READY:.status.containerStatuses[*].ready,RESTARTS:.status.containerStatuses[*].restartCount'
   oc auth can-i list poddisruptionbudgets.policy -n <project>
   oc get poddisruptionbudgets.policy -n <project> -o custom-columns='NAME:.metadata.name,GEN:.metadata.generation,OBSERVED:.status.observedGeneration,ALLOWED:.status.disruptionsAllowed,HEALTHY:.status.currentHealthy,DESIRED:.status.desiredHealthy,EXPECTED:.status.expectedPods'
   oc auth can-i list events.events.k8s.io -n <project>
   oc get events.events.k8s.io -n <project> -o custom-columns='OBJECT:.regarding.uid,EVENT:.eventTime,LAST:.series.lastObservedTime,LEGACY_LAST:.deprecatedLastTimestamp,REASON:.reason,TYPE:.type'
   ```
   Substitute approved project names before running individual commands. PDB counts are usable only when observed and current generations agree; a positive disruption allowance is not a database quorum guarantee. Pod Ready/restart and event reason projections are starting points; compare actual service SLIs, not phase alone. Event timestamps may be absent and events expire; do not infer ordering from creation time. No channel changes, update-request commands, MHC/MCP changes, node drains, restarts, restores or other mutations.
5. Complete the decision sheet below; report **NO-GO** for stale/partial state, unresolved graph/preconditions/conditional risks, degraded or unexplained progressing Operators, unhealthy or unexpectedly paused MCP, insufficient headroom, unverified independent platform and database backup/recovery evidence, or absent approvals.

## Example interpretation (illustrative, not observed)
| Observation | Meaning | Decision |
| --- | --- | --- |
| `Available=True, Progressing=False, Degraded=False` | Typical healthy Operator conditions | Continue preflight, not automatic GO |
| `Progressing=True` | Reconciliation in progress | Investigate before planning change |
| `Degraded=True` | Operator reports degradation | NO-GO; escalate |
| `Forbidden` | Reader lacks access | Record gap; request authorized collector |
| No candidate update | No verified update target from API; check channel/retrieval state | NO-GO until path verified |
| History `Partial`, or observedGeneration differs | In-progress/failed or stale reconciliation evidence | NO-GO; diagnose with platform |
| Conditional target `Recommended=False` or `Unknown` | Known risk or unresolved assessment | NO-GO until supported-path/risk review and approvals |
| MCP total 3, ready 2, updated 2, unavailable 1 | One node is not yet in the accepted ready/updated baseline | Hold; correlate MCO and node evidence |
| Matching version but different image or verified=false | Release identity/trust is unresolved | Hold; platform/security and Support review |
| Latest history Completed and every pool green but app latency breaches SLO | Platform transition does not prove app health | Hold closure; app/DBRE investigation |
| Backup exists but release match or restore rehearsal unknown | Recovery not demonstrated; etcd is not database recovery | NO-GO; platform/DBRE sign-off pending |

## Evidence worksheet
Record UTC time, sanitized cluster identifier, OCP version, topology, active context (sanitized), exact commands, actual outputs (redacted), identity scope and permission failures, observed generation/history and verification, intended/reconciled/history image digest comparison, risk names and verified risk decision, CVO conditions, Operator/MCP exceptions and pool counts, target support source and retrieval timestamp, risk/acknowledgment review, baseline SLOs and thresholds, MHC/pool control plan, platform backup version/pair/restore evidence reference, separate application/database RPO/RTO and recovery-test evidence, security/app/DBRE/platform/change approvals, change ID, GO/NO-GO rationale and reviewer. **Never store credentials, full kubeconfig, token-bearing URLs or raw Secrets.**

## Acceptance
Documentation exercise: classify at least one healthy and one degraded/forbidden scenario plus the conditional-risk and incomplete-recovery examples. Explain why a normal downgrade is unsupported, and why an etcd snapshot does not restore application data. Runtime validation: separately record actual command results from a permitted isolated cluster. Independent review and production approval are separate gates.

See [Chapter 014](../chapters/014-upgrade-planning-gates-and-post-checks.md) and [upgrade triage](../runbooks/upgrade-cvo-mcp-triage.md).


References: [OCP 4.22 update preparation](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/updating_clusters/preparing-to-update-a-cluster) · [OCP 4.22 ClusterVersion API](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/config_apis/clusterversion-config-openshift-io-v1) · [OCP 4.22 update procedure](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/updating_clusters/performing-a-cluster-update).
