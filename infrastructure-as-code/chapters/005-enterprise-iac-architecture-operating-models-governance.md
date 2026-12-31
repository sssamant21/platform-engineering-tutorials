# Chapter 005 — Enterprise IaC Architecture, Operating Models and Governance

[← 004](004-iac-lifecycle-git-workflows-change-management.md) · [Part 01](../README.md#part-01) · [Contents](../README.md) · [Lab 005](../labs/chapter-005/) · [006 →](006-iac-workstation-setup-cli-installation-toolchain-validation.md)

**Part 01 capstone:** IaC Fundamentals and Architecture | **Audience:** SRE, DBRE, DevOps, Security and Platform Engineering | **Level:** Intermediate–Advanced | **Lab cost:** $0

## Objectives
Design an enterprise IaC operating model; establish resource and state ownership, environment boundaries, identities, controls and approvals; evaluate centralized, federated and platform-as-product teams; create a reusable environment inventory; run local policy checks and design CI enforcement, isolation tests and incident-response drills.

## 1. Enterprise IaC is a socio-technical system
Infrastructure as Code requires more than Terraform modules. The complete system combines architecture, identity, state, Git workflows, review, security policy, CI/CD, operations, audit, ownership and disaster recovery. Success is measured by repeatability, lead time, safe change rate, recoverability and visibility—not number of Terraform files.

### Operating models
| Model | Structure | Benefits | Risks | Good fit |
|---|---|---|---|---|
| Central platform | Platform team owns templates, execution and guardrails | Standardization, shared expertise | Bottleneck and ticket queues | Regulated or early-stage platform |
| Federated | Product teams own stacks within central policies | Autonomy, faster delivery | Inconsistent practices and ownership drift | Mature multi-team organization |
| Hybrid platform-as-product | Platform owns golden paths, backends, identity and policies; service teams own scoped resources | Guardrails with self-service | Needs clear contracts and SLOs | Organizations that can maintain shared services and delegate scoped changes |

**Recommended hybrid responsibility contract:** platform team owns backend configuration, CI runners, base networking and security policies; application teams own service-specific stacks within approved boundaries; DBRE owns database availability, backup, recovery and data-impact approval; security owns policy and exception review; incident command owns emergency overrides. Ownership must be explicit per resource.

## 2. Reference architecture
```text
                   Organization Git + change tickets
                  /            |               \
              Modules       Live stacks        Policy code
                  \            |               /
                    PR / CODEOWNERS / CI checks
                         |  plan / scan / tests
                    central policy gate
                         |  approval / risk
               trusted CI identity (OIDC)
                         |
          +--------------+----------------+
          |              |                |
      AWS account    Azure subscription  GCP project
       prod/stage       prod/stage        prod/stage
          |              |                |
     per-stack state / lock / encryption / versioning
                         |
              metrics / audit / drift alerts
                         |
                 SRE on-call / DBRE / DR
```
State and provider access must be separated by account, subscription/project, environment and stack where appropriate. Avoid a single global state containing every environment. Do not reuse prod credentials in staging. Prefer short-lived identity federation, least privilege, policy-as-code, encryption, audit logging and protected state backups.

### Verify isolation

A CLI workspace selects state within a backend. Separate names alone do not enforce access boundaries. For staging and production, use independently scoped credentials and backend access policies. In an authorized sandbox, confirm the staging identity cannot read or write production state or assume the production deployment role. Record the target, identity and access decision without recording state contents. An OIDC trust policy should restrict the issuing workflow to the intended repository and environment.

### Layer boundaries
- **Organization/bootstrap:** identities, backend storage, key management and policy foundations; often separately bootstrapped with special recovery procedures.
- **Landing zone:** accounts/subscriptions/projects, networks, IAM and baseline logging.
- **Shared platform:** Kubernetes clusters, observability, DNS, secrets integrations.
- **Application/service:** load balancers, queues, service databases and scoped permissions.
- **Data plane:** DB provisioning is distinct from schema/data migration and restore. [RDS point-in-time recovery](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PIT.html) creates a new DB instance. Verify the restored data and client endpoint before cutover. Replacing infrastructure alone does not restore data.

## 3. Governance controls
| Control | Requirement | Evidence |
|---|---|---|
| Ownership | Named team, service, environment, cost center | Inventory and tags |
| Identity | CI OIDC, least privilege, separate prod role | IAM policy and audit |
| State | Encrypted, versioned, locked, backed up | Backend settings and restore drill |
| Git | Protected main, CODEOWNERS, mandatory checks | PR and branch rules |
| Plan | Environment-scoped plan, no unreviewed replacement | Sanitized plan summary |
| Approval | Service owner for production, plus DBRE for production data-bearing changes | Change ticket and reviewer record |
| Secrets | Secret manager, restricted plans and state, sanitized logs | Scan results and access logs |
| Cost | Tags, budget alerts, lifecycle | Cost allocation reports |
| Reliability | SLO checks, tested rollback/restore, RPO/RTO | Smoke tests and DR evidence |
| Drift | Scheduled read-only scans, triage ownership | Drift incident log |

A compliance exception should have an approver, justification, expiry and compensating controls. An emergency break-glass path must be logged and reconciled after stabilization.

## 4. Repo and state design
```text
iac/
  modules/
    network/
    kubernetes/
    database/
  live/
    aws/dev/network/
    aws/prod/network/
    aws/prod/database/
    azure/staging/platform/
    azure/prod/platform/
  policies/
  pipelines/
  docs/
```
Treat this as a conceptual layout; different organizations may use separate repositories for modules and live stacks. Backend key naming example: `iac/aws/prod/network.tfstate`. State backend encryption, versioning and locking are cloud/provider-specific; validate implementation and recovery rather than assuming defaults. Do not commit `terraform.tfstate`, `*.tfplan` or secrets.

The full state location includes the backend and storage namespace. For S3, record the bucket and effective object key. For Azure Blob, record the storage account, container and blob key. Check workspace-specific paths where applicable. S3 native locking requires a compatible CLI and explicit lockfile configuration. The Azure backend uses native blob locking. Check locking separately from encryption and backup recovery.

## 5. Prerequisites
Python 3.9+, Terraform >=1.5 (or compatible OpenTofu), Git. No cloud credentials. From the checkout root enter `infrastructure-as-code/labs/chapter-005` in a disposable copy with no existing state or overrides. Run commands individually. For OpenTofu use `tofu` consistently in a separate fresh directory. The sample governance policy is intentionally simple and must not be mistaken for a production-grade OPA/Sentinel policy engine.

## 6. Lab A — Terraform environment identity and governance metadata
Use supplied `main.tf`. Commands:
```bash
terraform init
terraform fmt -check
terraform validate
terraform plan -out=lab.tfplan
terraform show -no-color lab.tfplan
```

Expect one create for `terraform_data.governance` and no destroys. Stop on any discrepancy. Applying a saved plan executes immediately. After review, run the following commands.

```bash
terraform apply lab.tfplan
terraform output -json
terraform plan -detailed-exitcode
```
Expected: one local `terraform_data.governance` resource with `environment=lab`, `owner=platform-sre`, `cost_center=training`. Read each plan status immediately with `echo $?` in Bash or `$LASTEXITCODE` in PowerShell. With detailed exit codes, 0 means no changes, 1 means error and 2 means proposed changes. Expect 0 on the second plan. JSON output can reveal sensitive values. Use only synthetic inputs.

The next operation changes a label in the same local state. It demonstrates an input change. For the production model in this chapter, promote the reviewed source revision to a separately authorized target. Confirm the backend, identity and workspace, then create and approve a new plan for that target. Never transfer the lab plan or state as a promotion artifact.
```bash
terraform plan -var='environment=staging' -out=staging.tfplan
terraform show staging.tfplan
```

Expect one update in place to `terraform_data.governance` and no destroys. Stop on any discrepancy. Applying a saved plan executes immediately. After review, run the following commands.

```bash
terraform apply staging.tfplan
terraform plan -var='environment=staging' -detailed-exitcode
```
Expect an update then no changes. Production input is intentionally blocked:
```bash
terraform plan -var='environment=prod'
```
Expected validation error. Cleanup: approve only destruction of the one local resource with `terraform destroy -var='environment=staging'`, then `terraform state list` (empty). Remove the two saved plans after cleanup. Keep state and plans private.

## 7. Lab B — Governance inventory policy
The included `environments.json` is a fictional inventory with AWS and Azure stacks. Run:
```bash
python3 governance.py environments.json
python3 -m unittest -v test_governance.py
```
Expect PASS for the inventory and a successful test run. The CLI returns 0 on success and 1 on denial. The supplied AWS staging network may auto-apply under this example policy. Both production stacks require manual approval.

| Check | Local policy | What production must verify |
|---|---|---|
| Identity | Unique stack names, supported cloud and environment, nonempty owner and cost center | Actual account, role, service ownership and billing allocation |
| State | Unique keys across this inventory using `iac/<cloud>/<environment>/<slug>.tfstate` | Effective storage target, access policies, lock behavior and a tested restore |
| Controls | Encryption, locking and versioning must each be JSON true | Backend settings and independent evidence |
| Approval | Production requires `auto_apply: false` and `service-owner`. Production stacks with `data_bearing: true` also require `dbre` | Authorized people approved this exact plan for this target |

Use lowercase letters or digits to start the slug. Subsequent characters may also include underscores and hyphens. This is a lab naming convention. Real backends can use other layouts.

**Trust boundary.** Mark a stack data-bearing when changes could destroy or replace persistent application data. The sample platform stack assumes no persistent application storage. A name cannot determine data impact. The inventory author can also misclassify a stack or type approval labels. In CI, compare the complete inventory against a trusted service catalog and planned resource actions. Stop for unknown classifications, missing stacks or mismatched targets. Require independent review of policy changes and keep deployment credentials out of untrusted checks.

**Negative drill.** In a temporary copy of the original inventory, change one field at a time on the AWS production database. Set `state.encrypted` to false, reuse the staging network key, set `auto_apply` to true, or remove `dbre`. Run the CLI after each change. Expect exit 1 and a matching denial. Restore the baseline between cases. Rename the database to `orders-primary` and repeat the missing DBRE check. The denial must persist.

## 8. Lab C — Architecture and responsibility review
Create a written decision record for an EKS + RDS application spanning staging/prod:
1. List cloud account, environment, network, cluster, DB and IAM resource owners.
2. Draw state boundaries; do not put prod DB and staging Kubernetes in one state.
3. Identify who may approve a DB replacement, and which evidence is required.
4. Specify workload identity, state backup and restore test frequency.
5. Specify SLO smoke tests, rollback vs restore, change windows and incident escalation.
6. Confirm how emergency console changes are reconciled back into Git.

**Acceptance:** each resource has one authoritative IaC controller, one owning team and one operational escalation path.

### Worked decision record

For a hypothetical orders service, use separate staging and production AWS accounts. The platform team owns network and EKS stacks. DBRE owns the RDS stack. Each stack has a separate state object and deployment role. Route cluster alerts to platform on-call and database alerts to DBRE. The service owner coordinates customer impact.

If the production plan replaces RDS, pause deployment. Require the service owner and DBRE to review recovery targets, restore evidence, connectivity and a cutover plan. A point-in-time restore creates a new DB instance. Validate data consistency and application reads and writes on the recovery target before switching traffic. Define how to handle writes after cutover before proposing a switch back. Record measured data loss and recovery time against the agreed objectives.

## 9. Production SRE / DBRE scenarios
**A — Shared RDS module change:** A module update affects 20 database stacks. Pin versions, stage rollout, generate per-stack plans, detect replacement risks and require DBRE approval. Use canaries; a successful module test does not guarantee safe prod migration.

**B — Elasticsearch disk throughput incident:** A platform-owned storage policy conflicts with a DBRE emergency IOPS upgrade. Preserve incident changes, classify drift, review cost and performance, update desired code and avoid auto-revert during the incident.

**C — Cross-account EKS provisioning:** CI identity can deploy to staging but not prod. Diagnose OIDC trust, role assumption, permissions boundaries and account mapping; never copy prod credentials into a pipeline secret.

**D — Remote state compromise:** State backend access is unexpectedly broadened. Restrict access, preserve audit logs, rotate exposed credentials, restore access boundaries and verify state version integrity. Assume state may contain sensitive data.

**E — Terraform controller conflict:** Helm and Terraform both manage the same Kubernetes resource. Freeze conflicting writers, define ownership, migrate resource state carefully and test reconciliation.

**F — Disaster recovery:** Region outage affects IaC backend and app workloads. Validate independent access to versioned state backups, encryption keys, provider credentials and recovery runbooks. DR success requires data consistency and application tests, not only recreated infrastructure.

**G — FinOps:** Orphaned staging resources are expensive. Reconcile ownership tags and state inventories, validate retention, and decommission through reviewed plans rather than manual deletion.

## 10. Runbooks
### Standard platform onboarding
1. Assign service owner, platform contact and DBRE contact.
2. Allocate environment and account boundaries.
3. Provision isolated backend, keys, access policies and locking.
4. Register approved module versions and mandatory CI checks.
5. Validate plan/approval/deploy workflow in nonprod.
6. Test SLO checks, state restore and incident escalation.
7. Record inventory, cost tags and audit evidence.

### Governance violation
1. Stop unsafe apply and preserve sanitized plan evidence.
2. Determine affected stacks, owners and blast radius.
3. Classify policy failure, exception eligibility and security exposure.
4. Correct code or control; require documented exception with expiry if necessary.
5. Re-run checks, obtain approvals and validate runtime health.

### State/backend recovery
1. Halt writers and confirm no active applies.
2. Validate backend identity, lock and access/audit history.
3. Preserve the current version securely. Compare the candidate backup’s lineage, serial and timestamp with deployment history. Rehearse restoration in an isolated backend without production write access.
4. Restore only under controlled runbook with independent approval.
5. Compare restored bindings with actual resource IDs, including objects created since backup. Review a fresh plan for unintended creates, replacements and deletes before resuming writes.
6. Verify application health and retain incident evidence.

### Emergency change
Declare incident, use time-limited break-glass access, document manual changes, stabilize and monitor, reconcile through reviewed Git changes, revoke elevated access, and complete RCA/COA.

## 11. Troubleshooting
| Symptom | Cause | Safe response |
|---|---|---|
| Duplicate backend key | Two stacks share state | Block deployment; isolate state before apply |
| Prod auto-apply enabled | Unsafe pipeline setting | Disable; require production approvals |
| Policy validator fails | Missing owner/control | Correct inventory; do not bypass |
| Terraform plan proposes DB replace | Immutable change or state mismatch | Stop; DBRE review, migration/restore design |
| State locked | Active writer or stale lease | Coordinate; no blind force-unlock |
| Cross-account AccessDenied | Trust/role/scope mismatch | Repair least privilege and federation |
| Unexpected drift | Console change/controller conflict | Identify authority, approve remediation |
| SLO regression after apply | Runtime impact | Incident response and safe recovery |

## 12. Tests and acceptance
| Test | Command | Pass condition |
|---|---|---|
| Terraform formatting | `terraform fmt -check` | exit 0 |
| Terraform syntax | `terraform validate` | success |
| Idempotence | `terraform plan -detailed-exitcode` after the first apply. Include `-var=environment=staging` after the update | exit 0 |
| Prod guard | `terraform plan -var='environment=prod'` | fails |
| Governance inventory | `python3 governance.py environments.json` | PASS |
| Governance unit tests | `python3 -m unittest -v test_governance.py` | all pass |
| Cleanup | `terraform state list` after destroy | empty |

## 13. Final Part 01 assessment
1. Explain how state differs from desired state.
2. Draw an architecture separating code, CI, identity, backend, providers and monitoring.
3. Choose an operating model and document ownership boundaries.
4. Describe safe drift remediation during a production incident.
5. Explain why Git revert cannot recover deleted DB data.
6. Specify controls for prod database replacement.
7. Show how state recovery is tested.
8. Explain who approves exceptions and how they expire.

**Completion:** Chapter 005 is the Part 01 capstone. Record offline test results, the architecture decision and outstanding exercises separately. A local policy pass cannot establish cloud isolation, deployment approval or disaster recovery readiness.

### Official references

- [Terraform CLI workspaces](https://developer.hashicorp.com/terraform/cli/workspaces)
- [State locking](https://developer.hashicorp.com/terraform/language/state/locking)
- [Sensitive data](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [Saved plan execution](https://developer.hashicorp.com/terraform/cli/commands/apply)
- [Planning and exit codes](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [S3 backend](https://developer.hashicorp.com/terraform/language/backend/s3)
- [Azure backend](https://developer.hashicorp.com/terraform/language/backend/azurerm)
- [GitHub Actions OIDC](https://docs.github.com/en/actions/concepts/security/openid-connect)
- [Amazon RDS point-in-time recovery](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PIT.html)

> **Operational check.** Separate CLI workspaces share a backend. Use independent configurations and credentials for access boundaries. [Terraform CLI workspaces](https://developer.hashicorp.com/terraform/cli/workspaces).

[← 004](004-iac-lifecycle-git-workflows-change-management.md) · [Part 01](../README.md#part-01) · [Contents](../README.md) · [Lab 005](../labs/chapter-005/) · [006 →](006-iac-workstation-setup-cli-installation-toolchain-validation.md)
