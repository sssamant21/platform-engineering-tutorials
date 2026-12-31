# Chapter 045 — Azure Stateful Data, Storage, Resilience and Production Operations Capstone

[← 044](044-azure-compute-aks-application-infrastructure-terraform.md) · [Part 09](../README.md#part-09) · [Contents](../README.md) · [Lab 045](../labs/chapter-045/) · [046 →](046-google-cloud-infrastructure-as-code-foundations-terraform-google-provider.md)

**Part 09 — Azure Infrastructure as Code · Chapter 045/120**  
**Audience:** DBRE, SRE, platform engineering, cloud security and incident commanders  
**Prerequisites:** Chapters 041–044, Terraform 1.12.2 (tested plan JSON 1.2), Python >=3.9, Bash. Approved Azure sandbox for optional integration<br>
**Scope:** Azure Database for PostgreSQL Flexible Server, Azure SQL, Storage, managed disks, Azure Backup, encryption, private networking, failover and recoverability.

> **Execution boundary:** Required labs run **offline** with Terraform's built-in `terraform_data`; AzureRM examples are **review-only**. No database, disk, backup or Key Vault resource is created by the offline exercises. Production recovery is not accepted until a real restore is performed, measured and signed off.

## 1. Learning objectives

By the end, design an Azure data platform with appropriate RPO/RTO, availability zones, backups, point-in-time restore, private DNS, CMK/Key Vault dependencies, retention, audit and cost controls. Demonstrate a fail-closed Terraform policy gate, run negative tests, distinguish an IaC state restore from a database restore, and produce an auditable 100-point SRE/DBRE production acceptance packet.

## 2. Architecture and dependency graph

| Layer | Before recovery | Evidence before cutover |
|---|---|---|
| Foundation | Verify approved tenant, identities, state and change authority | Scoped access and independent state recovery |
| Network and keys | Rebuild private resolution, routes and access to required key versions | Service-mediated decrypt and TLS from recovery clients |
| Data | Select a consistent database, blob and volume recovery point | Reconciled transaction markers and object checksums |
| Application | Fence the old writer and isolate jobs and consumers | Fresh connections, one active writer and measured SLOs |

**Recovery dependencies:** a healthy Terraform state cannot recover deleted database rows; a database backup cannot repair missing private DNS, disabled CMK versions, revoked identities or application credentials. Keep an independently testable recovery plan for each layer.

## 3. PostgreSQL Flexible Server architecture

Zone-redundant storage keeps replicas within one region. For a regional recovery exercise, inventory the destination copy, its recovery timestamp, private DNS and key access. Restore in isolation and validate application reads and writes before authorizing cutover.

Choose tier, vCores, memory, storage and IOPS based on observed CPU, memory, buffer/cache, WAL, checkpoint pressure, latency and connections. Plan compute scaling and storage growth separately; validate service-specific shrink and downgrade limitations before a change. Use private networking appropriate to the chosen mode: VNet integration with delegated subnet and required DNS, or supported Private Link configuration; they are not interchangeable.

For HA, verify the current regional and tier support for same-zone or zone-redundant configurations, failover behavior and maintenance impact. High availability is **not** a substitute for backup or logical corruption recovery. PostgreSQL point-in-time restore typically provisions a **new server**; plan DNS, applications, users/roles, extensions, firewall/network settings, credentials and controlled cutover. Review service-specific retention limits, geo-redundancy options, PITR granularity and actual restore tests rather than assuming universal values.

**DBRE guardrails:** enforce TLS, least-privilege admin, managed identity where supported, connection pooling (e.g. PgBouncer when appropriate), parameter change review, slow query telemetry, autovacuum and bloat visibility, WAL/replication lag alerts, backup retention and restore rehearsals. Monitor connection storms during AKS autoscaling.

### Choose the PostgreSQL recovery path

- **Instance failure.** Same-zone HA shares a zone failure domain. Zone-redundant HA places the standby in another zone. Verify availability in the chosen SKU and region. Reconnect pools with bounded retries and check transaction outcomes before replaying non-idempotent writes.
- **Logical deletion.** Native backup retention defaults to seven days and is configurable from 7 to 35 days. Inspect the actual earliest and latest restorable times. Select a UTC point before the bad transaction and restore to a separate server. Verify target networking, HA, parameters and backup settings before routing clients.
- **Regional loss.** Select geo-redundant backup at server creation where supported. Paired-region replication is asynchronous and may lag by an hour. Geo-restore uses the latest available replicated point. Arbitrary point-in-time selection applies to the source-region PITR workflow. A 60-minute target therefore needs evidence from the destination.
- **Long retention.** Azure Backup offers separate PostgreSQL protection for up to ten years. Confirm supported server types, schedule, restore format and available recovery points for the selected policy. Test the actual restore path independently of native PITR.

## 4. Azure SQL and Managed Instance

Select Azure SQL Database, elastic pool or Managed Instance based on SQL Server compatibility, cross-database features, operational constraints, performance and migration needs. Review provisioned versus serverless compute, service tier, storage and backup retention. Distinguish PITR, long-term retention, geo-restore, failover groups and active geo-replication. A failover group is not the same as a backup restore and does not prevent application-level corruption replication.

Use Microsoft Entra authentication and private endpoints where feasible, restrict public network access, enforce TLS, audit data-plane access and configure alerts for DTU/vCore, CPU, IO, deadlocks, blocking, storage and failed logins.

For Azure SQL Database, short-term retention defaults to seven days. Configure 1–35 days, or 1–7 for Basic. Long-term retention can retain selected backups for up to ten years. Managed Instance has its own restore and target constraints. Inventory instance-level logins, jobs and dependencies separately. Confirm geo-redundant backup storage before relying on geo-restore. A forced failover can lose unreplicated writes. Fence old writers and record the data-owner decision before opening the new endpoint.

## 5. Azure Storage and persistent workloads

- **Blob Storage:** account redundancy (LRS/ZRS/GRS/GZRS as supported), versioning, soft delete, lifecycle rules, immutable retention where required, private endpoints, encryption, RBAC and recovery testing.
- **Azure Files:** SMB/NFS requirements, identity, network, snapshots, share quota and workload compatibility.
- **Managed disks:** performance tiers, throughput/IOPS, encryption, snapshots, zone behavior and VM/AKS attachment constraints. A disk snapshot alone may not be application-consistent.
- **AKS PVs:** CSI driver, StorageClass, reclaim policy, snapshots, topology, detach/attach time and restore workflows. Kubernetes manifests or Helm charts alone do not recover persistent database contents.
- **State backend:** Azure Blob versioning, leases, private networking, Microsoft Entra data-plane authorization, backup and immutable audit trail.

Consider egress, transactions, replication, snapshots, Log Analytics ingestion and cross-region backup costs. Budget the cost of **restore drills**, not just steady-state storage.

**Storage recovery exercise.** ZRS protects within a region. The sample has no secondary region. Blob versioning requires a compatible account without hierarchical namespace. Blob soft delete and container soft delete cover different deletion scopes. For an overwritten object, inspect versions and copy the verified version to a quarantine destination. For a deleted container, recover the container within retention first. Verify metadata and checksums before promotion. Test independent backup recovery if the account itself is lost.

Azure Disk Backup uses crash-consistent incremental snapshots. Quiesce the workload or use a database-aware backup when application consistency is required. For AKS, inventory CSI drivers, supported volumes, namespace selection and storage classes. Restore to an isolated target and verify a real mount and application transaction. Keep immutable audit records separate from the writable Terraform state blob.

## 6. Security and encryption

Azure-managed encryption at rest is common but does not automatically satisfy customer-managed key policy. CMK designs require Key Vault availability, soft delete, purge protection, rotation policy, managed identity grants and tested recovery. Deleting or disabling a key may render data inaccessible. Keep vault, DNS and identity recovery procedures independent of the data workload.

Use Azure Policy for allowed regions, TLS, public access, diagnostics and tagging. Do not store database passwords, storage keys or connection strings in Terraform state, examples, `.tfvars` or CI output. Terraform `sensitive` does not remove values from state. Prefer workload identities, Entra auth and controlled secret injection.

Disabling Shared Key restricts authorization but does not guarantee that provider state contains no sensitive attributes. Protect historical state, backups, JSON output and CI artifacts. Grant the recovery identity service-specific permissions and verify access to historical key versions. An Entra data role cannot repair missing private DNS or an inaccessible key.

## 7. Backup, replication, PITR and disaster recovery

**Define objectives:** RPO = maximum tolerable data loss; RTO = maximum tolerable service interruption. Record observed values during a drill. HA failover, asynchronous replicas, PITR, long-term backups and cross-region recovery address different failures. An asynchronous replica may carry the same logical corruption as primary; a backup retained before corruption is often necessary.

~~~text
Incident -> stop writes / preserve evidence -> identify last-good recovery point
         -> confirm backup availability + key + private DNS + identity
         -> restore to isolated target -> integrity and application validation
         -> approve cutover -> controlled traffic shift -> monitor -> retrospective
~~~

For PostgreSQL, validate schema, row counts, constraints, roles, extensions, WAL consistency and application queries; for Azure SQL, run DBCC/integrity checks as appropriate and test application access. For Storage, validate object versions, checksums, metadata, permissions and lifecycle controls. Protect the last good copy from accidental deletion.

### Timed drill with synthetic data

1. Record ordered transaction IDs, UTC commit times and linked blob versions in an independent ledger. Use synchronized clocks. Define the interruption start and the application recovery criteria before the drill.
2. Fence the original writer, pause queues and scheduled jobs, and isolate outgoing integrations. Preserve the original data and protect remaining recovery points.
3. Restore the database and related objects. Find the last contiguous verified transaction. Check business totals and reconcile subsequent valid writes without replaying the corruption. Reject gaps even when the newest row looks current.
4. Prove the old writer cannot accept writes. After authorization, shift traffic, refresh clients and verify read/write correctness and latency. Failback after new writes requires reverse synchronization and a new fencing decision.

| Event | UTC on December 1, 2026 |
|---|---|
| Last contiguous recovered commit | 13:42 |
| Service interrupted | 14:00 |
| Application recovery criteria met | 15:12 |

The observed data gap is 18 minutes and interruption is 72 minutes. These satisfy the example objectives of 60 and 240 minutes. Include detection, approval and client cutover in elapsed time. The gate rounds partial minutes up and rejects inconsistent timestamps, reported gaps or missed objectives. These synthetic measurements demonstrate arithmetic only. In a real drill record the lost transaction IDs, actual service probes, evidence location and sign-off.

## 8. Terraform ownership and change safety

Separate `foundation` (state, identities), `network`, `data`, `backup`, `monitoring` and `applications` stacks with explicit outputs and stable versioned module contracts. Pin AzureRM and Terraform versions. Use `prevent_destroy` for critical resources as defense-in-depth, but remember it is not a complete guardrail: configuration removal can bypass intended protection unless an external plan gate also denies deletion.

Production applies require peer-reviewed plan, resource replacement inspection, DBRE approval, maintenance window, backup verification and rollback/cutover design. Do not use `terraform destroy` in production data roots.

## 9. Executable capstone lab

~~~text
labs/chapter-045/
  versions.tf, variables.tf, main.tf, outputs.tf
  environments/dev.tfvars, environments/prod.tfvars
  examples/azurerm-stateful-data.tf.example
  examples/azure-data-preflight.sh.example
  data-policy.json
  fixtures/data-safe.json, data-unsafe.json
  fixtures/plan-safe.json, plan-destructive.json
  data_gate.py, test_data_gate.py, run-preflight.sh
  runbook.md, acceptance.md, .gitignore
~~~

### Lab A — Offline architecture and resilience contracts

Start a fresh Bash session at the repository root with private local storage, a clean Terraform environment and no cloud credentials. All IDs are fictional. The offline root requires Terraform 1.8.0 or later within the configured version range. Use 1.12.2 to reproduce the reference run. Terraform 1.7.5 omits `complete` and `applyable` from this plan. The gate requires both flags and compares planned contract values with the reviewed inputs.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-045"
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
printf '%s\n' terraform_data.{data,operations,recovery,storage}_contract > expected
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

The wrapper independently rejects unsafe metadata and a replacement, runs Python tests and verifies a fresh local dev plan. Use --policy-only to skip Terraform explicitly. The synthetic positive fixture permits a recovery update and three no-ops. Change just observed_rto_minutes to 500 in a private copy of the safe manifest and expect exit 1 when paired with the safe plan. Exit 2 indicates unreadable input or bad invocation.

The Python checks pin the teaching policy and exact input set. Protect the code and fixtures together. The dev gate checks inputs, addresses, provider and actions. Review actual attributes separately. Synthetic claims cannot demonstrate live Azure compliance, effective access or recovery.

The teaching policy pins the exercise tenant, subscription mapping and ceilings. The Terraform root checks architecture declarations and integer targets. The separate JSON manifest includes synthetic drill results. A reviewed AzureRM plan and independently collected recovery evidence are required for operational acceptance.

### Lab C — Optional sandbox AzureRM plan review

The example pins AzureRM 4.50.0 and assumes OIDC, prior provider registration and an isolated backend. It declares a resource group and a Standard ZRS storage account with Blob versioning and 14-day blob and container soft delete. It omits databases, private endpoints, DNS, role grants, CMKs and a backup vault. Plan those separately. Ensure the runner can reach the private data endpoint and has scoped Blob permissions before data-plane operations. Provider storage authentication and backend authentication must each be configured.

For an optional interactive check, set EXPECTED_AZURE_TENANT_ID, EXPECTED_AZURE_SUBSCRIPTION_ID and EXPECTED_AZURE_USER_OBJECT_ID from the sandbox approval. Run the Bash helper with an Azure public-cloud user session and Graph access. It verifies only the CLI context. Independently verify the CI federated principal and effective permissions.

1. Verify Azure tenant/subscription, approved region, PostgreSQL/SQL availability, SKU/zone quotas, pricing, delegated subnet or private endpoint design, and Key Vault grants.
2. Inspect `examples/azurerm-stateful-data.tf.example` in a separate approved root. It is a minimal **review-only** sketch, not a production-complete deployment.
3. Configure OIDC/managed identity and encrypted private state; run `terraform init`, `terraform validate`, `terraform plan` with no automatic apply.
4. Review public network access, HA, backups, storage redundancy, encryption, diagnostics and delete/replace actions with DBRE and Security.
5. If formally approved for a disposable sandbox, deploy, write non-sensitive test records, trigger a controlled restore to a separate target, validate integrity and record measured RPO/RTO.
6. Retain evidence of cleanup, backup retention and residual billing.

## 10. Production SRE/DBRE failure scenarios

| Scenario | Signal | First response | Recovery validation |
|---|---|---|---|
| PostgreSQL accidental delete | missing rows, audit event | stop writes, identify PITR timestamp | isolated restore, row/query checks |
| PostgreSQL HA failover | connection resets, replica transition | retry/backoff, assess pool | read/write and latency SLO |
| Azure SQL logical corruption | integrity/query errors | freeze changes, identify clean backup | isolated restore, DB integrity |
| Storage object deletion | 404 / missing object | version/soft-delete inventory | checksum and ACL verification |
| CMK revoked or disabled | database/storage unavailable | restore authorized key path | decrypt and application tests |
| Private DNS regression | NXDOMAIN / public IP | inspect zone links/forwarders | TLS + DB query |
| AKS PV lost | pod Pending / mount errors | protect disk/snapshot evidence | volume and application recovery |
| Terraform state outage | blob 403 / lease errors | inspect identity/DNS/lock | state read and drift validation |
| Region disruption | service unavailable | invoke DR and data-loss decision | measured RPO/RTO |
| Backup retention gap | desired point unavailable | escalate, preserve remaining copies | updated backup policy/drill |

## 11. Troubleshooting matrix

| Symptom | Inspect | Avoid |
|---|---|---|
| PostgreSQL connection timeouts | private DNS, delegated subnet, NSG, TLS, DB health | opening public access |
| PITR target inaccessible | restore state, target network, identity, extensions | cutting over before validation |
| Storage 403 | RBAC data actions, firewall, private endpoint | distributing account keys |
| SQL failover errors | failover group, DNS, application retries | assuming zero data loss |
| Key Vault denies decrypt | managed identity, RBAC, key version, private DNS | disabling CMK |
| High storage latency | tier, IOPS, throughput, throttling, app IO | scaling CPU blindly |
| Backup job failed | policy, service limits, credentials, quotas | marking backup as successful |
| Terraform proposes delete | state/address drift, immutable properties | blind apply |

## 12. Operational runbooks

**Change preflight:** identify owner, change ticket, SLO, DB size, backup age, last successful restore, retention, encryption, private DNS and IAM. Run policy/test/plan. Freeze if destructive actions or missing evidence. Obtain DBRE, SRE, Security and change-management approval.

**Accidental PostgreSQL deletion:** stop affected writes, preserve logs, determine exact timestamp and scope, restore to isolated server, validate schema/roles/row counts and application queries, then approve cutover. Never overwrite the original before evidence preservation.

**Azure SQL restore:** identify recovery objective and clean point, create isolated restored database, validate integrity, logins and application behavior, update routing only after sign-off.

**CMK outage:** declare high severity, freeze key operations, inspect Key Vault and managed identity, recover soft-deleted or disabled key where authorized, restore private network/RBAC, verify decrypt and DB writes.

**Storage data loss:** inspect blob versions, soft delete, immutability, replication and backup, restore into isolated container and compare checksums.

**Region failover:** check last recoverable point and business-approved data loss, recover DNS, identities, keys and private network, then restore and validate data before application cutover, measure actual RPO/RTO.

**State backend failure:** preserve state versions and blob lease; verify identity, DNS, storage network and encryption; do not force-unlock without verifying no active writer.

## 13. Observability and reliability acceptance

Alert on backup failures/age, storage utilization, PostgreSQL CPU/memory/IO, failed connections, replication lag where available, SQL storage and deadlocks, Key Vault failures, private DNS resolution, application error budget and recovery test staleness. Retain evidence in a secured audit location. Record runbook owner, escalation, service dependency map, tested restore duration, test data integrity, and outstanding exceptions.

## 14. 100-point capstone assessment

| Domain | Points |
|---|---:|
| PostgreSQL and Azure SQL data architecture | 20 |
| Storage, private networking, identity and encryption | 20 |
| Backup, PITR, HA and DR design | 20 |
| Executable Terraform and automated negative tests | 15 |
| SRE/DBRE incidents and measured restore drills | 15 |
| Observability, cost, change approval and audit | 10 |

**Pass:** >=85/100 and zero critical failures. Critical: unapproved public data access, missing backup/restore evidence, untested CMK recovery, plaintext secrets in state, destructive production plan, missed recovery objectives, unfenced writers or no DBRE approval. Publication of this chapter is **not** production acceptance.

## 15. Cleanup and final review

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

Review: Why is HA not a backup? Why does PITR restore require cutover? What dependencies can prevent decrypt after regional recovery? How does Azure Blob state versioning differ from PostgreSQL PITR? What evidence proves an RTO rather than an estimate?

> **Operational check.** A PostgreSQL Flexible Server point-in-time restore creates a new server. Validate connectivity and data before switching clients. [PostgreSQL backups and geo-restore](https://learn.microsoft.com/en-us/azure/postgresql/backup-restore/concepts-backup-restore).

## Official references

- [PostgreSQL backups and geo-restore](https://learn.microsoft.com/en-us/azure/postgresql/backup-restore/concepts-backup-restore)
- [PostgreSQL HA](https://learn.microsoft.com/en-us/azure/postgresql/high-availability/concepts-high-availability)
- [PostgreSQL customer-managed keys](https://learn.microsoft.com/en-us/azure/postgresql/security/security-data-encryption)
- [SQL Database backups](https://learn.microsoft.com/en-us/azure/azure-sql/database/automated-backups-overview?view=azuresql)
- [Managed Instance backups](https://learn.microsoft.com/en-us/azure/azure-sql/managed-instance/automated-backups-overview?view=azuresql)
- [SQL failover groups](https://learn.microsoft.com/en-us/azure/azure-sql/database/failover-group-sql-db?view=azuresql)
- [Storage redundancy](https://learn.microsoft.com/en-us/azure/storage/common/storage-redundancy)
- [Blob versioning](https://learn.microsoft.com/en-us/azure/storage/blobs/versioning-overview)
- [Blob soft delete](https://learn.microsoft.com/en-us/azure/storage/blobs/soft-delete-blob-overview)
- [Storage private endpoints](https://learn.microsoft.com/en-us/azure/storage/common/storage-private-endpoints)
- [Disk Backup](https://learn.microsoft.com/en-us/azure/backup/disk-backup-overview)
- [AKS Backup](https://learn.microsoft.com/en-us/azure/backup/azure-kubernetes-service-cluster-backup)
- [PostgreSQL long-term backup](https://learn.microsoft.com/en-us/azure/backup/backup-azure-database-postgresql-flex-overview)
- [Shared Key restrictions](https://learn.microsoft.com/en-us/azure/storage/common/shared-key-authorization-prevent)
- [PostgreSQL custom restore](https://learn.microsoft.com/en-us/azure/postgresql/backup-restore/how-to-restore-custom-restore-point)
- [Azure backend](https://developer.hashicorp.com/terraform/language/backend/azurerm)
- [Terraform lifecycle](https://developer.hashicorp.com/terraform/language/meta-arguments/lifecycle)
- [AzureRM storage account](https://registry.terraform.io/providers/hashicorp/azurerm/4.50.0/docs/resources/storage_account)
- [AzureRM authentication](https://registry.terraform.io/providers/hashicorp/azurerm/4.50.0/docs)

**Part 09 ends here.** Record live acceptance independently.

[← 044](044-azure-compute-aks-application-infrastructure-terraform.md) · [Part 09](../README.md#part-09) · [Contents](../README.md) · [Lab 045](../labs/chapter-045/) · [046 →](046-google-cloud-infrastructure-as-code-foundations-terraform-google-provider.md)
