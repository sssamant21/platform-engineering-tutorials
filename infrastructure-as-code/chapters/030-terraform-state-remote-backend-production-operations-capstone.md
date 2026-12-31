# Chapter 030 — Terraform State and Remote Backend Production Operations Capstone

[← 029](029-terraform-state-migration-backup-restore-disaster-recovery.md) · [Part 06](../README.md#part-06) · [Contents](../README.md) · [Lab 030](../labs/chapter-030/) · [031 →](031-terraform-module-architecture-interfaces-reusable-design-patterns.md)

**Part 06 — State and Remote Backends (final capstone)**  
**Audience:** SRE, DBRE, Platform Engineering, Cloud Security  
**Toolchain:** Terraform >= 1.5, Python >= 3.9, Bash; optional OpenTofu with compatibility validation  
**Execution model:** Local-only, zero-cloud-cost lab plus *illustrative* production backend examples. Publication does not imply tests or cloud recovery drills have run.

## 1. Mission and learning objectives

Operate a production-grade Terraform state service safely across normal changes, concurrent operations, drift, state migration, backup/restore and disaster recovery. This capstone integrates Chapters 026–029 into a single acceptance workflow with:

1. State identity, address, lineage and serial inspection.
2. Remote backend selection, least-privilege access, encryption, locking and versioning.
3. Safe import, move, remove and drift reconciliation decisions.
4. Backup integrity, migration and recovery with explicit RPO/RTO.
5. Automated, fail-closed operational policy and plan-action gates.
6. Incident response, DBRE data recovery separation and audit evidence.

**Boundary:** Terraform state is a map of managed infrastructure; it is not a PostgreSQL WAL archive, RDS snapshot, OpenSearch snapshot, Redis RDB/AOF, Kafka log or Kubernetes persistent volume backup.

## 2. Reference production architecture

~~~text
Git-reviewed HCL + pinned CLI/providers + ticket
                    |
     CI OIDC / workload identity + RBAC
                    |
       Preflight: validate + policy + plan
                    |
          Human change approval
                    |
    Remote state backend / exclusive lock
     |           |             |
  Encryption  Versioning    Audit events
     |           |             |
  Protected backup / DR copy (separate failure domain)
                    |
        Approved plan/apply or recovery
                    |
      Verify addresses, lineage, serial
                    |
   Verify real objects + DB data + application SLO
                    |
          Acceptance evidence / RCA
~~~

Map shared dependencies such as identity, encryption keys, regions and networks. Design independent recovery paths for state and application data. An encrypted state object can still be read by an overprivileged principal. A successful lock does not prove an application is healthy. A successful `terraform plan` does not prove a database restore meets RPO/RTO.

## 3. State identity and authoritative source

For the ownership example, preserve the original database ID and contract through reviewed inputs before removing the reference. Inspect the saved plan for one `forget` action and three unchanged peers. Reject any database delete or application update. The separate synthetic acceptance fixture expects a database update and cannot approve this handoff.

State typically contains `lineage`, `serial`, resource instances, outputs and provider data. **Lineage** distinguishes a state history; **serial** identifies successive snapshots. Neither is a cryptographic integrity proof. Before any migration or restore, independently verify the account/project, backend bucket/container, key, workspace, lineage, serial, resource addresses and object IDs.

Do not manually edit internal state JSON. Do not assume `terraform state pull` is safe to share: it can expose sensitive provider attributes and outputs. Keep raw state, plans, debug logs and backup archives out of Git and general ticket systems. A redacted metadata summary is safer but still needs access review.

## 4. Backend reference and lock behavior

| Backend | Typical locking | Required production controls |
|---|---|---|
| S3 | native S3 lockfile on supported Terraform versions; DynamoDB locking is deprecated | private bucket, scoped IAM, encryption, versioning, lock object permissions, audit |
| Azure Blob | blob lease | Entra identity/RBAC, encryption, versioning/soft delete, logs |
| GCS | backend-managed locking | scoped IAM, versioning, encryption, audit |
| HCP Terraform | workspace/run concurrency | workspace permissions, managed state versions, audit |

For S3, `use_lockfile = true` requires a sufficiently recent Terraform version (Terraform 1.10+); verify your pinned CLI. Grant scoped read, write and delete access to the lock object. Keep locking enabled. Only recover your own abandoned lock after automatic unlock fails, with verified ownership, the matching ID, no active writer and incident approval. Escalate ambiguous locks to the backend owner. Coordinate writers across the gap between plan and apply.

`terraform init -migrate-state` attempts to copy existing state and may prompt across workspaces. `-reconfigure` discards the previous backend configuration without copying state.

## 5. Change and recovery decision matrix

| Situation | Preferred path | Stop condition |
|---|---|---|
| Routine approved update | plan → review → apply → verify | unexpected delete/replacement |
| Address rename | `moved` block + plan | change to object identity |
| Existing object adoption | import block + ownership check | duplicate state ownership |
| Ownership transfer | `removed` block with `destroy = false` | no receiving owner |
| Drift | classify → update HCL or reconcile | unknown manual/security change |
| Backend migration | freeze → backup → migrate → verify | divergent state or active writers |
| Lost/corrupt state | freeze → identify authoritative version → restore → reconcile | unknown lineage or stale snapshot |
| Data outage | DB/platform restore runbook | attempting state restore as data recovery |

## 6. Capstone repository layout

~~~text
labs/chapter-030/
  versions.tf
  variables.tf
  main.tf
  outputs.tf
  environments/dev.tfvars
  environments/prod.tfvars
  policy/acceptance-policy.json
  fixtures/state.json
  fixtures/acceptance-safe.json
  fixtures/acceptance-unsafe.json
  fixtures/plan-safe.json
  fixtures/plan-destructive.json
  acceptance_gate.py
  test_acceptance_gate.py
  snapshot_summary.py
  run-preflight.sh
  examples/s3-backend.tf.example
  examples/migration-runbook.sh.example
  examples/ownership-transfer.tf.example
  .gitattributes
  .gitignore
~~~

The executable Terraform resources use only the built-in `terraform_data` provider and simulate network, database and application contracts. They **do not provision a real DB, cluster or remote backend**. The policy fixtures represent declared evidence, not independently verified cloud controls.

## 7. Lab 1 — Build the baseline

Use Bash in a fresh, private shell on encrypted local storage with no CLI overrides, workspace selection, shared data directory or injected variables. Start at the repository root. Keep this session open for all labs. Stop on any failure. Use a reviewed Terraform release meeting versions.tf. The sample policy and state are separate synthetic fixtures.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-030"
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
terraform plan -input=false -var-file=environments/dev.tfvars -out=chapter030.tfplan
terraform show chapter030.tfplan
~~~

Proceed only for four new local terraform_data objects named network, database, application and audit with dev inputs. Never reuse this state for prod. The backup flag and replicas are simulated values.

~~~bash
terraform apply chapter030.tfplan
terraform state list | LC_ALL=C sort > "$work/addresses"
printf '%s\n' terraform_data.{application,audit,database,network} | diff - "$work/addresses"
terraform plan -input=false -var-file=environments/dev.tfvars -detailed-exitcode
~~~

Require exit 0. Exit 1 means error and 2 means changes. Both stop the exercise.

## 8. Lab 2 — Private snapshot and integrity check

Freeze writers. Keep state, plans and evidence private throughout. A failed pull may leave an empty or partial file. Start over in a fresh directory after any failure.

~~~bash
terraform state pull > "$work/snapshot.json"
python3 "$lab/snapshot_summary.py" "$work/snapshot.json" > "$work/metadata.json"
~~~

The raw serial must fall between 0 and 2^64 − 1 inclusive. Metadata includes the digest, byte count, lineage, serial, stable CLI version and number of resource groups. A group may include several instances. This limited v4 parser does not establish full state validity. Protect metadata separately from the snapshot in production.

## 9. Lab 3 — Automated operational acceptance

~~~bash
bash "$lab/run-preflight.sh" --policy-only
python3 "$lab/acceptance_gate.py" "$lab/fixtures/acceptance-safe.json" "$lab/fixtures/plan-safe.json" "$lab/policy/acceptance-policy.json" "$lab/fixtures/state.json"
~~~

Expect the safe pair to pass. Preflight separately denies unsafe evidence with a safe plan and destructive actions with safe evidence, then runs unit tests. The gate exits 1 for denial and 2 for usage or unreadable files. Full preflight without the flag also runs formatting, initialization without backend access and validation in the lab directory. Use a clean copy for this and expect failure if the selected CLI is unavailable.

This separate synthetic prod exercise checks four addresses with one instance each, distinct IDs, exact snapshot bytes, history and a simulated approval record. Only the database may update and the other three actions must be no-op. This is a strict subset of plan JSON. Full Terraform JSON, extra fields, creates, transfers, imports and deletions are outside this gate. Never load fixtures as real state or use this result to authorize an apply.

The policy and evidence share a repository, so coordinated edits can invalidate the exercise. In production, independently authenticate the approval and bind it to the protected saved plan, revision, inputs, caller, workspace and current backend version. Review actual before/after values and drift. Recheck freshness before applying the reviewed artifact. Verify access, locking, backup and health independently. Collect post-change evidence after the operation.

## 10. Lab 4 — Concurrency and stale-plan incident

Tabletop two operators targeting the same backend. Record the active run, lock ID, backend object version and change ticket. Confirm the second writer waits or fails according to the backend; never use `-lock=false` as a workaround. If a saved plan predates a successful state update, discard and replan. A lock released after a failed apply is not evidence of full rollback: compare state with real resources.

## 11. Lab 5 — Import, move, forget and drift

- **Move:** rename `terraform_data.database` in a separate initialized local baseline, update application and output references and add a `moved` block from `terraform_data.database` to the new address; verify no unintended delete/create.
- **Import:** use a separately approved cloud sandbox and a real existing object ID. A fabricated `terraform_data` ID is not a valid demonstration of cloud import.
- **Forget:** use `removed` with `destroy = false` (Terraform >=1.7) or a controlled `state rm` with receiving-owner evidence; redirect dependent references and remove the original declaration to prevent recreation. Confirm the receiving owner has adopted the existing ID before resuming writes.
- **Drift:** compare a `plan -refresh-only` with the desired-state plan, identify authorized manual changes, and choose reconciliation under approval.
- **Failure:** simulate an address conflict or duplicate ownership in a JSON fixture; require denial.

## 12. Lab 6 — Backup, migration and DR game day

1. Declare incident commander, change owner, rollback owner and freeze window.
2. Drain all writers. Verify backend/account/workspace identity, lock ownership and an empty destination for each workspace.
3. Take an encrypted, versioned state snapshot; capture lineage, serial, checksum and object version.
4. Verify independent DR destination, credentials and access logs.
5. Rehearse `init -migrate-state` only in an approved disposable remote-backend sandbox. Edit the backend in the initialized source directory, preserve .terraform and review each copy prompt.
6. Inject source outage, 403, stale snapshot, mismatched lineage, serial regression and partial migration.
7. Determine authoritative state using evidence; never blindly overwrite with `state push` or bypass safety checks.
8. Restore state under exclusive ownership, create a **fresh** plan and review all changes.
9. Validate real infrastructure identities, DB data consistency, application SLO and RPO/RTO.
10. Measure the loss window from the latest recoverable point to the incident and elapsed time from disruption through verified recovery. Compare these with the declared RPO and RTO. Record evidence, deviations, RCA, follow-up and cleanup.

If histories diverge, fence both sides. Compare audit events, versions and live IDs. Serial orders snapshots only within a history. A higher serial alone cannot establish authority. Reopen one writer path only after reconciliation and sign-off.

No-cloud exercises validate process logic; they do not prove remote backend lock or cloud restore behavior.

## 13. Production SRE/DBRE failure scenarios

| Platform | Terraform concern | Independent acceptance |
|---|---|---|
| PostgreSQL / Aurora / RDS | state identity, parameter and subnet changes | WAL/PITR, replication, consistency, backups |
| Elasticsearch / OpenSearch | domain sizing and network drift | shard allocation, snapshots, search latency |
| EKS / AKS | cluster, IAM and node pool state | control plane, workloads, storage, PDBs |
| Redis | replication topology and security | persistence, failover, client reconnection |
| Kafka / MSK | broker/network changes | ISR, offsets, consumer lag |
| Snowflake | grants, integrations and warehouse config | privilege review, query health, spend |
| MongoDB | cluster topology and network state | replica set quorum, backup restore, data checks |

## 14. Troubleshooting and safe responses

| Symptom | Investigation | Action |
|---|---|---|
| All resources planned for creation | wrong backend, empty state | stop; verify identity/lineage |
| Unexpected replacement | address/config/provider change | stop; classify and reapprove |
| Lock acquisition fails | active operation/stale lock | verify owner; no blind force unlock |
| Migration leaves two states | partial transfer | freeze; compare versions, choose authority |
| Backend 403 | workload identity or IAM | verify caller, scope and logs |
| Serial mismatch | stale snapshot | stop; compare authoritative version |
| Lineage mismatch | wrong state history | isolate and investigate |
| Drift after emergency repair | out-of-band change | reconcile desired config |
| State restore succeeds, DB fails | state ≠ data backup | invoke DB PITR/restore runbook |
| Secret exposed in state artifact | excessive artifact access | contain, rotate, audit |

## 15. Production runbooks

**Normal change:** identity/backend check → backup/versioning check → validate/test → plan and policy → review approval → apply with lock → verify objects and SLO → audit.

**Lock incident:** freeze competing jobs → identify lock owner and active run → verify no writer remains → protected backup → authorized recovery/unlock with recorded ID → fresh plan.

**State migration:** review source/destination → sandbox rehearsal → freeze → backup → approved migrate-state → compare lineage/serial/addresses → verify permissions and lock → fresh plan → health acceptance → retire old access after rollback window.

**State corruption:** stop writers → preserve audit and state versions → select authoritative state → restore using CLI safety checks → reconcile actual resources → fresh plan → verify DB/application health.

**Security breach:** restrict state access → rotate exposed credentials → review access logs and versions → correct IAM and storage policies → incident RCA.

**Data DR:** execute platform-specific database/storage restore; Terraform state recovery is only a supporting infrastructure step.

## 16. Capstone acceptance (100 points)

| Area | Points |
|---|---:|
| Architecture, identity, state integrity | 15 |
| Backend IAM, encryption, versioning and locking | 20 |
| Safe state operations and drift handling | 15 |
| Automated lab, policy and negative tests | 20 |
| Backup, migration and DR game day | 20 |
| SRE/DBRE evidence, runbooks and audit | 10 |

Score only demonstrated controls. Leave remote and live recovery acceptance pending until independently observed.

**Pass:** >=85 and no critical failure. **Critical failure:** exposed state/credentials, public state, duplicate active ownership, unlocked concurrent writers, unverified lineage, unapproved destruction, no recoverable snapshot, or treating Terraform state recovery as data recovery.

Evidence pack: sanitized CLI versions, test output, state address summary, policy output, backup integrity metadata, restore timeline, authoritative-state decision, resource health checks, RPO/RTO observations and owner sign-off. Do not include raw state or secrets.

## 17. Cleanup



Return to the original lab only after the exercise. Verify the directory, default workspace and four expected addresses before planning.

~~~bash
cd "$work/source"
[[ $(terraform workspace show) == default ]]
terraform state list | LC_ALL=C sort | diff - "$work/addresses"
terraform plan -destroy -input=false -var-file=environments/dev.tfvars -out=cleanup.tfplan
terraform show cleanup.tfplan
~~~

Only after confirming exactly the four local deletions, run the following.

~~~bash
terraform apply cleanup.tfplan
terraform state list > "$work/remaining"
[[ ! -s "$work/remaining" ]]
cd "$lab"
~~~

Retain approved evidence and dispose of the private temporary directory including backups and plans under your storage policy. Never upload raw artifacts.

## 18. Review questions

1. How are lineage and serial used in recovery decisions?
2. Why is remote state encryption insufficient without IAM?
3. When is a `moved` block safer than `state mv`?
4. Why can `state rm` create orphaned infrastructure?
5. What distinguishes `init -migrate-state` from `-reconfigure`?
6. How does a stale plan threaten production safety?
7. What does a backend lock not protect?
8. Why are state RPO/RTO and database RPO/RTO separate?
9. What evidence proves a restored state is authoritative?
10. What are the acceptance criteria for returning to service?

> **Operational check.** Check the lock identifier and the active writer before deciding whether to release an abandoned lock. [Lock recovery](https://developer.hashicorp.com/terraform/language/state/locking).

## Official references

- [Plan JSON](https://developer.hashicorp.com/terraform/internals/json-format)
- [Lock recovery](https://developer.hashicorp.com/terraform/language/state/locking)
- [S3](https://developer.hashicorp.com/terraform/language/backend/s3)
- [Azure Blob](https://developer.hashicorp.com/terraform/language/backend/azurerm)
- [GCS](https://developer.hashicorp.com/terraform/language/backend/gcs)
- [Backend initialization](https://developer.hashicorp.com/terraform/cli/commands/init)
- [Address moves](https://developer.hashicorp.com/terraform/language/modules/develop/refactoring)
- [Ownership removal](https://developer.hashicorp.com/terraform/language/state/remove)
- [Plan modes and exit codes](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [State export](https://developer.hashicorp.com/terraform/cli/commands/state/pull)
- [Import](https://developer.hashicorp.com/terraform/language/import)
- [Sensitive artifacts](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)

[← 029](029-terraform-state-migration-backup-restore-disaster-recovery.md) · [Part 06](../README.md#part-06) · [Contents](../README.md) · [Lab 030](../labs/chapter-030/) · [031 →](031-terraform-module-architecture-interfaces-reusable-design-patterns.md)
