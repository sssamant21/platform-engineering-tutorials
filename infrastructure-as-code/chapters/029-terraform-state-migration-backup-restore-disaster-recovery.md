# Chapter 029 — Terraform State Migration, Backup, Restore and Disaster Recovery

[← 028](028-terraform-state-operations-import-move-remove-drift-reconciliation.md) · [Part 06](../README.md#part-06) · [Contents](../README.md) · [Lab 029](../labs/chapter-029/) · [030 →](030-terraform-state-remote-backend-production-operations-capstone.md)

**Part 06 — State and Remote Backends** · **Audience:** SRE/DBRE/Platform Engineering · **Lab:** offline Terraform and Python · **Status:** [See course evidence](../STATUS.md).

## Objectives

Design and rehearse safe Terraform state backup, backend migration, restore and disaster recovery. Understand lineage, serial, encryption, state locking, source/destination identity, retention, versioned snapshots, recovery point and time objectives, stale-plan invalidation and post-recovery reconciliation. Create an executable no-cloud lab, a deterministic DR manifest policy, negative tests, incident simulations and production runbooks.

## 1. Production architecture

~~~text
Git revision + verified caller + change ticket
                   |
        Freeze concurrent state writers
                   |
      Verify source backend / lineage / serial
                   |
       Encrypted, versioned state snapshot
                   |
      Integrity check + access + retention
                   |
       Migration or DR recovery decision
                   |
     Destination backend + locking + IAM
                   |
    Restore / migrate under change control
                   |
  Fresh plan, real-resource identity, health
                   |
  SRE/DBRE acceptance + audit + rollback
~~~

**Key distinction:** Terraform state DR restores the infrastructure *mapping*, not database contents, Kafka offsets, Elasticsearch shards, Redis keys or Kubernetes workload data. Application and data DR require separate backups, PITR, replicas, restore drills and validated RPO/RTO.

## 2. State backup design

State may contain secrets, private endpoint information, provider attributes and resource IDs. Encrypt snapshots in transit and at rest, restrict IAM, version objects, protect against accidental deletion and set retention according to policy. Avoid placing raw state in Git, tickets, CI logs or general artifact storage. The local lab's `terraform state pull` output is sensitive and must be stored in a private restricted location, not committed.

Capture a backup manifest with: environment, backend source/destination, owner, change ticket, snapshot ID, lineage, serial, SHA-256 checksum, encryption, versioning, retention, lock/freeze evidence, recovery drill status and independent object-health verification. A checksum detects accidental snapshot changes; it does **not** prove the snapshot is authorized, confidential or free of malicious alteration. In production, sign/attest manifests and verify cloud audit logs.

## 3. Backend migration fundamentals

In a local rehearsal, changing from the default state path to a fresh local backend path preserved lineage, all three object IDs and the serial on both tested Terraform versions. Record the source and destination serial independently. Investigate any difference against the backend history. A local file copy cannot establish that a remote backend replicated its versions or granted the intended access.

`terraform init -migrate-state` attempts to move existing state into a newly configured backend. `terraform init -reconfigure` accepts new backend configuration **without migrating existing state**. Rehearse in a sandbox first. Pin the CLI and providers. Inventory all workspaces and their actual backend accounts, regions, buckets and keys. Verify target access, encryption, version history, recoverability and lock permissions. Stop on unexpected destination state. Freeze CI, scheduled jobs and manual writers, drain active runs and capture protected source versions before editing configuration. A per-operation lock cannot cover the whole maintenance window.

Lineage identifies a history. Compare serials only within that history. Even equal serials can hide divergent copies. Compare mappings, object IDs, audit history and backend versions. Preserve the original backend object separately because `state pull` can upgrade the exported format. A digest covers only the exact bytes captured.

Never treat `terraform state push` as routine recovery. It can overwrite authoritative state; use only with documented emergency procedure, verified backups, exclusive ownership and the CLI's safety checks. Do not bypass lineage/serial protections or force state push to make a mismatch disappear.

## 4. RPO, RTO and recovery dependencies

- **State RPO** sets the acceptable loss window. Compare the incident time with the latest recoverable consistent point and account for intervening writes.
- **State RTO** sets the recovery time budget. Measure from disruption through verified access, locks, reconciliation and acceptance. Record both elapsed time and the recovery point in a timed drill.
- **Application RPO/RTO:** separate measures of data loss and service restoration; state recovery alone cannot satisfy them.
- **Recovery order:** restore control-plane identity, backend and locks; identify authoritative state; reconcile real resources; then validate application/database recovery.
- **Failure domain:** state and backup copies must not share an unmitigated account, region, credential or deletion failure domain.

## 5. Lab files

~~~text
labs/chapter-029/
  versions.tf
  variables.tf
  main.tf
  outputs.tf
  environments/dev.tfvars
  environments/prod.tfvars
  dr-policy.json
  sample-dr-safe.json
  sample-dr-unsafe.json
  sample-state.json
  state_dr_policy.py
  test_state_dr_policy.py
  snapshot_manifest.py
  run-preflight.sh
  examples/backend-migration.sh.example
  examples/s3-backend.tf.example
  .gitattributes
  .gitignore
~~~

The executable Terraform lab uses only `terraform_data` and local state. Backend migration snippets are **illustrative**; no cloud credentials or cloud infrastructure are needed. The Python validator checks declared controls and synthetic state metadata, not actual cloud IAM, object versioning or lock acquisition.

## 6. Lab A — Establish an isolated state baseline

Use Bash in a fresh, private shell on encrypted local storage with no CLI overrides, workspace selection, shared data directory or injected variables. Start at the repository root. Keep this session open for all labs. Stop on any failure. Use a reviewed Terraform release meeting versions.tf. The sample policy and state are separate synthetic fixtures.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-029"
work=$(mktemp -d)
mkdir "$work/source" "$work/source/environments"
cd "$work/source"
cp "$lab"/{main,variables,outputs,versions}.tf .
cp "$lab/environments/dev.tfvars" environments/
terraform version
terraform fmt -check -recursive
terraform init -input=false
terraform validate
[[ $(terraform workspace show) == default ]]
terraform plan -input=false -var-file=environments/dev.tfvars -out=chapter029.tfplan
terraform show chapter029.tfplan
~~~

Proceed only for three new local terraform_data objects named network, database and application with dev inputs. Never reuse this state for prod. The backup flag and replicas are simulated values.

~~~bash
terraform apply chapter029.tfplan
terraform state list | LC_ALL=C sort > "$work/addresses"
printf '%s\n' terraform_data.{application,database,network} | diff - "$work/addresses"
terraform plan -input=false -var-file=environments/dev.tfvars -detailed-exitcode
~~~

Require exit 0. Exit 1 means error and 2 means changes. Both stop the exercise.

## 7. Lab B — Private snapshot and integrity check

Freeze writers. Keep state, plans and evidence private throughout. A failed pull may leave an empty or partial file. Start over in a fresh directory after any failure.

~~~bash
terraform state pull > "$work/snapshot.json"
python3 "$lab/snapshot_manifest.py" "$work/snapshot.json" > "$work/metadata.json"
~~~

The raw serial must fall between 0 and 2^64 − 1 inclusive. Metadata includes the digest, byte count, lineage, serial, stable CLI version and number of resource groups. A group may include several instances. This limited v4 parser does not establish full state validity. Protect metadata separately from the snapshot in production.

## 8. Lab C — Validate DR policy

~~~bash
(cd "$lab" && bash run-preflight.sh --policy-only)
~~~

Expect a safe pass, intentional unsafe denials and passing unit tests. Run `bash run-preflight.sh` in a clean copy of the lab for additional CLI checks. Missing tools fail full preflight. The policy command exits 0 on acceptance, 1 on denial and 2 on usage or manifest/policy read or decode errors.

The two-resource fixture is for Python only. Keep its Git bytes unchanged using .gitattributes. The validator compares bytes with the manifest digest and checks the change ticket, route, snapshot ID, digest, lineage and serial against a simulated approval in dr-policy.json. A coordinated edit of all three files can defeat this simulation. Production requires independently authenticated, current approvals, verified backend identities and a fresh version check. The matched ticket, control flags and RPO/RTO targets are declarations. They cannot establish actual authorization, backup age or measured recovery performance.

## 9. Lab D — Restore a disposable local copy and review migration

Only use the local synthetic configuration from Lab A. Keep the original frozen. Create a new destination, compare restored metadata with Lab B and require identical addresses and a zero-change plan. Never apply or destroy from the duplicate.

~~~bash
(
  mkdir "$work/recovery"
  cd "$work/recovery"
  cp "$work/source"/{main,variables,outputs,versions}.tf .
  cp -R "$work/source/environments" .
  terraform init -input=false
  [[ $(terraform workspace show) == default && ! -e terraform.tfstate ]]
  cp "$work/snapshot.json" terraform.tfstate
  python3 "$lab/snapshot_manifest.py" terraform.tfstate | cmp - "$work/metadata.json"
  terraform state list | LC_ALL=C sort | diff - "$work/addresses"
  terraform plan -input=false -var-file=environments/dev.tfvars -detailed-exitcode
)
~~~

This tests a local copy only. For a separate approved sandbox migration, follow section 3 and review both example files. For S3 native locking use Terraform 1.10+ and grant the lock object read, write and delete permissions. In the **initialized source directory**, preserve .terraform backend metadata, change the backend block and run `terraform init -migrate-state`. Review every workspace prompt. Avoid automatic copying. Verify the destination independently, including identity, lineage, serial, addresses, actual objects, locking and a fresh plan with the original inputs. Discard all earlier saved plans.

Keep the old location read-only through retention. If migration fails, freeze both sides and preserve versions. Return to the source only after proving it remains authoritative and fencing the destination. If either side accepted new writes, reconcile both histories and real objects with the owner before reopening one writer path.

## 10. Lab E — Recovery and failure injection

- Change lineage or serial in a **copy** of sample-state.json; validator must deny a mismatch.
- Set snapshot SHA-256 to malformed value; deny.
- Disable encryption, versioning, locking, freeze or restore test; deny.
- Set RPO/RTO to zero or negative; deny.
- Reuse source as destination backend; deny.
- Change retention below policy minimum; deny.
- Simulate expired IAM identity and backend 403; follow identity runbook.
- Simulate partial migration with two divergent state versions; freeze and determine authoritative state.
- Simulate stale saved plan after recovery; discard and regenerate.
- Simulate a DB outage with healthy Terraform state; follow separate DB recovery, not state restore.

## 11. Production SRE/DBRE scenarios

| Platform | State DR boundary | Independent validation |
|---|---|---|
| RDS/Aurora | cluster/instance/subnet/KMS mappings | PITR, snapshot restore, replica health |
| PostgreSQL | instance/parameter/role resources | WAL, recovery timeline, data consistency |
| Elasticsearch/OpenSearch | domain/index infrastructure mapping | snapshots, shard allocation, search SLO |
| EKS/AKS | cluster/node/IAM/network state | control plane, workloads, PDBs, storage |
| Redis | cache topology and settings | RDB/AOF, replication, client behavior |
| Snowflake | warehouse/grant/integration mapping | privileges, query outcomes, cost |
| Kafka/MSK | broker/network/configuration mapping | ISR, partitions, offsets, consumer lag |

## 12. Troubleshooting matrix

| Symptom | Likely cause | Safe response |
|---|---|---|
| State key missing | wrong backend/workspace | stop; verify identity and key |
| Lineage mismatch | wrong state history | freeze; compare trusted versions |
| Serial regression | stale snapshot | reconcile actual objects before restore |
| Lock held | active writer | verify owner; do not force-unlock blindly |
| Backend 403 | IAM or identity expiry | verify caller and scoped permissions |
| Migration incomplete | network/credential failure | preserve both copies, select authority |
| Plan wants to recreate everything | empty/wrong state | stop; do not apply |
| Raw state exposed | unsafe artifact handling | contain, rotate, audit |
| State restored, app unhealthy | data/infra mismatch | run DBRE/service recovery |
| DR drill exceeds RTO | slow identity/backend restore | improve automation and rehearse |

## 13. Production runbooks

**Scheduled state backup:** verify backend/identity → lock/freeze or consistent versioned snapshot → encrypted copy → checksum and lineage/serial → retention → protected access → restore test → audit.

**Backend migration:** change approval → source/destination verification → freeze → backup → staging rehearsal → migrate-state → lineage/address comparison → fresh plan → application health → retire source after rollback period.

**State corruption:** stop all writers → preserve forensic evidence → find authoritative version → verify cloud resources → restore with exclusive lock and CLI safeguards → fresh plan → owner approval → verify SLO/data → RCA.

**Backend outage:** isolate pipeline → restore backend/identity/permissions → verify locks and versions → resume only after clean plan.

**Database DR:** independently recover data, WAL/PITR/snapshots, replicas and application connections; then reconcile Terraform state.

## 14. Acceptance (100 points)

| Control | Points |
|---|---:|
| State backup architecture, encryption and retention | 20 |
| Backend migration and lock safety | 20 |
| Snapshot metadata and policy/tests | 20 |
| DR drills, RPO/RTO and recovery | 25 |
| SRE/DBRE runbooks and evidence | 15 |

Pass 85+ with no critical failure. Critical: leaked raw state, unverified source/destination, no recoverable backup, unsafe state push, no locking, cross-environment state reuse or conflating state DR with database PITR. Record sanitized CLI versions, state address summary, checksum metadata, policy/test evidence and approved cleanup.

## 15. Cleanup

Return to the original lab only after the exercise. Verify the directory, default workspace and three expected addresses before planning.

~~~bash
cd "$work/source"
[[ $(terraform workspace show) == default ]]
terraform state list | LC_ALL=C sort | diff - "$work/addresses"
terraform plan -destroy -input=false -var-file=environments/dev.tfvars -out=cleanup.tfplan
terraform show cleanup.tfplan
~~~

Only after confirming exactly the three local deletions, run the following.

~~~bash
terraform apply cleanup.tfplan
terraform state list > "$work/remaining"
[[ ! -s "$work/remaining" ]]
cd "$lab"
~~~

Retain approved evidence and dispose of the private temporary directory including the recovery copy, backups and plans under your storage policy. Never upload raw artifacts.

## 16. Knowledge check

How do lineage and serial differ? What is the purpose of state versioning? Why is SHA-256 not proof of backup authorization? How does `init -migrate-state` differ from `init -reconfigure`? What makes a state snapshot recoverable? Why is force-push dangerous? How do state RPO/RTO differ from database RPO/RTO? How do you handle divergent state versions? What must be validated after migration? Why must a stale plan be discarded?

> **Operational check.** State push checks lineage and serial. Investigate a rejection before considering any override. [State push safeguards](https://developer.hashicorp.com/terraform/cli/commands/state/push).

## References

- [Initialization and migration](https://developer.hashicorp.com/terraform/cli/commands/init)
- [State export](https://developer.hashicorp.com/terraform/cli/commands/state/pull)
- [State push safeguards](https://developer.hashicorp.com/terraform/cli/commands/state/push)
- [State locking](https://developer.hashicorp.com/terraform/language/state/locking)
- [S3 permissions](https://developer.hashicorp.com/terraform/language/backend/s3)
- [Local state](https://developer.hashicorp.com/terraform/language/backend/local)
- [Sensitive data](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [Plan exit codes](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Saved plans](https://developer.hashicorp.com/terraform/cli/commands/apply)
- [Backend configuration](https://developer.hashicorp.com/terraform/language/backend)

[← 028](028-terraform-state-operations-import-move-remove-drift-reconciliation.md) · [Part 06](../README.md#part-06) · [Contents](../README.md) · [Lab 029](../labs/chapter-029/) · [030 →](030-terraform-state-remote-backend-production-operations-capstone.md)
