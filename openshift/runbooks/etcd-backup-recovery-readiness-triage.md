# Runbook — etcd Backup and Recovery Readiness Triage

**Status:** Draft / not production-approved. **Scope:** Assessment and escalation only; no restore commands.

## Trigger
Backup freshness alert, missing backup attestation, API/control-plane outage, suspected etcd quorum loss, or application recovery gap.

## Safe first response
1. Declare incident severity per local policy and establish incident commander. Confirm cluster alias, exact OCP version, topology, and authorized context; never expose tokens. Before any network-bearing `oc` command (including `whoami`), use local context/endpoint inspection to compare the active kubeconfig's API server against the independently approved HTTPS endpoint. Stop on mismatch, empty value, or failed lookup; do not derive the expected value from the same kubeconfig. Verify trusted TLS configuration and approved identity through the established incident-access process. Use a stable dedicated kubeconfig; do not switch contexts during the incident workflow. Follow the [Lab 015 endpoint guard](../labs/015-recovery-read-only-readiness-audit.md) for guarded Bash/PowerShell examples; its isolated-cluster authorization does not extend to production.
2. If the API is reachable, perform the least-privilege preflight below and run **only** reads individually authorized as `yes`. Do not substitute `get` for `list`: named `clusterversion/version` requires `get`, while ClusterOperator, node and MachineConfigPool collections require `list`; named Infrastructure/cluster requires `get`. For control-plane nodes, the label selector does not reduce the cluster-scoped `list nodes` permission requirement. If API access is unavailable, use approved out-of-band monitoring and provider escalation; do not attempt recovery by guessing commands.

   **Linux/macOS and PowerShell (only after the independent local endpoint guard succeeds):**

   ```bash
   oc whoami
   oc config current-context
   oc auth can-i get clusterversions.config.openshift.io/version
   oc auth can-i list clusteroperators.config.openshift.io
   oc auth can-i list nodes
   oc auth can-i list machineconfigpools.machineconfiguration.openshift.io
   oc auth can-i get infrastructures.config.openshift.io/cluster
   # Execute each read only after its matching check returns yes:
   oc get clusterversion version
   oc get clusteroperators
   oc get nodes -l node-role.kubernetes.io/master
   oc get machineconfigpools
   oc get infrastructure cluster
   ```

   The same individual `oc` invocations are applicable in PowerShell; use the lab's PowerShell preflight rather than running Bash-specific syntax.

   These are **manual gates, not an automatically gated script**: do not copy/paste the entire block blindly. Each `can-i` command must exit successfully and return exactly `yes` before its matching read; `no`, `Forbidden`, missing authentication, or an indeterminate error means **skip that read**, preserve sanitized error text and request access through the designated cluster owner. Record each skipped/failed check as an evidence gap, not as healthy. `oc get` may itself fail even after `can-i yes`; escalate that failure and never report a successful audit. Never switch to a privileged context solely to complete triage. `oc whoami` and context output can identify personnel or infrastructure; sanitize evidence before sharing.
3. Request backup-owner attestation (no raw artifacts): exact release match, snapshot and static-resource pairing, freshness and supported mechanism, integrity/retrieval checks, independent encrypted destination and key/archive separation, last timed restore rehearsal. Confirm a separate application/PV/database recoverable point and dependencies with DBRE/application owners. Never treat an in-cluster copy or backup job success alone as proof of recoverability.
4. Classify impact and recovery path before action:

   | Evidence | Supported direction (planning/escalation only) |
   | --- | --- |
   | API unreachable or TLS/auth failures, quorum unknown | Verify endpoint/trust, approved out-of-band monitoring, provider/Platform escalation; no restore assumption. |
   | One etcd member unhealthy, quorum intact | Support-guided member recovery/replacement for the exact installation/machine-set topology; no speculative full restore. |
   | Confirmed unrecoverable quorum loss/critical API-state deletion | Incident command, Red Hat/provider Support, release-matched verified backup pair and applicable topology-specific last-resort procedure. |
   | Failed cluster update | Supported blocker diagnosis/forward recovery; not a version downgrade. Consider etcd restoration only for catastrophic unrecoverable failure under Support guidance. |
   | PV or DB failure while control plane healthy | Storage/application-native recovery with DBRE/data owner; no etcd restore. |

5. Record platform and per-service RPO/RTO, verified recoverable points, potential API change loss and database transaction loss, restoration and validation duration. Apply approved environment-specific thresholds for backup age, evidence gaps, API availability, DB quorum/replica lag and application SLO burn; missing or stale telemetry is not healthy. See the example in [Chapter 015](../chapters/015-etcd-backup-platform-and-application-recovery.md).

## Escalation and authorization
- **Platform SRE/cluster owner:** control-plane diagnosis and approved supported recovery plan.
- **Red Hat/provider support:** unsupported or uncertain topology, quorum-loss recovery, or ambiguous version-specific procedure.
- **Security/backup owner:** artifact encryption, restricted access, chain of custody, retention.
- **DBRE/application/data owner:** WAL/log/PVC restore sequence, consistency checks, transaction/data-loss sign-off.
- **Incident commander/change manager:** business impact, maintenance window, go/no-go, rollback limitations, communications.

## Stop / no-go conditions
Unknown cluster identity, missing or unverified snapshot/static-resource pair, uncertain release compatibility, absent approvals, no data-loss estimate, unprotected credentials, or unresolved application recovery dependency. Recovery is a high-risk state-changing procedure; never infer it is reversible. An in-place OCP version downgrade is unsupported; resolve failed updates with supported recovery guidance and Red Hat Support. A destructive last-resort etcd restore requires matching z-stream artifacts, support for the exact topology, protection from divergent control-plane state and separately authorized data-reconciliation steps. It does not restore PV/DB bytes. Use the installed-version procedure only after approval and a separate authorized execution plan. Do not enable preview backup feature gates or improvise quorum/member actions in this runbook.

## Post-recovery acceptance (for separately authorized exercise)
Check API/etcd health, CVO/ClusterOperators, nodes/MCPs, storage and volume ownership/attachment, networking/routes, RBAC/certificate trust and monitoring. Application owners verify functional transactions, latency/errors and dependency health; DBRE confirms DB-native consistency, replication and accepted recoverable point before traffic reopens. Security verifies access and backup custody; incident authority signs off actual recovery duration, estimated/validated loss and deviations from approved RPO/RTO. A successful API response alone is insufficient. Escalate on unresolved drift or data inconsistency rather than declaring recovery complete.

[Chapter](../chapters/015-etcd-backup-platform-and-application-recovery.md) · [Read-only lab](../labs/015-recovery-read-only-readiness-audit.md) · [OCP 4.22 control-plane backup and restore](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/backup_and_restore/control-plane-backup-and-restore) · [OCP 4.22 etcd member recovery](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/etcd/backing-up-and-restoring-etcd-data) · [OCP 4.22 update preparation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/updating_clusters/preparing-to-update-a-cluster)
