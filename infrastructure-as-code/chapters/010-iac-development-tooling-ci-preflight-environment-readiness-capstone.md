# Chapter 010 — IaC Development Tooling Integration, CI Preflight and Environment Readiness Capstone

[← 009](009-provider-installation-plugin-caching-registries-network-troubleshooting.md) · [Part 02](../README.md#part-02) · [Contents](../README.md) · [Lab 010](../labs/chapter-010/) · [011 →](011-terraform-configuration-language-blocks-arguments-expressions-hcl-syntax.md)

**Part 02 capstone (006–010)** · **Audience:** SRE, DBRE, DevOps, Platform Engineering · **Level:** Intermediate/Advanced · **Cost:** $0 local; optional CI runner minutes · **Status:** [See course evidence](../STATUS.md).

## Learning outcomes
1. Integrate Git, Python, Terraform/OpenTofu, formatting, validation, tests and CI into one reproducible workflow.
2. Explain the distinction between a developer preflight, a CI gate, a plan approval and a production apply.
3. Validate environment boundaries, provider/CLI versions, credential hygiene, state/plan exclusions and ownership.
4. Execute a no-cloud Terraform lab and automated Python tests; deliberately trigger and resolve failed gates.
5. Produce an evidence-backed go/no-go decision for an SRE/DBRE infrastructure change.

## 1. Theory: preflight is an independent safety boundary
A workstation is not a production deployment environment. Preflight catches errors early; protected CI enforces the organization's approved controls; the production pipeline uses an independently authorized, short-lived deployment identity. Successful formatting and unit tests cannot prove that a cloud change is safe.

| Stage | Input | Gate | Evidence | Failure response |
|---|---|---|---|---|
| Developer | Branch and local tooling | fmt, syntax, unit tests | Local transcript | Fix before PR |
| PR CI | Immutable commit | policy, secrets scan, provider lock review | Check results | Block merge |
| Plan | Scoped backend and CI role | identity, drift, replacement review | Sanitized plan | Stop if unsafe |
| Approval | Change ticket and plan | owner, DBRE, security as needed | Approval record | Reject or defer |
| Apply | Approved artifact + protected runner | exact commit/identity and lock | Audit log | Abort on mismatch |
| Verify | Deployed infrastructure | SLO smoke tests, health and cost | Metrics | Roll back or recover |
| Close | Change evidence | drift reconciliation, documentation | Ticket/RCA | Follow up |

### Reference architecture
```text
Developer: Git + editor + terraform/tofu + Python
    |
    +--> local preflight (format, validate, policy, tests)
    |
Pull request --> CI (pinned toolchain, trusted runner, no prod secrets)
    |
    +--> static checks / policy / secret scanning
    +--> nonprod plan --> review --> promote source revision
    +--> separate production plan --> independent approval
    |
Protected prod deployment identity + isolated backend + state lock
    |
    +--> apply the exact approved production plan
    +--> SLO verification / audit / drift monitoring
```

**Core principles:** fail closed; use least privilege; separate dev/staging/prod identities and backends; pin CLI/provider/module versions; commit reviewed provider lockfiles; never commit state, plans or secrets; avoid `-auto-approve` for production; and preserve human review for data-impacting changes.

## 2. Toolchain and repo contracts
Use Git, Python 3.9+, and Terraform >=1.5 or a compatible approved OpenTofu. GitHub Actions is illustrated; equivalent gates can be implemented in GitLab CI/Jenkins. In production, pin third-party CI actions to reviewed full commit SHAs and runners to approved immutable images; the supplied sample uses only first-party checkout and a Python stdlib test path. Its no-cloud job intentionally does not perform a production plan/apply.

```text
labs/chapter-010/
  main.tf                  # local terraform_data smoke test
  readiness.json           # fictional change inventory and gate policy
  preflight.py             # stdlib read-only policy and file checks
  test_preflight.py        # unit tests and negative cases
  run-preflight.sh         # optional local shell wrapper
  .gitignore               # state, plans, caches and secrets exclusions
  ci-preflight.yml.example # copy into .github/workflows/ after review
```

### Identity and state separation
For each stack, verify **repository path, cloud account/subscription/project, CI role, backend key, environment, service owner and DBRE approval** independently. Terraform CLI workspaces do not provide IAM or account isolation. Do not rely on a workspace name to select a production cloud identity.

## 3. Prerequisites
- Windows 11 + WSL2 Ubuntu, native Linux or macOS; use a shell with Git, Python 3 and Terraform/OpenTofu available.
- Use a fresh checkout. Begin Lab A at the repository root and keep the original lab directory free of generated state and saved plans.
- No cloud account, remote backend, credentials or provider downloads are required for the core lab.
- Use one engine throughout a lab; do not switch Terraform and OpenTofu against a shared state.

```bash
git --version
python3 --version
terraform version   # or tofu version
git status --short
```

## 4. Lab A — Execute the local IaC lifecycle
`main.tf` uses built-in `terraform_data`; no external provider installation or cloud charges.

```bash
lab="$PWD/infrastructure-as-code/labs/chapter-010"
work=$(mktemp -d) && cp "$lab/main.tf" "$work/" && cd "$work"
```

Stop if setup fails. Confirm that the current directory is the new private directory containing only `main.tf`. The separate directory keeps state backups and plans out of the preflight scan. Run each command individually. For OpenTofu, replace the executable name throughout Lab A.

```bash
terraform init
terraform fmt -check
terraform validate
terraform plan -out=chapter010.tfplan
terraform show -no-color chapter010.tfplan
```

Review the plan. Expect only a create for `terraform_data.readiness`. Stop if any other action appears. Applying a saved plan executes immediately without a second prompt. Use JSON output only with synthetic data.

```bash
terraform apply chapter010.tfplan
terraform output -json
terraform plan -detailed-exitcode
```

Read the last status immediately with `echo $?` in Bash or `$LASTEXITCODE` in PowerShell. Expect 0 for no changes. Investigate 2 for changes and 1 for an error. Confirm the output field `readiness_record.value.environment` is `lab`.

Approve destruction of the single lab resource only.

```bash
terraform destroy
terraform state list
```

Confirm the state list is empty. Record sanitized results, return to the source directory with `cd "$lab"`, then discard only the newly created temporary directory after inspecting its contents. Destroy can leave state backups and the saved plan on disk.

## 5. Lab B — Run the policy preflight and unit tests
The included `readiness.json` is an intentionally fictional inventory. It describes a nonproduction AWS EKS stack and a production AWS RDS stack; no cloud API is called.

Run in the original `infrastructure-as-code/labs/chapter-010` directory. The first two commands run the individual checks. The third runs both together.

```bash
python3 preflight.py readiness.json
python3 -m unittest -v test_preflight.py
bash run-preflight.sh --policy-only
```

**Expected result.** The supplied fixture passes the policy checks. The CLI version and runner image are illustrative declarations. The image is a placeholder. A PASS does not establish that this image exists or was used.

| Check | Local rule | Independent evidence needed |
|---|---|---|
| Stack | Unique IDs, backend keys and CI identity labels. Match the ID `<cloud>-<environment>-<slug>` to `iac/<cloud>/<environment>/<slug>.tfstate` and identity `oidc-<environment>-<role>` | Real account, role trust, backend storage location and workspace |
| Ownership | Nonempty owner and cost center. Supported services are network, kubernetes, database and rds | Trusted service catalog and actual plan actions |
| Production | No auto-apply. Require service-owner and, for data-bearing stacks, DBRE approval labels. Database and RDS stacks must declare `data_bearing: true` | Authorized reviewers bound to the exact revision, target and plan |
| State | Encryption, locking and versioning flags must be true | Backend configuration and restore drill |
| Toolchain | Stable X.Y.Z version and image digest syntax | Verified binary, runner provenance and applicable provider lockfile |

The filename check walks the lab directory on disk, independently of Git tracking. For example, an ignored dummy state file can fail a local run yet be absent from a fresh CI checkout. A clean checkout cannot establish that every workstation is clean.

The scanner checks common filenames in the script directory and its descendants even when the manifest is elsewhere. It skips `.terraform`, `.git`, `.venv` and `__pycache__` directories. It checks three literal ignore rules. It cannot identify arbitrary credentials, renamed plans, previously tracked files or secrets in history. Use independent secret scanning and review Git tracking.

**Full local check.** After confirming an approved engine and exact stable version in the manifest, run the wrapper without flags.

```bash
bash run-preflight.sh
```

The wrapper repeats the Python checks, checks the selected binary’s first version line, then runs formatting, backend-disabled initialization and validation. Missing tools, mismatches or failed commands return nonzero. If the example version differs from your approved version, record the mismatch and review a manifest update in a disposable checkout. Do not downgrade to satisfy the example. Neither mode runs a plan or authorizes deployment.

## 6. Lab C — Negative and recovery drills
Start each case from a fresh temporary copy of the manifest and run `python3 preflight.py /path/to/copy.json`, substituting the actual path. Each mutation below must produce `DENY` and exit 1:
1. Set production `auto_apply` to `true`.
2. Remove the production database `dbre` approval.
3. Duplicate an existing backend key across two stacks.
4. Change `state.encrypted` to `false`.
5. Replace exact `cli_version` with `latest`.
6. Replace `ci_image` digest with a mutable tag.

Run against the unchanged original and confirm PASS. Create a dummy `unsafe.tfstate` inside the lab directory and rerun preflight: the artifact check should fail; delete the dummy file and rerun. **Never use actual secrets or production state for this drill.**

## 7. Lab D — CI integration and evidence
Review `ci-preflight.yml.example` and copy it to `.github/workflows/iac-chapter-010-preflight.yml` only after confirming repository policy, action pinning, job permissions and path filters. The sample runs Python tests and manifest policy checks with **no cloud credentials**. Add Terraform/OpenTofu formatting and validation only after installing a verified approved binary in a pinned CI runner; do not assume a GitHub-hosted image has the correct version.

The sample pins checkout to a full commit and disables persisted checkout credentials. The job still has a GitHub token with `contents: read`. Keep it separate from any cloud deployment identity. The hosted runner label is mutable. Treat a pull request’s scripts and policy as untrusted. Keep this job isolated from deployment secrets and protect changes to the workflow and checks through independent review. A path-filtered workflow can leave a required check pending when it is skipped. If making this a required check, design an always-running workflow with an explicit scope decision. The sample only runs the policy mode. Check the job exit status as well as its output. A declaration check can print PASS before a later CLI check fails in full mode. Record the mode, source revision and final status together.

PR checklist:
- [ ] Scope and affected stacks documented
- [ ] Owner/DBRE approvals for stateful changes
- [ ] Local and CI tests passing
- [ ] Exact CLI and provider lockfile review completed
- [ ] Plan produced using intended identity and backend
- [ ] Destructive changes and data restore plan reviewed
- [ ] Smoke tests, rollback, monitoring and audit evidence ready

## 8. Lab E — Part 02 readiness assessment
Using Chapters 006–009, produce an evidence record containing:
1. Host OS/architecture, shell, Git, Python and IaC CLI versions.
2. Repository layout, root modules, environment/state boundaries.
3. Provider constraints, lockfile, checksum and approved mirror/cache strategy.
4. DNS/TLS/proxy diagnostics or documented offline limitation.
5. Preflight test output, no-change plan and cleanup.
6. Named owner, DBRE contact, escalation and incident runbook.

**Worked decision.** The manifest and tests pass, but the selected engine is absent and no restore test is recorded. Record policy PASS, full local check FAIL, deployment NO-GO. Assign the platform team to verify the toolchain and DBRE to supply recovery evidence before reassessment.

**Go/no-go:** fail if any production environment uses auto-apply, has missing state protection, ambiguous identity, unreviewed provider upgrade, unapproved database replacement, or unverified restore path.

## 9. Production SRE / DBRE scenarios
**EKS version upgrade:** A PR changes the EKS module and node groups. CI verifies toolchain, per-environment plans and rollback; platform team reviews PDBs, capacity, networking and cluster health before staged rollout.

**AKS identity mismatch:** Local CLI points at one subscription while CI identity targets another. Abort and compare subscription IDs, backend, service principal/workload identity and PR scope; do not use workstation credentials for production.

**RDS/Aurora replacement:** Provider update proposes replacement (`-/+` or `+/-`) for a production DB. Halt; DBRE validates snapshots, PITR, RPO/RTO, cutover and data-integrity tests. Git revert alone cannot recover lost data.

**Elasticsearch disk incident:** Emergency IOPS hotfix causes drift. Preserve incident mitigation; temporarily suspend conflicting automation under change control; reconcile code after performance stabilizes.

**Provider registry outage:** CI `init` fails. Verify DNS/TLS, lockfile and approved mirror/cache; never disable checksum verification or blindly run `init -upgrade`.

**Shared state lock:** Two pipelines target one backend. Stop competing writers, identify ownership, wait for legitimate apply and coordinate any lock recovery. Never force-unlock without proof.

**FinOps orphan cleanup:** An inventory review identifies potentially stale resources with missing cost centers. Verify inventory and owners, retention, application dependency and backup policy before approved destroy.

**Compromised runner:** Suspected token exposure requires disabling deployments, revoking/rotating credentials, preserving logs, rebuilding trusted runners and auditing provider artifacts.

## 10. Troubleshooting
| Failure | Diagnosis | Safe response |
|---|---|---|
| Python preflight DENY | Missing owner/state control/approval | Correct inventory and rerun |
| CI passes but local fails | Version/path/platform drift | Compare exact binaries and environment |
| `terraform fmt -check` fails | Unformatted HCL | Run fmt and review diff |
| `terraform validate` fails | Syntax/module initialization | Inspect error, run init and fix |
| Plan exit 2 | Proposed changes | Review; not an idempotent no-op |
| Provider checksum mismatch | Wrong package or tampering | Quarantine; verify trusted source |
| Production auto-apply | Unsafe workflow | Disable; require approvals |
| Duplicate backend | State ownership conflict | Stop and design state separation |
| Database replacement | Immutable change or state drift | Block, DBRE-approved migration |
| Git state artifact detected | Sensitive file in working tree | Remove, assess exposure and history |

## 11. Operational runbooks
### Workstation-to-CI onboarding
Record approved tool versions → install from trusted sources → validate PATH/architecture → clone repository → run local fmt/validate/tests → verify backend/account boundaries → open PR → run protected CI.

### Failed preflight
Capture sanitized error and commit SHA → identify gate owner → remediate config/policy → rerun tests → update ticket → do not bypass mandatory checks.

### Unsafe production plan
Pause pipeline → verify cloud identity, backend and workspace → inspect plan for replacement/deletion → involve resource owner/DBRE → validate backups and rollback/restore → regenerate reviewed plan.

### Emergency break-glass
Declare incident and owner → use time-limited authorized identity → record manual changes → stabilize service and collect metrics → reconcile Git/state through approved PR → revoke elevation → complete RCA/COA.

### Recovery from exposed state or credentials
Contain access → preserve audit evidence → revoke exposed tokens → rotate credentials → review state versions and resource access → restore only with approval → validate application and data integrity.

## 12. Security, testing and FinOps
Prefer short-lived OIDC workload identity, least-privilege roles, separate production backends, encrypted/versioned state, signed or checksum-verified providers, pinned CI artifacts, secret scanning, cost tags and policy-as-code. Avoid leaking plan/state or credentials in CI logs. Track cost impact of changes before apply, especially storage class upgrades, database replacements and node scaling.

## 13. Acceptance matrix
| Check | Command | Expected |
|---|---|---|
| Python manifest gate | `python3 preflight.py readiness.json` | PASS |
| Unit tests | `python3 -m unittest -v test_preflight.py` | All pass |
| Terraform format | `terraform fmt -check` | Exit 0 |
| Terraform validate | `terraform init && terraform validate` | Exit 0 |
| Idempotence | `terraform plan -detailed-exitcode` after apply | Exit 0 |
| Cleanup | `terraform destroy && terraform state list` | No resources |
| Unsafe prod policy | Negative manifest mutation | DENY, exit 1 |
| Forbidden artifact | Dummy `unsafe.tfstate` | DENY, exit 1 |
| CI | Approved PR workflow | Checks green; approval evidence |

## 14. Part 02 final assessment
1. Explain the difference between developer validation and a protected CI gate.
2. Why does a provider lockfile not pin the CLI binary?
3. How do plugin cache and filesystem mirror differ?
4. Why do Terraform workspaces not guarantee production isolation?
5. Which identity and backend facts must be verified before applying?
6. Why is a no-change plan useful but insufficient as a production acceptance test?
7. How should a production DB replacement be reviewed?
8. What are the recovery steps for a compromised CI runner?
9. How do you document a DNS/TLS outage without disabling verification?
10. Which evidence proves the environment is ready for a controlled rollout?

Record Part 02 documentation review separately from native engine, hosted CI and operational acceptance evidence.

### Official references

- [Terraform validation](https://developer.hashicorp.com/terraform/cli/commands/validate)
- [Saved plan execution](https://developer.hashicorp.com/terraform/cli/commands/apply)
- [Plan status codes](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Sensitive data](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [GitHub Actions secure use](https://docs.github.com/en/actions/reference/security/secure-use)
- [Workflow syntax and path filters](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)
- [Checkout configuration](https://github.com/actions/checkout)
- [Git ignore rules](https://git-scm.com/docs/gitignore)
- [CLI workspace isolation](https://developer.hashicorp.com/terraform/cli/workspaces)

> **Operational check.** Terraform validate checks configuration consistency without checking remote services. [Terraform validation](https://developer.hashicorp.com/terraform/cli/commands/validate).

[← 009](009-provider-installation-plugin-caching-registries-network-troubleshooting.md) · [Part 02](../README.md#part-02) · [Contents](../README.md) · [Lab 010](../labs/chapter-010/) · [011 →](011-terraform-configuration-language-blocks-arguments-expressions-hcl-syntax.md)
