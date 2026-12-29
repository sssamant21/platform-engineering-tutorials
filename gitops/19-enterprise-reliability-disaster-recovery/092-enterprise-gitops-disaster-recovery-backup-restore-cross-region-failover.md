# Chapter 092 — Enterprise GitOps Disaster Recovery, Backup, Restore and Cross-Region Failover

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 19:** Enterprise Reliability, Disaster Recovery and Resilience  
**Chapter:** 092 / 100  
**Audience:** SRE, Platform Engineering, DBRE, Security, Incident Command and Release Engineering

> **Safety boundary:** All commands and failure exercises target disposable, explicitly approved lab infrastructure. Never restore over a production namespace, promote a writer, modify live DNS, delete volumes, or disable production reconciliation without a reviewed change and incident authority. Replace placeholders and verify version-specific commands.

## 1. Learning objectives

By the end, you will be able to design a dependency-aware GitOps disaster recovery (DR) plan, define independently measurable RPO/RTO targets, recover Git and immutable artifacts, rebuild Argo CD and Kubernetes safely, restore application-consistent data, enforce single-writer fencing, execute region failover and failback, and produce an auditable DR acceptance report.

## 2. Core distinctions

- **High availability:** handles component or availability-zone faults inside a designed failure domain.
- **Disaster recovery:** restores service when a region, cluster, source-control plane or critical dependency is unavailable.
- **GitOps recovery:** reconstructs desired-state controllers and configuration; it does **not** recreate lost database transactions or automatically restore secrets.
- **RPO** is the maximum acceptable loss expressed in time. For a stopped-write drill compare the verified last contiguous commit with the disruption boundary.
- **RTO** is the maximum acceptable service interruption. Measure elapsed time from disruption through validated client recovery. Record detection and declaration separately.
- **Control plane vs data plane:** running workloads can remain healthy while Git or Argo CD is unavailable; reconciliation can be healthy while the application is down.

## 3. Reference architecture

```text
             Protected Git + verified DR mirror
                    |         |
            Signed OCI registry + DR replica
                    |         |
             Pinned IaC/bootstrap repository
                    |         |
       +------------+---------+------------+
       | primary region                    | secondary region
       | Kubernetes + Argo CD              | Kubernetes + Argo CD
       | workload identity + KMS           | workload identity + KMS
       | external secret manager           | replicated secrets/DR grants
       | app + primary data writer         | app standby + data replica
       +------------+----------------------+------------+
                    |  fenced writer ownership          |
                    +--- health-gated DNS/traffic ------+
                  Independent monitoring and backup vault
```

Choose **active/passive** for a stateful application unless its database explicitly supports safe multi-writer semantics. Keep the standby's reconciliation scope isolated and prevent two controllers from independently promoting or mutating the same stateful authority. Backup vaults should be independently protected from primary credentials and destructive policies.

## 4. Recovery dependency order

1. Incident declaration, release freeze, authorization and source-of-truth selection.
2. Cloud account access, network, identity, KMS, object-store recovery and infrastructure provisioning.
3. Kubernetes control plane, CNI, cluster DNS, CSI, ingress and admission policy prerequisites.
4. Secret provider, workload identities, Argo CD CRDs, controllers, AppProjects and cluster credentials.
5. Verify Git, image and Helm dependencies. Review Applications offline. Hold sync, pruning, jobs and migrations.
6. Restore data to independent storage or catch up a read-only replica. Verify the candidate point and application invariants.
7. Fence the old writer and prove it cannot commit after reconnection. Check final replay and reconcile all acknowledged writes. Obtain approval for the observed gap before promoting one writer.
8. Validate a client transaction, shift traffic gradually, monitor service and plan controlled failback.

**Important:** A Git commit, Kubernetes object export, CSI snapshot and native database backup protect different state. Record separate owners, schedules, retention, immutability and restore evidence.

## 5. Recovery policy and planning table

| Recovery asset | Example target (illustrative only) | Recovery evidence |
|---|---|---|
| Git desired state | RPO 15 min; RTO 60 min | Mirror lag and verified commit refs |
| OCI/Helm artifacts | Approved release available within 60 min | Digest, signature and registry pull |
| GitOps controllers | RPO 1 hour; RTO 90 min | Rebuilt Argo CD and healthy reconciliation |
| Database ready for application use | RPO 5 min; RTO 120 min | Transaction ID/WAL position and synthetic check |
| User-facing routing | RTO 150 min | TLS, DNS and end-to-end client success |

Targets above are **examples, not promises**. Determine each target with business owners, then prove it during drills. Use one disruption clock. Here the database must be ready by minute 120 and client traffic validated by minute 150. Include approvals and validation in the critical path. A release count is a freshness condition, not a time-based RPO. These targets are specific to this example and supersede no approved policy.

## 6. Backup design and operational controls

Maintain protected Git history and independently restorable mirrors; escrow immutable OCI images by digest; version-lock Helm charts and Terraform modules; preserve Argo CD Applications, AppProjects, ApplicationSets and bootstrap definitions; use Velero for supported Kubernetes resources and volume workflows; use CSI snapshots only when supported and pair them with database-native consistency procedures. For PostgreSQL, plan base backup plus WAL/PITR or verified logical restore according to RPO; for MongoDB, follow the operator or backup platform's consistent snapshot/oplog recovery procedure; for Redis, confirm RDB/AOF and durability semantics. Protect encryption keys and recovery identities separately.

**Managed Kubernetes caveat:** EKS, AKS and GKE control-plane/etcd backup access differs from self-managed clusters. Do not assume you can directly restore managed etcd. Recreate managed clusters using IaC and restore supported resources and data through provider-supported workflows.

Backups must be encrypted, access controlled, retention tested, isolated from production deletion authority, monitored for failures, and periodically restored into a clean environment. An untested backup is not a validated recovery path.

## 7. Preflight for isolated staging

Use clean Bash sessions with jq, trusted configuration and EXPECTED_SERVER set to the exact approved HTTPS API URL including any explicit port. Save the following as dr-context.sh in a trusted directory and load it only with source as shown. Use the same disposable cluster for the namespace exercise in Labs 07 and 11. Supply a separate approved context for the clean recovery cluster in Lab 12. Verify account, region, endpoint, TLS and privileges independently. The namespace UIDs come from a separately approved inventory.

~~~bash
set -euo pipefail
: "${LAB_CONFIG:?}" "${LAB_CONTEXT:?}" "${EXPECTED_SYSTEM_UID:?}"
unset k
candidate=(kubectl --kubeconfig "$LAB_CONFIG" --context "$LAB_CONTEXT" --request-timeout=20s)
[[ "${EXPECTED_SERVER:?}" == https://?* ]] || return 1
"${candidate[@]}" config view --minify -o json |
  jq -se --arg url "${EXPECTED_SERVER:?}" --arg ctx "$LAB_CONTEXT" 'if length != 1 then error("expected one response") else .[0] end |
    ."current-context" == $ctx and (.clusters | length) == 1 and
    (.contexts | length) == 1 and .contexts[0].name == $ctx and
    (.users | length) == 1 and (.users[0].name | type == "string" and length > 0) and
    .contexts[0].context.user == .users[0].name and
    .contexts[0].context.cluster == .clusters[0].name and
    (.clusters[0].cluster | .server == $url and
      .["insecure-skip-tls-verify"] != true and
      .["tls-server-name"] == null and .["proxy-url"] == null)' >/dev/null || return 1
check_ns() {
  local actual
  actual=$("${k[@]}" get namespace "$1" -o jsonpath='{.metadata.uid}') || return 1
  [[ -n "$actual" && "$actual" == "$2" ]] || { echo "Unexpected namespace" >&2; return 1; }
}
system_uid=$("${candidate[@]}" get namespace kube-system -o jsonpath='{.metadata.uid}') || return 1
[[ "$system_uid" == "$EXPECTED_SYSTEM_UID" ]] || return 1
k=("${candidate[@]}")
LAB_NS=gitops-dr-lab
RESTORE_NS=gitops-dr-restored
~~~

Use a trusted kubeconfig with a named user bound to the selected context. The name checks configuration consistency only. Verify the authenticated principal separately. Run each shell example from the trusted directory. Stop on any failed check. Use individual read-only credentials for inventory. Restrict Backup and Restore creation to the approved lab administrator because the Velero controller can exercise broader permissions. Never use the same recovery credentials for production.

## 8. Hands-on labs — 18 evidence-driven exercises

Record the approved target, owner, UTC start and end, abort condition, rollback owner, evidence location and result for each exercise. Mark simulated results explicitly. Abort on scope mismatch, unknown write authority, lost monitoring or unexpected data changes.

### Lab 01 — DR inventory and criticality

Map Git, registry, identity, KMS, DNS, infrastructure state, GitOps objects and databases to failure domains. Identify which resources cannot be restored from Git. On the management cluster run:

~~~bash
source ./dr-context.sh || exit 1
"${k[@]}" -n argocd get applications.argoproj.io,applicationsets.argoproj.io,appprojects.argoproj.io -o name
~~~

**Pass:** every dependency has an owner, a recovery method and a test independent of primary access.

### Lab 02 — RPO/RTO calculation

Use integer UTC epoch seconds from an independent transaction ledger and client probes. For this exercise writes stop at disruption. If acknowledgements continue, investigate every subsequent write and reconcile the full history before scoring. Do not substitute backup completion time for the database recovery point.

~~~python
def score_dr(point, disruption, declared, db_ready, validated, *,
             fenced, integrity, client_ok):
    times = (point, disruption, declared, db_ready, validated)
    if any(type(t) is not int or t < 0 for t in times):
        raise ValueError("Missing or invalid timestamp")
    if not (point <= disruption <= declared <= validated
            and disruption <= db_ready <= validated):
        raise ValueError("Verify clocks and event order")
    gap = disruption - point
    database = db_ready - disruption
    downtime = validated - disruption
    evidence = all(v is True for v in (fenced, integrity, client_ok))
    passed = evidence and gap <= 300 and database <= 7200 and downtime <= 9000
    return gap, database, downtime, passed
~~~

**Pass:** for a 09:56 recovery point, 10:00 disruption, 10:10 declaration, 11:45 database readiness and 12:20 validated service on the same UTC day, expect 240, 6300 and 8400 seconds. All three checks pass only with verified evidence. This calculation cannot authorize promotion or certify the remaining assets.

### Lab 03 — Git repository recovery

Use a reviewed synthetic repository without credentials in the URL. Freeze fixture updates during comparison. Set APPROVED_COMMIT from an independently verified signed release record. Run once against the source and once against the protected secondary using separate absolute paths under trusted private directories. The commands read remote refs and make a local mirror only.

~~~bash
set -euo pipefail
umask 077
: "${LAB_REPO_URL:?}" "${APPROVED_COMMIT:?}" "${MIRROR_DIR:?}"
[[ "$APPROVED_COMMIT" =~ ^[0-9a-f]{40}$ && "$MIRROR_DIR" == /* && ! -e "$MIRROR_DIR" && ! -L "$MIRROR_DIR" ]]
export GIT_NO_REPLACE_OBJECTS=1
git clone --mirror --no-local -- "$LAB_REPO_URL" "$MIRROR_DIR"
git -C "$MIRROR_DIR" fsck --full
head_sha=$(git -C "$MIRROR_DIR" rev-parse --verify 'refs/heads/main^{commit}')
[[ "$head_sha" == "$APPROVED_COMMIT" ]]
git -C "$MIRROR_DIR" show-ref --heads --tags
~~~

**Pass:** compare protected branches and tags, verify signatures against trusted signers and test recovery with DR credentials. This SHA-1 fixture assumes main is the approved tip. Check Git LFS content, submodules, protected branch settings, CI configuration outside Git and deploy access separately. A local clone does not provision an independent Git service.

### Lab 04 — Artifact escrow

~~~bash
source ./dr-context.sh || exit 1
check_ns "$LAB_NS" "${EXPECTED_SOURCE_UID:?}"
"${k[@]}" -n "$LAB_NS" get deployments -o custom-columns='NAME:.metadata.name,MAIN:.spec.template.spec.containers[*].image,INIT:.spec.template.spec.initContainers[*].image'
~~~

**Pass:** supplement this Deployment sample with StatefulSets, jobs, injected containers and platform images. Verify signed digests, platform manifests, attestations and a cold pull using recovery credentials. Check chart and module availability separately.

### Lab 05 — Argo CD object recovery

Use the Lab 01 name inventory to reconcile protected Git definitions against live scope. Application specifications can contain sensitive parameters. Do not archive raw YAML in tickets. Use the matching Argo CD admin export/import procedure with protected storage and test decryption separately. Inspect restored cluster registrations and repository access before enabling controllers.

**Pass:** rebuild an isolated instance with production access blocked, compare projects, applications, generators and destinations, and verify negative access tests. Object names alone are insufficient.

### Lab 06 — Bootstrap ordering

Draw the dependency graph from Section 4. Restore the minimum trusted bootstrap bundle before relying on GitOps. Verify compatible APIs before creating custom resources.

~~~bash
source ./dr-context.sh || exit 1
"${k[@]}" get crd applications.argoproj.io applicationsets.argoproj.io appprojects.argoproj.io
"${k[@]}" -n argocd get deployments,statefulsets,pods
~~~

**Pass:** required CRDs are established and controllers Ready. Verify applicable secret and snapshot controllers separately. Keep external reconciliation held.

### Lab 07 — Velero staging backup

Use Velero 1.17-compatible CRDs and plugins. Precreate a disposable ConfigMap named dr-marker with label drill=lab092 and nonsecret data field marker set to lab092-v1. Reserve the label for this one object. Verify the default backup location, encryption, retention and authorization. Use a fresh fixture for each run. Save as backup.yaml.

~~~yaml
apiVersion: velero.io/v1
kind: Backup
metadata:
  name: lab092
  namespace: velero
spec:
  storageLocation: default
  includedNamespaces: [gitops-dr-lab]
  includedResources: [configmaps]
  includeClusterResources: false
  labelSelector:
    matchLabels: {drill: lab092}
  snapshotVolumes: false
~~~

~~~bash
source ./dr-context.sh || exit 1
check_ns "$LAB_NS" "${EXPECTED_SOURCE_UID:?}"
check_ns velero "${EXPECTED_VELERO_UID:?}"
items=$("${k[@]}" -n "$LAB_NS" get configmaps -l drill=lab092 -o name)
[[ "$items" == configmap/dr-marker ]]
"${k[@]}" -n velero create -f backup.yaml
~~~

**Pass:** wait for terminal status using the reviewed controller timeout. Require Completed, no errors, zero warnings for this fixture and an archive containing the expected marker. Check object-store accessibility from recovery. Creation only submits a request. This test excludes Secrets, volumes and workloads.

### Lab 08 — CSI snapshot readiness

~~~bash
source ./dr-context.sh || exit 1
check_ns "$LAB_NS" "${EXPECTED_SOURCE_UID:?}"
"${k[@]}" get volumesnapshotclasses.snapshot.storage.k8s.io,csidrivers.storage.k8s.io
"${k[@]}" -n "$LAB_NS" get pvc,volumesnapshots.snapshot.storage.k8s.io
~~~

**Pass:** match driver, storage and snapshot classes. Check deletion policy, readiness, retained content, encryption and regional portability. Restore a disposable copy to independent storage and verify application invariants. If snapshots are unsupported, record the limitation and test a native backup path.

### Lab 09 — Database-consistent restore

For this PostgreSQL logical restore use trusted local libpq service profiles lab092_source and lab092_recovery on separate disposable instances. Independently verify server identities, TLS, source read permissions and a dedicated destination role with CREATE DATABASE only in the sandbox. Use protected credential files and an absolute path to an encrypted private scratch directory outside Git. Require compatible clients and a trusted source. Restoring an untrusted dump can execute arbitrary database code.

The quiesced source database lab092_source contains a synthetic public.dr_ledger table with unique positive integer id and integer amount, both non-null. Record a known nonempty ledger from the independent test client as EXPECTED_LEDGER, in the format below. The recovery profile connects to postgres for database creation. Use a clean environment without conflicting libpq overrides.

~~~bash
set -euo pipefail
umask 077
: "${PGSERVICEFILE:?}" "${DR_SCRATCH:?}" "${EXPECTED_LEDGER:?}"
[[ "$DR_SCRATCH" == /* && -d "$DR_SCRATCH" ]]
[[ "$EXPECTED_LEDGER" =~ ^[1-9][0-9]*:-?[0-9]+(,[1-9][0-9]*:-?[0-9]+)*$ ]]
src="service=lab092_source dbname=lab092_source"
dst="service=lab092_recovery dbname=lab092_restored"
ledger() {
  psql -X -w -v ON_ERROR_STOP=1 -At -d "$1" -c \
    "SELECT string_agg(id::text || ':' || amount::text, ',' ORDER BY id) FROM public.dr_ledger"
}
before=$(ledger "$src")
[[ "$before" == "$EXPECTED_LEDGER" ]]
work=$(mktemp -d "$DR_SCRATCH/lab092.XXXXXXXX")
pg_dump -w --format=custom --file="$work/lab.dump" --dbname="$src"
pg_restore --list "$work/lab.dump" > "$work/contents.txt"
psql -X -w -v ON_ERROR_STOP=1 -d "service=lab092_recovery dbname=postgres" \
  -c 'CREATE DATABASE lab092_restored TEMPLATE template0'
pg_restore -w --exit-on-error --single-transaction --no-owner --no-privileges \
  --dbname="$dst" "$work/lab.dump"
after=$(ledger "$dst")
[[ "$after" == "$EXPECTED_LEDGER" ]]
~~~

**Pass:** an existing destination must cause a stop. A two-row ledger might read `1:100,2:250`. Compare with independent evidence and run application-level consistency checks. Keep the database isolated on any failure. Review the protected archive and scratch retention. Rebuild grants separately because this lab omits ownership and ACL replay. A logical dump covers one database and cannot test physical PITR. For the five-minute objective separately restore a compatible base backup with continuous WAL through a chosen recovery point, check for gaps and record measured loss.

### Lab 10 — Secret and key recovery

Using a DR workload identity, read a synthetic secret and decrypt a test object with source-region access unavailable. Confirm the expected caller and version through audit metadata. Repeat with an unrelated principal and require an authorization denial.

**Pass:** both checks produce the expected evidence without printing secrets. A ServiceAccount or ExternalSecret listing cannot prove key access.

### Lab 11 — Restore into an alternate namespace

Use the completed Lab 07 backup and a separate precreated namespace with no prior restored marker. Confirm no competing writers or reconcilers. Verify the protected archive, backup UID and storage location against the Lab 07 record. Supply EXPECTED_BACKUP_UID from that record. After submission capture the new restore UID as EXPECTED_RESTORE_OBJECT_UID separately from EXPECTED_RESTORE_UID, which identifies the destination namespace. This lab stops on any warnings pending investigation. Save as restore.yaml.

~~~yaml
apiVersion: velero.io/v1
kind: Restore
metadata:
  name: lab092-restore
  namespace: velero
spec:
  backupName: lab092
  includedNamespaces: [gitops-dr-lab]
  namespaceMapping:
    gitops-dr-lab: gitops-dr-restored
  includedResources: [configmaps]
  includeClusterResources: false
  restorePVs: false
~~~

~~~bash
source ./dr-context.sh || exit 1
check_ns velero "${EXPECTED_VELERO_UID:?}"
check_ns "$RESTORE_NS" "${EXPECTED_RESTORE_UID:?}"
"${k[@]}" -n velero get backups.velero.io lab092 -o json |
  jq -se --arg uid "${EXPECTED_BACKUP_UID:?}" 'if length != 1 then error("expected one response") else .[0] end |
    .metadata.uid == $uid and .metadata.deletionTimestamp == null and
    .spec.storageLocation == "default" and .status.phase == "Completed" and
    (.status | (has("errors") | not) or .errors == 0) and
    (.status | (has("warnings") | not) or .warnings == 0)' >/dev/null
prior=$("${k[@]}" -n "$RESTORE_NS" get configmap dr-marker --ignore-not-found -o name)
[[ -z "$prior" ]]
"${k[@]}" -n velero create -f restore.yaml -o jsonpath='{.metadata.uid}{"\n"}'
~~~

For this fixture an omitted counter means zero. Reject a present counter unless it equals numeric zero. Avoid the jq fallback operator here because it also replaces false. After the controller finishes, run the following separately.

~~~bash
source ./dr-context.sh || exit 1
check_ns velero "${EXPECTED_VELERO_UID:?}"
check_ns "$RESTORE_NS" "${EXPECTED_RESTORE_UID:?}"
"${k[@]}" -n velero get restores.velero.io lab092-restore -o json |
  jq -se --arg uid "${EXPECTED_RESTORE_OBJECT_UID:?}" 'if length != 1 then error("expected one response") else .[0] end |
    .metadata.uid == $uid and .metadata.deletionTimestamp == null and
    .spec.backupName == "lab092" and .status.phase == "Completed" and
    (.status | (has("errors") | not) or .errors == 0) and
    (.status | (has("warnings") | not) or .warnings == 0)' >/dev/null
value=$("${k[@]}" -n "$RESTORE_NS" get configmap dr-marker -o jsonpath='{.data.marker}')
[[ "$value" == lab092-v1 ]]
~~~

**Pass:** verify item-level results, no errors, zero warnings for this fixture, correct marker and unchanged source. This demonstrates namespace mapping only. It cannot establish cross-region data recovery.

### Lab 12 — Cold bootstrap

Recreate the destination cluster from reviewed IaC using separate state. Repeat Lab 06 with the new approved identity. Restore networking, policy and controllers without enabling application writes.

**Pass:** verify DNS resolution, admission controls, registry pulls and restricted projects. Record elapsed time and all manual dependencies.

### Lab 13 — Argo CD sync safety

~~~bash
source ./dr-context.sh || exit 1
"${k[@]}" -n argocd get applications.argoproj.io \
  -o custom-columns='APP:.metadata.name,SERVER:.spec.destination.server,NAME:.spec.destination.name,NS:.spec.destination.namespace,REV:.status.sync.revision,REVS:.status.sync.revisions,SYNC:.status.sync.status'
~~~

**Pass:** resolve named destinations to trusted servers. Compare approved and actual source revisions, ownership, sync windows, finalizers and pending deletes. Check generated and retained Applications. Release only a reviewed read-only canary with the former controller unable to mutate its resources.

### Lab 14 — Region dependency verification

Test the secondary region with primary dependencies isolated. Verify fresh identity exchange, key access, registry pulls, DNS, quotas, admission, network controls, replication lag and independent monitoring.

**Pass:** record a fresh positive check and owner for each dependency. Flag any source-only dependency as a blocker.

### Lab 15 — Writer fencing rehearsal

Stop synthetic clients and workers. Use the database platform's approved persistent fence. Demonstrate rejection of a write from both an existing session and a reconnected former writer. A timeout alone is inconclusive. Recheck final replay, ledger and approved loss limits before Gate D.

**Pass:** retain audit evidence of exclusive authority, a successful transaction through the new writer and continued former-writer denial. On an ambiguous promotion outcome inspect authoritative state before retrying.

### Lab 16 — DNS and traffic cutover

Use a private staging hostname and a synthetic health endpoint that returns exactly the expected region identifier. Set the hostname and region from independently approved inventory. Adjust TTL in advance and allow the old TTL to expire. Check multiple resolvers and long-lived connections.

~~~bash
set -euo pipefail
: "${LAB_FQDN:?}" "${EXPECTED_REGION:?}"
[[ "$LAB_FQDN" =~ ^[a-z0-9][a-z0-9.-]+$ ]]
response=$(curl -q -fsS --connect-timeout 3 --max-time 5 \
  --write-out '|%{http_code}' "https://$LAB_FQDN/health/region")
[[ "$response" == "$EXPECTED_REGION|200" ]]
~~~

**Pass:** the region probe is preliminary. Validate a unique synthetic write and read through the normal client path, including reconnects. Check stale sessions, TLS and the agreed SLO window. Stop shifting traffic on regression. After recovery writes start, require Lab 17 before reversal.

### Lab 17 — Failback and reconciliation

Back up the authoritative recovery site. Keep the original isolated and replay recovery writes into it. Preserve both histories and stop if conflicts appear. Quiesce and fence the recovery writer, confirm final catch-up, then promote the original under approval. Shift staging traffic gradually.

**Pass:** verify ledger parity, client writes and reads, former-writer denial, downstream replay and exact GitOps ownership. Document any unplanned loss.

### Lab 18 — Full DR game day and acceptance

Run a tabletop followed by a controlled staging drill. Assign incident command, a data lead and independent safety observer. Test the stop path. Execute Gates A–G and collect client, database and audit evidence using a common UTC timeline.

**Pass:** score the exercise using Section 12. Distinguish tabletop, simulated and live observations. Unknowns remain pending.

## 9. Failover decision gates

**Gate A — Declare:** service owner and incident commander agree that recovery threshold is reached and primary health is insufficient.  
**Gate B — Recoverability:** mirror revision, signed artifacts, secrets, KMS and data recovery point are independently verified.  
**Gate C — Single writer:** old writer is demonstrably fenced; if fencing cannot be proven, do not promote.  
**Gate D — Promote:** verify final replay and invariants first. Promote exactly one writer under the approved database procedure and validate a synthetic write/read. On timeout verify the actual role before retrying.  
**Gate E — Route:** shift traffic only after app and data are healthy, TLS valid and rollback authority understood.  
**Gate F — Stabilize:** maintain incident watch, freeze risky releases, collect lag, error-rate and latency evidence.  
**Gate G — Failback:** resynchronize data in the correct direction; fence current writer before switching back.

## 10. Troubleshooting — 20 operational scenarios

| # | Scenario | Symptom | Containment / verification | Prevention |
|---|---|---|---|---|
| 1 | Git host unreachable | Repository fetch failures | Validate DNS, auth, provider status; use verified DR mirror | Restore primary only after integrity checks |
| 2 | Mirror stale | Unexpected missing commits | Compare refs and signed commit IDs; stop cutover | Set mirror lag alerts |
| 3 | Registry unavailable | ImagePullBackOff | Validate digest exists in secondary registry | Restore original image source after tests |
| 4 | Missing image signature | Admission denial | Quarantine artifact; verify provenance and trust root | Require signature gate |
| 5 | Velero backup partial | PartiallyFailed phase | Inspect item-level errors and permissions | Re-run and test restore |
| 6 | Object store denied | AccessDenied | Check DR role, bucket policy, KMS grants | Least-privilege credential test |
| 7 | CSI snapshot unsupported | No VolumeSnapshotClass | Confirm driver and supported storage path | Use native database backup |
| 8 | Snapshot inconsistent | DB checksum/transaction errors | Use application-aware backup and WAL/binlog | Regular restore verification |
| 9 | KMS key inaccessible | Decrypt failures | Validate DR key grants and key-region policy | Escrow/recovery drills |
| 10 | ExternalSecret stale | Secret not synchronized | Inspect controller conditions and provider connectivity | Identity and replication alerting |
| 11 | Argo CD CRDs missing | No matches for kind | Install compatible CRDs before custom resources | Pin versions |
| 12 | AppProject denied | Application invalid | Restore AppProject and destination policy first | Bootstrap dependency checks |
| 13 | Dual controller ownership | Competing syncs | Suspend secondary/primary reconciliation by approved policy | Single active writer/control owner |
| 14 | DB split brain | Two writable primaries | Stop writes on both sides, preserve histories and reconcile under DBRE control | Fencing automation and drill |
| 15 | Replica lag high | RPO breach risk | Hold promotion pending gap review. Record any approved breach as a missed objective | Lag threshold alerts |
| 16 | DNS cache stale | Mixed client routing | Inspect TTL, resolver caching, connection pools | Cutover observation window |
| 17 | Health probe false green | Endpoint healthy but transactions fail | Run write/read synthetic checks | End-to-end acceptance tests |
| 18 | Quota exhausted | Pending pods/volumes | Check cloud quotas, node and storage capacity | Reserved DR capacity |
| 19 | Observability dark | No telemetry in DR | Use independent synthetic checks and logs | Out-of-region monitoring |
| 20 | Failback data drift | Checksums or version mismatch | Stop failback, resynchronize authoritative data | Document reversible failback gates |

## 11. Eight production runbooks

### RB-01 Declare DR

Trigger: approved outage threshold. Incident commander records severity, incident ID, region health, affected SLIs and decision authority. Freeze releases; preserve evidence. Exit: declared recovery strategy or return to primary.

**Required record:** incident/change ID, operator, UTC timestamps, redacted procedures and approvals, observed state, abort decision, validation screenshots/logs and communication updates.

### RB-02 Recover Git and artifacts

Verify mirror integrity, protected refs, deployment commit and signed OCI digests. Rotate compromised credentials through approved vault. Exit: reproducible immutable desired state. Rollback: stop sync and return to trusted mirror.

**Required record:** incident/change ID, operator, UTC timestamps, redacted procedures and approvals, observed state, abort decision, validation screenshots/logs and communication updates.

### RB-03 Restore control plane

Provision clean DR cluster using pinned IaC, network, DNS, CSI, policies, identities, secret controller and Argo CD in dependency order. Exit: API and reconciliation checks pass. Rollback: disable sync and preserve cluster forensics.

**Required record:** incident/change ID, operator, UTC timestamps, redacted procedures and approvals, observed state, abort decision, validation screenshots/logs and communication updates.

### RB-04 Restore persistent data

Confirm backup timestamp, encryption key, native DB recovery and WAL/binlog boundary. Restore to isolated target; run integrity and business invariants. Exit: signed RPO evidence. Rollback: keep target isolated, never overwrite sole good copy.

**Required record:** incident/change ID, operator, UTC timestamps, redacted procedures and approvals, observed state, abort decision, validation screenshots/logs and communication updates.

### RB-05 Fence and promote writer

Verify old-primary write isolation at network, identity and database layers. Require dual authorization, explicit epoch/lease or equivalent fencing evidence. Promote once, run transactional probes. Abort: uncertain old-writer state.

**Required record:** incident/change ID, operator, UTC timestamps, redacted procedures and approvals, observed state, abort decision, validation screenshots/logs and communication updates.

### RB-06 Shift user traffic

Check TLS, ingress, WAF, DNS TTL, health and synthetic transactions. Move a small controlled cohort before full cutover where feasible. Monitor error rate and saturation. Rollback only when writer authority and data direction are safe.

**Required record:** incident/change ID, operator, UTC timestamps, redacted procedures and approvals, observed state, abort decision, validation screenshots/logs and communication updates.

### RB-07 Reconcile and stabilize

Unfreeze approved delivery paths gradually; compare Git revisions, Application sync status, resource health, data lag and error budgets. Keep old region fenced until explicitly released. Exit: sustained SLO observation window.

**Required record:** incident/change ID, operator, UTC timestamps, redacted procedures and approvals, observed state, abort decision, validation screenshots/logs and communication updates.

### RB-08 Failback and close

Plan reverse replication and resynchronization; take fresh backup; validate parity; schedule change window; fence current writer before reverse promotion. Publish RCA, measured RTO/RPO, owners, remediation deadlines and retest date.

**Required record:** incident/change ID, operator, UTC timestamps, redacted procedures and approvals, observed state, abort decision, validation screenshots/logs and communication updates.

## 12. Evidence and scorecard (100 points)

| Category | Points | Evidence |
|---|---:|---|
| Recovery objectives and dependency ownership | 15 | Signed RPO/RTO and service inventory |
| Git, registry and immutable supply chain | 10 | Mirror integrity and verified digests |
| Backup and encrypted key recovery | 15 | Successful clean-room restore |
| Kubernetes and Argo CD bootstrap | 15 | Version-pinned rebuild transcript |
| Database consistency and single-writer fencing | 15 | Transaction check and fence proof |
| Cross-region routing and observability | 10 | Client-side synthetic health |
| Failback and rollback readiness | 10 | Reverse-sync and abort plan |
| Game day, incident communication and remediation | 10 | Timed exercise and owner signoff |
| **Total** | **100** | |

**Mandatory gates (regardless of score):** no production blast radius; no plaintext secret exposure; successful application-consistent data recovery; provably single writer; signed RPO/RTO measurements; functioning user-facing transaction; validated failback/rollback ownership. Recommend 90/100 minimum plus all mandatory gates for acceptance.

## 13. Sample DR drill report template

```text
Incident/drill ID:
Primary / secondary region:
Incident commander / database owner / platform owner:
Start UTC / declaration UTC / recovered transaction UTC:
Target RPO / observed RPO:
Target RTO / observed RTO:
Source Git revision / OCI digest:
Backup ID / DB recovery point / validation checksum:
Old writer fence evidence:
DNS/traffic change ID and observed client health:
Alerts and synthetic check results:
Abort decisions / unexpected impacts:
Runbook deviations / corrective actions / owners / due dates:
Approvers / next scheduled restore drill:
```

## 14. Cleanup and rollback

Confirm the authoritative writer first. Return synthetic traffic to the original endpoint only after completing Lab 17. Otherwise keep the approved recovery site authoritative. Only then delete **explicitly identified disposable** restored namespaces, backups and temporary artifacts according to retention policy. Never delete a backup used as sole recovery evidence. Keep redacted drill logs and checksums in the approved evidence store.

## 15. Definition of done

The team can rebuild a clean isolated GitOps control plane from pinned sources, restore representative stateful data to a known point, demonstrate verified old-writer fencing, execute client-observed regional cutover, safely reverse the operation, and show measured RPO/RTO within approved limits. Publish the dependency map, drill artifacts, exception register and follow-up owners.

## Official references

- [Inspect a kubeconfig locally](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_config/kubectl_config_view/)
- [Velero resource filters](https://velero.io/docs/v1.17/resource-filtering/)
- [Velero restore behavior](https://velero.io/docs/v1.17/restore-reference/)
- [PostgreSQL archive restore](https://www.postgresql.org/docs/current/app-pgrestore.html)
- [PostgreSQL logical backup](https://www.postgresql.org/docs/current/app-pgdump.html)
- [PostgreSQL continuous archiving and PITR](https://www.postgresql.org/docs/current/continuous-archiving.html)
- [Git mirror cloning](https://git-scm.com/docs/git-clone)
- [Argo CD disaster recovery](https://argo-cd.readthedocs.io/en/stable/operator-manual/disaster_recovery/)
- [Recovery objectives](https://docs.cloud.google.com/architecture/dr-scenarios-planning-guide)

---

[← Previous · 091](091-enterprise-gitops-reliability-engineering-high-availability-resilience-architecture.md) · [GitOps index](../README.md) · [Next · 093 →](093-enterprise-gitops-business-continuity-chaos-engineering-disaster-recovery-game-days.md)
