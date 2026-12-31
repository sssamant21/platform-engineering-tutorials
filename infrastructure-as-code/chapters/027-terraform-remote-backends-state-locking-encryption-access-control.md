# Chapter 027 — Terraform Remote Backends, State Locking, Encryption and Access Control

[← 026](026-terraform-state-architecture-state-files-metadata-backend-fundamentals.md) · [Part 06](../README.md#part-06) · [Contents](../README.md) · [Lab 027](../labs/chapter-027/) · [028 →](028-terraform-state-operations-import-move-remove-drift-reconciliation.md)

**Part 06 — State and Remote Backends** · **Audience:** SRE/DBRE/Platform Engineering · **Core lab:** no-cloud backend security acceptance simulation · **Status:** [See course evidence](../STATUS.md).

## 1. Learning objectives

Design production remote state for AWS S3, Azure Blob, Google Cloud Storage and HCP Terraform; explain backend initialization and credential handling; compare locking and concurrency models; enforce encryption, least privilege, versioning, isolation and recovery; detect unsafe backend configurations through executable Python policy; simulate lock contention and migration failures without provisioning cloud resources.

**Critical distinction:** A remote backend stores Terraform state; it is not a database backup, application recovery system, secret vault or automatic guarantee of exclusive access. Capabilities and syntax depend on the Terraform/OpenTofu release and backend version. Terraform ships backend implementations with the CLI. Pin and verify the engine build. Upgrading the AWS provider plugin does not add S3 backend features. OpenTofu has separate release and compatibility requirements.

## 2. Reference architecture

~~~text
Approved Git revision / change ticket
                 |
      CI workload identity / SSO
                 |
  terraform init -backend-config=...
                 |
  Remote backend (state + lock mechanism)
   |          |            |
  ACL/IAM   Encryption    Versioning
   |          |            |
     backend-specific audit trail
                 |
       saved plan + policy gate
                 |
   change approval + exact-plan apply
                 |
      DBRE/SRE health and data checks
~~~

State locking protects against concurrent state writes only when the backend and clients honor the same lock protocol. A stale lock is an incident requiring ownership verification, not an invitation to use `-lock=false` or force-unlock blindly. Backend storage encryption does not prevent a highly privileged reader from retrieving sensitive plaintext state.

## 3. Backend architecture and configuration

To observe local contention, keep `terraform console -var-file=input.tfvars` open in the initialized disposable directory after Lab A applies. From a second shell in that directory run `terraform plan -input=false -lock-timeout=1s -var-file=input.tfvars`. On the tested Linux filesystem, the plan failed to acquire the local lock. Exit the console normally and repeat the plan. Expect no changes. Investigate any different result before drawing conclusions about locking. Cloud lock protocols require separate tests.

Terraform initializes a backend before planning. A backend block selects the storage mechanism; backend configuration values are provided at init time. Backend blocks do not accept ordinary Terraform input variable references. `terraform init -reconfigure` accepts changed backend settings without automatically migrating existing state; `terraform init -migrate-state` attempts to copy state, potentially across multiple workspaces, and requires explicit verification and rollback planning.

Never hardcode access keys, tokens or passwords in `.tf`, `.tfbackend`, command history or CI logs. Backend settings may be cached in `.terraform` and plan files; use approved environment-based identity and short-lived credentials. Isolate production state per workload, environment, account/subscription/project and privilege boundary.

A root configuration can select only one backend. A partial backend block can take nonsecret settings at initialization using -backend-config. The HCP Terraform cloud block is an alternative to a backend block. Keep each example in a separate project. The cloud examples are not interchangeable with a .tfbackend file, which contains top-level backend arguments only.

## 4. Backend comparison

| Backend | Storage | Locking / concurrency | Security and recovery |
|---|---|---|---|
| AWS S3 | versioned bucket/object key | S3 lockfile support in current Terraform versions; legacy DynamoDB locking exists in older configurations but is deprecated in newer Terraform | S3 IAM, TLS, SSE-KMS or SSE-S3, versioning, CloudTrail/data-event strategy, recovery |
| Azure Blob | Azure Storage blob | Azure blob lease-based locking | Entra ID/RBAC, TLS, encryption, versioning/soft delete, diagnostic logs |
| Google Cloud Storage | GCS bucket/object prefix | GCS backend supports state locking | IAM, TLS, Google-managed or CMEK encryption, object versioning and audit |
| HCP Terraform | managed remote state and runs | platform-managed concurrency and workspace controls | organization/workspace access, variables, run history, state versions |

### AWS S3

Terraform 1.10 introduced native S3 locking. Enable it with `use_lockfile = true`. Bucket versioning is separate. DynamoDB locking is deprecated in current Terraform. During a supported transition, clients configured with both mechanisms acquire both. Keep a common lock protocol until every writer is upgraded. Never mix S3-only and DynamoDB-only writers against the same key.

For the default workspace in the example, use these distinct permission scopes.

| Scope | Required S3 actions |
|---|---|
| Bucket, with listing scoped to the relevant path | s3:ListBucket |
| iac/prod/database/terraform.tfstate | s3:GetObject, s3:PutObject |
| iac/prod/database/terraform.tfstate.tflock | s3:GetObject, s3:PutObject, s3:DeleteObject |

Normal default-workspace state updates do not require deleting the state object. Omitting lock deletion can leave a lock after a successful write. Named workspaces change object paths and may require additional permissions. Review KMS key permissions separately if using SSE-KMS. The encrypt setting alone does not select a specific customer-managed key. Verify transport policy, version retention and object-level audit logging independently.

### Azure Blob

The example uses Entra data-plane authorization and managed identity on a supported host. Use a reviewed container scope for Storage Blob Data Contributor. Verify extra management-plane permissions if looking up the blob endpoint. Test lease acquisition and release. Blob versioning is unavailable on hierarchical namespace accounts. Choose a compatible account and verify soft delete and retention separately.

### Google Cloud Storage

The backend prefix selects a directory-like object path. In the default workspace the example uses iac/staging/search/default.tfstate and a separate default.tflock object. Scope Storage Object Admin to a dedicated bucket, review all principals and test both state and lock operations. Confirm the actual Application Default Credentials used for backend access. Enable versioning and review lifecycle rules that expire older generations.

### HCP Terraform

The example selects an organization and workspace with a cloud block. The inventory uses hcp as a label, not a Terraform backend type. Restrict state access separately from the ability to run changes. Workspace locking normally queues standard runs. Plan-only runs and planning stages of saved-plan runs can proceed while locked. Applying a saved plan requires an unlocked workspace. Use platform controls to investigate queued operations.

## 5. Lock and state security controls

Required production controls: approved storage identity; narrowly scoped read/write/list/delete permissions needed for state and lock operations; distinct production state key; encryption at rest/in transit; state versioning or equivalent rollback; access audit; non-public storage; lock enforcement; no static plaintext credentials; backup and restore drill; documented RPO/RTO and incident ownership. Evaluate break-glass identity separately.

State snapshots can include passwords, tokens, private data and provider attributes even when Terraform marks values `sensitive`. Do not post `terraform state pull`, `terraform show -json`, saved plans or state snapshots to tickets or GitHub.

## 6. Lab design

~~~text
labs/chapter-027/
  versions.tf
  variables.tf
  main.tf
  outputs.tf
  environments/dev.tfvars
  environments/prod.tfvars
  backend-policy.json
  backend-inventory.json
  backend-inventory-unsafe.json
  backend_security.py
  test_backend_security.py
  examples/s3.backend.tf.example
  examples/azure.backend.tf.example
  examples/gcs.backend.tf.example
  examples/hcp-terraform.tf.example
  run-preflight.sh
  .gitignore
~~~

The core uses local state and two built-in terraform_data resources. It requires Terraform 1.5 or later, Python 3.9 or later and Bash. The backend_type input classifies a simulated target. It cannot change or verify the active backend. Even the prod.tfvars example leaves this lab on local state. The separate .example files are excluded from init and require approved storage, identities and replacement of placeholder names before any cloud testing.

## 7. Lab A — Local baseline and graph

Start with a clean shell and no shared data directory, workspace or CLI overrides. Use an approved private temporary directory outside Git. Run these blocks in order. Full preflight requires an installed CLI. The policy-only option in Lab B works independently.

~~~bash
set -euo pipefail
umask 077
cd infrastructure-as-code/labs/chapter-027
src=$PWD
bash run-preflight.sh
lab=$(mktemp -d)
echo "$lab"
cp versions.tf main.tf variables.tf outputs.tf "$lab/"
cp environments/dev.tfvars "$lab/input.tfvars"
cd "$lab"
terraform init -input=false
terraform validate
terraform graph > graph.dot
terraform plan -input=false -lock-timeout=30s -var-file=input.tfvars -out=chapter027.tfplan
terraform show -no-color chapter027.tfplan
~~~

Verify that audit_contract references state_boundary and that only those two local terraform_data records will be created. Confirm dev and the local classification. Approve the saved plan before continuing. Applying a saved plan skips interactive confirmation.

~~~bash
terraform apply chapter027.tfplan
terraform state list
terraform output
rc=0
terraform plan -input=false -var-file=input.tfvars -detailed-exitcode || rc=$?
echo "plan exit=$rc"
[[ "$rc" == 0 ]] || exit 1
~~~

Expect two addresses and exit 0. Exit 1 indicates an error and 2 indicates changes. Do not reuse this state for production simulation.

## 8. Lab B — Policy and negative fixtures

~~~bash
(
  cd "$src"
  python3 backend_security.py backend-inventory.json backend-policy.json
  rc=0
  python3 backend_security.py backend-inventory-unsafe.json backend-policy.json || rc=$?
  [[ "$rc" == 1 ]] || exit 1
  python3 -m unittest -v test_backend_security.py
  bash run-preflight.sh --policy-only
)
~~~

Exit 0 means the declared inventory matches the four reviewed profiles. Exit 1 means policy denial and 2 means usage or input error. The profiles intentionally cover one target per backend. Review the policy independently of the inventory. For larger estates identify each target by its storage account or bucket and object path, or its organization and workspace. A path by itself is not globally unique.

Identity labels and HCP permission names are teaching shorthand. The JSON is neither deployable IAM nor a live permissions report. The checker requires literal true values for all six control declarations and public_access set to false. The versioning flag for HCP denotes state history. An unexpected field is denied, but a secret hidden in an allowed string may evade detection. Verify effective privileges, transport, encryption, audit events and restore results with service evidence.

## 9. Lab C — Lock contention rehearsal

~~~bash
(cd "$src" && python3 -m unittest -v test_backend_security.BackendSecurityTests.test_lock_contention_model)
~~~

This test creates an exclusive temporary marker, confirms that a second acquisition fails, releases the marker and retries. It does not invoke the Terraform locking protocol. In an approved disposable backend, verify that a competing operation requiring the same lock waits or fails. For supported CLI operations, -lock-timeout=30s retries acquisition for up to 30 seconds. This setting does not expire an existing lock.

Record the operation ID, lock ID, state path, owner and runner. Confirm job completion with its owner and check for active writers. Use backend-specific recovery only for a verified abandoned lock. Never disable locking to bypass contention. A lock protects a state operation, not the entire interval between plan and approval.

## 10. Lab D — Backend migration rehearsal

1. Verify source and destination backend identity, permissions, versioning, lock behavior and object keys.
2. Freeze writers and capture an encrypted, access-controlled, versioned state backup.
3. Test migration with **disposable** source/destination backends.
4. Use `terraform init -migrate-state` only after approved migration plan; inspect resulting lineage, serial and resource addresses.
5. Run a fresh plan; ensure no unintended create/delete/replacement.
6. Verify application/data health, then retire old access after a rollback period.
7. If migration fails, stop writers, preserve both copies, determine authoritative state and recover under change control.

Reconfiguration alone does not copy state. After migration discard existing plans. A saved plan can retain earlier backend settings. Replan from the verified target before resuming writers.

The following in-memory exercise models a frozen copy with no expected changes. Require identical metadata for this specific scenario. Other supported migration procedures can alter metadata and require separate reconciliation.

~~~bash
python3 - <<'PYLAB'
source = {"lineage": "lab-a", "serial": 8, "addresses": ["network", "database"]}
for patch in ({"lineage": "lab-b"}, {"serial": 7}, {"serial": 9}, {"addresses": []}):
    candidate = dict(source, **patch)
    mismatches = [field for field in source if candidate.get(field) != source[field]]
    if not mismatches:
        raise SystemExit("Expected migration discrepancy")
    print("Stop and reconcile", mismatches)
PYLAB
~~~

Matching metadata alone cannot prove equality of attributes or correctness of live infrastructure.

## 11. Lab E — Failure injection

- Disable encryption, versioning, lock support, TLS, audit or restore-test flag in a disposable JSON fixture; expect denial.
- Substitute a production path in the dev profile; expect denial.
- Add an access_key or client_secret field; expect denial.
- Change an identity reference to a static token; expect denial.
- Change permissions to `*` or make state public; expect denial.
- Set production backend to local; expect denial.
- Simulate an expired workload identity or storage 403; follow the identity runbook.
- Simulate a stale lock and an interrupted apply; document evidence needed before authorized unlock.
- Simulate object version restore with lineage/serial mismatch; freeze and reconcile rather than blindly overwrite.

## 12. Production SRE/DBRE scenarios

**RDS/Aurora:** isolate Terraform state from database snapshots/PITR; test both restore workflows and IAM boundaries.

**PostgreSQL:** protect endpoint/parameter and possibly credential metadata; state rollback cannot undo SQL data changes.

**Elasticsearch/OpenSearch:** state restores do not reconstruct deleted indices or shards; retain separate snapshot/restore runbooks.

**EKS/AKS:** separate cluster foundation state from application namespaces; avoid cyclic Kubernetes provider bootstrap.

**Redis:** state does not preserve RDB/AOF data; validate replica and persistence recovery separately.

**Snowflake:** state can contain roles, grants, warehouses and sensitive connection settings; enforce RBAC and audit.

**Kafka/MSK:** broker configuration state is distinct from topic data, ISR, offsets and consumer recovery.

## 13. Troubleshooting matrix

| Symptom | Likely cause | Safe action |
|---|---|---|
| Backend 403/AccessDenied | expired identity or wrong scope | verify caller, resource, permissions |
| Lock acquisition timeout | concurrent writer or stale lock | identify owner and active job |
| State key not found | wrong environment/key | stop, verify backend identity |
| Unexpected resource creation | empty/wrong state | stop, reconcile, never apply blindly |
| State serial conflict | concurrent update or stale copy | compare versions and lineage |
| S3 lockfile error | unsupported CLI or permissions | verify version and lock-object rights |
| Azure lease conflict | active lease/operation | investigate owner before recovery |
| GCS access error | bucket/object IAM | verify scoped permissions |
| State contains secret | provider attributes/output | restrict, rotate if exposed |
| Backend migration mismatch | incomplete migration | freeze, restore verified authoritative copy |
| Partial apply | API failure | reconcile actual resources and state |
| CI plan stale | another apply occurred | regenerate plan and approval |

## 14. Production runbooks

**Backend onboarding:** identify account/project/subscription → configure private encrypted versioned storage → configure workload identity and scoped permissions → verify locking → test audit and restore → approve state key naming → stage rollout.

**Lock incident:** freeze competing pipelines → identify active lock owner and backend operation → confirm no writer remains → backup state → use the backend recovery procedure only for a verified abandoned lock with recorded approval and lock ID → replan and validate.

**Backend outage:** stop applies → protect latest verified state version → restore backend availability → validate lineage/serial/resources → replan, approve and resume.

**Credential exposure:** revoke/rotate, restrict state access, audit read events, remove leaked artifacts, improve identity and secrets handling.

**State version recovery:** freeze → compare trusted versions and remote resources → restore only with change approval → run read-only validation and plan → verify application/data health.

## 15. Acceptance rubric (100 points)

| Control | Points |
|---|---:|
| Backend selection and architecture | 20 |
| Identity, encryption, isolation and audit | 25 |
| Locking and concurrent-writer recovery | 20 |
| Executable lab, policy and negative tests | 20 |
| Migration, restore and SRE/DBRE runbooks | 15 |

Pass 85+ with no critical failures. Critical: public state, static plaintext credentials, production local backend, disabled locking, no recoverable state version, or unauthorized force-unlock. Record sanitized CLI version, state keys, policy/test output, lock test evidence and restore drill. **Authored tests have not been executed by GitHub publication.**

## 16. Cleanup

~~~bash
[[ "$PWD" == "$lab" ]] || exit 1
terraform plan -destroy -input=false -var-file=input.tfvars -out=cleanup.tfplan
terraform show -no-color cleanup.tfplan
~~~

Confirm that the only deletions are the two disposable dev records. Stop if the backend or addresses differ.

~~~bash
terraform apply cleanup.tfplan
remaining=$(terraform state list)
[[ -z "$remaining" ]] || exit 1
rm -f chapter027.tfplan cleanup.tfplan graph.dot
cd "$src"
git status --short
~~~

Discard the private lab directory under local retention rules after verifying cleanup. Preserve state if cleanup fails. Never delete production backend objects during this lab.

## 17. Knowledge check

How does a backend differ from a provider? Why are backend variables unavailable in a backend block? What does a lock protect? Why is encryption not equivalent to access control? Why is state versioning essential? How do S3 lockfiles differ from legacy DynamoDB locking? What does an Azure lease do? How should stale locks be handled? Why is a remote-state restore not a PostgreSQL PITR restore? What distinguishes `init -migrate-state` from `init -reconfigure`?

> **Operational check.** S3 state locking through a lock file is opt-in. Check the engine version and lock object permissions. [S3 backend and lock permissions](https://developer.hashicorp.com/terraform/language/backend/s3).

## References

- [S3 backend and lock permissions](https://developer.hashicorp.com/terraform/language/backend/s3)
- [Azure Blob authentication](https://developer.hashicorp.com/terraform/language/backend/azurerm)
- [GCS permissions](https://developer.hashicorp.com/terraform/language/backend/gcs)
- [Remote backend](https://developer.hashicorp.com/terraform/language/backend/remote)
- [Terraform cloud integration](https://developer.hashicorp.com/terraform/language/block/terraform)
- [State locking](https://developer.hashicorp.com/terraform/language/state/locking)
- [Backend initialization](https://developer.hashicorp.com/terraform/cli/commands/init)
- [Force-unlock limitations](https://developer.hashicorp.com/terraform/cli/commands/force-unlock)
- [Planning and lock timeout](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [HCP run and lock behavior](https://developer.hashicorp.com/terraform/cloud-docs/workspaces/run/remote-operations)
- [Sensitive data](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [Backend configuration](https://developer.hashicorp.com/terraform/language/backend)
- [Local backend](https://developer.hashicorp.com/terraform/language/backend/local)
- [Azure versioning limits](https://learn.microsoft.com/en-us/azure/storage/blobs/versioning-overview)
- [GCS object versions](https://docs.cloud.google.com/storage/docs/object-versioning)
- [S3 versioning](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Versioning.html)
- [Terraform 1.10 release notes](https://github.com/hashicorp/terraform/blob/v1.10.0/CHANGELOG.md)
- [Terraform 1.10 GCS object paths](https://github.com/hashicorp/terraform/blob/v1.10.0/internal/backend/remote-state/gcs/backend_state.go)

[← 026](026-terraform-state-architecture-state-files-metadata-backend-fundamentals.md) · [Part 06](../README.md#part-06) · [Contents](../README.md) · [Lab 027](../labs/chapter-027/) · [028 →](028-terraform-state-operations-import-move-remove-drift-reconciliation.md)
