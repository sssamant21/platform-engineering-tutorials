# Chapter 094 — Enterprise GitOps Operational Readiness, Resilience Testing and Recovery Automation

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 19:** Enterprise Reliability, Disaster Recovery and Resilience  
**Chapter:** 094 / 100  
**Audience:** SRE, Platform Engineering, DBRE, Security, Incident Command and Release Engineering

> **Safety:** Use an explicitly approved disposable staging environment. The automation examples default to inspection, planning and dry-run; they do not authorize production mutation, data promotion, DNS changes or secret disclosure. Require change approval, context allowlists, operator confirmation and independently tested rollback.

## 1. Objectives

Build repeatable operational-readiness checks and resilience test gates; build a restricted planning pipeline and model recovery decisions; validate backup freshness and integrity, immutable artifacts, identity, control-plane bootstrap and database consistency; separate plan from execute; prove RTO/RPO; and produce an auditable production readiness decision.

## 2. Reliability automation principles

1. **Safe by default:** plan-only, read-only checks, least privilege, and no implicit production fallback.
2. **Deterministic:** pinned Git revisions, image digests, Helm chart versions, IaC and tool versions.
3. **Dependency aware:** identity/network/storage/CRDs before Argo CD Applications; data recovery before traffic cutover.
4. **Idempotent:** retries must not duplicate database promotion, credentials, DNS updates or destructive operations.
5. **Observable:** every gate writes structured status, UTC timestamps, actor and evidence.
6. **Reversible:** a documented abort path exists before each mutation.
7. **Human controlled:** high-impact changes require protected approvals; automation never silently promotes a second writer.

## 3. Reference architecture

```text
GitLab protected recovery pipeline
       |
       +-- validate context / approvals / policy
       +-- verify Git commit + OCI signatures
       +-- verify backup, KMS, secrets, restore point
       +-- PLAN (read-only; produce review artifact)
       +-- MANUAL APPROVAL
       +-- isolated staging restore + synthetic tests
       +-- DB fencing gate / data owner signoff
       +-- controlled regional recovery (separate approved workflow)
       +-- evidence + rollback + acceptance report
                 |
        Independent SLO monitoring
```

A passing Argo CD health check does not prove a business transaction, data consistency or recoverability. A backup marked Completed is insufficient without a clean-room restore.

## 4. Recovery readiness gates

| Gate | Evidence | Fail-closed rule |
|---|---|---|
| Environment | Exact context, namespace and account allowlist | Reject unknown target |
| Authorization | Change ID, operator, dual approval | No mutation without approval |
| Source integrity | Git revision, signed image digest | Reject mutable/unverified artifacts |
| Backup | Fresh, completed, encrypted, restorable | Reject stale/partial backup |
| Secrets | DR identity and key access | Never expose secret values |
| Bootstrap | Compatible CRDs, CSI, CNI, Argo CD | Restore dependencies in order |
| Data | DB-consistent recovery point and checksums | No promotion without validation |
| Fencing | Old writer demonstrably disabled | Stop on ambiguous authority |
| Service | TLS, DNS, synthetic read/write and SLO | No traffic shift on failed checks |
| Rollback | Owner, reverse plan, snapshot of current state | Stop if no safe abort path |

## 5. Example read-only preflight script

Save as `scripts/dr-preflight.sh`. Use Bash 4 or later and jq. This example assumes Argo CD and the workload share a disposable cluster. For separate clusters use independent inventories and clients as in Chapter 093. Mount a trusted, immutable kubeconfig at /run/dr/config and a file at /run/dr/inventory with exactly one line containing the approved API URL and the UIDs of kube-system, gitops-dr-lab and argocd, in that order, separated by spaces. Obtain these independently from the platform owner. Verify cloud account, CA trust, credential source and expiry before mounting. Disable insecure TLS and prevent job users from replacing the mounts or overriding trusted tools.

Grant get on those named namespaces and list on only the resources below in their respective namespaces. The script checks list authorization and performs the actual lists. Even a successful empty list proves access only. The change ID is a correlation field. Verify ticket authority independently.

```bash
#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
[[ ${CHANGE_ID:-} =~ ^CHG-[0-9]{1,12}$ ]] || exit 20
[[ ${RECOVERY_MODE:-} == plan ]] || exit 21
mapfile -t inventory < /run/dr/inventory
[[ ${#inventory[@]} == 1 ]] || exit 22
read -r server system_uid lab_uid argo_uid extra <<< "${inventory[0]}"
[[ -n $system_uid && -n $lab_uid && -n $argo_uid && -z $extra ]] || exit 22
k=(kubectl --kubeconfig=/run/dr/config --context=dr-staging --request-timeout=15s)
[[ "$server" == https://?* ]] || exit 23
"${k[@]}" config view --minify -o json |
  jq -se --arg url "$server" --arg ctx "dr-staging" 'if length != 1 then error("expected one response") else .[0] end |
    ."current-context" == $ctx and (.clusters | length) == 1 and
    (.contexts | length) == 1 and .contexts[0].name == $ctx and
    (.users | length) == 1 and (.users[0].name | type == "string" and length > 0) and
    .contexts[0].context.user == .users[0].name and
    .contexts[0].context.cluster == .clusters[0].name and
    (.clusters[0].cluster | .server == $url and
      .["insecure-skip-tls-verify"] != true and
      .["tls-server-name"] == null and .["proxy-url"] == null)' >/dev/null || exit 23
verify_ns() {
  local uid
  uid=$("${k[@]}" get namespace "$1" -o jsonpath='{.metadata.uid}') || return 1
  [[ $uid == "$2" ]]
}
verify_ns kube-system "$system_uid"
verify_ns gitops-dr-lab "$lab_uid"
verify_ns argocd "$argo_uid"
inspect() {
  "${k[@]}" auth can-i list "$2" -n "$1" --quiet
  "${k[@]}" -n "$1" get "$2" -o name >/dev/null
}
for kind in deployments.apps pods services; do
  inspect gitops-dr-lab "$kind"
done
inspect argocd applications.argoproj.io
stamp=$(date -u +%FT%TZ)
mkdir recovery-evidence
printf 'access=verified change=%s context=dr-staging namespace=gitops-dr-lab utc=%s execution=blocked\n' \
  "$CHANGE_ID" "$stamp" > recovery-evidence/access.txt
```

For both preflight and dry run use a named kubeconfig user and verify its actual identity separately. A successful list can be empty. Compare the required objects and their health with inventory before declaring readiness. Run from a clean trusted working directory. Existing evidence directories cause a failure. Keep stderr and job logs restricted. Test wrong endpoint, recreated namespaces, denied access and a failed list after a positive authorization check. None may produce a success record.

## 6. Example GitLab CI recovery gate

Use this as a dedicated pipeline. Replace the image placeholder with an approved digest for an image containing Bash, kubectl, jq and core utilities. Use an isolated protected runner with a fresh workspace. Restrict pipeline and manual job variable overrides, protect the default branch and configure the recovery-plan environment with authorized operators before use. Where environment protection is unavailable, enforce authorization separately before providing access. The validation job runs automatically on eligible pushes and needs its own restricted read-only identity.

```yaml
workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true"'
    - when: never
stages: [validate, plan]
default:
  image: registry.example.invalid/platform/kubectl@sha256:REPLACE_WITH_VERIFIED_DIGEST
  tags: [protected-dr]
variables:
  GIT_STRATEGY: clone
  RECOVERY_MODE: "plan"
dr_validate:
  timeout: 5m
  stage: validate
  script:
    - bash scripts/dr-preflight.sh
  artifacts:
    expire_in: 1 day
    paths: [recovery-evidence/access.txt]
dr_plan:
  timeout: 5m
  stage: plan
  environment:
    name: recovery-plan
  when: manual
  allow_failure: false
  needs:
    - job: dr_validate
      artifacts: true
  script:
    - test "$RECOVERY_MODE" = plan
    - test -s recovery-evidence/access.txt
    - |
      set -eu
      mkdir plan-output
      {
        cat recovery-evidence/access.txt
        printf 'commit=%s pipeline=%s\n' "${CI_COMMIT_SHA:?}" "${CI_PIPELINE_ID:?}"
        echo 'Pending review: backup and key access, isolated restore, integrity, fencing, synthetic tests, rollback owner'
        echo 'No execution authorized'
      } > plan-output/plan.txt
  artifacts:
    expire_in: 1 day
    paths: [plan-output/plan.txt]
```

The manual job packages the upstream result. It cannot establish current readiness. Retain the GitLab audit record for the operator and approvals. Restrict artifact access and check actual retention settings. Re-run validation if evidence expires or scope changes. Keep execution in a separate reviewed workflow. Bind approvals to the exact target, release, backup, plan digest and expiry. Immediately recheck gates under an exclusive recovery lock and record durable operation IDs. After a timeout reconcile actual state before any retry.

## 7. Hands-on labs — 18 operational exercises

All exercises require a recorded hypothesis, expected result, exact context, UTC timestamp, rollback owner, evidence artifact and stop condition. Substitute only disposable resources.

Stop on any unexpected scope, credential exposure, loss of telemetry, uncertain writer authority or failed transaction. Preserve redacted evidence. Run any change under separate staging approval.

### Lab 01 — Operational inventory

Map account, API endpoint, namespace UIDs, Argo CD destinations and owners against independent inventory.

**Acceptance.** Reject any unmapped dependency or shared production target.

### Lab 02 — Readiness baseline

Collect ten minutes of independent transaction results, p95 latency, error rate, ready replicas and revision age. Agree thresholds before testing.

**Acceptance.** Record sample counts and UTC range. Missing traffic or telemetry leaves the baseline unknown.

### Lab 03 — Read-only preflight script

In a fresh workspace set CHANGE_ID to a synthetic value such as CHG-42 and RECOVERY_MODE to plan. Export both and run Section 5 with Bash. Repeat with a mismatched inventory fixture.

**Acceptance.** Only the matching authorized fixture produces access.txt.

### Lab 04 — Artifact verification

Compare the checked-out commit with an independently approved release manifest. Verify the signer identity and trust root for each digest, including init containers, and check chart content against its lock or digest.

**Acceptance.** Reject a substituted digest or untrusted signer even when the tag matches.

### Lab 05 — Backup freshness gate

Inspect the selected Velero backup UID, phase, errors, warnings, item coverage, volume results and retention. Validate the database checkpoint and available log chain separately.

**Acceptance.** Reject incomplete coverage, missing keys or an excessive recovery gap. Backup completion time alone cannot establish the checkpoint.

### Lab 06 — Secrets readiness gate

Use synthetic ciphertext and the intended recovery identity. Verify decryption and process adoption via a nonsecret version marker. Repeat with an unauthorized identity.

**Acceptance.** Only the intended identity succeeds. Keep plaintext and credentials out of logs.

### Lab 07 — Argo CD dependency ordering

Draw the dependency graph from network and storage to CRDs, ready controllers, projects, repositories and Applications. Simulate a missing CRD.

**Acceptance.** Block dependent sync until APIs are served and controllers are ready. Keep auto-sync and pruning contained during bootstrap.

### Lab 08 — CI recovery pipeline lint

Use GitLab CI Lint with the complete configuration and simulate the default branch push. Test an unprotected ref, tag, unauthorized operator and expired artifact in an isolated project.

**Acceptance.** Only the eligible push creates the workflow. Verify manual job restrictions separately from syntax checks.

### Lab 09 — Dry-run Kubernetes apply

Use a separate approved sandbox identity with get and patch permissions for one disposable ConfigMap. Check the explicit target as in Section 5. Submit the fixture below with server dry run.

**Acceptance.** Verify no persisted change. Repeat with the read-only identity and expect denial. Stop if admission cannot support dry run.

In a dedicated Bash session with the verified sandbox kubeconfig at /run/dr/dry-config, confirm the existing dr-marker object is disposable. Dry run requires the same authorization as a real request. Never grant this permission to the CI inspection identity.

Supply the approved HTTPS endpoint as EXPECTED_SERVER and the destination namespace UID as EXPECTED_NS_UID. Use jq and grant the dry-run identity read access to that specific namespace object for the identity check.

```bash
set -euo pipefail
k=(kubectl --kubeconfig=/run/dr/dry-config --context=dr-staging --request-timeout=15s)
[[ "${EXPECTED_SERVER:?}" == https://?* ]] || exit 1
"${k[@]}" config view --minify -o json |
  jq -se --arg url "${EXPECTED_SERVER:?}" --arg ctx "dr-staging" 'if length != 1 then error("expected one response") else .[0] end |
    ."current-context" == $ctx and (.clusters | length) == 1 and
    (.contexts | length) == 1 and .contexts[0].name == $ctx and
    (.users | length) == 1 and (.users[0].name | type == "string" and length > 0) and
    .contexts[0].context.user == .users[0].name and
    .contexts[0].context.cluster == .clusters[0].name and
    (.clusters[0].cluster | .server == $url and
      .["insecure-skip-tls-verify"] != true and
      .["tls-server-name"] == null and .["proxy-url"] == null)' >/dev/null || exit 1
uid=$("${k[@]}" get namespace gitops-dr-lab -o jsonpath='{.metadata.uid}')
[[ "$uid" == "${EXPECTED_NS_UID:?}" ]]
"${k[@]}" \
  -n gitops-dr-lab apply --server-side --dry-run=server --validate=strict -f - <<'YAML'
apiVersion: v1
kind: ConfigMap
metadata:
  name: dr-marker
  namespace: gitops-dr-lab
data:
  marker: rehearsal
YAML
```

### Lab 10 — Recovery plan mode

Run the manual job with a valid upstream artifact. Match its commit and change ID to the ticket. Have a second operator supply named owners, scope, impact estimate, rollback and expiry in the review record.

**Acceptance.** Missing evidence blocks review. Neither job can authorize restoration.

### Lab 11 — Clean-room restore

Use the isolated ConfigMap exercise from [Chapter 092](092-enterprise-gitops-disaster-recovery-backup-restore-cross-region-failover.md). Select the exact backup and explicitly limit source namespace and resource types. Exclude cluster resources. Verify the empty destination, distinct storage and blocked production connectivity before a separately approved restore.

**Acceptance.** Namespace mapping renames targets but does not filter the backup. Check skipped items, errors, warnings and marker contents. Record database recovery separately.

### Lab 12 — Data consistency verification

At a common checkpoint compare ordered committed IDs against the independent ledger from [Chapter 093](093-enterprise-gitops-business-continuity-chaos-engineering-disaster-recovery-game-days.md). Compare canonical row hashes, totals and referential invariants. Inject a changed amount while keeping counts equal.

**Acceptance.** Detect the alteration and quarantine the result. Obtain data-owner signoff only after reconciliation.

### Lab 13 — Writer fencing gate

Model an unreachable former primary and an expired lease with an active stale client. Require storage or database enforcement and verify former-writer denial on reconnect in a separate isolated drill.

**Acceptance.** Unknown authority blocks writes. A simulated decision or endpoint list cannot certify fencing.

### Lab 14 — Synthetic transaction gate

After verified isolation and writer authorization, use the private staging client to create a unique synthetic order, read it back and repeat with the same idempotency key.

**Acceptance.** Verify one durable record with the expected amount and one downstream effect. Resolve ambiguous timeouts before retry.

### Lab 15 — Recovery observability

Record independent alert delivery, reconciliation latency and client success through recovery. Simulate a missing heartbeat.

**Acceptance.** Missing telemetry stops the exercise. Compare the verified timeline with Section 11.

### Lab 16 — Rollback automation rehearsal

Test abort before writes and after a synthetic write. In the second case stop intake, preserve new transactions and reconcile the return site before switching authority.

**Acceptance.** Require a new fence and parity proof before reverse promotion. A Git revert cannot undo committed data.

### Lab 17 — Audit and evidence packaging

Package the redacted report, job IDs, timestamps, backup identifiers and reviewer decisions. Sign the manifest using the approved evidence service.

**Acceptance.** Verify the signature independently and ensure a modified copy fails verification.

### Lab 18 — Unattended negative tests

Run the offline model below, then test each Section 10 failure independently in staging. Include a timeout following a submitted operation.

**Acceptance.** Require a blocked decision for every unsafe input and no duplicate submission after an ambiguous result.

This Python model checks final evidence for a staging traffic decision. It trusts its inputs and performs no actions. In a real workflow independently authenticate each result, bind it to this operation and reject expired evidence.

```python
required = set("scope approvals source keys bootstrap restored integrity fenced transaction telemetry rollback".split())

def eligible(evidence, gap_seconds, rpo_seconds):
    return (
        type(evidence) is dict
        and evidence.keys() == required
        and all(value is True for value in evidence.values())
        and type(gap_seconds) is int
        and type(rpo_seconds) is int
        and 0 <= gap_seconds <= rpo_seconds
    )

good = dict.fromkeys(required, True)
assert eligible(good, 300, 300)
assert not eligible(good, 301, 300)
for gate in required:
    for bad in (False, None, 1, "true"):
        assert not eligible({**good, gate: bad}, 0, 300)
    assert not eligible({k: True for k in required - {gate}}, 0, 300)
```

## 8. Troubleshooting — 20 recovery automation failures

| # | Failure | Signal | Operator response |
|---|---|---|---|
| 1 | Wrong kube context | Preflight context mismatch | Stop immediately; require allowlisted context and human approval |
| 2 | Missing namespace | kubectl NotFound | Create only approved disposable destination after review |
| 3 | RBAC denied | Forbidden | Verify least-privilege DR role; never use cluster-admin shortcut |
| 4 | Backup stale | Verified recovery gap exceeds RPO | Block restore; select validated recovery point |
| 5 | Backup partial | Velero PartiallyFailed | Reject partial backup and validate a complete replacement |
| 6 | Object storage denied | AccessDenied | Verify bucket policy, role and KMS grants |
| 7 | Restore collision | AlreadyExists | Use isolated target or approved resource mapping |
| 8 | CRD absent | No matches for kind | Bootstrap matching CRD/controller first |
| 9 | Argo CD unhealthy | Unknown or Degraded | Inspect controller, repo-server, repository credentials and events |
| 10 | Git mirror behind | Missing revision | Block promotion; verify refs and provenance |
| 11 | OCI digest unavailable | Pull failure and confirmed missing digest | Distinguish auth and network failures before restoring the signed artifact |
| 12 | Image policy rejected | Admission denied | Validate signature and trust root |
| 13 | ExternalSecret not ready | SecretSyncError | Check workload identity and provider connectivity |
| 14 | StorageClass missing | PVC references absent class | Use compatible driver or native DB backup |
| 15 | Restore checksum mismatch | Synthetic data differs | Quarantine restore and retry from consistent point |
| 16 | Dual writer possible | Old primary not fenced | Abort promotion; enforce authoritative lease/fence |
| 17 | Synthetic check fails | 5xx or incorrect response | Hold traffic; diagnose service/data dependencies |
| 18 | Telemetry unavailable | No data | Use independent probe; do not claim success |
| 19 | Approval missing | Protected job blocked | Keep automation in plan mode |
| 20 | Rollback ambiguous | Unknown data authority | Stop and escalate to DB owner and incident commander |

## 9. Eight production recovery runbooks

Rehearse these decisions in staging. For every runbook record owner, time, evidence, decision and rollback status. Escalate changes of scope immediately.

### RB-01 Preflight and authorization

**Trigger, procedure and decision gate:** Confirm change ticket, incident authority, approved context, owners, blast radius, safe window and stop conditions. Without execution approval stay in authorized planning scope.

### RB-02 Backup and recovery point selection

**Trigger, procedure and decision gate:** Inspect backup success, timestamp, object-store access, encryption key and database-consistent recovery boundary. Reject stale or incomplete backups.

### RB-03 Control-plane bootstrap

**Trigger, procedure and decision gate:** Rebuild cluster prerequisites, identity, CNI/CSI, policy, secret controller and Argo CD in pinned order. Verify CRDs and AppProjects before Applications.

### RB-04 Safe GitOps reconciliation

**Trigger, procedure and decision gate:** Check immutable source revision, target cluster and pruning settings. Enable synchronization only for approved isolated targets.

### RB-05 Data restore and fencing

**Trigger, procedure and decision gate:** Restore data into isolated target, validate checksums and transactions, prove old-writer isolation and require dual authorization before promotion.

### RB-06 Synthetic traffic recovery

**Trigger, procedure and decision gate:** Validate TLS, DNS, routing and user transactions. Shift traffic only after signed service and data checks.

### RB-07 Rollback and abort

**Trigger, procedure and decision gate:** On unknown context, unexpected resource deletion, split-brain risk, missing telemetry or breached thresholds: stop, isolate, preserve evidence and escalate. After writes, follow Lab 16 before any return to the old site.

### RB-08 Evidence and closure

**Trigger, procedure and decision gate:** Record measured duration and data gap against RTO/RPO, commits, digests, backup IDs, operator actions, failed gates, RCA, follow-up owners and retest date.

## 10. Automated test matrix

These are integration requirements. Sections 5–6 cover access and planning only. Lab 18 tests decision logic with synthetic inputs.

| Test | Expected outcome |
|---|---|
| Approved context + healthy dependencies | Access evidence available for plan review |
| Wrong context or missing change ID | Hard fail before API mutation |
| Missing/partial/stale backup | Restore execution blocked |
| Unverified Git or image digest | Deployment blocked |
| Secrets/KMS inaccessible | Recovery blocked without leaking values |
| Missing CRDs/CSI | Bootstrap gate fails with actionable error |
| Failed data checksum | No writer promotion |
| Old writer not fenced | No secondary promotion |
| Synthetic user transaction fails | No DNS/traffic cutover |
| Rollback owner absent | Execution blocked |
| Telemetry unavailable | No readiness acceptance |

## 11. RTO/RPO measurement

Measure from first business impact until the agreed transaction and SLO remain healthy through the required stability period. Record declaration and first success separately. Compare elapsed duration with the RTO. Compare the time from the latest verified consistent checkpoint after replay to the last possible source write with the RPO. Use impact as that boundary only when writes stopped at impact. Otherwise use the confirmed fence and reconcile intervening acknowledgements. Use synchronized UTC clocks and an independent ledger. If evidence is missing, report unknown.

For example, impact at 12:00, declaration at 12:05, first success at 12:12 and stable recovery at 12:17 give 17 minutes of interruption. With writes stopped at impact, a verified 11:58 checkpoint against a 12:00 failure gives a two-minute gap. A 15-minute RTO fails and a five-minute RPO passes.

## 12. Acceptance scorecard (100 points)

| Area | Points |
|---|---:|
| Recovery ownership and dependency mapping | 10 |
| Environment and authorization gates | 15 |
| Source integrity and policy controls | 10 |
| Backup and restore verification | 15 |
| Bootstrap and GitOps reconciliation | 15 |
| Data consistency and fencing | 15 |
| Synthetic tests and SLO observability | 10 |
| Rollback, audit evidence and retest | 10 |
| **Total** | **100** |

**Pass:** 90/100 or higher **and** every mandatory gate: isolated approved scope, fail-closed authorization, restorable backup, single writer, consistent data, user-facing transaction, both recovery objectives met, safe rollback and independent telemetry. Award points only for demonstrated rows. Missing mandatory proof leaves acceptance pending. Any failed mandatory gate blocks acceptance regardless of score.

## 13. Readiness report template

```text
Change/incident ID:
Environment and approved Kubernetes context:
Operator / reviewer / DB owner / incident commander:
Git commit / signed image digest / Helm version:
Backup ID / backup age / restore checksum:
KMS and secret recovery validation:
Bootstrap dependency checks:
Data consistency / writer fencing evidence:
Synthetic transaction / SLO baseline:
Start UTC / recovered UTC / measured RTO:
Failure boundary / restore point / measured RPO:
Rollback plan and test evidence:
Failed gates / exceptions / corrective actions:
Approval and next drill date:
```

## 14. Cleanup and definition of done

Remove only explicitly labeled disposable resources after verifying original traffic and authoritative data writer. Preserve backups and redacted evidence under the approved retention policy. Chapter completion requires a reproducible plan-only workflow, negative tests that stop before mutation, a successful clean-room restore, verified service and data integrity, and an owner-approved recovery assessment.

### Primary references

- [Inspect a kubeconfig locally](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_config/kubectl_config_view/)
- [GitLab manual jobs and protected environments](https://docs.gitlab.com/ci/jobs/job_control/)
- [GitLab CI Lint](https://docs.gitlab.com/ci/yaml/lint/)
- [Kubernetes dry-run semantics](https://kubernetes.io/docs/reference/using-api/api-concepts/)
- [kubectl authorization checks](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)
- [Velero restore behavior (check installed version)](https://velero.io/docs/main/restore-reference/)
- [Google Cloud recovery planning](https://docs.cloud.google.com/architecture/dr-scenarios-planning-guide)

---

[← Previous · 093](093-enterprise-gitops-business-continuity-chaos-engineering-disaster-recovery-game-days.md) · [GitOps index](../README.md) · [Next · 095 →](095-enterprise-gitops-reliability-disaster-recovery-operational-resilience-capstone.md)
