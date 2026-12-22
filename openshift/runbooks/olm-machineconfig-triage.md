# Runbook — OLM Add-on Operator and MachineConfigPool Triage

**Status:** Draft, not production-certified. **Owner:** Platform Engineering on-call; involve Operator owner, DBRE and application team for stateful services.

## Trigger and severity

Trigger on CSV Failed/Pending, Subscription/InstallPlan stall, unhealthy CatalogSource, blocked or persistently retrying ClusterExtension/ClusterCatalog, or MCP Degraded/Updating beyond an approved window. Assess user-facing impact separately from condition state; escalate immediately for unavailable critical workloads or multiple NotReady nodes.

Run commands individually after confirming the approved API endpoint, current identity and target against inventory. Require `oc auth can-i` exit 0 and exact `yes` for every matching read: `list` for collections, `get resource/name` for named objects, and independent checks for extra namespaces or subresources. A `describe` may attempt additional related-object/event reads. Denied or inconclusive checks are evidence gaps; skip them. See [Chapter 001 authorization pattern](../chapters/001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access). Prefer the affected Operator namespace; all-namespace inventory is a separate permission decision.

## Initial read-only checks

Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Production incident reads require separate approval. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

For release and platform Operator evidence, follow [Lab 011 preflight](../labs/011-olm-machineconfig-read-only-audit.md#procedure) with named checks. Use the [Lab 011 selected-field evidence pairs](../labs/011-olm-machineconfig-read-only-audit.md#selected-field-evidence-pairs) for named Subscription, CSV, InstallPlan, catalog, ClusterExtension, MCP and node evidence. Use only applicable model and independently approved scope; the catalog may be in a different namespace. The lab has no executable mutation. If the named query fails, record exact exit/status and request the appropriate owner to collect sanitized evidence instead of widening access.

## Branching diagnosis

**Classic OLM (v0):** compare desired currentCSV to installedCSV, the referenced plan's approval/phase/targets and catalog connectivity. Use the exact plan reference rather than the most recent-looking name. An intentional manual wait is not an outage; an approved failed plan requires dependency/API, image and permission evidence. Confirm OperatorGroup target scope and installer security boundaries. A Succeeded CSV or Complete plan does not prove operand readiness.

**OLM v1:** compare version intent, observed bundle and each condition generation. Installed and Progressing are independent; catalog Serving and Progressing can both be True. Retrying may be transient; Blocked or a condition stale against current spec needs scoped owner investigation. No classic InstallPlan exists for this lifecycle model. Do not force catalog priorities, version constraints or upgrade edges, including a SelfCertified constraint bypass. Installer privilege changes require security review.

**MCP:** compare desired/current config, observed generation, paused state, maxUnavailable, conditions and all counts. Existing unavailable nodes consume the pool's disruption budget and separate pools can advance simultaneously. Verify individual node's config/state/Ready and schedulability, effective node disruption policy, storage and workload recovery capacity. A degraded pool can reflect configuration drift, blocked drain or daemon failure; a matching rendered name or Updated count is not sufficient to close the incident. No manual edited node files or MCO annotations.

## Safeguards, escalation and recovery

Never approve an InstallPlan, edit a Subscription, delete a CSV, force a ClusterExtension change, alter catalog priority/source, change MCP pause state, apply MachineConfig, reboot/drain nodes, or force a rollout without approved change and impact analysis. Preserve workload quorum, storage attachment and PDB protections. Each environment needs explicit stop conditions for unexpected unavailability, capacity/replication loss and SLO breach, agreed with platform, application and DBRE; an elapsed time or healthy pool alone is not enough. Involve security for SCC/RBAC requirements, network team for registry/catalog connectivity, and DBRE for stateful operands. Rollback of Operator upgrades and node configuration is version- and vendor-dependent; obtain a documented supported plan before change. Changing a channel or version constraint is not a supported downgrade guarantee. Supported cluster update recovery is distinct from unsupported ordinary version downgrade; etcd protection is not application/database backup. Validate independent restore/failover evidence before a stateful change. For critical impact, follow incident command and approved recovery procedure rather than improvising.

## Closeout evidence

Record sanitized cluster/version, affected Operator/namespace or MCP, conditions and timeline, application impact, change correlation, owner decisions, recovery action, and post-checks. Verify the original alert clears and application health is independently restored. No live execution has been performed for this draft.

References: [Red Hat OCP 4.22 Operators](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/operators/understanding-operators), [Machine configuration](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/machine_configuration/machine-config-index).
