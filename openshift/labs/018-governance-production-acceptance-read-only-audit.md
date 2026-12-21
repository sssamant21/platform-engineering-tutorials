# Lab 018 — Read-only Governance and Production Acceptance Audit

**Status:** Draft only; not executed. **Duration:** 25–35 minutes. **Scope:** Explicitly approved isolated non-production cluster or tabletop with fictional outputs; no production operations.

## 1. Prerequisites and target gate

Compatible `oc` CLI, trusted dedicated kubeconfig (unchanged during the session), independently approved HTTPS API endpoint, expected context, principal and namespace, approved scope and owner contacts. If no authorized isolated cluster exists, use the tabletop. Follow the canonical [Lab 016 target procedure](016-incident-read-only-triage.md).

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

Verify exit 0 and expected identity and version; stop if either fails or is unexpected. Use Bash `$?` or PowerShell `$LASTEXITCODE` immediately after the native process to inspect the exit code. Never print raw kubeconfig, credentials or Secret contents.

## 2. Read-only platform and project evidence

Run each permission/read pair individually, not as a batch script. Execute the matching read only if the permission check returns **exactly yes and exit 0**. On no, nonzero, ambiguous, discovery/connection failure or subsequent denial, stop that query and request sanitized evidence from the appropriately authorized owner. A preflight is not a guarantee that a later read succeeds.

ClusterVersion is a named singleton; the other commands inventory collections with separate list permissions. Apply these cluster-scoped reads only if explicitly included in the approved role/scope; a project-only auditor must request a platform handoff.

```sh
oc auth can-i get clusterversions.config.openshift.io/version
oc get clusterversions.config.openshift.io version

oc auth can-i list clusteroperators.config.openshift.io
oc get clusteroperators.config.openshift.io

oc auth can-i list nodes
oc get nodes

oc auth can-i list machineconfigpools.machineconfiguration.openshift.io
oc get machineconfigpools.machineconfiguration.openshift.io
```

For a specific approved project replace the fictional `example-project` consistently. Do not use all-namespace queries.

```sh
oc auth can-i list pods -n example-project
oc get pods -n example-project

oc auth can-i list persistentvolumeclaims -n example-project
oc get persistentvolumeclaims -n example-project
```

Optionally inspect just the status of an affected Operator with the corresponding named permission (replace the example with an approved existing Operator). Do not dump raw manifests or use describe commands which may make supplementary requests beyond the checked resource.

```sh
oc auth can-i get clusteroperators.config.openshift.io/example-operator
oc get clusteroperators.config.openshift.io example-operator -o 'jsonpath={.status.conditions}'
```

Use authorized console monitoring and owner-approved SLI data for application and database evidence; view availability is role-dependent. This basic audit cannot establish comprehensive RBAC/SCC policy compliance or recoverability. Ask Security for a scoped authorization/admission review and DBRE for backup, restore and native replication/integrity evidence. No support archives, database connections or state changes in this lab.

## 3. Expected and failure patterns (illustrative, not observed)

| Observation | Interpretation / next step |
| --- | --- |
| ClusterVersion reports completed release and desired state | Record actual release/update history and conditions; reconcile against approved baseline. |
| Operators Available=True, Progressing=False, Degraded=False | Example settled state; evaluate actual messages and rollout context. |
| Nodes Ready; MCP UPDATED=True, UPDATING=False, DEGRADED=False | Example steady state for managed pools, not proof of application availability or database health. |
| Degraded/Progressing longer than approved window, NotReady, Pending PVC | Investigate relevant incident with owners. Never remediate merely to make a checklist green. |
| Forbidden, Unauthorized or nonzero preflight | Stop that query; hand off to appropriate owner. No access escalation or TLS bypass. |
| Missing resource type or no results | Verify exact version/topology/scope and applicable capabilities; not inherently healthy or failed. |
| Missing/stale SLI or no restore results | Classify unverified. Cannot pass a required gate. |

## 4. Fictional acceptance exercise

The examples below are explicitly synthetic; no thresholds are universal. Assume the service owner requires ≤0.1% eligible request failures in a 30-minute observation with data no more than one minute stale, a 15-minute RPO and 60-minute RTO, and independent approval.

| Evidence | Example outcome |
| --- | --- |
| 8 failures / 2,000 eligible requests (0.4%); telemetry two minutes stale | Exceeds example error threshold and freshness gate; no pass. |
| Disruption at 10:00, recovered point 09:40 UTC, verified service restoration at 10:50 UTC | 20-minute recovery-point gap exceeds 15-minute RPO; 50-minute elapsed recovery meets RTO only. |
| Cluster and workload views green | Does not override failed service/data checks. |
| Independent Security sign-off absent | Required gate remains unverified. |

Result: **BLOCK / NO-GO**, escalate to app, DBRE, platform, Security and change authority. Do not infer healthy production state from synthetic figures. A low-risk documentation typo alone could be an exception if policy permits and documented independent risk acceptance and an expiry exist; it cannot waive the failed SLO/RPO or absent approval.

## 5. Evidence worksheet

| Field | Record actual values; initial status |
| --- | --- |
| UTC, audited revision/version, environment class, approved identity/scope | Not verified |
| Each check verb/resource/name/scope and command exit/actual result; denied/skipped checks | Not executed |
| Platform conditions and topology findings | Not executed |
| Service SLO and freshness, capacity and failure-domain evidence | Not verified |
| Security role/SCC review; backup/restore and DBRE integrity evidence with RPO/RTO | Not verified |
| Risk classification, ticket, owner and deadline | Pending |
| Independent reviewer and change/acceptance decision | Pending |

Keep detailed actual output in approved access-controlled evidence storage; include only sanitized references and summaries in the learning repository. Expected lab result is an evidence-based recommendation, not permission to act. Mark tabletop, static, mock and real cluster results separately. No actual Lab 018 pass until isolated execution and reviewer evidence are recorded.

[Chapter 018](../chapters/018-enterprise-governance-and-production-acceptance.md) · [Production acceptance runbook](../runbooks/production-acceptance-and-change-gates.md). Reference: [OCP 4.22 config APIs](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/config_apis/config-apis).
