# Red Hat OpenShift Container Platform (OCP) Administration

**Author and Maintainer — Surendra Samant**

[Copyright and licensing](../COPYRIGHT.md)

**Enterprise Learning Path for Platform Engineers, SREs and DBREs**

A dedicated, hands-on OpenShift administration track alongside [Kubernetes Administration](../kubernetes/README.md). Kubernetes concepts are prerequisites; these lessons focus on Red Hat OpenShift operational differences and production administration.

- **Scope:** OpenShift Container Platform 4.x, with Red Hat OCP 4.22 documentation as the initial reference baseline.
- **Format:** 18 chapters, designed for approximately 60 minutes each, with lab work, diagnostics, and evidence.
- **Audience:** Beginner-to-advanced platform administrators, SREs, and DBREs supporting stateful workloads.
- **Policy:** No commands are certified for the reader's production cluster without version-specific review and environment validation.

## Start here

- [Master plan — all 18 chapters](MASTER-PLAN.md)
- [Progress and validation tracker](PROGRESS-TRACKER.md)
- [Publication-readiness and independent acceptance gates](validation/V01-documentation-security-and-runtime-evidence-gates.md)
- [Chapter 001 — first lesson](chapters/001-ocp-architecture-and-cluster-health.md)

**Using examples safely:** Angle-bracket names such as `<project>` or `<node-name>` are non-runnable placeholders, not shell syntax. Substitute independently approved values before use; do not paste entire blocks, omit quotes, or substitute production targets. Follow each lab’s target and permission gates. YAML/JSON examples are illustrative; locally parsed manifests do not establish API admission, image compatibility or runtime behavior. Some official links use a localized Red Hat navigation page with English technical content.

**Educational release — not production-certified.** All 18 chapter sets received scoped source/static review; all 212 offline regression cases passed, including native Linux PowerShell 7.6.6 mocks and parser checks. Live OpenShift cluster execution (0/18 labs) and independent external technical review are explicitly deferred for educational publication. Windows/macOS native execution, actual cluster/API behavior, backup integrity, recovery timing and environment-specific production approvals remain unverified. The repository owner authorized educational publication with these limitations on 2026-12-21; use labs only on explicitly approved isolated non-production targets, or as tabletop exercises. See the release decision register for unresolved link-access and publishing limitations.

## Level 1 — Foundations and daily administration

| Chapter | Lab | Runbook |
| --- | --- | --- |
| [Chapter 001 — OCP architecture and first cluster health audit](chapters/001-ocp-architecture-and-cluster-health.md) | [Lab 001 — Read-only cluster health audit](labs/001-read-only-cluster-health-audit.md) | [Runbook — Cluster health triage](runbooks/cluster-health-triage.md) |
| [Chapter 002 — CLI, console, kubeconfig and RBAC](chapters/002-ocp-cli-console-and-access.md) | [Lab 002 — Context and RBAC verification](labs/002-oc-cli-context-and-rbac.md) | [Runbook — CLI login, context and RBAC triage](runbooks/cli-login-context-rbac-triage.md) |
| [Chapter 003 — Control plane, RHCOS, CRI-O and nodes](chapters/003-ocp-control-plane-rhcos-crio-and-nodes.md) | [Lab 003 — Control-plane and node inventory](labs/003-control-plane-rhcos-crio-node-inventory.md) | [Runbook — Node runtime and MachineConfigPool triage](runbooks/node-runtime-and-machineconfigpool-triage.md) |
| [Chapter 004 — Cluster Operators, CVO and update state](chapters/004-cluster-operators-cvo-and-update-state.md) | [Lab 004 — CVO and Cluster Operator read-only audit](labs/004-clusteroperator-cvo-read-only-audit.md) | [Runbook — Cluster Operator / CVO degraded triage](runbooks/clusteroperator-cvo-degraded-triage.md) |
| [Chapter 005 — Machine API, MachineSets and safe node operations](chapters/005-machine-api-machinesets-and-node-operations.md) | [Lab 005 — Machine and node inventory](labs/005-machine-api-node-inventory.md) | [Runbook — Machine API and node triage](runbooks/machine-api-node-triage.md) |
| [Chapter 006 — Projects, pods, deployments and workload lifecycle](chapters/006-projects-pods-deployments-and-workload-lifecycle.md) | [Lab 006 — Disposable deployment lifecycle](labs/006-disposable-deployment-lifecycle.md) | [Runbook — Deployment and pod triage](runbooks/workload-deployment-triage.md) |

## Level 2 — Enterprise operations

| Chapter | Lab | Runbook |
| --- | --- | --- |
| [Chapter 007 — Projects, ResourceQuotas, LimitRanges and multitenancy](chapters/007-projects-quotas-limitranges-and-multitenancy.md) | [Lab 007 — Project quota and LimitRange audit](labs/007-project-quota-and-limitrange-audit.md) | [Runbook — Project quota and LimitRange triage](runbooks/project-quota-limitrange-triage.md) |
| [Chapter 008 — Persistent storage, PV/PVC, StorageClass and CSI](chapters/008-persistent-storage-pv-pvc-storageclass-and-csi.md) | [Lab 008 — Read-only storage audit](labs/008-persistent-storage-read-only-audit.md) | [Runbook — PVC and CSI storage triage](runbooks/pvc-csi-storage-triage.md) |
| [Chapter 009 — OVN-Kubernetes, Services, Routes, DNS and ingress](chapters/009-ovn-kubernetes-services-routes-and-ingress.md) | [Lab 009 — Read-only Service and Route audit](labs/009-network-service-route-read-only-audit.md) | [Runbook — Network, Route, DNS and ingress triage](runbooks/ovn-service-route-dns-ingress-triage.md) |
| [Chapter 010 — Authentication, RBAC, SCC and ServiceAccounts](chapters/010-authentication-rbac-scc-and-serviceaccounts.md) | [Lab 010 — Read-only security and access audit](labs/010-security-rbac-scc-read-only-audit.md) | [Runbook — RBAC, SCC and ServiceAccount access triage](runbooks/rbac-scc-serviceaccount-access-triage.md) |
| [Chapter 011 — OLM, add-on Operators and MachineConfig](chapters/011-olm-addon-operators-and-machineconfig.md) | [Lab 011 — Read-only OLM and MCP audit](labs/011-olm-machineconfig-read-only-audit.md) | [Runbook — OLM and MachineConfig triage](runbooks/olm-machineconfig-triage.md) |
| [Chapter 012 — Monitoring, logs, events and alerting](chapters/012-monitoring-logging-events-and-alerting.md) | [Lab 012 — Read-only observability evidence](labs/012-observability-read-only-evidence.md) | [Runbook — Monitoring, alerts and logging triage](runbooks/monitoring-alert-logging-triage.md) |

## Level 3 — Production engineering and recovery

| Chapter | Lab | Runbook |
| --- | --- | --- |
| [Chapter 013 — Capacity, resource pressure and autoscaling](chapters/013-capacity-resource-pressure-and-autoscaling.md) | [Lab 013 — Read-only capacity and scheduling audit](labs/013-capacity-pressure-read-only-audit.md) | [Runbook — Capacity, scheduling and autoscaling triage](runbooks/capacity-scheduling-autoscaling-triage.md) |
| [Chapter 014 — Upgrade planning, gates and post-checks](chapters/014-upgrade-planning-gates-and-post-checks.md) | [Lab 014 — Read-only upgrade preflight](labs/014-upgrade-read-only-preflight.md) | [Runbook — Upgrade, CVO and MCP triage](runbooks/upgrade-cvo-mcp-triage.md) |
| [Chapter 015 — etcd backup, platform and application recovery](chapters/015-etcd-backup-platform-and-application-recovery.md) | [Lab 015 — Read-only recovery readiness audit](labs/015-recovery-read-only-readiness-audit.md) | [Runbook — etcd backup and recovery readiness triage](runbooks/etcd-backup-recovery-readiness-triage.md) |
| [Chapter 016 — Incident response and cluster failure triage](chapters/016-incident-response-and-cluster-failure-triage.md) | [Lab 016 — Read-only incident triage](labs/016-incident-read-only-triage.md) | [Runbook — Cluster incident response triage](runbooks/cluster-incident-response-triage.md) |
| [Chapter 017 — Stateful services, HA and data safety](chapters/017-stateful-services-ha-and-data-safety.md) | [Lab 017 — Read-only stateful HA audit](labs/017-stateful-ha-read-only-audit.md) | [Runbook — Stateful workload HA triage](runbooks/stateful-workload-ha-triage.md) |
| [Chapter 018 — Governance and production acceptance](chapters/018-enterprise-governance-and-production-acceptance.md) | [Lab 018 — Read-only governance and acceptance audit](labs/018-governance-production-acceptance-read-only-audit.md) | [Runbook — Production acceptance and change gates](runbooks/production-acceptance-and-change-gates.md) |

## Repository conventions

- `chapters/` — canonical numbered tutorials
- `labs/` — runnable exercises with validation and evidence criteria
- `runbooks/` — operational diagnosis, escalation and recovery procedures
- `tests/` and `validation/` — offline checks, mock scenarios and evidence protocols
- `MASTER-PLAN.md` — syllabus and learning sequence
- `PROGRESS-TRACKER.md` — drafting, testing and approval status

## Operational safety standards

- Labs are isolated, explicitly authorized non-production exercises; use a tabletop when an approved lab is unavailable. Actual incident/production diagnostics need their own authorized identity, scope and procedure. Mutations require separate approval and supported recovery options.
- Before any API-bearing request, check the locally configured context and HTTPS endpoint against independently approved inventory using the [Lab 016 safety preflight](labs/016-incident-read-only-triage.md). Only then confirm principal and server version, and check exact authorization for each read (success status and exact yes). Never bypass TLS or elevate just to complete a lab.
- An OCP version downgrade is unsupported. Supported update recovery and exceptional version-specific etcd disaster recovery are distinct; etcd cluster state does not restore application/PV/database data. See Chapters 014 and 015.
- Never print, commit or paste kubeconfig credentials, bearer tokens, passwords or Secrets.
- Use non-production environments for disruption, drain, scaling, upgrades and restore exercises.
- Record actual lab output separately from examples; never mark a runtime test passed without execution evidence.
- Review the exact OCP minor version, topology and supported configuration against Red Hat documentation.

## References

- [Red Hat OpenShift Container Platform 4.22 documentation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22)
- [Red Hat Cluster Operators reference](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/operators/operator-reference)
- [Red Hat OpenShift troubleshooting](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/support/troubleshooting)
