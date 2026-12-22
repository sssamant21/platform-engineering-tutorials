# Chapter 018 — Enterprise Governance and Production Acceptance

**Audience:** OpenShift platform administrators, SREs and DBREs  
**Duration:** Approximately 60 minutes  
**Baseline:** Red Hat OpenShift Container Platform 4.22; verify the exact deployed release, topology and support.  
**Status:** Educational release; authorized for documentation publication only. Scoped source/static review complete; real-cluster validation, independent review and production approval pending. Live cluster testing and independent review are deferred for educational publication only; not production-certified.

[Lab 018](../labs/018-governance-production-acceptance-read-only-audit.md) · [Runbook](../runbooks/production-acceptance-and-change-gates.md) · [Learning path](../README.md)

## Learning objectives and prerequisites (10 minutes)

Build an auditable decision for a new cluster/service, material change or recovery: establish ownership, verify support scope, inspect least-privilege evidence, evaluate service and data safety, and decide whether the change can proceed. Prerequisites: Chapters 001–017, named platform/security/application/data owners and change authority, approved scope and evidence access. The hands-on [Lab 018](../labs/018-governance-production-acceptance-read-only-audit.md) uses an isolated non-production environment or tabletop only. See the [Kubernetes track](../../kubernetes/README.md) for generic fundamentals.

## Ownership and decision rights (15 minutes)

This is an organizational governance template, not a Red Hat product default. Record named primary and deputy, on-call coverage, escalation deadline, delegation and approval boundaries in the service catalog. Distinguish responsibility to execute from authority to accept risk.

| Domain | Accountable decision owner | Responsible executor | Consult / sign-off as applicable |
| --- | --- | --- | --- |
| OCP lifecycle, CVO, Operators, RHCOS/MCP, Machine API where applicable | Platform engineering | Authorized platform SRE | Change authority; Security, app and DBRE impact owners |
| Projects, IAM, RBAC/SCC, workload identity | Security / platform IAM owner | Authorized IAM/platform admin | Application owner, compliance |
| Capacity, monitoring, ingress, network and CSI | Platform engineering | Platform/storage/network SRE | Application and DBRE |
| Database replication, backup, failover and integrity | DBRE/data-service owner | Authorized DBRE/operator owner | Data owner, app owner, platform, continuity |
| Data classification, retention and disposition | Business and data governance owners | Data engineering / authorized data custodian | Legal/compliance, app, DBRE |
| Application release, service SLO, functional correctness | Application owner | Application engineering | Platform, DBRE and business |
| Incident coordination, severity and communications | Incident commander | Assigned responders | Affected owners and change authority |
| Production modification and risk acceptance | Designated change authority | Named implementer | Relevant independent platform, security, app and DBRE approvers |

The incident commander coordinates restoration; application and DBRE owners confirm service and data integrity, and the change authority authorizes changes under policy. The business/data owner approves retention and allowable business/data-loss risk with compliance; platform and DBRE may stop work when safety controls fail. The requester or implementer must not self-attest required independent technical, security or change approval. Record approved delegates and explicit emergency-path review; escalation is not implicit authorization. An incident declaration is not blanket permission to perform destructive operations. Escalate unresolved accountability or conflicting approvals instead of silently accepting risk.

## Operational controls and evidence (10 minutes)

- **Inventory and support:** Record exact installed release, topology/failure domains, provider, support lifecycle, dependencies, Operator/database versions and approved configuration. Confirm current version-specific procedures, hardware/CSI compatibility, supported update graph and conditional risks.
- **Access:** Prefer federated/managed identities and scoped RoleBindings where possible. RBAC governs API action authorization; SCC constrains workload admission/runtime security context. Do not confuse an authenticated user or successful permission check with change approval. No routine cluster-admin access; time-limited break-glass access requires an incident/ticket, monitoring and post-use revocation/review. See [Chapter 010](010-authentication-rbac-scc-and-serviceaccounts.md).
- **Observability:** Define separate cluster, service and data indicators. Platform health uses observed CVO/Operator conditions, node/MCP status and service capacity. User workload metrics may require configured monitoring; check signal validity, scrape freshness, time window, customer traffic and alert delivery. Application owner defines service SLO and error-budget policy with business; DBRE defines database durability, availability, replication and recovery criteria with data/app owners. Do not use one fixed threshold for all services. See [Chapter 012](012-monitoring-logging-events-and-alerting.md).
- **Evidence:** Bind each gate to the exact target, installed release, intended configuration or change revision, command/collector identity and UTC observation window. Record allowed age of evidence and who must refresh it after a target, policy, scope or version change. Use the gated read-only inventory in Lab 018 or the equivalent authorized web console views, noting scope and missing or stale evidence. Maintain protected links to actual test output, command, identity/role, version, UTC and reviewer. Never post credential-bearing outputs, raw resource dumps, patient/customer information or support bundles to GitHub or unapproved tickets. Red Hat diagnostic collection may create pods/resources and collect sensitive material; authorize collection, capacity, destination and retention separately.
- **Change:** Review target, blast radius, dependency changes, approval, expected impact and supported recovery options before each mutation; reconcile implementation with Operator ownership. Explicitly define stop conditions. Use reviewed procedures rather than modifying a cluster from this teaching path.

### Audit policy and evidence custody

On self-managed OpenShift, audit policy is centrally configured through the named APIServer config resource. Its top-level audit profile controls request evidence detail: Default is metadata-oriented (with documented exclusions and OAuth token exceptions); WriteRequestBodies and AllRequestBodies increase body logging and resource overhead. Certain sensitive resources remain metadata-only. None disables auditing, and a top-level None overrides custom rules. Ordered group-specific rules take precedence over the normal top-level profile for matching requests, so a group-specific rule can alter coverage. Do not confuse Kubernetes Events or application logs with API audit records.

Security and platform jointly approve required coverage, exemptions, retention, integrity/access and transfer controls; privacy and performance risks increase with more detailed logging. The APIServer spec expresses desired state, not the realized policy or delivery. Confirm the relevant API server revisions/rollout, actual effective group policy and independently observed audit capture/delivery and freshness; approved protected audit evidence is separate from the sanitized decision record. Use [Lab 018](../labs/018-governance-production-acceptance-read-only-audit.md#optional-audit-policy-configuration-and-rollout-evidence-security-and-platform-approved) for named selected-field reads under separate authorization; no policy edits, audit body dumps or support collections. The provider owner supplies equivalent evidence for managed topology or inaccessible components. A green audit transport dashboard without fresh expected records is insufficient.

## Production acceptance and publication are different (10 minutes)

| Gate | Required evidence | Evidence owner / pass criterion |
| --- | --- | --- |
| Support/architecture | Exact OCP release, topology, dependencies, compatibility and recovery path | Platform: configuration and proposed operation supported |
| IAM/security | Role/scope and SCC review, break-glass lifecycle, effective audit policy/rollout and delivered records, data classification, encryption, credential management | Security: least privilege and approved exceptions |
| Platform availability/capacity | CV/CO/node/MCP state where applicable, network/storage and headroom in credible failure domains | Platform: environment-specific release/health/headroom gates met |
| Service availability | Service SLI numerator/denominator, time window, latency/error/correctness and telemetry freshness | App: approved SLO/recovery acceptance gates met |
| Data safety | Separate etcd and application/DB backup scope and restore demonstrations; replication, fencing and integrity | Platform + DBRE + app: owner-approved RPO/RTO and consistency evidence |
| Change/operations | Approved change, dependency impact, communication, tested stop/recovery paths, alert/paging and runbooks | Change authority + on-call owners: explicit go/no-go and exercised or approved evidence |
| Verification | Exact revision, real isolated lab outputs/errors for the applicable procedure, independent technical/security review and resolved blocking findings | Independent reviewers: signed scope-specific acceptance |

Before the audit, classify each gate mandatory, optional or outside approved scope with the relevant owner and approval basis. A failed or unverified mandatory gate is NO-GO. Only optional noncritical gaps can receive a policy-permitted, independently accepted and time-limited exception with compensating control, recheck and revocation criteria; an exception cannot waive a mandatory evidence or support requirement. A readiness recommendation and actual authorized execution are separate decisions. Revalidate evidence after scope/release changes or expiry.

A documentation publication decision (source and code review, navigation, references, disclosed limitations) is not approval of a live environment or change. Static checks, mocks, tabletop arithmetic and real isolated cluster tests prove different things. A skipped test or missing evidence remains unverified. The learning path must not be represented as production-certified or independently reviewed until those gates are satisfied. The educational release may disclose and defer live lab execution and independent technical review; those deferrals do not waive any production acceptance gate. The repository owner authorized the educational documentation release on 2026-12-21; preserve operational approval boundaries and do not interpret publication as any approval of a cluster change.

## Change approval and recovery template (10 minutes)

Record change ID and sanitized target, exact versions and reviewed procedure revision, requester/implementer/independent approver, impacted tenants and databases, supported procedure and dependencies, window/time zone, baseline and customer SLO, minimum eligible sample, freshness and observation window, per-step validation, concrete stop thresholds and dependency owners. Define evidence source, baseline, threshold/duration, evaluation owner and failure action for each guardrail before execution. A failed stop guardrail means pause further changes and invoke the authorized incident/recovery decision path; not automatic rollback. Describe reversible actions separately from irreversible or support-directed recovery.

- For a failed OpenShift update, inspect blockers and work toward a supported recovery with Red Hat Support. **In-place downgrade to a previous OCP version is unsupported.** Do not represent an etcd restoration as routine update rollback ([Chapter 014](014-upgrade-planning-gates-and-post-checks.md)).
- Etcd backup preserves cluster resource state; for exceptional control-plane DR use the documented topology-specific procedure and the required matching z-stream backup pair, with separate authorization. It does not restore PV contents, database records or external services. DBRE/app owners must demonstrate product-specific recovery (backup/PITR, storage consistency, dependency/key availability, validated restore), not simply report a snapshot exists ([Chapter 015](015-etcd-backup-platform-and-application-recovery.md)).
- Stateful operations require workload-specific leader/quorum, replication, fencing and durability requirements ([Chapter 017](017-stateful-services-ha-and-data-safety.md)); no generic failover, forced detach or restart is authorized by this chapter.

RPO is the maximum acceptable data-loss interval; RTO is the maximum acceptable service restoration time. Agree both with relevant stakeholders, and measure actual recovered data point and verified restoration time in an authorized rehearsal. Example: if disruption occurs at 10:00 UTC and the verified recovered point is 09:40, the recovered-point gap is 20 minutes (not proof of exactly 20 minutes of lost transactions). A 15-minute RPO would fail. If verified service restoration occurs 10:50, the elapsed recovery time is 50 minutes; a 60-minute RTO would pass. These hypothetical outcomes do not substitute for data reconciliation or actual recovery evidence.

## Final review exercise (5 minutes)

Complete Lab 018 and the [production acceptance runbook](../runbooks/production-acceptance-and-change-gates.md). Classify each required gate as verified, blocked or not verified; explicitly document any policy-permitted, time-limited noncritical exception. A conditional readiness recommendation is not a production authorization; no exception can waive an unsupported operation, safety-critical evidence or required approval.

## References

- [OCP 4.22 documentation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22)
- [OCP 4.22 config APIs](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/config_apis/config-apis)
- [OCP 4.22 RBAC](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/authentication_and_authorization/using-rbac), [OCP 4.22 SCC](https://docs.redhat.com/it/documentation/openshift_container_platform/4.22/html/authentication_and_authorization/managing-pod-security-policies)
- [OCP 4.22 audit policy configuration](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/security_and_compliance/audit-log-policy-config)
- [OCP 4.22 APIServer config API](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/config_apis/apiserver-config-openshift-io-v1)
- [OCP 4.22 KubeAPIServer operator API](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/operator_apis/kubeapiserver-operator-openshift-io-v1)
- [OCP 4.22 support collection](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/support/gathering-cluster-data)
- [OCP 4.22 preparing updates](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/updating_clusters/preparing-to-update-a-cluster)
- [OCP 4.22 control-plane DR](https://docs.redhat.com/de/documentation/openshift_container_platform/4.22/html/backup_and_restore/control-plane-backup-and-restore)
- [Red Hat OpenShift 4.22 monitoring stack](https://docs.redhat.com/en/documentation/monitoring_stack_for_red_hat_openshift/4.22)
- [Track master plan](../MASTER-PLAN.md) · [Progress tracker](../PROGRESS-TRACKER.md)
