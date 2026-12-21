# Lab 018 — Read-only Governance and Production Acceptance Audit

**Status:** Draft only; not executed. **Duration:** 25–35 minutes. **Scope:** Explicitly approved isolated non-production cluster or tabletop with fictional outputs; no production operations.

## 1. Prerequisites and target gate

Compatible `oc` CLI, trusted dedicated kubeconfig (unchanged during the session), independently approved HTTPS API endpoint, expected context, principal, exact permitted OCP server release and namespace, approved scope and owner contacts. If no authorized isolated cluster exists, use the tabletop. Follow the canonical [Lab 016 target procedure](016-incident-read-only-triage.md).

Run these local-only commands individually before contacting the API:

```sh
oc config current-context
oc config view --minify -o 'jsonpath={.clusters[0].cluster.server}'
```

Check each native exit status immediately. Proceed only with exit 0, exactly one nonempty context and exactly one HTTPS endpoint matching the independently obtained approved values. Stop on mismatch, ambiguity or failure. This manual comparison is not itself a TLS or principal verifier and is not atomic; keep the trusted configuration/session stable. Never switch endpoints or disable TLS validation.

Only after verifying the approved target, confirm the principal and server/client version individually:

```sh
oc whoami
oc version
```

Verify the principal against the independent approved identity before running the version query; verify the reported OpenShift server release, not only the client or Kubernetes version. Stop on failure, ambiguity or mismatch. Use Bash `$?` or PowerShell `$LASTEXITCODE` immediately after the native process to inspect the exit code. Never print raw kubeconfig, credentials or Secret contents.

## 2. Read-only platform, project and audit policy evidence

Run each permission/read pair individually, not as a batch script. Execute the matching read only if the permission check returns **exactly yes and exit 0**. On no, nonzero, ambiguous output, discovery/connection failure or subsequent denial, stop that query and request sanitized evidence from the appropriately authorized owner. A preflight is not a guarantee that a later read succeeds.

Reuse previously reviewed, scope-specific procedures rather than repeating broad inventory commands. Never run an entire referenced lab merely to populate a checklist; use only the necessary pairs after verifying scope and identity. For each applicable gate record time, authorization outcome, actual result, and any handoff.

| Evidence domain | Canonical procedure and owner |
| --- | --- |
| Release/CVO, Operators, MCP and nodes | Platform: [Lab 014 step 2](014-upgrade-read-only-preflight.md#procedure) selects freshness, latest attempted release and condition/rollout fields. Collection list is distinct from named get. Use [Lab 016 named follow-ups](016-incident-read-only-triage.md#platform-and-compute-follow-up) when a named resource suffices. |
| Approved project workload | App/platform: [Lab 016 project follow-up](016-incident-read-only-triage.md#project-workload-and-event-follow-up), including named pods and UID-correlated events. List only if separately authorized for that project. |
| Storage, network and capacity | Storage/network/platform: [Lab 008 named evidence](008-persistent-storage-read-only-audit.md#named-selected-field-evidence-optional-by-authorization), [Lab 009 selected fields](009-network-service-route-read-only-audit.md#selected-field-evidence-pairs), [Lab 013](013-capacity-pressure-read-only-audit.md) for eligible failure-domain headroom. |
| Least privilege and admission | Security: [Lab 010 selected evidence](010-security-rbac-scc-read-only-audit.md#selected-field-evidence-pairs) and approved Security review of effective roles, group membership, bindings and admission. A partial projection or successful self-check is not proof of policy compliance. |
| Monitoring / service SLI | Application/platform: [Lab 012](012-observability-read-only-evidence.md) and owner-approved eligible request denominator, latency/error/correctness, freshness and paging evidence. Console availability depends on role. |
| Recoverability and database HA | Platform and DBRE/app: [Lab 015](015-recovery-read-only-readiness-audit.md) (readiness only, not a restore) and [Lab 017](017-stateful-ha-read-only-audit.md) for relevant named workload/PDB and product-native evidence handoff. |

### Optional audit policy configuration and rollout evidence (Security and platform approved)

These two cluster-scoped named resources require separate get permissions, not project rights. They are illustrative for a self-managed topology exposing these APIs; if unavailable or outside scope, use the provider/platform owner handoff. Do not elevate permissions, change audit policy or read raw audit logs.

```sh
oc auth can-i get apiservers.config.openshift.io/cluster
oc get apiservers.config.openshift.io cluster -o 'jsonpath={"generation="}{.metadata.generation}{" profile="}{.spec.audit.profile}{"\n"}{range .spec.audit.customRules[*]}{"rule profile="}{.profile}{"\n"}{end}'

oc auth can-i get kubeapiservers.operator.openshift.io/cluster
oc get kubeapiservers.operator.openshift.io cluster -o 'jsonpath={"generation="}{.metadata.generation}{" observed="}{.status.observedGeneration}{" latestRevision="}{.status.latestAvailableRevision}{"\n"}{range .status.nodeStatuses[*]}{.nodeName}{" current="}{.currentRevision}{" target="}{.targetRevision}{" lastFailed="}{.lastFailedRevision}{" failedReason="}{.lastFailedReason}{"\n"}{end}{range .status.conditions[*]}{.type}{" "}{.status}{" "}{.reason}{" "}{.lastTransitionTime}{"\n"}{end}'
```

- The APIServer object shows desired policy, not realized log delivery. An unset top-level profile defaults to Default per the 4.22 API, but a blank projection or denied/missing result does not establish an unset field. Custom group rules are evaluated in order; this projection intentionally shows only the ordered profiles, not group identities. Security must verify the actual group-to-rule mapping and effective profile in restricted evidence storage. Top-level None disables auditing and ignores custom rules; block production acceptance until the approved audit requirement is reconciled.
- Audit changes require verified API server rollout. The named KubeAPIServer operator resource reports its own generation/observed generation, latest available revision, per-node current/target and failed revision, and conditions. Do not compare the two different resources' generations or treat historical failure counters as current failure by themselves. An expected revision must be associated with the actual approved change by the platform owner; check the managed nodes, rollout conditions and expected revisions, not just a single number. Missing, stale, unexplained divergent or incomplete evidence is unverified. Check the applicable OpenShift/OAuth API server rollout through authorized owner evidence too. This read does not verify the actual audit policy on every server.
- Security/platform must independently verify approved log capture, access, retention and delivery/freshness with a scoped, sanitized audit record from an authorized source. Do not collect request bodies or tokens for this lab. A configured profile and completed revision do not prove that forwarded evidence is complete or durable. A projected field reduces displayed data, not API permission scope. If native PowerShell quoting or a selected read fails, stop and seek the scoped handoff; do not substitute raw YAML/JSON or describe.

No support archives, database connections or state changes in this lab.

## 3. Expected and failure patterns (illustrative, not observed)

| Observation | Interpretation / next step |
| --- | --- |
| ClusterVersion reports completed release and desired state | Record actual release/update history and conditions; reconcile against approved baseline. |
| Operators Available=True, Progressing=False, Degraded=False | Example settled state; evaluate actual messages and rollout context. |
| Nodes Ready; MCP UPDATED=True, UPDATING=False, DEGRADED=False | Example steady state for managed pools, not proof of application availability or database health. |
| Degraded/Progressing longer than approved window, NotReady, Pending PVC | Investigate relevant incident with owners. Never remediate merely to make a checklist green. |
| Forbidden, Unauthorized or nonzero preflight | Stop that query; hand off to appropriate owner. No access escalation or TLS bypass. |
| Missing resource type or no results | Verify exact version/topology/scope and applicable capabilities; not inherently healthy or failed. |
| Audit profile None or an unresolved group rule | Block if required audit coverage cannot be established; Security/platform reconcile approved policy. No audit changes. |
| Latest KAS revision advances but a managed node remains at an older revision | Rollout may be in progress; verify expected revision and actual complete application with owner; not an audit pass. |
| Missing/stale SLI or no restore results | Classify unverified. Cannot pass a required gate. |

## 4. Fictional acceptance exercise

The examples below are explicitly synthetic; no thresholds are universal. Assume the service owner requires ≤0.1% eligible request failures in a 30-minute observation with at least 1,000 eligible requests and data no more than one minute stale, a 15-minute RPO and 60-minute RTO, and independent approval.

| Evidence | Example outcome |
| --- | --- |
| 8 failures / 2,000 eligible requests (0.4%); telemetry two minutes stale | Recorded sample exceeds the example error threshold; stale data means current SLI remains unverified. No pass. |
| Disruption at 10:00, recovered point 09:40 UTC, verified service restoration at 10:50 UTC | 20-minute recovery-point gap exceeds 15-minute RPO; 50-minute elapsed recovery meets RTO only. |
| Cluster and workload views green | Does not override failed service/data checks. |
| Independent Security sign-off absent | Required gate remains unverified. |
| Audit profile Default with ordinal custom rules; no group mapping or delivered audit record | Desired configuration is not evidence of effective coverage; required audit gate not verified. |

Result: **BLOCK / NO-GO**, escalate to app, DBRE, platform, Security and change authority. Do not infer healthy production state from synthetic figures. A low-risk optional documentation typo could be an exception if policy permits, a compensating control, independent risk acceptance and expiry exist; it cannot waive a failed mandatory gate, unverified audit coverage or absent approval.

## 5. Evidence worksheet

| Field | Record actual values; initial status |
| --- | --- |
| UTC, audited revision/version, environment class, approved identity/scope | Not verified |
| Each check verb/resource/name/scope and command exit/actual result; denied/skipped checks | Not executed |
| Platform conditions and topology findings | Not executed |
| Service SLO and freshness, capacity and failure-domain evidence | Not verified |
| Security role/SCC review; audit desired/effective policy and rollout/log-delivery evidence | Not verified |
| Backup/restore and DBRE integrity evidence with RPO/RTO | Not verified |
| Gate scope (mandatory/optional/explicitly outside approved scope), evidence link, freshness, result, owner and reason | Not verified |
| Risk classification, ticket, owner, exception expiry/recheck and deadline | Pending |
| Independent reviewer and change/acceptance decision | Pending |

Keep detailed actual output in approved access-controlled evidence storage; include only sanitized references and summaries in the learning repository. Expected lab result is an evidence-based recommendation, not permission to act. Mark tabletop, static, mock and real cluster results separately. No actual Lab 018 pass until isolated execution and reviewer evidence are recorded.

[Chapter 018](../chapters/018-enterprise-governance-and-production-acceptance.md) · [Production acceptance runbook](../runbooks/production-acceptance-and-change-gates.md). References: [OCP 4.22 audit policy](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/security_and_compliance/audit-log-policy-config) · [OCP 4.22 config APIs](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/config_apis/config-apis).
