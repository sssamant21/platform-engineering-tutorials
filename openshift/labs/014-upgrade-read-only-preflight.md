# Lab 014 — Read-only Upgrade Preflight and Go/No-Go

**Environment:** authorized isolated non-production OCP 4.22 cluster only. **No upgrade performed.** Time: 25–30 minutes. **Status:** Draft only.

## Preconditions
A least-privilege cluster reader with `get` on the named `clusterversion/version` object and `list` on ClusterOperators, MachineConfigPools and nodes; approved cluster identifier; compatible `oc`; ticket/reference; no secrets in evidence. If a check is forbidden, record the missing permission and ask a designated administrator to collect only that output. Do not grant cluster-admin for the lab.

## Procedure
1. Before any API-bearing query, complete the [local context, endpoint and identity gate](016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.
2. Check each authorization separately before making its corresponding read. The following are manual gates for Bash/PowerShell, not a script: run each check and then its paired read one at a time, only on exact `yes` with exit status 0. Check immediately with `echo $?` (Bash) or `$LASTEXITCODE` (PowerShell). Skip denied, malformed or failed checks; they are not authorization. A later read can still be denied.
   ```sh
   oc auth can-i get clusterversions.config.openshift.io/version
   oc get clusterversions.config.openshift.io version -o json
   oc auth can-i list clusteroperators.config.openshift.io
   oc get clusteroperators.config.openshift.io
   oc auth can-i list machineconfigpools.machineconfiguration.openshift.io
   oc get machineconfigpools.machineconfiguration.openshift.io -o custom-columns='NAME:.metadata.name,PAUSED:.spec.paused,TOTAL:.status.machineCount,READY:.status.readyMachineCount,UPDATED:.status.updatedMachineCount,DEGRADED:.status.degradedMachineCount,UNAVAILABLE:.status.unavailableMachineCount'
   oc get machineconfigpools.machineconfiguration.openshift.io
   oc auth can-i list nodes
   oc get nodes
   ```
   The named-object `get` check is **not** a substitute for collection `list`. The single MCP list gate covers both adjacent MCP collection reads; run each individually and recheck if scope/identity changes. In the custom columns, UPDATED/DEGRADED are numeric counts, not condition booleans; the default table exposes rollout conditions. Absent fields are unknown, not zero. A `no` response or `Forbidden` means skip that read, record the gap and request an authorized collector; do not elevate privileges. On some clusters, `oc auth can-i` may itself be denied due to SelfSubjectAccessReview restrictions: stop and escalate. ClusterVersion JSON can contain internal URLs and configuration details; inspect locally and redact before sharing or committing evidence. For PowerShell, run the same individual commands directly; avoid shell-specific `&&` chaining.
3. Where authorized, compare desired version, newest history state and generation; inspect `availableUpdates`, conditional `release`/`Recommended` conditions, CVO failures/progress and `Upgradeable` reasons. Verify the exact live path against Red Hat's update advice. Optional: an authorized platform collector may run only the read-only `oc adm upgrade recommend` invocation with the matching CLI and appropriate session/monitoring access. If its alert checks are skipped or fail, record incomplete risk evidence; never export bearer tokens or grant extra privilege. Console alternative: observe Administration → Cluster Settings without editing controls.
4. Compare MCP conditions and counts (including paused state and unavailable members), nodes and Operator state. For service evidence, use an approved namespace and individually gate reads below; never list every tenant's workloads just for the lab. Follow [Lab 013](013-capacity-pressure-read-only-audit.md) for scheduling/metrics and [Lab 008](008-persistent-storage-read-only-audit.md) for storage. For DB-native health/backup evidence use approved owner records, not credentials or ad hoc database operations.
   ```sh
   oc auth can-i list pods -n <project>
   oc get pods -n <project> -o wide
   oc auth can-i list poddisruptionbudgets.policy -n <project>
   oc get poddisruptionbudgets.policy -n <project>
   oc auth can-i list events -n <project>
   oc get events -n <project> --sort-by=.metadata.creationTimestamp
   ```
   Substitute approved project names before running individual commands. No channel changes, update-request commands, MHC/MCP changes, node drains, restarts, restores or other mutations.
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
| Latest history Completed and every pool green but app latency breaches SLO | Platform transition does not prove app health | Hold closure; app/DBRE investigation |
| Backup exists but release match or restore rehearsal unknown | Recovery not demonstrated; etcd is not database recovery | NO-GO; platform/DBRE sign-off pending |

## Evidence worksheet
Record UTC time, sanitized cluster identifier, OCP version, topology, active context (sanitized), exact commands, actual outputs (redacted), identity scope and permission failures, observed generation/history, CVO conditions, Operator/MCP exceptions and pool counts, target support source and retrieval timestamp, risk/acknowledgment review, baseline SLOs and thresholds, MHC/pool control plan, platform backup version/pair/restore evidence reference, separate application/database RPO/RTO and recovery-test evidence, security/app/DBRE/platform/change approvals, change ID, GO/NO-GO rationale and reviewer. **Never store credentials, full kubeconfig, token-bearing URLs or raw Secrets.**

## Acceptance
Documentation exercise: classify at least one healthy and one degraded/forbidden scenario plus the conditional-risk and incomplete-recovery examples. Explain why a normal downgrade is unsupported, and why an etcd snapshot does not restore application data. Runtime validation: separately record actual command results from a permitted isolated cluster. Independent review and production approval are separate gates.

See [Chapter 014](../chapters/014-upgrade-planning-gates-and-post-checks.md) and [upgrade triage](../runbooks/upgrade-cvo-mcp-triage.md).


References: [OCP 4.22 update preparation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/updating_clusters/preparing-to-update-a-cluster) · [OCP 4.22 ClusterVersion API](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/config_apis/clusterversion-config-openshift-io-v1) · [OCP 4.22 update procedure](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/updating_clusters/performing-a-cluster-update).
