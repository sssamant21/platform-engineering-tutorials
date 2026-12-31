# Chapter 040 — AWS Stateful Data, Storage, Resilience and Production Operations Capstone

[← 039](039-aws-compute-eks-application-infrastructure-terraform.md) · [Part 08](../README.md#part-08) · [Contents](../README.md) · [Lab 040](../labs/chapter-040/) · [041 →](041-azure-iac-foundations-terraform-azurerm-provider.md)

**Part 08 — AWS Infrastructure as Code · Chapter 040/120 (Part 08 capstone)**  
**Audience:** SRE, DBRE, Platform Engineering, Cloud Security, Incident Command  
**Prerequisites:** Chapters 036–039; Terraform >=1.7 with plan JSON 1.2, Python >=3.9, Bash<br>
**Execution boundary:** The default lab uses only `terraform_data`, never AWS APIs. AWS templates are review-only, require a separate approved account and may incur charges. Publication and authored tests are **not** production acceptance.

## 1. Mission

Engineer a defensible, recoverable AWS stateful platform integrating RDS/Aurora PostgreSQL, S3, EBS, EFS, KMS, backup governance, cross-AZ availability, cross-region disaster recovery, workload monitoring and change control. Prove that infrastructure declaration, application data recovery and SRE/DBRE operational acceptance are distinct requirements.

**Outcomes:** design data tiers and failure domains; choose RPO/RTO targets; define backup/restore and encryption contracts; detect destructive Terraform changes; exercise fail-closed policy tests; document recovery, evidence and rollback; and complete a 100-point capstone.

## 2. Reference architecture

~~~text
Git + CI OIDC + protected environment + approved change
                  |
       Terraform AWS provider + S3 remote state
                  |
  +---------------+------------------+
  |                                  |
VPC private data subnets         Compute / EKS
  |                                  |
RDS/Aurora PostgreSQL <---------- workload IAM
  |  writer + multi-AZ / readers      |
  |  automated backups / PITR         +-- EBS CSI encrypted volumes
  |  manual snapshots                 +-- EFS CSI shared files
  |  KMS key / Secrets Manager        +-- S3 object storage
  |                                  |
  +------------ CloudWatch Database Insights
  |              CloudTrail / AWS Backup / Config
  +------------ DR: copied backups, tested restore, DNS/fencing
                  |
           Incident command + RPO/RTO evidence
~~~

The platform must be deployed across independent AZ failure domains where supported. Region failover needs a usable recovery point already available in the destination, IAM/KMS access, network paths, application cutover, writer fencing and tested restoration.

## 3. Storage selection and workload contracts

Separate the database storage key, the key that protects the managed master secret and the bucket encryption key when reviewing permissions. The example specifies storage and bucket keys. It does not select a customer managed key for the master secret. Confirm the secret key and restore-role access independently before a recovery drill.

| Service | Strength | Operational hazard | Recovery evidence |
|---|---|---|---|
| RDS PostgreSQL | managed relational engine, PITR | failover, storage/engine changes, logical corruption | restored DB query + point-in-time validation |
| Aurora PostgreSQL | distributed storage, readers, failover | cluster/instance changes, parameter compatibility | cluster failover + cross-region restore |
| S3 | durable object storage, versioning | overwrite, lifecycle expiration, bucket/KMS policy | version restore and object checksum |
| EBS | block volume, AZ attachment | wrong AZ, snapshot gap, CSI binding | snapshot restore and filesystem/app validation |
| EFS | Regional or One Zone shared file storage | NFS access, throughput, access points | mount recovery and file-level restore |
| AWS Backup | centralized backup policies/vaults | insufficient coverage, retention and KMS | restore job and independent recovery verification |

RDS Multi-AZ improves availability but is **not** a substitute for backup, PITR or cross-region DR. A read replica is not an immutable backup. S3 versioning is not a universal backup strategy; consider immutable/locked backup copies with appropriate governance and retention.

## 4. RDS/Aurora DBRE architecture

Choose engine/version deliberately, review end-of-support and upgrade paths, DB subnet groups across AZs, security groups, parameter groups, storage type/IOPS, encryption and KMS. Production contracts should include backup retention, deletion protection, storage autoscaling limits, Multi-AZ or Aurora HA, log exports and observability.

RDS backup retention supports PITR only within the configured recovery window. RPO/RTO targets must be measured by executing restore, validating data and timing application cutover. A manual snapshot restore creates a separate DB instance/cluster; it does not overwrite the original automatically. Check endpoint changes, DNS TTL, connection pools and replica lag.

For PostgreSQL, test schema migration rollback, transaction consistency, logical backup compatibility, replication slots, long-running transactions and connection saturation. For Aurora, distinguish cluster-level from instance-level configuration and failover behavior.

### Select the recovery path

| Deployment | Availability | Recovery considerations |
|---|---|---|
| RDS Multi-AZ DB instance | One non-readable standby | DB instance retention is 0–35 days. Zero disables automated backups. Verify supported source and destination Regions for native automated backup replication. |
| RDS Multi-AZ DB cluster | Writer and two readable standbys across three AZs | Retention is 1–35 days. Native cross-Region automated backup replication for DB instances does not cover this cluster type. |
| Aurora PostgreSQL | Regional storage spans AZs. Place a failover reader in another AZ for faster promotion. | Retention is 1–35 days. When restoring a provisioned cluster via CLI or API, create its writer explicitly after the cluster restore. |

The production exercise requires 7–35 days. Check actual earliest and latest restorable times before selecting a UTC timestamp. For a supported RDS instance, native automated backup replication transfers snapshots and logs. AWS Backup copies of RDS continuous backups are snapshots at the configured copy frequency. Measure the age of the latest usable destination point, including transfer lag. An hourly snapshot alone cannot guarantee a 15-minute recovery point objective.

### Time a recovery drill

Use an isolated destination with outbound jobs, integrations and production writes disabled. Record ordered transaction markers and corresponding object versions. Validate the last contiguous commit, business totals, referential integrity and linked objects before enabling traffic. Test the application with scoped credentials and record the incident timeline in UTC.

| Event | Example UTC on the same day |
|---|---|
| Latest verified contiguous commit recovered | 13:52 |
| Service interruption | 14:00 |
| Service passes agreed read/write and latency checks | 14:47 |

The observed recovery point gap is 8 minutes and the interruption lasts 47 minutes. Both meet the example RPO of 15 minutes and RTO of 60 minutes. Count detection, restoration, validation and client cutover. Round partial minutes up in this exercise. Record actual missing transaction IDs separately. A gap in the sequence invalidates a claim based solely on the newest row.

## 5. S3, EBS and EFS lifecycle

**S3:** block public access, bucket ownership controls, encryption, versioning, access logging and scoped IAM/KMS. Lifecycle policies can irreversibly remove historical object versions; review with data owners and retention policy. For cross-region replication, account for IAM, KMS key availability and replication lag.

**EBS:** encrypt volumes and snapshots, choose gp3/io2 based on IOPS/throughput needs, align CSI volume AZ with pod scheduling, protect against unintended replacement, and test restore with filesystem consistency.

**EFS:** configure mount targets in workload AZs, NFS 2049 security group access, TLS, access points and throughput mode; validate failover, backups and data permissions. EFS sharing does not imply workload-level consistency.

For S3, distinguish a delete marker from permanent deletion of a version. Check noncurrent version expiration and use Batch Replication for eligible existing objects omitted by live replication. Restore selected versions to a quarantine prefix and verify checksums before promotion.

For EBS, quiesce application writes and flush buffers before taking coordinated snapshots. Resume writes promptly under a tested procedure. Restore volumes in the consumer AZ and verify database recovery. For EFS Regional, use mount targets in the workload AZs. One Zone stores data in one AZ and needs a separate recovery design.

## 6. KMS, IAM and secret recovery

Use scoped roles and short-lived OIDC credentials. Separate deployment, runtime, backup and restore roles. Verify both key policy and IAM authorization, encryption context and cross-region KMS strategy. If the key is disabled or inaccessible, encrypted backups may be unusable even when present. Secrets Manager rotation can invalidate database clients; test staged rotation and reconnect.

Never commit production secrets, Terraform state, plans or DB connection strings. `sensitive = true` affects display, not necessarily storage. Limit state access, enable versioning/encryption and maintain an independent recovery process.

Use [AWS guidance on KMS key deletion](https://docs.aws.amazon.com/kms/latest/developerguide/deleting-keys.html) to decide when to escalate. Inventory source and destination key ARNs, grant scope and restore principals for each recovery point. Test service-mediated decryption through an isolated restore. Escalate pending deletion before the waiting period ends. A permanently deleted AWS KMS key cannot be recovered by restoring its policy.

## 7. Terraform state and safe change lifecycle

~~~text
PR -> fmt/validate -> Python policy tests -> terraform plan
   -> review resource changes, delete/replace, DB/storage impact
   -> DBRE + security + change approval -> protected apply
   -> observe service SLO -> verify backup/restore -> acceptance
~~~

Use isolated remote state by account/environment/workload and state locking. Protect critical data resources with `deletion_protection` where supported and selective `prevent_destroy`, but understand these are guardrails, not disaster recovery. Never blindly `terraform state rm`, `force-unlock` or `destroy` a production data resource.

Plan JSON review must inspect action arrays: `["delete","create"]` and `["create","delete"]` are both replacements. Also review `after_unknown`, output changes, resource address moves and drift. This capstone's offline policy checks declared manifest and a simplified plan fixture; it is **not** a complete policy engine for arbitrary AWS plans.

Removing the entire resource block also removes its prevent_destroy rule. Require independent checks of the saved plan, including in-place retention reductions, disabled backups and policy changes. Protect plan JSON as sensitive and verify the approved artifact digest before applying.

## 8. Executable capstone files

~~~text
labs/chapter-040/
  versions.tf, variables.tf, main.tf, outputs.tf
  environments/dev.tfvars, environments/prod.tfvars
  examples/aws-stateful-data.tf.example
  examples/aws-identity-preflight.sh.example
  stateful-policy.json
  fixtures/stateful-safe.json, stateful-unsafe.json
  fixtures/plan-safe.json, plan-destructive.json
  stateful_gate.py, test_stateful_gate.py
  run-preflight.sh, runbook.md, acceptance.md, .gitignore
~~~

## 9. Lab A — Offline Terraform data contracts

Use one fresh Bash session starting at the repository root, with encrypted local storage and no Terraform overrides or AWS credentials. The account IDs below are fictional teaching values. They must never select a real deployment. Use the dev fixture only.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-040"
work=$(mktemp -d)
mkdir "$work/dev"
cd "$work/dev"
cp "$lab"/{main,variables,versions,outputs}.tf .
cp "$lab/environments/dev.tfvars" inputs.tfvars
terraform version
terraform fmt -check -recursive
terraform init -input=false
terraform validate
[[ $(terraform workspace show) == default ]]
terraform plan -input=false -var-file=inputs.tfvars -out=dev.tfplan
terraform show -json dev.tfplan > dev-plan.json
python3 "$lab/stateful_gate.py" --initial-dev dev-plan.json
terraform show dev.tfplan
~~~

Inspect the saved plan and require four local creations, no AWS resources and the exact dev inputs. The initial-dev check covers JSON format 1.2, input values, addresses, provider and actions. Review actual attributes separately.

~~~bash
printf '%s\n' terraform_data.{database,object_storage,recovery,volume}_contract > expected
terraform apply dev.tfplan
terraform state list | LC_ALL=C sort | diff - expected
terraform output
terraform plan -input=false -var-file=inputs.tfvars -detailed-exitcode
~~~

Require exit 0. Stop on 1 (error) or 2 (changes). Do not reuse this state for another environment.

## 10. Lab B — Positive and negative policy gates

~~~bash
bash "$lab/run-preflight.sh" --policy-only
~~~

Expect a synthetic production update to pass. Unsafe stateful metadata and destructive actions must be rejected independently. For full preflight, run the wrapper without the flag in a clean checkout. It also checks formatting, initializes the local root, validates and inspects a temporary initial dev plan. A missing CLI fails full preflight.

The synthetic plan permits one recovery contract update and three no-ops. Its separate production manifest contains simulated attestations. The dev plan check verifies inputs and operations only. Review resulting values, permissions, storage and backup coverage independently. Neither check proves a successful restore or authorizes an AWS plan.

**Exercise.** In a private copy of the safe manifest change observed_rto_minutes from 47 to 61. Run the gate with the modified manifest, safe plan and original policy. Expect exit 1 even with dr_drill_passed set to true. Exit 2 indicates an input or invocation error.

## 11. Lab C — Optional AWS plan-only integration

The sample covers one Multi-AZ PostgreSQL DB instance and S3 only. Supply two or more private subnets across AZs, reviewed security groups, separate regional KMS key ARNs for storage and bucket, a supported PostgreSQL version and a unique valid final snapshot identifier. Verify the instance class and storage combination in the target Region. The sample delegates password management to RDS. Review Secrets Manager permissions and rotation. Check the 5.x provider constraint against the approved lock file. Keep deletion protection enabled.

1. Obtain dedicated sandbox account, budget and approvals.
2. In a clean profile-only shell with AWS CLI v2, set AWS_PROFILE, EXPECTED_AWS_ACCOUNT_ID and EXPECTED_AWS_ROLE from the sandbox approval. Review and run the identity script with Bash. It checks STS in us-east-1 and us-west-2. Verify actual backend and provider roles and Regions separately.
3. Review `examples/aws-stateful-data.tf.example`; substitute reviewed VPC subnet groups, KMS and IAM values.
4. In a separate working root, run `terraform init`, `terraform validate` and `terraform plan`.
5. Examine RDS engine/version, backup retention, deletion protection, KMS, storage replacement, bucket lifecycle and endpoint access.
6. **Do not apply** the example automatically; real RDS and storage services incur charges and require full design review.

## 12. SRE/DBRE incident scenarios

| Incident | Detection | Immediate response | Recovery validation |
|---|---|---|---|
| RDS writer AZ outage | connection failures, RDS events | verify failover, pool reconnect | read/write and latency SLO |
| Accidental DB table deletion | audit/row count anomaly | stop writes, choose PITR | row counts, checksums, app correctness |
| RDS storage saturation | free storage, latency | halt risky writes, capacity review | headroom, query latency |
| KMS key disabled | decrypt failures | security incident, key/grant review | restored decrypt and backups |
| S3 lifecycle data loss | object missing/version gap | suspend harmful lifecycle | restored version and checksum |
| EBS volume AZ mismatch | pod Pending, CSI errors | inspect PV/PVC/zone | filesystem and app integrity |
| EFS NFS outage | mount timeout, I/O errors | check mount targets/SG/DNS | application read/write |
| Cross-region failover | regional outage | fence old writer, restore/cutover | measured RPO/RTO and consistency |

## 13. Troubleshooting

| Symptom | Cause | Diagnostic action |
|---|---|---|
| RDS `InvalidDBSubnetGroup` | missing AZ coverage | inspect subnet group and VPC |
| Snapshot cannot restore | KMS policy or incompatible engine | inspect grants, engine/version, backup |
| Terraform wants to replace DB | immutable property change | freeze, assess data migration and PITR |
| S3 `AccessDenied` | bucket/IAM/KMS policy | inspect identity and CloudTrail |
| EBS attachment error | wrong AZ or quota | inspect instance/volume AZ |
| EFS mount timeout | SG 2049, DNS or endpoint | inspect mount targets and NFS path |
| Backup reports success but restore fails | incomplete recovery dependencies | exercise full restore and decrypt |
| Terraform state locked | concurrent apply | wait; incident review before unlock |

## 14. Production runbooks

**Pre-change:** verify identity, state isolation, backups, KMS decrypt and data-owner approval → run gates → inspect full plan → schedule change → canary → validate SLO and restore posture.

**RDS failover:** declare incident, inspect RDS events and endpoints, prevent split-brain, validate writer and replication, refresh connection pools, check queries and application health.

**PITR after logical deletion:** stop damaging writes, select a timestamp before loss, restore to **new** instance, validate data, reconcile intervening writes, perform approved cutover and record data loss.

**KMS recovery:** freeze key changes, verify key state/policies/grants, restore access under dual control, test backup decryptability and audit the incident.

**Regional DR:** confirm writer fencing, network/IAM/KMS availability, backup/replication freshness, restore data, cut over DNS/clients, validate integrity, measure RPO/RTO and perform failback separately.

**Terraform state corruption:** preserve versioned state, stop concurrent writers, restore state metadata under change control, refresh/plan carefully; **state restore does not restore DB data**.

## 15. 100-point enterprise acceptance

| Domain | Points |
|---|---:|
| RDS/Aurora HA, backup and DBRE design | 25 |
| S3/EBS/EFS encryption and lifecycle | 20 |
| IAM/KMS/secrets and state protection | 15 |
| Automated positive/negative plan gates | 15 |
| DR game day, observed RPO/RTO and data integrity | 15 |
| Incident command, observability and evidence | 10 |

**Pass:** >=85 and zero critical failures. Hard stops: no restorable backup, missing production encryption/deletion protection, public data exposure, unapproved data deletion/replacement, wrong account, missing recovery key, missed recovery objectives, or untested DR claims.

## 16. Cleanup and capstone review

In the original offline session confirm the dev workspace and inventory.

~~~bash
cd "$work/dev"
[[ $(terraform workspace show) == default ]]
terraform state list | LC_ALL=C sort | diff - expected
terraform plan -destroy -input=false -var-file=inputs.tfvars -out=cleanup.tfplan
terraform show cleanup.tfplan
~~~

Proceed only after confirming the four expected local deletions.

~~~bash
terraform apply cleanup.tfplan
terraform state list > remaining
[[ ! -s remaining ]]
cd "$lab"
~~~

Dispose of the private offline directory, including saved plans and state backups, under your storage policy.

Review: Why does Multi-AZ not replace PITR? What is the difference between a snapshot and a database-consistent restore? Why can KMS block recovery? Why do EBS volumes have AZ constraints? What is the effect of an S3 lifecycle policy on historical versions? How does a failover avoid two writers? Why must RPO/RTO be measured, not declared?

**Part 08 content ends here.** Record live acceptance separately.

> **Operational check.** A Multi-AZ DB instance standby does not serve reads. Distinguish that deployment from a Multi-AZ DB cluster. [RDS Multi-AZ deployments](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZ.html).

## Official references

- [RDS Multi-AZ deployments](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZ.html)
- [RDS point-in-time restore](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PIT.html)
- [RDS retention](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_WorkingWithAutomatedBackups.BackupRetention.html)
- [Aurora point-in-time restore](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-pitr.html)
- [Aurora availability](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Concepts.AuroraHighAvailability.html)
- [CloudWatch Database Insights](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PerfInsights.html)
- [AWS Backup continuous backups and copies](https://docs.aws.amazon.com/aws-backup/latest/devguide/point-in-time-recovery.html)
- [Restore testing](https://docs.aws.amazon.com/aws-backup/latest/devguide/restore-testing.html)
- [S3 replication coverage](https://docs.aws.amazon.com/AmazonS3/latest/userguide/replication-what-is-isnot-replicated.html)
- [S3 expiration](https://docs.aws.amazon.com/AmazonS3/latest/userguide/lifecycle-expire-general-considerations.html)
- [EBS snapshots](https://docs.aws.amazon.com/ebs/latest/userguide/ebs-creating-snapshot.html)
- [EFS storage types](https://docs.aws.amazon.com/efs/latest/ug/features.html)
- [Key deletion](https://docs.aws.amazon.com/kms/latest/developerguide/deleting-keys.html)
- [RDS automated backup replication](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_ReplicateBackups.html)
- [Terraform plan JSON](https://developer.hashicorp.com/terraform/internals/json-format)
- [Lifecycle rules](https://developer.hashicorp.com/terraform/language/meta-arguments/lifecycle)
- [Aurora backups](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Aurora.Managing.Backups.html)

[← 039](039-aws-compute-eks-application-infrastructure-terraform.md) · [Part 08](../README.md#part-08) · [Contents](../README.md) · [Lab 040](../labs/chapter-040/) · [041 →](041-azure-iac-foundations-terraform-azurerm-provider.md)
