# Chapter 008 — Terraform and OpenTofu Version Management, Provider Lockfiles and Reproducible Toolchains

[← 007](007-iac-repository-structure-environment-isolation-workspace-standards.md) · [Part 02](../README.md#part-02) · [Contents](../README.md) · [Lab 008](../labs/chapter-008/) · [009 →](009-provider-installation-plugin-caching-registries-network-troubleshooting.md)

**Part 02 — Development Environment and Tooling** | **Audience:** SRE, DBRE, DevOps, Platform Engineers | **Level:** Intermediate | **Lab cost:** $0

## Learning objectives
- Separate CLI, configuration-language, provider, module, and state compatibility.
- Pin approved Terraform/OpenTofu CLI versions and provider constraints.
- Generate, review, and commit provider dependency lockfiles where providers are used.
- Verify multi-platform checksums, mirrors, and CI reproducibility.
- Build an executable local no-cloud lab and Python policy gate with automated tests.
- Troubleshoot unexpected plans, registry failures, and version drift without risking production.

## 1. The five version layers
| Layer | Example | Governance |
|---|---|---|
| IaC CLI | Terraform 1.x or OpenTofu 1.x | Install approved exact version in CI; record binary checksum |
| Language/runtime | `required_version` | Declare compatible versions in root module |
| Provider plugin | `hashicorp/aws`, `hashicorp/azurerm` | Declare constraints; commit `.terraform.lock.hcl` |
| Reusable module | Git commit or registry version | Pin immutable approved releases |
| State/schema | Backend and provider-managed state | Backup, test migration and verify downgrade limitations |

**Important:** `required_version` is a compatibility constraint, not a package manager. For stable releases, `~> 3.6` means at least 3.6.0 and below 4.0.0, while `~> 3.6.0` stays below 3.7.0. Neither guarantees a safe upgrade. Pin the CLI in the runner image and verify the binary selected by PATH. A provider constraint is not a lock: the lockfile records a selected provider version and hashes. Terraform/OpenTofu may have differing lockfile behavior and compatibility over time; use separate, reviewed migration procedures rather than alternating tools against a production state.

## 2. Architecture
```text
Git commit + toolchain policy + module sources
       |
  CI runner image pinned by digest
       |
  Terraform OR OpenTofu binary (approved version + checksum)
       |
  root required_version + required_providers
       |
  .terraform.lock.hcl (provider selections and checksums)
       |
  verified registry / private provider mirror
       |
  plan (identity + backend + environment + commit)
       |
  policy/approval -> apply -> SLO verification -> audit
```
The provider lockfile does not pin the Terraform/OpenTofu CLI or modules. During `init`, the CLI resolves external providers and installs or reuses packages. A matching checksum establishes consistency with the recorded package. On first use, verify the provider source and signing identity before trusting the new hashes. Module source changes can affect plans even when provider versions stay unchanged.

## 3. Version-management strategy
Use a supported version manager such as `tfenv`, `tfswitch`, `tenv`, or an approved container image, based on organizational policy. Do not blindly pipe third-party install scripts into a shell. Use official release artifacts, verified checksums and pinned CI images. On Windows/WSL2 keep binary architecture and PATH explicit; a Windows `terraform.exe` is not the Linux binary for Ubuntu WSL.

For production: update CLI/provider/module versions in separate scoped PRs, plan in a nonproduction environment, inspect drift and replacements, run integration tests, then promote with owner/DBRE approval. Capture CLI version, provider versions, lockfile diff, commit SHA, backend identity and sanitized plan evidence.

## 4. Terraform provider lockfiles: exact workflow
For a root module with a real provider:
```hcl
terraform {
  required_version = ">= 1.5.0, < 2.0.0"
  required_providers {
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }
}
```
Save the snippet as `main.tf` in a new, empty, disposable directory outside the tutorial checkout. This optional Terraform exercise uses the provider registry. The source is a public provider and the example declares no resources. It exercises dependency selection only.

```bash
git init
terraform init
terraform providers
terraform providers lock -platform=linux_amd64 -platform=windows_amd64
git status --short
```

Adjust the platform list to match your runners, including ARM64 where applicable. Verify the source address, selected version, reported signer and package hashes. Locking Windows and Linux packages records checksums. It does not execute the provider on either platform. Stop on any unexplained change. A new lockfile is initially untracked, so a plain `git diff` may show nothing.

```bash
git add -- main.tf .terraform.lock.hcl
git diff --cached -- main.tf .terraform.lock.hcl
terraform init -lockfile=readonly
terraform validate
```

Commit the reviewed files in this scratch repository if proceeding to Lab D. Keep `.terraform/`, state and saved plans out of Git. Readonly mode suppresses lockfile changes and checks recorded hashes. Before relying on it, verify that the reviewed lockfile exists and contains the expected provider selection. In a fresh root requiring an external provider, Terraform 1.12.2 rejected readonly initialization without a lockfile. Stop and restore the reviewed file if a selection is missing. A locally calculated checksum for one platform does not establish coverage for other platforms. It does not guarantee offline operation. In CI, require the reviewed lockfile to exist for roots using external providers. Never combine readonly mode with `-upgrade`.

The lockfile can include `zh:` hashes for provider ZIP archives and `h1:` hashes computed from package contents. Multiple hashes are normal. A package from a mirror must still match a trusted hash. Review Terraform and OpenTofu lockfiles in their respective engine contexts because default registry addresses can differ.

## 5. Lab prerequisites
Python 3.9+, Git, Terraform >=1.5 or compatible OpenTofu. Lab A uses a built-in resource and requires no cloud credentials or external provider download. CLI update checks may still attempt network access. Use a new directory, and use **one engine** consistently. For WSL2, run Linux binaries in the Linux filesystem; PowerShell may use `py -3` instead of `python3`.

## 6. Lab A — Reproducible local plan with no external provider
From the repository root, enter `infrastructure-as-code/labs/chapter-008` in a clean disposable checkout. Use this directory for Labs A–C. For OpenTofu substitute `tofu` for the executable name in Lab A. Run commands individually and stop on unexpected results.
```bash
terraform version
terraform init
terraform fmt -check
terraform validate
terraform plan -out=lab.tfplan
terraform show -no-color lab.tfplan
```

Expect exactly one create for `terraform_data.toolchain` and no destroys. A saved plan executes without another confirmation. After reviewing it, run these commands. JSON output is appropriate here because the data is synthetic.

```bash
terraform apply lab.tfplan
terraform output -json
terraform plan -detailed-exitcode
```

Immediately check `echo $?` in Bash or `$LASTEXITCODE` in PowerShell. Expect 0. A status of 2 means proposed changes and 1 means an error. The output field `engine` is a literal string from the configuration. Use Lab C to identify the CLI.

Approve cleanup only for the single expected resource.

```bash
terraform destroy
terraform state list
```
Expect an empty state list. Remove the saved plan after verification. The built-in resource alone does not produce an external provider entry in the lockfile.

## 7. Lab B — Policy validation for pinned toolchain manifests
The included `toolchain.json` declares one approved engine, exact CLI version, approved provider version constraints, CI image digest, and lockfile expectations. `validate_toolchain.py` is a stdlib-only policy validator; it does not install software or parse a live provider lockfile.

```bash
python3 validate_toolchain.py toolchain.json
python3 -m unittest -v test_validate_toolchain.py
```
The example manifest is a fictional external-provider project, independent of Lab A. The version 1.9.8 is a sample value, and the image reference is a placeholder. The validator checks declaration syntax and required flags. It cannot establish image provenance, module pins, package availability or whether a lockfile is tracked in Git.

For this exercise use unique lowercase `namespace/name` provider addresses and either a stable exact version such as `3.6.1` or a constraint such as `~> 3.6` or `~> 3.6.0`. This deliberately limited policy excludes other valid Terraform forms. A built-in-only manifest can declare an empty provider list.

Expected result is `PASS` and all tests passing. Negative drills: copy `toolchain.json`, replace the exact CLI version with `latest`, remove the CI image digest, or set `lockfile_committed=false` for a declared external provider. Each must fail. Do not use a lab policy manifest as evidence that the local CLI or downloaded provider actually matches the declaration.

## 8. Lab C — Detect local CLI version drift
Use the supplied `check_cli.py`:
```bash
python3 check_cli.py toolchain.json
```
The checker validates the manifest first. It locates the selected executable on a trusted PATH and requires a matching first-line banner, such as `Terraform v1.9.8`. For OpenTofu the manifest engine is `tofu` and the expected label is `OpenTofu`. Use a separate reviewed manifest for each engine. The lab accepts stable X.Y.Z releases only. Prerelease, custom build, conflicting or unrecognized banners fail. Exit 0 means a matching declaration and banner. Exit 1 covers errors and mismatches. Verify artifact authenticity separately. This check may fail on a workstation with a different installed version; that is useful drift evidence. To run the test suite without a particular binary installed:
```bash
python3 -m unittest -v test_check_cli.py
```
The tests use fake command output and require no Terraform installation.

## 9. Lab D — Controlled provider upgrade (optional online)
Return to the disposable provider directory in Section 4. Start with a clean committed baseline and record the selected version. Choose a reviewed constraint that permits the intended new release. Changing a constraint does not guarantee a newer version exists.

```bash
terraform init -upgrade
terraform providers lock -platform=linux_amd64 -platform=windows_amd64
git diff -- main.tf .terraform.lock.hcl
terraform init -lockfile=readonly
terraform validate
terraform plan
```

Match the original platform list. Review all dependency changes because `-upgrade` can also reselect eligible modules. If the selected version is unchanged, record that outcome. Since this example declares no resources, a no-change plan cannot demonstrate application compatibility. Test a representative nonproduction stack before rollout. If the registry is unreachable, record this exercise as pending.

## 10. Production SRE/DBRE scenarios
**A — RDS/Aurora replacement after provider upgrade:** A provider schema change proposes replacement of a production database. Halt deployment; inspect provider lockfile diff, schema and state, validate PITR/backups and require DBRE-approved migration.

**B — EKS plan differs across CI runners:** One runner resolves a newer provider because the lockfile was not committed. Pin the lockfile and CLI image, rerun plan, inspect changes before apply.

**C — Azure AKS tool mismatch:** Windows native and WSL2 invoke different Terraform versions. Compare `where.exe terraform`, `command -v terraform`, `terraform version` and architecture; standardize via approved tooling.

**D — Elasticsearch storage emergency drift:** Disk IOPS increased manually during an incident. Do not let an automated provider upgrade revert the change; reconcile code after stabilization.

**E — Provider registry outage:** Use an approved provider mirror. A plugin cache alone can still require registry metadata; do not disable TLS or checksum validation. Existing plugins may be usable only if they match the lockfile and platform.

**F — Terraform/OpenTofu migration:** Before changing engines, review license, language, providers, state compatibility and rollback. Back up state, freeze writes, test a cloned nonproduction stack, and obtain approval. Do not casually switch the same production state.

**G — Security advisory:** A vulnerable provider version requires an upgrade. Coordinate risk-based rollout, inspect plan diffs and application SLOs; a lockfile alone does not remediate a vulnerability.

## 11. Troubleshooting
| Symptom | Likely cause | Safe response |
|---|---|---|
| Unsupported Terraform version | CLI outside `required_version` | Install approved CLI |
| Lockfile readonly error | Provider constraints differ from lock | Review change and regenerate in controlled PR |
| Provider checksum mismatch | Corrupt artifact, wrong platform or tampering | Stop; verify source and official checksums |
| Registry unavailable | Proxy, DNS, TLS or outage | Use approved mirror, preserve verification |
| Unexpected replacement | Provider schema/module upgrade | Block; owner/DBRE review |
| Windows/WSL binary mismatch | PATH or architecture | Confirm binary location and version |
| CI and local plans differ | CLI/provider/env/state mismatch | Compare pinned versions and inputs |
| Provider upgrade changes lockfile | Explicit `init -upgrade` | Review diff and test |
| State incompatibility | Unsupported engine/provider downgrade | Stop writes, verify supported recovery steps and reconcile actual resources before restoring any state backup |

## 12. Runbooks
**New project baseline:** choose engine → pin CLI in CI → declare `required_version` and providers → initialize → review/commit provider lockfile → validate across OS targets → register ownership and upgrade policy.

**Provider upgrade:** ticket/security advisory → change constraint → `init -upgrade` → review lockfile → tests and staging plan → production impact review → approved apply → verify SLOs → audit.

**Unexpected plan:** stop → confirm account/backend/workspace/commit → compare CLI and provider versions → inspect lockfile/module changes → get owner approval → regenerate plan.

**Supply-chain incident:** freeze downloads/applies → validate binary and provider checksums → inspect CI and registry logs → revoke compromised credentials if needed → restore approved artifacts → retest.

## 13. Security, FinOps and acceptance
Use verified binaries, signed artifacts when available, least-privilege CI identity, approved mirrors, dependency scanning, locked provider versions, immutable runner images, state encryption and versioning. Track provider upgrade work as maintenance, and quantify replacement/cost risk before rollout.

Acceptance:
- [ ] CLI version captured and compared to policy
- [ ] Terraform/OpenTofu local lab init/validate/apply/no-change/destroy succeeds
- [ ] Manifest policy tests pass and negative tests fail closed
- [ ] Optional online provider lab generates a real reviewed lockfile
- [ ] No state, plan, credentials or `.terraform/` artifacts committed
- [ ] SRE change ticket, plan review and recovery path documented

## 14. Knowledge check
1. What does `required_version` constrain?
2. Does a provider lockfile pin modules?
3. Why is `init -upgrade` a controlled change?
4. How are provider checksums different across platforms?
5. Why can a valid provider upgrade still be destructive?
6. Why must Terraform/OpenTofu migration include state compatibility?
7. How do CI image digests improve reproducibility?
8. How should a provider registry outage be handled?

### Official references

- [Terraform version constraints](https://developer.hashicorp.com/terraform/language/expressions/version-constraints)
- [Provider lockfile and checksum formats](https://developer.hashicorp.com/terraform/language/files/dependency-lock)
- [Multi-platform provider locking](https://developer.hashicorp.com/terraform/cli/commands/providers/lock)
- [Initialization and upgrades](https://developer.hashicorp.com/terraform/cli/commands/init)
- [Saved plan execution](https://developer.hashicorp.com/terraform/cli/commands/apply)
- [Built-in Terraform resource](https://developer.hashicorp.com/terraform/language/resources/terraform-data)
- [OpenTofu dependency lockfile](https://opentofu.org/docs/language/files/dependency-lock/)
- [OpenTofu provider locking](https://opentofu.org/docs/cli/commands/providers/lock/)
- [OpenTofu version command](https://opentofu.org/docs/cli/commands/version/)
- [Reviewing staged Git changes](https://git-scm.com/docs/git-diff)

> **Operational check.** The dependency lock file records provider selections. Pin remote module versions separately. [Provider lockfile and checksum formats](https://developer.hashicorp.com/terraform/language/files/dependency-lock).

[← 007](007-iac-repository-structure-environment-isolation-workspace-standards.md) · [Part 02](../README.md#part-02) · [Contents](../README.md) · [Lab 008](../labs/chapter-008/) · [009 →](009-provider-installation-plugin-caching-registries-network-troubleshooting.md)
