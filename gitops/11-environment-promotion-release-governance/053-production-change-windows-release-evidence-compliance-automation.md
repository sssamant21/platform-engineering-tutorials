# Chapter 053 — Production Change Windows, Release Evidence and Compliance Automation

**Track:** GitLab CI/CD, Helm, GitOps & Argo CD — Enterprise Tutorial Series  
**Part 11:** Environment Promotion and Release Governance  
**Chapter:** 053 / 100  
**Audience:** Platform Engineers, SREs, DevSecOps, Release Managers, Security and Compliance Teams

> **Safety:** All labs use a production-simulation environment, not customer-serving workloads. Treat change windows as a governance control, not as a substitute for automated technical enforcement. Never expose credentials, raw Secret values, customer data or sensitive audit logs in pipeline artifacts.

## 1. Learning objectives

By completing this chapter, you will be able to:

1. Design standard, normal and emergency production change workflows.
2. Enforce approved deployment windows and release freezes without bypassing GitOps.
3. Integrate GitLab CI/CD release gates, protected branches and approval evidence.
4. Understand the difference between GitLab deployment approvals and Argo CD reconciliation.
5. Build a verifiable release evidence package from GitLab, artifact registry, Argo CD and Kubernetes.
6. Automate preflight and post-deployment compliance checks.
7. Operate emergency changes, failed releases and audit-evidence recovery.
8. Validate governance using reproducible staging labs and acceptance criteria.

## 2. Architecture and trust boundaries

Follow [Chapter 051](051-environment-promotion-architecture-release-governance.md) for the four environments and [Chapter 052](052-gitlab-promotion-pipelines-approval-gates-release-automation.md) for build provenance and promotion order. This lab uses a protected GitLab environment called `prod-sim`. Its Argo CD Application, Project and Kubernetes namespace are all `demo-prod`. The Deployment is `demo-web`. Use only the verified disposable cluster.

The change owner approves the proposed scope. GitLab enforces merge review. After merge, an authorized release controller binds the final GitOps commit to the approval, checks live policy and requests a manual Argo CD sync. Independent collectors then verify deployment, workload health and evidence storage.

**Critical distinction:** GitLab protected environments and deployment approvals gate GitLab deployment jobs when configured and supported. They do **not automatically prevent Argo CD auto-sync** from deploying a merged GitOps commit. For a genuine change-window gate, the system must control the effective action: permission to merge the production GitOps change, a manual Argo CD sync, or another explicitly enforced promotion controller.

An approval comment, calendar entry or pipeline variable alone is not an enforceable boundary.

## 3. Change categories and policy

| Category | Example | Review and scheduling |
| --- | --- | --- |
| Standard | Repeated low-risk, preapproved maintenance | Documented template, automated tests, predefined eligibility |
| Normal | New service version or configuration change | Risk assessment, approvals, scheduled window |
| Emergency | Security fix or outage mitigation | Authorized incident/change commander, documented exception, retrospective review |

Do not use emergency classification to bypass basic identity, logging, artifact integrity or rollback checks. Define who may invoke emergency changes, how approval is recorded, and when retrospective review is due.

## 4. Change record contract

Keep the proposed change ID and reviewed MR head with the MR. The final merge SHA may differ from the source branch SHA. Store its binding in the external release system after merge. Do not try to embed a commit's own SHA in the file that creates that commit. Require fresh approval if the resulting content or scope changes.

This historical JSON fixture represents a trusted policy service response for one normal change. Save as `approval.json` for local tests only. The nested release is the expected candidate. The large repeated values are synthetic. A real service must verify the requester, independent reviewers, immutable artifact provenance, source pipeline, target cluster, MR and rollback evidence. Resolve the operator and environment from authenticated context. Never accept caller-supplied assertions of approval.

```json
{
  "release": {
    "changeId": "CHG-053",
    "classification": "normal",
    "environment": "prod-sim",
    "application": "demo-prod",
    "namespace": "demo-prod",
    "workload": "demo-web",
    "sourceCommit": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "gitopsCommit": "cccccccccccccccccccccccccccccccccccccccc",
    "image": "registry.example.internal/demo/web@sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    "previousDigest": "sha256:dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd",
    "runbook": "runbooks/demo-web-rollback.md"
  },
  "startsAt": "2026-10-20T22:00:00Z",
  "endsAt": "2026-10-20T23:00:00Z",
  "approvedAt": "2026-10-20T21:00:00Z",
  "expiresAt": "2026-10-20T22:50:00Z",
  "approved": true,
  "independentReview": true,
  "operatorAuthorized": true,
  "artifactVerified": true,
  "stagingPassed": true,
  "recoveryReady": true,
  "freeze": false,
  "incident": false
}
```

In production, collect the actual candidate independently from the trusted build record, GitOps merge evidence and rendered target manifest. Resolve the recovery runbook and verify the previous digest is still available. Keep secrets and raw logs outside these records.

## 5. Production change window rules

Use UTC instants and a synchronized service clock. Convert local schedules using their named time zone and resolve ambiguous or nonexistent daylight-saving times before approval. The lab accepts only whole-second UTC timestamps ending in `Z`. The start is inclusive. The end and approval expiry are exclusive. The earlier deadline wins. A revoked approval, active incident, freeze, stale response, untrusted clock or unavailable authority must block a new release.

Save as `check_window.py`. This Python 3.10+ example checks a single lab contract. The caller must supply a fresh authenticated policy response and independently observed candidate. Only the unit tests inject a clock. The production entry point must take its own time and repeat the checks immediately before dispatch.

```python
import json
import re
from datetime import datetime, timezone
from pathlib import Path

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate field")
    return result

def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique)

def utc(value):
    require(isinstance(value, str) and
            re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value),
            "expected UTC seconds")
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)

def evaluate(policy, candidate, now):
    positive = {"approved", "independentReview", "operatorAuthorized",
                "artifactVerified", "stagingPassed", "recoveryReady"}
    times = {"startsAt", "endsAt", "approvedAt", "expiresAt"}
    require(type(policy) is dict and set(policy) ==
            positive | times | {"release", "freeze", "incident"}, "policy shape")
    require(all(policy[k] is True for k in positive), "missing approval or evidence")
    require(policy["freeze"] is False and policy["incident"] is False, "blocked")
    fixed = dict(classification="normal", environment="prod-sim",
                 application="demo-prod", namespace="demo-prod", workload="demo-web",
                 runbook="runbooks/demo-web-rollback.md")
    fields = set(fixed) | {"changeId", "sourceCommit", "gitopsCommit", "image", "previousDigest"}
    require(type(candidate) is dict and set(candidate) == fields and
            all(type(v) is str for v in candidate.values()), "candidate shape")
    require(candidate == policy["release"], "release mismatch")
    require(all(candidate[k] == v for k, v in fixed.items()), "wrong scope")
    require(re.fullmatch(r"CHG-[0-9]+", candidate["changeId"]), "change ID")
    for key in ("sourceCommit", "gitopsCommit"):
        require(re.fullmatch(r"[0-9a-f]{40}", candidate[key]) and
                candidate[key] != "0" * 40, "invalid commit")
    require(re.fullmatch(r"registry[.]example[.]internal/demo/web@sha256:[0-9a-f]{64}",
                         candidate["image"]), "invalid image")
    require(re.fullmatch(r"sha256:[0-9a-f]{64}", candidate["previousDigest"]) and
            not candidate["image"].endswith(candidate["previousDigest"]), "rollback digest")
    start, end = utc(policy["startsAt"]), utc(policy["endsAt"])
    approved, expiry = utc(policy["approvedAt"]), utc(policy["expiresAt"])
    require(now.tzinfo is not None and now.utcoffset() is not None, "naive clock")
    require(start <= now < end and approved <= now < expiry, "outside authorization")
    return min(end, expiry)

def check_now(policy, candidate):
    return evaluate(policy, candidate, datetime.now(timezone.utc))
```

Only a successful return permits the controller to continue its remaining checks. Reject errors and missing inputs. The returned deadline is not a reusable permit. If policy requires completion within the window, reserve time for rollout, observation and recovery. Document how an in-flight operation is handled at expiry. A time check cannot stop an operation already underway.

## 6. Enforceable GitLab release design

Use a protected GitOps default branch with required approvals and the [Chapter 051](051-environment-promotion-architecture-release-governance.md) ownership rules. Restrict who can change the Application, release controller, CI definition and sync permissions. In this exercise only the release controller can perform the simulation sync. Remove other deployment paths or explicitly govern and audit emergency access.

The following GitOps pipeline is an **integration skeleton**. Supply reviewed scripts and digest-pinned runner images. The MR pipeline checks proposed content without deployment credentials. The protected push pipeline validates the merged candidate. A manual deployment job requests a controlled release using the merged revision.

```yaml
stages: [validate, evidence, release]

.reviewed_pipeline:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true"'

validate_change:
  extends: .reviewed_pipeline
  stage: validate
  image: registry.example.internal/ci/policy-tools:PINNED_VERSION
  script:
    - ./ci/validate_candidate.sh "$CI_COMMIT_SHA"

collect_preflight_evidence:
  extends: .reviewed_pipeline
  stage: evidence
  image: registry.example.internal/ci/audit-tools:PINNED_VERSION
  script:
    - ./ci/collect_preflight.sh "$CI_COMMIT_SHA"
  artifacts:
    paths: [evidence/preflight.json]
    expire_in: 7 days

release_prod_sim:
  stage: release
  image: registry.example.internal/ci/release-tools:PINNED_VERSION
  resource_group: prod-sim-release
  environment:
    name: prod-sim
  interruptible: false
  allow_failure: false
  rules:
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true"'
      changes:
        - apps/demo-web/overlays/prod/kustomization.yaml
      when: manual
  script:
    - ./ci/request_controlled_sync.sh prod-sim "$CI_COMMIT_SHA"
    - ./ci/verify_deployed_revision.sh "$CI_COMMIT_SHA"
    - ./ci/archive_redacted_evidence.sh "$CI_COMMIT_SHA"
```

Require the production proposal to change only that overlay's digest. Route shared base, policy, Application and mixed changes through separate protected review. A path filter alone cannot enforce scope. Check the exact diff in both the required pipeline and the trusted controller.

Protect `prod-sim` and configure eligible deployers and independent deployment approval where supported. After approval the job still requires manual execution. A resource group serializes jobs within this project. It cannot prevent another system from syncing or stop a stale job. The controller must independently verify the current protected HEAD, approved MR and release order, reject stale jobs, acquire the target lock and recheck live policy at dispatch. Record operation identity before any retry. GitLab job success must require verified deployment and archived evidence.

If auto-sync is enabled elsewhere, an in-window merge can still be reconciled after the window closes. Govern actual sync initiation too. Evaluate AppProject sync windows, including manual exceptions, as an additional control and test the effective policy. They do not validate a particular change ticket.

## 7. Freeze calendar and exceptions

Maintain a controlled calendar for blackout periods such as major business events, financial close, migration freezes and high-traffic windows.

GitLab exposes `CI_DEPLOY_FREEZE` before pipeline creation. A queued job can cross a freeze boundary. Never infer the current freeze state from an earlier pipeline snapshot.

Suggested policy:

- Normal changes are denied during a freeze.
- Standard changes follow explicitly documented freeze exemptions, if any.
- Emergency changes require a separate authorized incident workflow.
- A freeze override records the approving authority, reason, scope and expiry.
- CI and promotion controllers query a protected authoritative source rather than a developer-controlled file alone.

A freeze rule must be evaluated **again immediately before the effective production action**, not just when the MR was created.

## 8. Release evidence model

| Evidence source | Required fields | Purpose |
| --- | --- | --- |
| GitLab source repository | Source commit, author, pipeline | Prove what was built |
| Container registry | Digest, signature/provenance, SBOM reference | Prove artifact identity |
| GitOps repository | MR, reviewers, approved commit | Prove desired-state authorization |
| Change system | Change ID, classification, window, approval | Prove scheduling/governance |
| Argo CD | Application, sync operation, revision, result | Prove reconciliation action |
| Kubernetes | Workload image digest, readiness, audit event | Prove observed deployment |
| Monitoring | Smoke tests, SLO signals, rollback status | Prove operational outcome |

**Evidence integrity:** Preserve timestamps, source IDs and hashes. Use access-controlled, retention-governed storage with immutability or tamper-evident controls appropriate to the compliance requirements. An ordinary mutable CI artifact is not, by itself, an immutable audit archive.

## 9. Evidence manifest and hashing

Save this synthetic record as `evidence/release.json` for the local integrity drill. Use actual protected evidence references for a live assessment. Keep the source record separate from the approved snapshot and compare identities before archiving.

```json
{
  "schemaVersion": 1,
  "changeId": "CHG-053",
  "environment": "prod-sim",
  "application": "demo-prod",
  "namespace": "demo-prod",
  "workload": "demo-web",
  "sourceCommit": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "gitopsCommit": "cccccccccccccccccccccccccccccccccccccccc",
  "image": "registry.example.internal/demo/web@sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "approvalReference": "lab-approval-053",
  "actor": "lab-release-controller",
  "operation": "lab-operation-053",
  "startedAt": "2026-10-20T22:10:00Z",
  "collectedAt": "2026-10-20T22:30:00Z",
  "sync": "Synced",
  "health": "Healthy",
  "runtimeEvidence": "lab-runtime-053",
  "smokeEvidence": "lab-smoke-053"
}
```

```bash
set -eu -o pipefail
umask 077
python3 - <<'PY'
from check_window import load, evaluate, utc, require

policy = load("approval.json")
record = load("evidence/release.json")
expected = {"schemaVersion", "changeId", "environment", "application", "namespace",
            "workload", "sourceCommit", "gitopsCommit", "image", "approvalReference",
            "actor", "operation", "startedAt", "collectedAt", "sync", "health",
            "runtimeEvidence", "smokeEvidence"}
require(type(record) is dict and set(record) == expected and
        type(record["schemaVersion"]) is int and record["schemaVersion"] == 1,
        "unexpected evidence schema")
candidate = policy["release"].copy()
for key in ("changeId", "environment", "application", "namespace", "workload",
            "sourceCommit", "gitopsCommit", "image"):
    require(record[key] == candidate[key], "evidence mismatch")
start = utc(record["startedAt"])
evaluate(policy, candidate, start)
require(utc(record["collectedAt"]) >= start, "collection predates dispatch")
require(record["sync"] == "Synced" and record["health"] == "Healthy", "unhealthy release")
for key in ("approvalReference", "actor", "operation", "runtimeEvidence", "smokeEvidence"):
    require(type(record[key]) is str and record[key].strip(), "missing evidence reference")
print("Local consistency checks passed")
PY
sha256sum evidence/release.json > evidence/release.sha256
```

This retrospective check assumes a preserved policy snapshot for the actual dispatch time. It cannot authenticate the actor, prove the clock was accurate or establish that a reference points to genuine evidence. Verify those separately. Hash the exact archived bytes and preserve the expected checksum independently. A checksum cannot authenticate its own author. Keep failed outcomes as incident evidence even when the success check rejects them.

## 10. Preflight validation

Use the verified [Chapter 038](../08-argocd-fundamentals-installation/038-argocd-cli-ui-authentication-repository-connectivity.md) helpers with an authorized read-only reviewer. Match the environment and credential scope to the approved disposable target. Read the GitOps revision from the independently authenticated release record.

```bash
set -eu -o pipefail
read -r -p "Approved merged GitOps commit: " rev
[[ "$rev" =~ ^[0-9a-f]{40}$ && ! "$rev" =~ ^0{40}$ ]] || exit 1
verify_target() {
  lab_argo app get demo-prod --app-namespace argocd --refresh --timeout 60 -o json |
    jq -se --arg rev "$rev" '
      select(length == 1) | .[0] |
      ((.spec | keys) - ["project","destination","source","sources","syncPolicy","ignoreDifferences"] == []) and
      .metadata.name == "demo-prod" and .metadata.namespace == "argocd" and
      .metadata.deletionTimestamp == null and (.metadata.ownerReferences // []) == [] and
      .spec.project == "demo-prod" and .operation == null and
      (.metadata.finalizers // []) == [] and
      (.status.operationState.phase != "Running" and .status.operationState.phase != "Terminating") and
      .spec.destination == {server:"https://kubernetes.default.svc",namespace:"demo-prod"} and
      .spec.source == {repoURL:"https://gitlab.example.internal/platform/gitops-config.git",
        targetRevision:"main",path:"apps/demo-web/overlays/prod"} and
      (.spec.sources // []) == [] and (.spec.syncPolicy // {}) == {} and
      (.spec.ignoreDifferences // []) == [] and .status.sync.revision == $rev and
      (.status.sync.status == "Synced" or .status.sync.status == "OutOfSync") and
      ([.status.conditions[]? | select(.type | test("Error$|Warning$"))] | length) == 0'
}
verify_target || exit 1
rc=0
lab_argo app diff demo-prod --app-namespace argocd --revision "$rev" --diff-exit-code 42 || rc=$?
case "$rc" in
  0) echo "No change. Verify existing deployment history." ;;
  42) echo "Review the exact diff. No sync has been authorized." ;;
  *) exit "$rc" ;;
esac
```

Verify the desired image against the approved digest using [Chapter 051](051-environment-promotion-architecture-release-governance.md)'s render check. Confirm the preceding gates, artifact policy, active window, absence of freezes or competing operations, recovery owner and on-call coverage. A passing preflight never grants lasting permission. Keep the diff private. Only the section 6 workflow can request a release in this exercise.

## 11. Lab A — Change-window allow/deny tests

Save the following as `test_window.py` next to `check_window.py`. Run `python3 -m unittest -v test_window`. These deterministic tests replay the historical fixture without altering the system clock.

```python
import unittest
from copy import deepcopy
from check_window import evaluate, load, utc

class Window(unittest.TestCase):
    def setUp(self):
        self.policy = load("approval.json")
        self.release = deepcopy(self.policy["release"])

    def test_interval(self):
        for clock, allowed in [("21:59:59", False), ("22:00:00", True),
                               ("22:49:59", True), ("22:50:00", False),
                               ("23:00:00", False)]:
            now = utc("2026-10-20T" + clock + "Z")
            with self.subTest(clock=clock):
                if allowed:
                    self.assertEqual(evaluate(self.policy, self.release, now),
                                     utc(self.policy["expiresAt"]))
                else:
                    with self.assertRaises(ValueError):
                        evaluate(self.policy, self.release, now)

    def test_end_exclusive(self):
        self.policy["expiresAt"] = "2026-10-21T00:00:00Z"
        with self.assertRaises(ValueError):
            evaluate(self.policy, self.release, utc(self.policy["endsAt"]))

    def test_policy_change(self):
        now = utc("2026-10-20T22:10:00Z")
        for key, value in (("freeze", True), ("incident", True), ("approved", False),
                           ("operatorAuthorized", False), ("stagingPassed", "true"),
                           ("approvedAt", "2026-10-20T22:11:00Z"),
                           ("endsAt", self.policy["startsAt"])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                evaluate({**self.policy, key: value}, self.release, now)

    def test_wrong_candidate(self):
        for key in ("environment", "gitopsCommit", "image", "sourceCommit"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                evaluate(self.policy, {**self.release, key: "other"},
                         utc("2026-10-20T22:10:00Z"))

    def test_invalid_times(self):
        for value in ("2026-10-20T22:00:00", "2026-02-30T22:00:00Z", "invalid"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                utc(value)
```

The clock must come from the protected service in live use. A failed lookup, missing field, parsing error or invalid policy must stop dispatch.

## 12. Lab B — Approval and freeze enforcement

In a disposable GitLab project:

1. Protect the GitOps default branch.
2. Require production-simulation CODEOWNERS and independent MR approvals.
3. Test direct push restrictions using a developer identity in the isolated project.
4. Attempt a merge without the required approvals.
5. Mark a test freeze active in the authoritative lab policy source.
6. Start with an already approved, queued job. Confirm the fresh freeze check prevents sync and records the reason. Repeat with expired approval, moved HEAD and an unavailable policy service.
7. Remove the freeze using an approved administrative action and revalidate.

**Pass:** direct pushes, unapproved merges and frozen releases are blocked and auditable. Do not use an administrator token to simulate a normal developer.

## 13. Lab C — Collect end-to-end release evidence

After an approved simulation deployment, use the section 10 session. Confirm the operation belongs to this change using the controller record, initiator and timestamps. The latest status alone can describe an earlier release. If a newer change has already superseded it, obtain the preserved operation record.

```bash
read -r -p "Approved image digest: " digest
[[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]] || exit 1
verify_target || exit 1
lab_argo app get demo-prod --app-namespace argocd -o json |
  jq -se --arg rev "$rev" '
    select(length == 1) | .[0] |
    .status.operationState.phase == "Succeeded" and
    .status.operationState.syncResult.revision == $rev and
    .status.sync.revision == $rev and .status.sync.status == "Synced" and
    .status.health.status == "Healthy"'
lab_kube -n demo-prod rollout status deployment/demo-web --timeout=180s
lab_kube -n demo-prod get deployment demo-web -o json |
  jq -se --arg image "registry.example.internal/demo/web@$digest" '
    select(length == 1) | .[0] |
    .metadata.namespace == "demo-prod" and .metadata.name == "demo-web" and
    .metadata.deletionTimestamp == null and .metadata.generation != null and
    .metadata.generation == .status.observedGeneration and
    .status.replicas == 3 and .status.availableReplicas == 3 and
    .spec.replicas == 3 and .status.updatedReplicas == 3 and .status.readyReplicas == 3 and
    (.spec.template.spec.containers | length) == 1 and
    [.spec.template.spec.containers[] | select(.name == "web") | .image] == [$image]'
lab_kube -n demo-prod get pods -l app=demo-web -o json |
  jq -se 'select(length == 1) | .[0] |
    [.items[] | select(.metadata.deletionTimestamp == null) |
    select(.metadata.namespace == "demo-prod") |
    {pod:.metadata.name,uid:.metadata.uid,owners:.metadata.ownerReferences,
     runtime:[.status.containerStatuses[]? | select(.name=="web") | {ready,imageID}]}] |
    select(length == 3 and (map(.uid) | unique | length) == 3 and
      (map(.pod) | unique | length) == 3 and all(.[];
      (.uid | type == "string" and length > 0) and
      (.pod | type == "string" and length > 0) and
      (.runtime | length) == 1 and .runtime[0].ready == true and
      (.runtime[0].imageID | type == "string" and length > 0)))'
lab_kube -n demo-prod get endpointslices -l kubernetes.io/service-name=demo-web
```

Require three distinct non-terminating Pod identities. Repeated rows cannot establish three replicas. Trace Pods through the current ReplicaSet to the Deployment. Verify each running container against registry evidence, allowing for the appropriate platform manifest of an approved image index. The Deployment template alone does not establish runtime identity. Check ready endpoints, smoke results and SLOs over the agreed window. Require redacted audit evidence for all links in section 8.

## 14. Lab D — Simulate evidence loss and recovery

First complete section 9 with synthetic data. Use two temporary directories to model separate storage roles. This simulation changes only a disposable copy. Local directories under one identity do not establish independent trust.

```bash
set -eu -o pipefail
umask 077
archive=$(mktemp -d)
trial=$(mktemp -d)
sha256sum -c evidence/release.sha256
cp evidence/release.json "$archive/original.json"
mkdir "$trial/evidence"
cp evidence/release.json "$trial/evidence/release.json"
trusted="$PWD/evidence/release.sha256"
(
  cd "$trial"
  sha256sum -c "$trusted"
  printf '\n' >> evidence/release.json
  if sha256sum -c "$trusted"; then exit 1; fi
  cp "$archive/original.json" evidence/release.json
  sha256sum -c "$trusted"
)
cmp evidence/release.json "$trial/evidence/release.json"
```

Expect success, a checksum mismatch after the added newline and success after recovery. Investigate any I/O error separately. Remove only the temporary copies after verification. For a live test retrieve the original and authenticated checksum from independently protected systems. Verify actor, retrieval audit, retention and recovery time.

## 15. Lab E — Emergency change tabletop

**Scenario:** A severe staging-simulation vulnerability requires immediate remediation during a freeze.

1. Open an emergency change record with incident reference.
2. Identify authorized emergency approver and incident commander.
3. Confirm artifact integrity, blast radius and rollback owner.
4. Record the freeze exception with expiry and scope.
5. Walk through the separate emergency policy and protected release path. The normal section 5 validator must reject emergency classification.
6. Validate application health and monitor for regressions.
7. Perform retrospective review and remove temporary permissions.

**Pass:** the exception is narrow, time-bound, logged and independently reviewed after resolution. No permanent admin privilege is introduced.

## 16. Compliance automation design

A reliable compliance pipeline checks **policy as code** rather than relying solely on manual checklists.

Suggested checks include the following.

- Change record schema and required fields.
- Allowed environment and approved release classification.
- Artifact digest format and provenance.
- Protected GitOps path and CODEOWNERS approval state.
- Freeze/window authorization from a trusted source.
- AppProject source/destination and Kubernetes admission policy.
- Expected Git revision and deployed digest.
- Redacted evidence package completeness.
- Required reviewer sign-off and retention destination.

Use OPA/Conftest, a schema validator or another approved policy engine. CI checks are advisory if privileged users can bypass the enforcement path; regularly test negative cases.

## 17. Monitoring and alerting

| Detection | Source | Response |
| --- | --- | --- |
| Production sync outside window | Argo CD event + change calendar | Security/release review |
| GitOps branch protection changed | GitLab audit | Investigate and restore policy |
| Missing deployment evidence | Evidence pipeline | Hold release closure |
| Unapproved digest deployed | Kubernetes workload vs release record | Stop promotion, investigate |
| Emergency override active after expiry | Change system | Revoke exception |
| Repeated approval failures | GitLab audit | Investigate permissions or abuse |
| Argo CD OutOfSync after approved merge | Argo CD status | Diagnose reconciliation |
| Post-release SLO regression | Metrics/APM | Roll back or mitigate |

Define alerts to distinguish planned emergency changes from suspicious activity; do not suppress evidence collection during incidents.

## 18. Ten troubleshooting scenarios

| # | Symptom | Likely cause | Resolution |
| --- | --- | --- | --- |
| 1 | Release denied during valid window | Clock/timezone or policy lookup | Verify UTC conversion and approved record |
| 2 | Release allowed during freeze | Gate checked only at MR creation | Recheck at effective deployment action |
| 3 | Deployment occurred before approval | Argo CD auto-sync after merge | Move gate to protected merge or controlled sync |
| 4 | GitLab approvals appear missing | Tier/settings/CODEOWNERS configuration | Validate enforcement with negative test |
| 5 | CI evidence artifact missing | Expiry or failed upload | Restore from controlled audit archive |
| 6 | Checksum mismatch | Archived bytes changed or wrong reference | Compare trusted hash and recover original |
| 7 | Argo CD Synced but wrong image | Incorrect source/digest record | Compare desired and observed workload digests |
| 8 | Change window expired mid-release | Long-running rollout | Apply documented continuation/abort policy |
| 9 | Emergency override remains active | Missing expiry/revocation automation | Revoke and audit scope |
| 10 | Audit shows sync but no actor | Identity/correlation gap | Correlate IdP, Argo CD, GitLab and K8s audit |

## 19. Production runbook — scheduled release

**T-60 minutes:** confirm owner, change approval, freeze status, artifact integrity, staging evidence, monitoring and rollback readiness.

**At window start:** revalidate approval and window against the trusted source; permit the protected GitOps merge or authorized manual sync; record the exact action time and actor.

**During rollout:** watch Argo CD revision, Kubernetes readiness, application smoke tests and error/latency metrics. Pause subsequent promotions on regression.

**At completion:** verify observed image digest, release revision, health and SLOs; collect redacted evidence; archive with retention controls; close the change only after validation.

## 20. Production runbook — unauthorized or out-of-window release

1. Declare the incident and identify the affected application/cluster.
2. Preserve GitLab, Argo CD, Kubernetes and identity audit evidence.
3. Determine whether the release is still progressing and whether customers are affected.
4. Stop subsequent promotions using approved controls; avoid broad control-plane disruption.
5. Validate the actual deployed digest and Git revision.
6. Restore reviewed known-good state if necessary and safe.
7. Revoke compromised credentials or overrides using the identity owner.
8. Repair the missing enforcement boundary and add a regression test.
9. Record root cause, detection gap, incident owner and follow-up deadline.

Do not delete audit logs, blindly disable Argo CD or assume reverting Git also reverses external data migrations.

## 21. Rollback and cleanup

For application rollback, revert the approved GitOps promotion to a previously tested digest, reconcile and verify readiness. For policy rollback, restore the last reviewed approval/window configuration without enabling broad bypasses. Database migrations and external side effects require separate recovery plans.

After labs, close temporary change records without deleting their history. Revoke temporary overrides and retire disposable branches. Preserve redacted evidence under the agreed retention policy. Do not remove shared production resources.

## 22. Acceptance criteria

- [ ] Change classifications, approvers and escalation paths are documented.
- [ ] Change windows and freezes are checked at the effective deployment boundary.
- [ ] GitLab protected branches and required approvals are enforced.
- [ ] Argo CD auto-sync cannot bypass the intended release governance.
- [ ] Approved source, GitOps revision and immutable image digest are linked.
- [ ] Staging validation and production-simulation health checks pass.
- [ ] Emergency override is time-bound, scoped and auditable.
- [ ] Evidence includes change ID, approvals, actor, revision and observed digest.
- [ ] Evidence archive has appropriate access, integrity and retention controls.
- [ ] Unauthorized and out-of-window negative tests are denied.
- [ ] Incident, rollback and evidence-recovery runbooks are tested.
- [ ] Security, release and platform owners sign off.

Record PASS, FAIL or NOT TESTED for each control with the test mode, reviewer and redacted evidence. A local fixture cannot certify live compliance.

## 23. Knowledge check

1. Why does a GitLab deployment approval not automatically gate Argo CD auto-sync?
2. Where should a change-window check occur for an auto-sync production Application?
3. Why is a pipeline-supplied timestamp not proof of approval?
4. What distinguishes a standard change from an emergency change?
5. How can a checksum support evidence integrity, and what are its limits?
6. Which sources establish that an approved digest actually ran in Kubernetes?
7. What should happen when a deployment continues beyond its window?
8. Why should evidence be retained outside ordinary short-lived CI artifacts?

## 24. References

- [jq input streams and exit status](https://jqlang.org/manual/)

- [Kubernetes object names and UIDs](https://kubernetes.io/docs/concepts/overview/working-with-objects/names/)

- [GitLab Protected Branches](https://docs.gitlab.com/user/project/repository/branches/protected/)
- [GitLab Merge Request Approvals](https://docs.gitlab.com/user/project/merge_requests/approvals/)
- [GitLab Protected Environments](https://docs.gitlab.com/ci/environments/protected_environments/)
- [GitLab Deployment Approvals](https://docs.gitlab.com/ci/environments/deployment_approvals/)
- [GitLab Job Artifacts](https://docs.gitlab.com/ci/jobs/job_artifacts/)
- [Argo CD Automated Sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Argo CD Sync Options](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-options/)
- [Kubernetes Auditing](https://kubernetes.io/docs/tasks/debug/debug-cluster/audit/)
- [GitLab predefined variables](https://docs.gitlab.com/ci/variables/predefined_variables/)
- [Argo CD sync windows](https://argo-cd.readthedocs.io/en/stable/user-guide/sync_windows/)
- [Python datetime](https://docs.python.org/3/library/datetime.html)

---

[← Previous · 052](052-gitlab-promotion-pipelines-approval-gates-release-automation.md) · [GitOps index](../README.md) · [Next · 054 →](054-gitops-release-rollback-disaster-recovery-deployment-safety-controls.md)
