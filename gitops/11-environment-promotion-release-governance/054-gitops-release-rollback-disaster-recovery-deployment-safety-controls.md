# Chapter 054 — GitOps Release Rollback, Disaster Recovery and Deployment Safety Controls

**Track:** GitLab CI/CD, Helm, GitOps & Argo CD — Enterprise Tutorial Series  
**Part 11:** Environment Promotion and Release Governance  
**Chapter:** 054 / 100  
**Audience:** Platform Engineers, SREs, Release Managers, DevSecOps, Database Reliability Engineers

> **Safety:** Run destructive and failure-injection exercises only in disposable staging clusters. A Git revert does not automatically restore databases, external state or deleted resources. Never enable automated pruning or forceful rollback against production without an approved impact assessment.

## 1. Learning objectives

After this chapter, you can:

1. Distinguish deployment rollback, configuration revert, roll-forward, and disaster recovery.
2. Select a recovery strategy based on failure mode and data compatibility.
3. Explain why Argo CD history rollback differs from GitOps source-of-truth rollback.
4. Design safe Kubernetes rollout settings, health probes, and disruption controls.
5. Handle database expand-and-contract migrations and irreversible state changes.
6. Build automated release validation, promotion holds, and recovery evidence.
7. Recover from Git, registry, Argo CD, cluster, and secret-management outages.
8. Execute production-style recovery labs with measurable RTO and RPO objectives.

## 2. Reference architecture

Use the four-overlay Kustomize repository from [Chapter 051](../11-environment-promotion-release-governance/051-environment-promotion-architecture-release-governance.md), including its Service, render checker and per-environment Projects. This chapter uses the standalone `demo-staging` Application and namespace with manual sync. Keep the other environments unchanged. The release owner freezes promotions, the application and data owners decide whether the old version can safely run, and the platform operator verifies the approved recovery. Use the verified Bash helpers from [Chapter 038](../08-argocd-fundamentals-installation/038-argocd-cli-ui-authentication-repository-connectivity.md) for live commands only.

**Core principle:** Git is authoritative for declared configuration. Kubernetes runtime state and external data systems are separate recovery domains. Restoring a Deployment spec does not restore lost database records or reverse a schema migration.

## 3. Recovery terminology and decision table

| Mechanism | Restores | Does not restore |
| --- | --- | --- |
| Git revert | An inverse change on top of current Git history | Stateful data, external side effects |
| Argo CD sync to reverted Git | Live resources toward reviewed desired state | Data changes or deleted external assets |
| Kubernetes rollout undo | A retained Pod template revision | Durable Git source; Argo CD may overwrite it |
| Argo CD historical rollback | Historical application deployment when supported | Future Git auto-sync reconciliation; database state |
| Roll forward | Service through a reviewed fix | Automatically undo previous data loss |
| Database PITR | Database to supported point in time | Other systems' independent state |
| Cluster/Argo CD DR | Control plane or workload platform state | Unbacked external data and missing Git artifacts |

**Decision rule:** prefer a reviewed GitOps revert for reversible application/configuration failures. Use roll-forward when reverting is unsafe due to schema or protocol changes. Use backup/restore for confirmed state loss, subject to recovery-point and consistency requirements.

## 4. Failure classification and blast radius

| Failure | Impact | First response |
| --- | --- | --- |
| Bad container image | Pods crash, readiness fails | Stop promotions; revert approved digest |
| Bad Helm/Kustomize values | Wrong resources or config | Revert configuration commit |
| Wrong GitOps target revision | Unintended release | Restore approved revision and audit actor |
| Broken database migration | Schema/data incompatibility | Stop writes as appropriate; DBRE-led recovery |
| Argo CD outage | Reconciliation delayed | Repair GitOps control plane |
| Registry outage | New image pulls fail | Restore registry/cache or defer rollout |
| Git provider outage | New manifest fetch fails | Restore Git access; avoid uncontrolled changes |
| Cluster failure | Workloads and API unavailable | Invoke platform DR procedure |
| Secret rotation failure | Authentication failures | Restore valid credential through secret manager |
| Accidental prune | Resources removed | Restore manifests; recover persistent data separately |

## 5. Safety controls before every production release

Use multiple independent controls:

- Protected GitOps branches, CODEOWNERS, independent approvals and signed release evidence.
- Immutable image digest, SBOM, signature and policy validation.
- Staging smoke tests, health checks and performance baselines.
- Explicit AppProject sources/destinations and Kubernetes RBAC/admission policies.
- Readiness/startup probes, resource requests and sensible rollout strategy.
- Change window, deployment freeze and rollback owner.
- Tested database compatibility and backup/restore procedures.
- Auditable release revision, observed digest and post-release SLO checks.

Argo CD sync status indicates desired/live reconciliation; it does not prove end-user functionality. Include application-level tests.

## 6. Kubernetes rollout safety

This offline example is the effective Staging Deployment after the overlay is rendered. Fold any desired changes into reviewed Kustomize inputs before the drill. Never apply it alongside the GitOps-owned Deployment. Use a verified non-root image that can serve both endpoints on port 8080 with a read-only root filesystem.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo-web
  namespace: demo-staging
spec:
  replicas: 2
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0
  minReadySeconds: 10
  progressDeadlineSeconds: 180
  selector:
    matchLabels:
      app: demo-web
  template:
    metadata:
      labels:
        app: demo-web
    spec:
      terminationGracePeriodSeconds: 30
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: web
          image: registry.example.internal/demo/web@sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities: {drop: ["ALL"]}
          ports:
            - containerPort: 8080
          startupProbe:
            httpGet:
              path: /healthz
              port: 8080
            failureThreshold: 30
            periodSeconds: 2
          readinessProbe:
            httpGet:
              path: /readyz
              port: 8080
            periodSeconds: 5
          livenessProbe:
            httpGet:
              path: /healthz
              port: 8080
            periodSeconds: 10
          resources:
            requests:
              cpu: 100m
              memory: 128Mi
            limits:
              cpu: 500m
              memory: 512Mi
```

The repeated digest is synthetic. The Chapter 051 baseline serves `/healthz`. Verify `/readyz` separately before adopting this example. A startup probe delays readiness and liveness checks until startup succeeds. Thirty failures at two-second intervals give a nominal 60-second startup budget. Readiness failure removes a Pod from normal Service traffic. At the configured failure threshold the kubelet terminates the failing container. The Deployment’s Always restart policy causes a restart. Keep liveness independent of downstream outages.

With two desired replicas the Deployment can surge to three non-terminating Pods and aims to retain two available replicas during the update. Allow extra capacity for terminating Pods. A Ready Pod must remain ready for ten seconds to count as available. A stalled rollout can report `ProgressDeadlineExceeded` after 180 seconds without progress. Kubernetes does not automatically undo the revision. Neither zero configured unavailability nor a disruption budget guarantees zero user impact. PDBs do not constrain the Deployment controller's own rolling updates.

```bash
lab_kube -n demo-staging rollout status deploy/demo-web --timeout=5m
lab_kube -n demo-staging get deploy demo-web -o wide
lab_kube -n demo-staging get pods -l app=demo-web -o wide
```

## 7. GitOps revert versus Kubernetes rollback

### Prepare a reviewable rollback

Use a fresh, disposable checkout of the approved GitOps repository with Bash, Git, Python 3.10+, PyYAML and kubectl. Verify the origin, complete history and trusted validation scripts. Freeze competing releases. Start from the current protected branch tip, even when another environment has advanced. Identify the **actual single-parent promotion commit** that changed the Staging digest. The failed Argo CD revision may be a later merge commit. Confirm their relationship using release evidence.

The following exercise accepts exactly one digest substitution in the [Chapter 051](051-environment-promotion-architecture-release-governance.md) overlay. It requires a regular 100644 overlay and stops on merge commits, mixed changes, a dirty checkout or a later Staging edit. It permits unrelated later changes elsewhere. Use an individually reviewed corrective MR for cases outside these constraints. Never guess a merge parent.

```bash
set -eu -o pipefail
git fetch origin main
tip=$(git rev-parse --verify 'FETCH_HEAD^{commit}')
dirty=$(git status --porcelain --untracked-files=all)
[[ -z "$dirty" && "$(git rev-parse HEAD)" == "$tip" ]] || exit 1
read -r -p "Failed promotion commit: " failed
read -r -p "Failed image digest: " bad
read -r -p "Approved rollback digest: " good
[[ "$failed" =~ ^[0-9a-f]{40}$ && "$bad" =~ ^sha256:[0-9a-f]{64}$ ]] || exit 1
[[ "$good" =~ ^sha256:[0-9a-f]{64}$ && "$good" != "$bad" ]] || exit 1
git merge-base --is-ancestor "$failed" "$tip"
overlay=apps/demo-web/overlays/staging/kustomization.yaml
python3 - "$failed" "$tip" "$overlay" "$bad" "$good" <<'PY'
import subprocess
import sys

failed, tip, path, bad, good = sys.argv[1:]
def git(*args):
    return subprocess.check_output(["git", *args])

parents = git("rev-list", "--parents", "-n", "1", failed).split()
if len(parents) != 2:
    raise SystemExit("Require a single-parent promotion")
parent = parents[1].decode()
if git("diff", "--no-renames", "--name-only", "-z", parent, failed) != path.encode() + b"\0":
    raise SystemExit("Unexpected changed paths")
if git("rev-list", "-1", tip, "--", path).strip().decode() != failed:
    raise SystemExit("Staging has moved")
for rev in (parent, failed, tip):
    if not git("ls-tree", rev, "--", path).startswith(b"100644 blob "):
        raise SystemExit("Require a regular non-executable overlay")
old, new = (git("show", rev + ":" + path) for rev in (parent, failed))
needle = ("digest: " + good).encode()
if old.count(needle) != 1 or old.replace(needle, ("digest: " + bad).encode()) != new:
    raise SystemExit("Expected only the approved digest substitution")
PY
python3 policies/check-render.py staging "$bad"
git switch -c "recovery/staging-$failed" "$tip"
git revert --no-commit "$failed"
git diff --cached --check
git diff --cached --exit-code "$failed^" -- "$overlay"
git diff --cached --exit-code "$tip" -- . ":(exclude)$overlay"
python3 policies/check-render.py staging "$good"
git diff --cached -- "$overlay"
```

Stop on any failure. Keep conflicts out of the release path. Inspect `git status` and use `git revert --abort` only when a revert is in progress. A completed no-commit revert can leave staged changes without an active sequencer. Preserve evidence and use a fresh checkout rather than resetting shared work.

Review the entire rendered change against the approved baseline, including shared base files. Run peer render checks using each peer's own approved digest. A digest-only change cannot establish compatibility with newer shared configuration. Once reviewed, commit on the recovery branch and open an MR through the protected process in [Chapter 052](../11-environment-promotion-release-governance/052-gitlab-promotion-pipelines-approval-gates-release-automation.md). Revalidate the latest target and proposal at merge. Never push directly to main.

```bash
[[ "$(git branch --show-current)" == "recovery/staging-$failed" ]] || exit 1
[[ "$(git rev-parse HEAD)" == "$tip" ]] || exit 1
git diff --exit-code
git diff --cached --exit-code "$failed^" -- "$overlay"
git diff --cached --exit-code "$tip" -- . ":(exclude)$overlay"
git commit -m "Restore approved Staging digest after $failed"
```

### Distinguish recovery mechanisms

```bash
lab_kube -n demo-staging rollout history deploy/demo-web
lab_argo app history demo-staging --app-namespace argocd
```

Kubernetes rollout history records retained Pod templates. A live undo leaves Git unchanged and a later sync can reintroduce the failure. Argo CD history rollback uses an Application history ID and cannot run with automated sync enabled. It does not repair the tracked branch. Helm-rendered Applications managed by Argo CD generally have no Helm release history for `helm rollback`. Prefer the reviewed Git recovery and verify the new commit.

## 8. Database migration compatibility

For PostgreSQL, MongoDB, Snowflake, or any stateful dependency, application rollback must be coordinated with the data migration plan.

### Expand-and-contract pattern

1. **Expand:** add new columns/collections/indexes while preserving old application compatibility.
2. **Migrate:** backfill or dual-write with validation, throttling and observability.
3. **Switch:** deploy code reading the new schema/representation.
4. **Observe:** verify reads, writes, latency, error rates and data quality.
5. **Contract:** remove old schema only after rollback window and compatibility tests.

| Change | Rollback risk | Preferred approach |
| --- | --- | --- |
| Add nullable column | Usually low | Revert app if old schema still works |
| Rename/drop column | High | Delay destructive change until safe |
| Rebuild index | Performance/capacity | Evaluate DB-specific impact and rollback |
| Transform data irreversibly | High | Snapshot/backup and forward repair |
| Change API payload | Client compatibility | Versioned contracts and dual support |

Define the **recovery point objective (RPO)** as tolerable data loss measured in time and the **recovery time objective (RTO)** as the service restoration deadline relative to the agreed disruption start. For PostgreSQL physical PITR, confirm a valid base backup and uninterrupted required WAL through the target. Physical recovery restores the database cluster as a whole. Use an isolated restore to extract or reconcile affected records. A cutover to an earlier state can discard later valid writes. Preserve the original and obtain data-owner approval.

## 9. Stateful recovery preflight

Before any production data restore:

```text
Incident/change ID:
Affected database, table/collection and region:
Failure time and last known-good point:
Backup/PITR availability and integrity:
Expected RPO and RTO:
Writes continuing or paused:
Replication/CDC/downstream impact:
Encryption and access prerequisites:
Restore target (isolated preferred):
Validation queries and checksums:
Cutover/failback owner:
Customer and compliance communication:
```

Restore to an isolated target. Fence writers and external consumers before cutover. Compare record counts, business invariants, transaction markers and downstream offsets. Account for duplicate or missing events before replay. Preserve a failback path and prevent simultaneous writers. For a logical corruption incident define the last clean transaction separately from the detection time. Never treat a GitOps rollback as a substitute for database recovery.

## 10. Release automation safety gate

Use [Chapter 053](../11-environment-promotion-release-governance/053-production-change-windows-release-evidence-compliance-automation.md) for window, freeze and evidence rules. Bind the release decision to the actual environment and reviewed recovery. That chapter's normal production-simulation validator is specific to `demo-prod`. Do not use it unchanged for Staging. Use an authorized Staging policy with its own destination, release identity and approvers.

Require the approved revision, signed artifact, independent review, compatible data state, recovery owner, working backups, no competing operation and an active release authorization. Emergency recovery needs an explicit time-bound exception where required. Recheck at dispatch. If automated sync is enabled elsewhere, govern merge and actual sync start. A manual GitLab job cannot stop an independent auto-sync.

## 11. Hands-on lab A — Revert a broken application release

Use two reversible, approved builds in the disposable Staging namespace. Simulate an alert after the second release. Keep an intentionally broken image outside the normal promotion chain. A simulated alert only tests the recovery workflow.

1. Record the original approved digest, GitOps commit, healthy workload and HTTP baseline. Set an observation window, error and latency limits and recovery deadline.
2. Deploy the second build under the [Chapter 051](051-environment-promotion-architecture-release-governance.md) gates. Record the new applied revision, simulated failure and UTC timestamps. Freeze later promotions.
3. Confirm data compatibility, artifact availability and absence of a running sync. Execute section 7, approve the recovery MR and merge. Capture the **new merged rollback SHA** and the **previous good image digest**.
4. In a clean checkout of that SHA, follow Chapter 051 section 10 with `staging` and the approved recovery digest. Inspect the pinned diff and obtain authorization before manual sync. Recheck the gate if the branch moves. A clean diff requires separate history verification.
5. Verify the operation and rollout independently in the same session using the recorded revision and digest. The check below assumes a new successful sync, the [Chapter 051](051-environment-promotion-architecture-release-governance.md) Application and two Staging replicas.

```bash
set -eu -o pipefail
read -r -p "Merged recovery SHA: " recovered
read -r -p "Approved restored digest: " restored
[[ "$recovered" =~ ^[0-9a-f]{40}$ && ! "$recovered" =~ ^0{40}$ ]] || exit 1
[[ "$restored" =~ ^sha256:[0-9a-f]{64}$ ]] || exit 1
lab_argo app get demo-staging --app-namespace argocd --refresh --timeout 60 -o json |
  jq -se --arg rev "$recovered" '
    select(length == 1) | .[0] |
    ((.spec | keys) - ["project","destination","source","sources","syncPolicy","ignoreDifferences"] == []) and
    .metadata.name == "demo-staging" and .metadata.namespace == "argocd" and
    .metadata.deletionTimestamp == null and (.metadata.ownerReferences // []) == [] and
    (.metadata.finalizers // []) == [] and
    .spec.project == "demo-staging" and .operation == null and
    .spec.destination == {server:"https://kubernetes.default.svc",namespace:"demo-staging"} and
    .spec.source == {repoURL:"https://gitlab.example.internal/platform/gitops-config.git",
      path:"apps/demo-web/overlays/staging",targetRevision:"main"} and
    (.spec.sources // []) == [] and (.spec.syncPolicy // {}) == {} and
    (.spec.ignoreDifferences // []) == [] and
    .status.operationState.phase == "Succeeded" and
    .status.operationState.syncResult.revision == $rev and .status.sync.revision == $rev and
    .status.sync.status == "Synced" and .status.health.status == "Healthy" and
    ([.status.conditions[]? | select(.type | test("Error$|Warning$"))] | length) == 0'
lab_kube -n demo-staging rollout status deployment/demo-web --timeout=5m
lab_kube -n demo-staging get deployment demo-web -o json |
  jq -se --arg image "registry.example.internal/demo/web@$restored" '
    select(length == 1) | .[0] |
    .metadata.namespace == "demo-staging" and .metadata.name == "demo-web" and
    .metadata.deletionTimestamp == null and .metadata.generation != null and
    .metadata.generation == .status.observedGeneration and
    .spec.replicas == 2 and .status.replicas == 2 and .status.updatedReplicas == 2 and
    .status.availableReplicas == 2 and .status.readyReplicas == 2 and
    (.spec.template.spec.containers | length) == 1 and
    [.spec.template.spec.containers[] | select(.name == "web") | .image] == [$image]'
lab_kube -n demo-staging get endpointslices -l kubernetes.io/service-name=demo-web
```

The recovery check requires one Application response and one Deployment response. Do not concatenate snapshots collected at different times. Verify the current ReplicaSet, Pod runtime images against registry evidence, ready Service endpoints and application transactions. Record the initiator and operation timestamps. A template digest alone cannot prove runtime identity. Pass only after the observation window meets the agreed objectives.

## 12. Hands-on lab B — Detect a dangerous prune

Use the separate manual-sync `tenant-dev-demo` canary from [Chapter 048](../10-argocd-security-multitenancy-ha/048-argocd-security-hardening-auditability-operational-governance.md) section 13. It owns one unconsumed ConfigMap called `audit-canary` in the disposable `demo-dev` namespace. The Chapter 051 Staging Project excludes ConfigMaps. Do not widen it.

1. Verify the canary is healthy, pinned to the approved baseline with automatic sync disabled and has no pending operation. Record its live ConfigMap UID. Use a read-only Argo CD reviewer.
2. In a separate test branch replace the tracked ConfigMap declaration with a harmless, differently named test ConfigMap so the desired set remains nonempty. Push only to the isolated review branch. Never merge or sync this candidate.
3. Compare the exact candidate SHA with live state. An ordinary diff of the tracked baseline would miss the proposed removal.

```bash
read -r -p "Unmerged prune review SHA: " candidate
[[ "$candidate" =~ ^[0-9a-f]{40}$ && ! "$candidate" =~ ^0{40}$ ]] || exit 1
rc=0
lab_argo app diff tenant-dev-demo --app-namespace argocd \
  --revision "$candidate" --diff-exit-code 42 || rc=$?
[[ "$rc" == 42 ]] || exit 1
lab_kube -n demo-dev get configmap audit-canary -o jsonpath='{.metadata.uid}{"\n"}'
```

Exit 42 only establishes a difference. Verify that the original object is present live and absent from the candidate render. Identify the prospective prune and the proposed addition by kind, namespace and name. Check tracking, ownership and pruning options. Without pruning, removing a declaration can leave the live object behind. Close the test branch and verify the original UID and clean baseline. Do not test on storage, namespaces or real workloads.

## 13. Hands-on lab C — Stateful rollback tabletop

**Scenario:** a new application version writes a new database format that the old application cannot read.

1. Identify the incompatible write and affected records.
2. Determine whether an application-only rollback is safe.
3. Design a forward-compatible reader or compensating migration.
4. Verify backup integrity and isolated restore feasibility.
5. Define write pause, CDC and downstream consistency handling.
6. Produce an approved recovery decision and rollback/roll-forward matrix.

**Pass:** the team does not revert the application blindly; the plan identifies data ownership, RPO/RTO and validation steps.

## 14. Hands-on lab D — Argo CD API disruption

Use [Chapter 047](../10-argocd-security-multitenancy-ha/047-argocd-high-availability-scaling-production-resilience.md) section 9 in an isolated staging installation. Require two healthy server replicas on distinct nodes, a matching budget with spare allowance, verified ownership and approval. Use its UID-guarded Eviction API procedure once. Direct Pod deletion bypasses the disruption budget.

Measure normal ingress API availability and workload HTTP behavior independently before, during and after the eviction. Verify a replacement UID, restored replica spread, endpoints and budget. Report one graceful eviction separately from abrupt node loss or complete control-plane DR. Stop on rejection or unexpected impact. Mark unexecuted scenarios NOT TESTED.

## 15. Hands-on lab E — Git or registry outage simulation

Use dedicated dependency endpoints, an independent operator and an automatic restoration deadline. Use a tabletop if the blast radius cannot be isolated.

1. Record healthy Git access from repo-server and registry access from the workload nodes. Keep application probes running independently.
2. Interrupt only the dedicated Git endpoint. Request one controlled hard refresh. Confirm an actual failed fetch and controller evidence. A cached success is inconclusive.
3. Restore connectivity even if the observation fails. Require a fresh successful fetch, correct comparison and stable serving health.
4. Separately model registry failure. Running containers may continue serving and cached images can hide an outage. Use a dedicated test node and an approved, previously uncached image for a live pull test. Never evict healthy serving replicas to provoke a pull.
5. Restore registry access and verify an actual successful pull. Record detection, impact and recovery for each dependency. Do not change shared credentials or disable TLS.

## 16. Hands-on lab F — Recovery evidence and acceptance test

Capture:

```text
Release/change ID:
Failure injection ID:
Initial GitOps revision:
Initial image digest:
Failed revision and symptom:
Incident detection time:
Mitigation decision:
Approved revert or forward-fix commit:
Recovered GitOps revision:
Observed workload digest:
Readiness/smoke/SLO evidence:
Database compatibility decision:
Recovery time and objective:
Evidence references (redacted):
Reviewer:
```

For a disruption at 10:00 UTC with validated restoration at 10:18, observed recovery time is 18 minutes. If the last consistent recovered transaction is at 09:57, the potential loss interval is three minutes. Against a 20-minute RTO and two-minute RPO, the time target passes and the data target fails. Validate transaction completeness before claiming actual loss. Mark RPO unmeasured for a stateless drill without data evidence.

## 17. Disaster recovery architecture

| Dependency | Recovery source | Validation |
| --- | --- | --- |
| GitOps repository | Protected Git remote and backups | Expected commits/branches available |
| Argo CD config | Versioned manifests/Helm values and protected secret manager | Projects, applications and access restored |
| Cluster credentials | IAM/federation or approved secret recovery | Scoped authentication works |
| Container images | Registry replication/retention policy | Approved digests pull successfully |
| Kubernetes cluster | Infrastructure as code and cluster recovery plan | API, nodes, networking and storage healthy |
| Persistent data | DB-specific backups, PITR, snapshots | Integrity and RPO/RTO verified |
| Audit evidence | Independent retention-controlled archive | Records readable and tamper checks pass |

Recovery order depends on the incident. For a complete cluster loss, provision the target infrastructure, restore networking/IAM and secret dependencies, recover data with appropriate consistency, bootstrap Argo CD, reconcile workloads, then validate service behavior. Avoid assuming all applications can safely sync before their databases are ready.

## 18. Monitoring and rollback triggers

Define alerting on:

- Deployment unavailable replicas and rollout deadline exceeded.
- CrashLoopBackOff, ImagePullBackOff and failed readiness.
- Argo CD sync failure, repeated OutOfSync or Degraded health.
- Increased 5xx, latency, queue depth and business-transaction errors.
- Database connection failures, schema mismatch and data quality regressions.
- Kubernetes API admission denials and unauthorized deployment activity.
- Failed credential rotation, Git/registry access and control-plane availability.

Use agreed error budgets and release-specific thresholds. Automatic rollback may be suitable for stateless canaries but should not run blindly after irreversible data migrations.

## 19. Troubleshooting — twelve recovery failures

| # | Symptom | Investigation | Response |
| --- | --- | --- | --- |
| 1 | Git revert merged, pods unchanged | Argo CD revision/sync state | Refresh and reconcile approved state |
| 2 | Rollback immediately undone | Auto-sync desired state still bad | Fix Git source of truth |
| 3 | Revert has merge conflicts | Later GitOps commits | Review diff and produce safe revert |
| 4 | Healthy pods but service errors | Application/API/dependency metrics | Diagnose outside Kubernetes readiness |
| 5 | Old app crashes after rollback | Incompatible DB schema/data | Roll forward or DBRE-led recovery |
| 6 | ImagePullBackOff during recovery | Registry, digest, pull credentials | Restore artifact availability |
| 7 | Argo CD unavailable | API, Redis, controller, ingress | Restore dependency/bootstrap |
| 8 | Rollout stalls | Capacity, probes, scheduling, image pulls | Correct capacity or deployment settings |
| 9 | Prune deleted resource | GitOps deletion, finalizers | Restore manifest and data separately |
| 10 | Restore exceeds RTO | Backup size, network, recovery steps | Invoke DR escalation and optimize plan |
| 11 | Data restored but downstream wrong | CDC/replay/replication lag | Reconcile consumers and checkpoints |
| 12 | Evidence incomplete | Logs expired or missing correlation | Repair independent audit collection |

## 20. Production runbook — failed release

**Trigger:** deployment health degradation, failed sync, unexpected customer errors or a policy violation after promotion.

**First actions:**

Use only the verified context. These reads are scoped to the lab.

```bash
lab_argo app get demo-staging --app-namespace argocd --refresh
lab_argo app history demo-staging --app-namespace argocd
lab_kube -n demo-staging get deploy,pods,events
lab_kube -n demo-staging describe deploy demo-web
```

1. Declare the incident and record the deployed revision/digest.
2. Freeze subsequent promotions to the affected environment.
3. Determine whether the issue is application-only, configuration, infrastructure or stateful.
4. Check whether rollback is safe with current schema and data.
5. Revert reviewed GitOps state or roll forward under the approved emergency workflow.
6. Validate actual running digest, rollout, business transactions and SLOs.
7. Preserve redacted evidence and close only after the observation window.

## 21. Production runbook — GitOps control-plane disaster

1. Identify affected control-plane components and cluster blast radius.
2. Confirm workloads and databases are still operating before intervening.
3. Preserve logs and configuration revision identifiers.
4. Restore Git, registry, IAM/secret manager and Kubernetes API dependencies as needed.
5. Bootstrap Argo CD from a tested version-pinned recovery source.
6. Provision restrictive Projects and restore registrations with scoped credentials. Review all selectors, auto-sync settings, finalizers and deletion policies before restoring Applications or parents. Fence the old control plane to avoid competing reconciliation.
7. Reconcile canary Applications before broad fleet synchronization.
8. Confirm desired Git revisions, observed image digests, health and audit forwarding.
9. Document recovery timing, data impact and prevention actions.

Do not bulk-enable pruning or blindly sync all Applications during disaster recovery.

## 22. Rollback and cleanup

Remove only lab-created resources after confirming context, namespace, ownership and finalizer effects. Revoke disposable credentials and restore any reversible network blocks. Preserve redacted evidence per retention requirements.

For production, every rollback requires an explicit data-compatibility decision. Keep a known-good digest and Git commit, but also a tested forward-fix path when state cannot be reversed safely.

## 23. Acceptance criteria

- [ ] Release recovery decision matrix is documented.
- [ ] GitOps revert workflow uses protected merge approvals.
- [ ] Running image digest and revision are validated after recovery.
- [ ] Rollout probes, surge/unavailable and capacity are reviewed.
- [ ] Prospective prune reviewed without deletion in an isolated canary.
- [ ] Database expand-and-contract and irreversible migration risks are addressed.
- [ ] Backup/PITR integrity, RPO and RTO are validated for stateful services.
- [ ] Git, registry and Argo CD dependency recovery procedures are tested.
- [ ] Incident monitoring includes application SLOs, not only Kubernetes health.
- [ ] Unauthorized or unsafe recovery shortcuts are prohibited.
- [ ] Each of six labs has a mode, owner, evidence and PASS, FAIL or NOT TESTED result.
- [ ] Production rollback/DR runbooks have review and sign-off.

## 24. Knowledge check

1. Why can kubectl rollout undo be temporary under Argo CD?
2. When is roll-forward safer than rollback?
3. Why does a Git revert not restore deleted database records?
4. What does maxUnavailable: 0 protect, and what does it not guarantee?
5. How do you determine whether a prune operation is destructive?
6. What must be restored before Argo CD can recover a remote cluster?
7. Why must recovery validation include the observed running image digest?
8. How would you measure RPO/RTO for a database-dependent service?

## 25. References

- [jq input streams and exit status](https://jqlang.org/manual/)

- [Argo CD Rollback](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_app_rollback/)
- [Argo CD Automated Sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Argo CD Sync Options](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-options/)
- [Kubernetes Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Kubernetes Probes](https://kubernetes.io/docs/concepts/workloads/pods/probes/)
- [Kubernetes Pod Disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [PostgreSQL Continuous Archiving and PITR](https://www.postgresql.org/docs/current/continuous-archiving.html)
- [Git tree entries and modes](https://git-scm.com/docs/git-ls-tree)
- [Git revert and merge parents](https://git-scm.com/docs/git-revert)
- [Argo CD revision diff](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_app_diff/)
- [Argo CD disaster recovery](https://argo-cd.readthedocs.io/en/stable/operator-manual/disaster_recovery/)

---

[← Previous · 053](053-production-change-windows-release-evidence-compliance-automation.md) · [GitOps index](../README.md) · [Next · 055 →](055-enterprise-environment-promotion-release-governance-capstone.md)
