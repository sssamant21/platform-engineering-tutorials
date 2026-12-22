# V24 — OpenShift 4.22 independent technical review matrix

**Initial date:** 2026-11-22. **Updated:** 2026-12-21. **Status:** Independent review explicitly deferred for educational publication only; not performed, still required for production use; prior scoped source/static and mock evidence is recorded in the [progress tracker](../PROGRESS-TRACKER.md). No real OCP cluster testing or production certification.

## Review scope and evidence discipline

All 18 chapters are drafted and have scoped source/static review; this matrix is a separate independent review assignment. Do **not** add duplicate chapters. Review the existing chapters and their labs/runbooks against the [Red Hat OpenShift 4.22 documentation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22) and actual platform configuration. For every reviewed command, record the exact 4.22 documentation section, file/line, reviewer, result, and whether a lab was actually executed. Documentation inspection is not equivalent to runtime verification.

Prioritize these risk-based review gates:

| Priority | Existing chapter(s) | Required independent reviewers | Evidence / stop condition |
| --- | --- | --- | --- |
| P0 | 014 — upgrades | Platform + app + DBRE | Supported update path and conditional risks, available failure-domain capacity, CVO/MCP gates, approved service SLO and recovery plan; stop for unsupported downgrade, blocked Operator, unsafe disruption or unverified recovery |
| P0 | 015 — etcd/application recovery | Platform + DBRE + storage + app | Exact z-stream artifact/release, topology and supported recovery prerequisites; separate application/PV/database backup, restore and measured RPO/RTO; stop for missing artifacts, lost quorum/fencing, unsupported recovery or unresolved consistency |
| P0 | 010 — RBAC/SCC | Platform security + application | Exact identities/verbs/scope, authorization and admission outcomes, audited access/credential handling; stop for privilege broadening or exposed secrets |
| P0 | 017 — stateful HA | DBRE + platform/storage + application | Actual engine role/quorum/fencing, failure domains, CSI attach, PDB and service/data acceptance; stop for unavailable replicas, unverified recovery or split-brain risk |
| P0 | 018 — governance/acceptance | Change authority + independent platform/security + app/DBRE | Decision rights, environment-specific SLO, audit delivery, evidence freshness and approval separation; stop for incomplete sign-off or undeclared risk |
| P1 | 003/005/011 — control plane, node/Machine lifecycle, OLM/MCP | Platform + storage + DBRE for affected workloads | Runtime and topology, Machine API applicability, safe rollout/drain/InstallPlan and capacity; stop for a mutation presented as read-only or unsupported node/config change |
| P1 | 008/009 — CSI and networking | Storage/network + platform + app/DBRE | Actual PV/PVC identity, driver/topology, Service/EndpointSlice/Route/DNS and policy evidence; stop for unsafe attach/disruption or insecure route change |
| P1 | 006/007 — workload lifecycle, quotas and tenancy | App + platform security | Approved disposable workload, SCC admission, quota scope and tenant isolation, expected failures and scoped cleanup; stop for wrong project/identity or unmanaged write |
| P1 | 004/012/013/016 — cluster health, observability, capacity and incidents | Platform/SRE + app/DBRE where affected | Reconciliation interpretation, fresh telemetry, actual demand and headroom, evidence and escalation; stop for missing/ambiguous evidence or automatic mutations |
| P2 | 001/002 — architecture, access and client prerequisites | Platform + security | Version/topology/identity and exact read permissions against approved inventory; stop for credential disclosure, TLS bypass or misleading healthy status |

All 18 chapter sets are covered. Assign one named primary independent reviewer and required specialist(s) for each row; retain the source SHA and resolved finding record. A row covering multiple chapters still requires per-chapter evidence. Use the operational sign-off roles in [Chapter 018](../chapters/018-enterprise-governance-and-production-acceptance.md), not a generic approval checkbox.

## Evidence record (one row per reviewed command)

| Chapter / file / line | 4.22 authoritative reference | Static syntax review | Isolated lab result and exit code | Security / change reviewer | Status |
| --- | --- | --- | --- | --- | --- |
| Pending | Pending | Not reviewed | Not executed | Not assigned | DRAFT |

Allowed statuses: **DRAFT**, **STATIC-REVIEWED**, **ISOLATED-LAB-TESTED**, **INDEPENDENTLY-APPROVED**. Never infer a later status from an earlier one.

## Safe read-only baseline (requires approved access)

Use the canonical [Lab 018 read-only audit](../labs/018-governance-production-acceptance-read-only-audit.md) for named ClusterVersion and independent ClusterOperator and MCP collection checks. First compare the approved exact context and HTTPS endpoint locally, then identify the expected principal and version. Execute each read only after its own matching authorization query returns exit 0 and exact `yes`. Do not print kubeconfig, tokens or sensitive output. Denials, errors and unavailable evidence are findings, not an instruction to escalate or evidence of health.

## Release gate

Before marking PR ready or merging (reviewers may inspect the draft now): (1) reconcile the PR branch with current `main` without changing `kubernetes/`; (2) run scope and offline tests on an actual clean checkout with recorded exit codes; (3) verify Markdown links and version-sensitive commands; (4) execute approved isolated OCP labs; (5) obtain independent platform/security sign-off. Keep PR draft until these gates and the [V01 publication-readiness register](V01-documentation-security-and-runtime-evidence-gates.md) are satisfied. **Never run disruptive etcd, MachineConfig, node or upgrade operations against production as part of tutorial validation.**
