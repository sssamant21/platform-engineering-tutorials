# V03 — High-Risk OpenShift Administration Change Review Matrix

**Baseline:** Red Hat OpenShift Container Platform 4.22 (verify against the actual installed minor and patch release before any change). **Scope:** chapters 005, 008, 010, 011, 014, 015 and 017, associated labs/runbooks. **Status:** documentation review checklist only; not executed, approved or production-certified.

## Mandatory evidence for each proposed state-changing exercise

Record the change ticket, cluster identity (sanitized), OCP version, platform topology (managed/self-managed, cloud/bare metal), affected namespaces, data criticality, named owner, authorized operator, maintenance window, backup/restore evidence, preflight snapshot of health, expected effects, rollback decision point and independent approvers. Do not paste kubeconfigs, bearer tokens, Secret data, customer records or unsanitized support bundles into evidence.

Read-only access is the default for tutorials. Any create, patch, delete, drain, upgrade, restore, scale or permission change must be **separated from the diagnostic workflow** and clearly marked **approval-only**. Never interpret a successful `oc auth can-i` as authorization from change management.

| Topic | Read-only baseline to collect (RBAC permitting) | Approval-only action and risk | Required decision gate |
| --- | --- | --- | --- |
| CVO / upgrade (014) | [Lab 014 selected upgrade evidence](../labs/014-upgrade-read-only-preflight.md#procedure) | Upgrade changes control plane and operators; downgrade is **not** a routine rollback | Supported upgrade graph, release notes, backup, operator compatibility, outage budget and vendor escalation |
| etcd recovery (015) | [Recovery runbook selected evidence and owner backup inventory](../runbooks/etcd-backup-recovery-readiness-triage.md#safe-first-response); no archive contents | Restore can replace cluster state and invalidate newer writes | Incident commander, platform owner, recovery point/time objectives, tested restore procedure for exact topology and independent approval |
| MachineConfig / nodes (005) | [Lab 016 named MCP/node evidence](../labs/016-incident-read-only-triage.md#platform-and-compute-follow-up) | MCP changes and drains can restart nodes or disrupt quorum | Capacity, PodDisruptionBudgets, workload placement, canary, stop thresholds and maintenance approval |
| OLM / operators (011) | [Lab 011 named lifecycle evidence](../labs/011-olm-machineconfig-read-only-audit.md#selected-field-evidence-pairs) | InstallPlan approval or operator changes can affect controllers and CRDs | Channel/version compatibility, CRD impact, supported rollback plan and owner approval |
| Storage / stateful HA (008, 017) | [Lab 008 scoped storage evidence](../labs/008-persistent-storage-read-only-audit.md) and [Lab 017 stateful evidence](../labs/017-stateful-ha-read-only-audit.md) | PVC deletion, storage migration and failover can cause irreversible data loss or split brain | Storage and DBRE owners, application-consistent backup, fencing and single-writer proof, restore test |
| RBAC / SCC (010) | [Lab 010 selected access and binding evidence](../labs/010-security-rbac-scc-read-only-audit.md#selected-field-evidence-pairs) | Role, ClusterRoleBinding or SCC changes can grant privilege | Security review, least privilege, affected service accounts, expiry and access recertification |

These linked procedures are **observation only**; use their independent target and per-read authorization gates. Prefer named or approved project scope; cluster-wide inventory is a separate access decision, may expose infrastructure metadata and is not a default. Record denied or failed checks as evidence gaps, sanitize output, and request owner evidence rather than elevating privileges.

## Stop and escalation conditions

Stop immediately if cluster version/topology is unknown, CVO or critical Cluster Operators are degraded, a backup cannot be verified, quorum/fencing is uncertain, an unexpected permission is required, or the proposed recovery depends on an untested downgrade. Escalate to the platform incident commander; involve DBRE for stateful data and security for access changes. Preserve sanitized timestamps, symptoms and command exit status.

## Validation status and release-specific sources

- **Drafted:** review matrix and safety gates.
- **Not completed:** OCP 4.22 command-by-command documentation comparison, isolated lab execution, negative-case evidence, independent reviewer signatures, production approval.
- Authoritative baseline to consult for each procedure: [Red Hat OpenShift 4.22 documentation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22), particularly Updating clusters, Backup and restore, Machine configuration, Operators, Authentication and authorization, and Storage.
- Confirm the actual cluster version and platform-specific vendor guidance before approving any state-changing command. This matrix is not a substitute for an executable recovery runbook.

Related: [V01 gates](V01-documentation-security-and-runtime-evidence-gates.md), [progress tracker](../PROGRESS-TRACKER.md).
