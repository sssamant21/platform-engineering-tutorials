# Chapter 050 — GCP Stateful Data, Storage, Resilience and Production Operations Capstone

[← 049](049-gcp-compute-gke-application-infrastructure-terraform.md) · [Part 10](../README.md#part-10) · [Contents](../README.md) · [Lab 050](../labs/chapter-050/) · [051 →](051-kubernetes-terraform-provider-cluster-bootstrap-resource-management.md)

**Part 10 — GCP Infrastructure as Code | Chapter 050/120 | Final GCP capstone**  
**Audience:** DBRE, SRE, platform engineering, security, incident command, FinOps  
**Prerequisites:** Chapters 046–049, Bash, Terraform 1.12.2 (tested plan JSON 1.2), Python >=3.9, GCP sandbox only for optional approved integration.

> **Evidence boundary:** The mandatory lab is **offline**: Terraform `terraform_data` contracts and JSON policy fixtures create **no GCP infrastructure**. Review-only Google provider examples illustrate resource types but are not production-ready. Backups, RPO/RTO, CMEK, service reliability, restore success and security approvals must be proven in a real approved environment. Do not use Terraform state as a database backup or put credentials in Terraform inputs.

## 1. Learning objectives and capstone scenario

Design, deploy and operate resilient GCP data services with Terraform: Cloud SQL for PostgreSQL/MySQL, AlloyDB for PostgreSQL, Spanner, Bigtable, Firestore, Memorystore, Cloud Storage, Persistent Disk/Hyperdisk, Filestore and GKE CSI integration. Choose by transaction semantics, scaling, latency, consistency, geographic scope and operational ownership. Implement private connectivity, IAM/WIF, CMEK, backup/PITR, regional availability, disaster recovery, retention, observability, change management and FinOps. Perform fail-closed plan reviews and SRE/DBRE incident simulations.

**Capstone case:** A regulated application uses private GKE workloads, Cloud SQL for PostgreSQL as its transactional source, Cloud Storage for backup exports and artifacts, and Memorystore for cache. The platform must survive a zone failure and restore from data corruption; recovery targets are *illustrative design requirements*, not measured results: **RPO <=15 minutes** and **RTO <=60 minutes**. Verify each target in drills, including DNS, IAM, KMS and application cutover.

## 2. Reference architecture

| Path | Dependencies | Acceptance evidence |
|---|---|---|
| Provisioning | CI federation, limited deploy identity, private state bucket | Reviewed diff, backend access test and separate state recovery drill |
| Transactions | GKE, bounded connection pools, private Cloud SQL HA | TLS verification, reconnect behavior and committed write markers |
| Recovery | Backups, transaction logs, KMS and isolated destination | Restored data, integrity checks and application verification |
| Regional continuity | Independent access, network, replica or restore capacity | Fenced former writer, measured loss and timed cutover |
| Cache and files | Memorystore rebuild, object generations, CSI backups | Bounded database load, checksum verification and volume restore |

Treat exports as independent copies with their own access and retention. State, exports and managed database backups have separate recovery procedures.

**Failure-domain rule:** High availability, backup, read replica and disaster recovery are different. HA addresses local component failure; a replica can copy corruption; backup/PITR addresses recoverable history; cross-region DR needs separate identity, network, KMS and tested application cutover.

## 3. Service-selection matrix

The example retains 14 automated backups by count and requests seven days of transaction logs. Confirm the actual earliest recoverable timestamp before choosing a restore point. The bucket’s 604,800-second soft delete window applies separately to Cloud Storage.

For the optional direct gcloud session, export EXPECTED_GCP_ACCOUNT, EXPECTED_GCP_PROJECT_ID and EXPECTED_GCP_PROJECT_NUMBER from trusted inventory. Use a clean profile without impersonation or [credential overrides](https://docs.cloud.google.com/sdk/docs/authenticate).

| Service | Good fit | Operational risks | Recovery design |
|---|---|---|---|
| Cloud SQL PostgreSQL | relational OLTP, managed Postgres | connection limits, storage/IOPS, maintenance, replica lag | HA, backups, PITR, validated restore |
| AlloyDB for PostgreSQL | high-throughput PostgreSQL-compatible workloads | architecture, cost, compatibility, cluster lifecycle | service-specific backup/replica/DR |
| Spanner | globally distributed transactional workloads | schema/query model, cost, operational semantics | instance configuration and backup strategy |
| Bigtable | low-latency wide-column/time-series at scale | row-key hotspots, replication and schema design | cluster replication, backups as supported |
| Firestore | document/mobile/serverless workloads | query/index constraints, pricing, index fan-out | exports, PITR/backup where supported |
| Memorystore | cache and selected in-memory workloads | eviction, failover, cache stampede | HA where available; rebuild from source |
| Cloud Storage | objects, exports, archival | accidental delete, public access, lifecycle misconfiguration | versioning, soft delete/retention and replication |
| Persistent Disk/Hyperdisk | VM/GKE block storage | zone attachment, performance provisioning, snapshots | snapshot policy, restore, regional disk where appropriate |
| Filestore | shared NFS for supported workloads | throughput, tier/zone dependencies | backup/replication strategy |

Product features, editions, quotas and regional support change: verify current service documentation and pinned Terraform provider schema. Do not assume AlloyDB, Spanner or Redis failover has the same semantics as Cloud SQL.

## 4. Cloud SQL and AlloyDB architecture

Cloud SQL for PostgreSQL HA uses service-managed failover with regional configuration as supported by edition and region. Plan maintenance, connection draining, application retry and DNS/connection recovery. Read replicas are for read scaling or DR strategies, not a substitute for backups. For Cloud SQL, distinguish automated backup retention, transaction-log-based PITR retention, export and cross-region replica; availability and limits vary by edition. PITR restore typically creates a new instance and requires application cutover and validation, not an in-place undo.

For AlloyDB, validate cluster/instance topology, primary and read pool, automated backups, continuous backup, CMEK, networking and compatible extensions. Model connection pools carefully: HPA scaling from 10 to 100 pods with 20 connections each can overwhelm a managed database even when compute looks healthy. Protect credentials with Secret Manager and Workload Identity; avoid service-account keys and passwords in Terraform state.

**Zone failure.** Regional Cloud SQL HA synchronously replicates storage across zones. The standby does not serve read traffic. On failover the connection address remains the same but existing sessions break. Reconnect with bounded backoff and jitter. Resolve uncertain commits using an idempotency key or transaction ledger before retrying writes.

**Region failure.** Cross-region replication is asynchronous. Inspect the last applied transaction and compare it with an independent commit record. Lag metrics alone cannot establish the exact loss. Verify the chosen edition and DR topology before promotion. A standard promotion breaks replication from the old primary. Plan to rebuild protection and rehearse the return path.

**Corruption.** Select a timestamp before the first bad commit within the available recovery window. Verify the backup type and permitted recovery destinations. For this exercise recover to a new isolated instance. Compare the restored transaction sequence against the independent ledger and reconcile valid intervening changes before switching clients. A regional replica may already contain the corruption.

## 5. Storage architecture and lifecycle

Cloud Storage buckets use globally unique names and a location/storage class/replication design. Select regional, dual-region or multi-region location based on latency, durability, recovery and cost; understand that location does not replace object versioning, retention or an isolated backup copy. Enable public access prevention, uniform bucket-level access, audit logging and versioning/soft delete as appropriate. Lifecycle policies can **delete data**: simulate and peer-review retention and age filters. Retention policies and Bucket Lock can be irreversible; never lock a bucket in a lab without approval.

For GKE: use the supported Persistent Disk CSI driver, correct StorageClass binding mode, disk topology and Pod scheduling. `WaitForFirstConsumer` helps align volumes to selected nodes. Distinguish PV reclaim policy `Delete` versus `Retain`, CSI snapshots and database-consistent backups. A volume snapshot without WAL consistency is not guaranteed to restore a healthy PostgreSQL instance.

**Object recovery.** Uniform access centralizes permissions in IAM. Public access prevention still permits signed URLs. Inspect signing privileges and expiry separately. Overwriting a live object with versioning enabled retains a noncurrent generation. Deleting a specific generation can move it into soft delete when enabled. Record the bucket, object, generation and expiry before recovery. Restore or copy under controlled conditions, compare checksums and use generation preconditions to avoid overwriting newer work. Keep an independent copy outside the source failure domain.

A locked bucket retention policy cannot be removed or shortened. Model noncurrent generations, soft-deleted bytes and minimum storage duration charges in the budget. For a multi-volume database, coordinate a supported consistent backup across data and logs and prove recovery by starting an isolated copy.

## 6. Private connectivity, identity and encryption

Private Cloud SQL connectivity may use private services access or Private Service Connect depending on instance/service support and project design; validate service networking, DNS, firewall, TLS and connection method. GKE nodes and workloads require scoped IAM and Workload Identity Federation. Use CMEK only after reviewing KMS key location, permissions for Google-managed service agents, key version lifecycle, service availability and recovery. A disabled or destroyed CMEK key version can render stored data inaccessible; test key-access recovery in a sandbox. Protect GCS Terraform state with access control, versioning, encryption, restricted logging and locking.

**Key recovery.** Identify the exact key version and resource service agent. Verify key location and permissions for the source and recovery target. Restore a version scheduled for destruction before its deadline, then separately authorize re-enabling the disabled version. A newly rotated key cannot recover data requiring destroyed key material. Preserve versions required by older backups. Test decryption with an authorized operation against a restored copy.

## 7. Backup, PITR and DR engineering

Define workload-specific RPO/RTO, retention, legal hold, immutable/offline copies where supported, restore isolation, key availability and approval ownership. Document **what** is protected (data, schema, IAM, configuration, DNS, certificates), **how** it is restored and **who** approves cutover. For Cloud SQL: inventory backups, PITR settings and recovery windows; restore to isolated test instance, verify tables/row counts/checksums/application queries, measure elapsed time, and decide promotion/cutover. Never overwrite a healthy production instance as a first restore attempt.

DR runbook phases: declare incident; freeze writes when required; identify last-known-good recovery point; confirm KMS/IAM/network dependencies; restore into a supported, isolated destination; validate consistency and replication; switch application endpoints; measure RPO/RTO; monitor; perform reconciliation and post-incident review. **Do not equate a successful backup job with a tested restore.**

## Measure recovery from application evidence

Use synchronized UTC clocks and an independent, ordered record of acknowledged commits. For this outage drill, record the last contiguous verified recovery point, service interruption and the first successful end-to-end check after integrity validation. Use a known marker cadence and disclose its uncertainty. If the interval could cross the target, leave the result unverified. Record any missing transactions separately. For delayed corruption also track detection time, containment, valid writes after the selected point and reconciliation.

| Synthetic event | UTC on 2025-01-01 | Epoch seconds |
|---|---|---:|
| Recovered through | 09:50:00 | 1735725000 |
| Service interruption | 10:00:00 | 1735725600 |
| Application verified | 10:45:00 | 1735728300 |

The observed recovery point gap is 600 seconds against a 900-second RPO. The outage lasts 2,700 seconds against a 3,600-second RTO. Include detection, decision, restore, validation and routing in elapsed outage time. A backup completion timestamp cannot establish either result.

Before promotion, fence all former writers including workers and scheduled jobs. Stop if fencing, integrity or the recovery point cannot be verified. Confirm one writer, read back an approved test transaction through the application, verify cache behavior and monitor errors and latency. If new writes have landed, reconcile and resynchronize before failback. A DNS reversal alone risks divergent histories.

## 8. Terraform architecture and change safety

~~~text
gcp-data-platform/
  foundations/          # projects, APIs, WIF, state and org policy
  network/              # Shared VPC, PSA/PSC, DNS, firewall
  encryption/           # KMS, service-agent grants
  database/             # Cloud SQL/AlloyDB, backups, PITR, HA
  object-storage/       # buckets, IAM, lifecycle, retention
  cache/                # Memorystore, private access
  gke-storage/          # CSI StorageClasses, snapshot policy
  observability/        # metrics, logging, alerts, budgets
  dr-validation/        # isolated restore drill evidence
~~~

Review resource types such as `google_sql_database_instance`, `google_sql_database`, `google_storage_bucket`, `google_storage_bucket_iam_member`, `google_kms_crypto_key`, `google_redis_instance`, `google_compute_disk`, `google_compute_snapshot`, `google_filestore_instance` and service-specific resources. Use version pinning, separate environment state, CI OIDC, review gates, `prevent_destroy` for selected critical objects, and organizational guardrails. **`prevent_destroy` is not a backup, and removing a resource block can remove its lifecycle guard**; independently block delete/replace plans.

## 9. Executable hands-on labs

Directory: `infrastructure-as-code/labs/chapter-050/`.

### Lab A — Offline Terraform contracts

Start a fresh Bash session at the repository root with private local storage, a clean Terraform environment and no cloud credentials. All IDs are fictional. The initial plan check requires the Terraform 1.12.2 status fields and exact exercise inputs.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-050"
work=$(mktemp -d)
cd "$work"
cp "$lab"/{main,variables,versions,outputs}.tf .
cp "$lab/environments/dev.tfvars" dev.tfvars
terraform fmt -check
terraform init -input=false
terraform validate
[[ $(terraform workspace show) == default ]]
terraform plan -input=false -var-file=dev.tfvars -out=dev.tfplan
terraform show -json dev.tfplan > dev-plan.json
python3 "$lab/data_gate.py" --initial-dev dev-plan.json
terraform show dev.tfplan
~~~

Review all four local creations, their attributes and outputs. Stop if the provider, inputs or operations are unexpected.

~~~bash
printf '%s\n' terraform_data.{database,operations,security,storage}_contract > expected
terraform apply dev.tfplan
terraform state list | LC_ALL=C sort | diff - expected
terraform output
terraform plan -input=false -var-file=dev.tfvars -detailed-exitcode
~~~

Require exit 0. Stop on 1 (error) or 2 (changes). Keep the session for cleanup.

### Lab B — Policy gate and negative tests

~~~bash
bash "$lab/run-preflight.sh"
~~~

The wrapper independently rejects unsafe metadata and a replacement, runs Python tests and verifies a fresh local dev plan. Use --policy-only to skip Terraform explicitly. The synthetic positive fixture permits an operations update and three no-ops. Change just the project number in a private copy of the safe manifest and expect exit 1 when paired with the safe plan. Exit 2 indicates unreadable input or bad invocation.

The Python checks pin the teaching policy and exact input set. Protect the code and fixtures together. The dev gate checks inputs, addresses, provider, planned inputs and actions. Review actual attributes separately. Synthetic claims cannot demonstrate live Google Cloud compliance, effective access or recovery.

The synthetic production fixture checks a fixed teaching profile with variable drill timestamps. Set recovered_through to 1735724699 or service_verified_at to 1735729201 in separate copies. Each must fail by one second. The offline Terraform contracts check supplied loss and outage durations independently. The drill evidence is illustrative and cannot certify a cloud restore.

### Lab C — Optional GCP sandbox plan

The Google 6.50.0 example uses private services access, PostgreSQL 16 Enterprise, encrypted connections, 14 retained automated backups by count and seven days of transaction logs. Confirm the actual earliest and latest restorable times. Validate server identity on clients. Check service networking, available address space, dedicated globally unique bucket name and regional support. The bucket has seven days of soft delete. It is separate from managed Cloud SQL backups. No export, CMEK binding, cross-region replica, application or restore is provisioned by this sketch.

Review three distinct controls. Terraform lifecycle prevention depends on the resource configuration. Provider deletion protection covers Terraform deletes. Cloud SQL API deletion protection also covers other clients. Keep protections enabled. Disposable cleanup needs a separately authorized change for the exact resources after verifying retained data, holds and costs.

1. Verify project, APIs, billing, IAM/WIF, quotas, approved region, KMS key and private network connectivity.
2. Review `examples/google-data.tf.example` as a **separate root**. It may create billable services if applied. Never place credentials in variables or state.
3. Inspect Cloud SQL HA/PITR/backup/maintenance settings, Cloud Storage access/lifecycle and deletion protection; peer-review plan.
4. With change approval, deploy disposable data only; generate test transactions, simulate loss and restore to an isolated instance.
5. Measure RPO/RTO, application connection recovery, IAM/KMS and data integrity; document cleanup, costs and evidence.

### Lab D — DR tabletop and recovery acceptance

Use `runbook.md` and `acceptance.md`. Assign incident commander, DBRE, SRE, security and application owner. Inject (a) accidental deletion, (b) region outage, (c) disabled CMEK version, (d) connection exhaustion. Require actual evidence, not checkboxes, for recovery time, recovery point, consistency and application cutover.

## 10. Production SRE/DBRE incidents

| Failure | Signals | Investigate | Recovery |
|---|---|---|---|
| Cloud SQL CPU/IOPS saturation | p95 query latency, disk queue | Query Insights, metrics, explain, workload | tune queries/indexes, rightsize |
| Connection pool exhaustion | connection refused/too many clients | pool fan-out, max connections, GKE HPA | cap pools, backpressure, pooler |
| Storage growth | capacity alert, write errors | table/index bloat, retention, disk growth | cleanup with owner, scale |
| PostgreSQL replication lag | stale reads, delayed replica | WAL generation, apply lag, I/O | reduce workload, resync as approved |
| Cloud SQL HA failover | reconnect errors | instance events, DNS, driver retries | reconnect, validate writes |
| PITR restore fails | backup unavailable | retention, recovery window, IAM/KMS | alternate recovery point, escalate |
| Object lifecycle deletes data | missing objects | lifecycle history, audit logs, versions | restore versions/isolated copy |
| GCS public exposure | security alert | IAM, public access prevention | block public access, audit |
| CMEK key disabled | database/object unavailable | KMS state, service-agent access | restore authorized key access |
| GKE PV zone mismatch | Pod Pending | PV node affinity, CSI events | migrate/restore correctly |
| Memorystore eviction | cache misses, backend surge | memory, TTL, hit rate | throttle, rebuild cache |
| Terraform destructive plan | delete/replace database | diff, drift, immutable args | block apply, migration plan |
| Region outage | service unavailable | region status, data replication | execute tested DR cutover |

## 11. Troubleshooting commands

For a direct CLI session, set EXPECTED_GCP_ACCOUNT, EXPECTED_GCP_PROJECT_ID and EXPECTED_GCP_PROJECT_NUMBER from trusted inventory. Check credential overrides and Terraform ADC separately. From the repository root use an approved instance, key project and verified Kubernetes context. The backup command below covers standard backups. Check the vault separately for enhanced backups. Skip the snapshot query where the API is absent.

~~~bash
set -euo pipefail
: "${EXPECTED_GCP_PROJECT_ID:?}" "${INSTANCE:?}" "${KEY_PROJECT:?}" "${RING:?}" "${KEY_LOCATION:?}" "${KUBE_CONTEXT:?}" "${NAMESPACE:?}"
bash infrastructure-as-code/labs/chapter-050/examples/gcp-data-diagnostics.sh.example
gcloud sql instances describe "$INSTANCE" --project="$EXPECTED_GCP_PROJECT_ID" --format='value(region,settings.availabilityType,settings.backupConfiguration.pointInTimeRecoveryEnabled)'
gcloud sql backups list --instance="$INSTANCE" --project="$EXPECTED_GCP_PROJECT_ID" --format='table(id,status,endTime)'
gcloud kms keys list --keyring="$RING" --location="$KEY_LOCATION" --project="$KEY_PROJECT" --format='value(name)'
kubectl --context="$KUBE_CONTEXT" -n "$NAMESPACE" get pvc
kubectl --context="$KUBE_CONTEXT" -n "$NAMESPACE" get volumesnapshots.snapshot.storage.k8s.io
~~~

Commands require scoped access and valid resource names; some commands/features vary by installed gcloud version and API. Avoid logging secrets, database passwords or sensitive backup contents.

## 12. Production runbooks

**Pre-change:** confirm data owner, region, RPO/RTO, backup/PITR, latest restore evidence, CMEK, service-agent IAM, private network, budget, state version, Terraform diff, ticket, security and DBRE approval. Deny delete/replace of protected resources.

**Cloud SQL slow queries:** correlate CPU, IOPS, connections, waits, query fingerprints and plans; throttle expensive callers, add indexes with change review, confirm p95 and error-budget recovery.

**Database connection storm:** inspect GKE HPA/MIG scale and per-process pools, enforce backpressure, cap connections, recover transaction throughput and validate no partial writes.

**PITR/data corruption:** isolate affected writers, identify known-good time, restore to new instance, validate schema/data and application behavior, cut over under approval, measure RPO/RTO.

**KMS incident:** freeze key operations, check version state and service-agent access, recover access if possible, verify decrypt/read/write; do not destroy versions.

**GCS accidental deletion:** inspect audit/lifecycle, object versions/soft-delete availability and retention; recover safely and verify checksums.

**GKE persistent volume incident:** inspect topology, CSI, snapshots and reclaim policy; coordinate DBRE for consistent restore and zone migration.

**Regional DR:** fail over network, IAM/KMS, database, cache and app in dependency order; confirm business transactions, measure RPO/RTO, document failback.

## 13. 100-point final Part 10 assessment

| Domain | Points | Required evidence |
|---|---:|---|
| Stateful service selection and architecture | 15 | ADR and data-flow diagram |
| Database HA, backup, PITR and integrity | 20 | tested restore and query checks |
| Storage, encryption, identity and private access | 20 | reviewed configuration and access tests |
| Terraform labs, policy and destructive-change controls | 15 | logs, fixtures and reviewed plan |
| SRE/DBRE incidents, DR and measured RPO/RTO | 20 | timeline, drills, recovery metrics |
| Monitoring, FinOps, audit and change approval | 10 | dashboards, cost estimate, sign-off |
| **Total** | **100** | |

**Pass >=85/100 with zero critical failures:** no proven restore, public database access, unapproved data deletion, inaccessible CMEK recovery, missing DBRE/security sign-off or missed mandatory RPO/RTO. Do not award points for tests merely authored but not run.

## 14. Cleanup and final review

In the same shell, verify the disposable local inventory.

~~~bash
cd "$work"
[[ $(terraform workspace show) == default ]]
terraform state list | LC_ALL=C sort | diff - expected
terraform plan -destroy -input=false -var-file=dev.tfvars -out=cleanup.tfplan
terraform show cleanup.tfplan
~~~

Proceed only if the plan removes exactly the four local contracts.

~~~bash
terraform apply cleanup.tfplan
terraform state list > remaining
[[ ! -s remaining ]]
cd "$lab"
~~~

Dispose of the temporary directory and its state backups according to your storage policy.

Questions: How is HA different from PITR? Why does a read replica not prevent corruption propagation? Why can CMEK disablement cause an outage? How can GKE HPA exhaust Cloud SQL? Why are CSI snapshots not automatically transaction-consistent? How do you measure real RPO/RTO?

> **Operational check.** Cloud SQL regional HA uses a standby in a different zone. Plan separately for a regional failure. [Cloud SQL HA](https://docs.cloud.google.com/sql/docs/postgres/high-availability).

## Official references

- [Cloud SQL HA](https://docs.cloud.google.com/sql/docs/postgres/high-availability)
- [Restore options](https://docs.cloud.google.com/sql/docs/postgres/backup-recovery/restore)
- [Point-in-time recovery](https://docs.cloud.google.com/sql/docs/postgres/backup-recovery/pitr)
- [Disaster recovery](https://docs.cloud.google.com/sql/docs/postgres/intro-to-cloud-sql-disaster-recovery)
- [Cloud SQL CMEK](https://docs.cloud.google.com/sql/docs/postgres/configure-cmek)
- [Private services access](https://docs.cloud.google.com/sql/docs/postgres/configure-private-services-access)
- [Soft delete](https://docs.cloud.google.com/storage/docs/soft-delete)
- [Object versioning](https://docs.cloud.google.com/storage/docs/object-versioning)
- [Bucket Lock](https://docs.cloud.google.com/storage/docs/bucket-lock)
- [Public access prevention](https://docs.cloud.google.com/storage/docs/public-access-prevention)
- [Object lifecycle](https://docs.cloud.google.com/storage/docs/lifecycle)
- [Key restoration](https://docs.cloud.google.com/kms/docs/destroy-restore)
- [AlloyDB recovery](https://docs.cloud.google.com/alloydb/docs/backup/overview)
- [GKE snapshots](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/persistent-volumes/volume-snapshots)
- [Deletion protection](https://docs.cloud.google.com/sql/docs/postgres/deletion-protection)
- [Terraform lifecycle](https://developer.hashicorp.com/terraform/language/meta-arguments/lifecycle)
- [Terraform plan JSON](https://developer.hashicorp.com/terraform/internals/json-format)
- [Google SQL instance resource](https://github.com/hashicorp/terraform-provider-google/blob/v6.50.0/website/docs/r/sql_database_instance.html.markdown)
- [Google bucket resource](https://github.com/hashicorp/terraform-provider-google/blob/v6.50.0/website/docs/r/storage_bucket.html.markdown)

Part 10 live integration and recovery acceptance remain pending.

[← 049](049-gcp-compute-gke-application-infrastructure-terraform.md) · [Part 10](../README.md#part-10) · [Contents](../README.md) · [Lab 050](../labs/chapter-050/) · [051 →](051-kubernetes-terraform-provider-cluster-bootstrap-resource-management.md)
