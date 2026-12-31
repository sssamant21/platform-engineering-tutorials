# Chapter 006 — IaC Workstation Setup, CLI Installation and Toolchain Validation

[← 005](005-enterprise-iac-architecture-operating-models-governance.md) · [Part 02](../README.md#part-02) · [Contents](../README.md) · [Lab 006](../labs/chapter-006/) · [007 →](007-iac-repository-structure-environment-isolation-workspace-standards.md)

**Part 02 — Development Environment and Tooling (006–010)** · **Audience:** SRE, DBRE, DevOps, Platform Engineering · **Cost:** $0 local lab · **Platforms:** Windows 11/WSL2, Ubuntu/Debian Linux

## Outcomes and prerequisites
Build a reproducible workstation for Git, VS Code, Terraform, OpenTofu, Python and optional Ansible. Diagnose PATH, architecture, shell, WSL integration, plugin/network and provider problems. Run a local no-cloud Terraform/OpenTofu exercise, execute an automated workstation audit, and document production SRE controls. Required: a non-production machine, permission to install approved tools, internet for initial package downloads, 4 GB free disk space recommended. Versions and installation commands change: use the vendors' current official documentation and your organization's pinned approved versions.

## 1. Why workstation consistency matters
Infrastructure changes pass through a chain: developer shell -> Git commit -> CI lint/tests -> plan -> approval -> deployment identity -> cloud API -> state backend. A different CLI version, platform architecture, provider lockfile or environment variable can change plan behavior. **Workstation setup is not production authorization**: use isolated credentials and a CI runner for approved production applies.

### Reference architecture
```text
Windows 11 Host
  ├── PowerShell / Windows Terminal
  ├── VS Code + Remote WSL extension
  └── WSL2 Ubuntu (recommended consistent Linux toolchain)
        ├── git, python3, pip/venv, curl, unzip
        ├── terraform OR tofu (separate state directories)
        ├── ansible (optional)
        └── ~/src/platform-engineering-tutorials/
              └── infrastructure-as-code/labs/chapter-006/
                    main.tf
                    validate_toolchain.py
                    test_validate_toolchain.py
                    workstation-manifest.json
                    .gitignore
```
Linux users can use the same commands directly without WSL. Prefer files under WSL's Linux filesystem (e.g. `~/src`) for Linux tooling instead of `/mnt/c` when permissions/performance matter. Keep shell environments and executable paths explicit.

## 2. Tool responsibility matrix
| Tool | Purpose | Check | Required for which lab? |
|---|---|---|---|
| Git | Version control | `git --version` | Lab B and Git workflow |
| Terraform | Declarative provisioning | `terraform version` | Lab A, choose one engine |
| OpenTofu | Open-source provisioning engine | `tofu version` | Lab A alternative |
| Python 3.9+ | Local test harness | `python3 --version` | Lab B |
| VS Code | Editing and integrated terminal | `code --version` | Optional editor |
| WSL2 | Linux environment on Windows | `wsl --status` | Windows recommended |
| Ansible | Configuration automation | `ansible --version` | Optional |
| Docker | Reproducible local runtimes | `docker version` | Optional future labs |

Terraform and OpenTofu share many concepts, but are separate products. Confirm licensing, supported syntax, provider compatibility and organizational approval. Never switch binaries against the same state without an explicit migration plan.

## 3. Windows 11 and WSL2 installation
In Windows PowerShell, inspect existing distributions first. If your approved Linux distribution is already on WSL 2, skip installation.
```powershell
wsl --status
wsl --list --verbose
```

Only if Ubuntu is needed, open an elevated PowerShell session for installation.

```powershell
wsl --install -d Ubuntu
```
Restart Windows if prompted; start Ubuntu and create your Linux username. If an existing distribution uses WSL 1, back it up and follow the Microsoft conversion instructions before proceeding. Verify `wsl --list --verbose` shows version 2. On managed laptops, virtualization, Windows features and installation permissions may require IT approval.

After installation, rerun `wsl --list --verbose` in PowerShell and confirm the intended distribution shows version 2. Then open that distribution. Run the remaining Linux commands in its shell.

Inside Ubuntu, check the architecture with `uname -m`. Linux x86_64 generally needs the Linux AMD64 package and aarch64 needs Linux ARM64. Install the Linux executable inside WSL. A Windows installation alone does not verify the WSL toolchain. Run these steps from a regular Linux account, stopping on errors.
```bash
sudo apt-get update
sudo apt-get install -y git curl unzip ca-certificates python3 python3-venv python3-pip
git --version
python3 --version
mkdir -p ~/src
cd ~/src
```

For a new checkout only, run the following.

```bash
git clone https://github.com/sssamant21/platform-engineering-tutorials.git
cd platform-engineering-tutorials/infrastructure-as-code/labs/chapter-006
```
If cloned already, use the existing directory and `git pull --ff-only` only when your working tree is clean. On native Linux, use the distro's package manager and equivalent steps.

## 4. Install Terraform or OpenTofu safely
Use official installation guides:
- Terraform: https://developer.hashicorp.com/terraform/install
- OpenTofu: https://opentofu.org/docs/intro/install/
- Git: https://git-scm.com/install/
- VS Code: https://code.visualstudio.com/docs/remote/wsl
- WSL: https://learn.microsoft.com/en-us/windows/wsl/install
- Ansible: https://docs.ansible.com/projects/ansible/latest/installation_guide/intro_installation.html

Prefer a vendor-signed package or a verified official repository with pinned approved versions. Avoid downloading arbitrary binaries or piping unknown internet scripts into a privileged shell. For Terraform, choose the official Linux package instructions for your distribution or verify the release archive against the vendor’s signed checksums before installing. For OpenTofu, follow the Linux package instructions from its installation guide. Choose an approved stable release compatible with the lab’s `>= 1.5.0` constraint. Inspect the selected path before invoking it. Set `engine=tofu` instead for OpenTofu.
```bash
engine=terraform
type -a "$engine"
uname -m
"$engine" version
```
On Windows PowerShell use `Get-Command terraform,tofu -ErrorAction SilentlyContinue` and `where.exe terraform` or `where.exe tofu`. Do not install both merely for this lab; one engine suffices.

## 5. VS Code and extensions
Install VS Code and the WSL extension on Windows. From Ubuntu, run `code .` to open the project in the WSL context; verify the bottom-left remote indicator. Add your organization's approved HCL/Terraform/OpenTofu, Python and YAML extensions. Use format-on-save only when its formatter is configured consistently with CI; do not let extensions auto-apply infrastructure.

Suggested workspace settings (`.vscode/settings.json`, optional):
```json
{
  "files.trimTrailingWhitespace": true,
  "files.insertFinalNewline": true,
  "editor.formatOnSave": false
}
```
Disable automatic credential collection and avoid pasting sensitive Terraform state or plans into editor assistants.

## 6. Environment, credentials and security
Use `git config --global user.name` and `git config --global user.email` for commit attribution, not authentication. GitHub SSH keys/tokens and cloud credentials are separate. Prefer SSO/OIDC and short-lived sessions; keep production roles off the developer machine when possible. List only relevant variable names in Bash with `compgen -e | grep -E '^(AWS_|ARM_|GOOGLE_|TF_)'`. In PowerShell use `Get-ChildItem Env: | Where-Object Name -Match '^(AWS_|ARM_|GOOGLE_|TF_)' | Select-Object -ExpandProperty Name`. Avoid printing credential values. Review unexpected CLI argument and workspace overrides before running the lab. Store secrets in approved credential stores, not shell profiles or `.tfvars` committed to Git.

Production guardrails: least privilege, isolated cloud profiles, no `sudo terraform apply`, pinned provider versions, protected state backend, policy gates, review of destructive plans, secure proxy/CA configuration, and an incident runbook for credential exposure.

## 7. Lab A — No-cloud IaC smoke test
Use `main.tf` in this lab directory; it uses built-in `terraform_data` and no cloud provider. Start from a fresh copy of `infrastructure-as-code/labs/chapter-006` without existing state. Run commands individually. If using OpenTofu, substitute `tofu` for every Terraform CLI invocation.
```bash
terraform init
terraform fmt -check
terraform validate
terraform plan -out=lab.tfplan
terraform show -no-color lab.tfplan
```

Expect only one create for `terraform_data.workstation` and no destroys. Stop on any discrepancy. A saved plan runs without another confirmation. After reviewing it, run the following commands. JSON output may reveal sensitive values, so use only the synthetic data.

```bash
terraform apply lab.tfplan
terraform output -json
terraform plan -detailed-exitcode
```

Immediately inspect `echo $?` in Bash or `$LASTEXITCODE` in PowerShell. Expect 0. A status of 2 means proposed changes with this flag, and 1 indicates an error. Confirm `workstation_check.value` contains `toolchain=ready` and `environment=lab`. These are literal values from the configuration. Lab B checks the installed tools.

For cleanup, approve removal of the single lab resource only.

```bash
terraform destroy
terraform state list
```
Expect an empty list. Remove the saved plan after verification. Keep state and plans out of Git.

## 8. Lab B — Automated workstation audit

Use a trusted checkout and PATH. The manifest selects predefined version probes. The script checks its own Python interpreter, Git and at least one IaC engine. The manifest name `python3` maps to [`sys.executable`](https://docs.python.org/3/library/sys.html#sys.executable). A different interpreter earlier on PATH does not change the interpreter already running the audit. It permits only the expected command, name, group and version argument. Invalid manifests fail before any probe runs. Each version subprocess has an eight-second timeout. This is a per-command limit, so the audit can take longer than eight seconds.

The audit recognizes common version banners and checks major and minor versions for Python (3.9+) and the engines (1.5+). It does not verify binary authenticity, exact release pins, prerelease eligibility, provider compatibility or production authorization. Review those separately. Missing optional tools or an unavailable alternate engine produce WARN. A failed requirement produces FAIL and exit 1. Check the audit status before running unit tests.

On native Windows with the Python launcher, use `py -3` in place of `python3` for both commands. Run the audit inside WSL separately if that is where you will work.

```bash
python3 validate_toolchain.py workstation-manifest.json
python3 -m unittest -v test_validate_toolchain.py
```
Use `python3 -m venv .venv` and `source .venv/bin/activate` for optional Python dependencies; do not install packages globally on managed Python environments. No third-party Python packages are required for this lab.

## 9. Lab C — Failure injection and recovery
1. **Missing optional tool.** Run `python3 -m unittest -v test_validate_toolchain.AuditTests.test_availability`. It simulates all 64 availability combinations, including missing VS Code with healthy required tools. Expect a warning in that case and a passing unit test.
2. **Missing engine.** The same test verifies that neither engine being available fails the audit. For a separate manifest error, set `iac_engines` to an empty list in a disposable copy and audit that copy. Expect exit 1 before execution. Leave the original intact.
3. **Wrong PATH:** inspect `command -v terraform` and `echo "$PATH"` (PowerShell: `$env:PATH`); repair your shell profile or install location, not a system-wide unsafe symlink.
4. **Provider download failure:** test proxy, DNS, TLS certificates and vendor registry access; do not disable TLS verification.
5. **WSL2 unavailable:** inspect Windows feature status and virtualization settings; involve IT for managed hardware.
6. **Second plan differs:** check variable inputs, state directory, CLI version and files; do not apply blindly.

## 10. Production SRE / DBRE cases
**Case 1 — AWS EKS provisioning fails on one laptop:** Compare Terraform version, provider lockfile, AWS profile and OIDC role. Reproduce on a clean CI runner; do not patch production IAM to satisfy a local setup issue.

**Case 2 — Azure AKS CI succeeds but Windows shell fails:** Check WSL path, Azure CLI login context, subscription, proxy and CA certificates. Never embed a service principal secret in a `.tfvars` file.

**Case 3 — RDS plan unexpectedly replaces DB:** Stop. Confirm engine/provider versions, workspace and backend; inspect immutable fields and resource addresses. DBRE must approve migration and tested PITR/restore before any destructive action.

**Case 4 — Elasticsearch storage configuration drift:** A console hotfix changes IOPS. Capture metrics and incident decision, reconcile desired code through review; prevent automated reversal during incident mitigation.

**Case 5 — Git credentials leaked in logs:** Revoke token, rotate credentials, inspect audit events and scrub retained logs per incident policy. An author email identifies a contributor and may be private. An access token is a credential.

**Case 6 — Provider registry outage:** Preserve dependency lockfile, use an approved provider mirror and retry. A plugin cache alone may still require registry access; never bypass checksum verification.

## 11. Troubleshooting quick reference
| Symptom | Check | Safe remediation |
|---|---|---|
| `terraform: command not found` | `command -v terraform` | Install approved binary, fix PATH |
| `tofu: command not found` | `command -v tofu` | Install OpenTofu or use Terraform |
| `code .` fails in WSL | VS Code WSL integration | Open VS Code, install Remote WSL |
| `wsl --install` blocked | Windows features/IT policy | Request admin/virtualization enablement |
| `terraform init` TLS failure | CA, proxy, DNS | Install trusted CA / approved proxy |
| `terraform validate` fails | Syntax, CLI version | `fmt`, inspect error, fix config |
| `terraform plan` exits 2 | Changes detected | Review plan; not a failure |
| Python audit fails | PATH or missing required engine | Inspect FAIL output, reinstall safely |
| Git unsafe repository warning | File ownership | Fix ownership; don't blanket trust directories |
| State lock | Another active run | Coordinate before any unlock |

## 12. Operational runbooks
**New workstation:** verify OS/architecture → install WSL2 if needed → install approved tools → validate PATH and versions → clone repo → run audit/tests → run no-cloud smoke test → destroy → record versions.

**Broken toolchain:** capture `--version` and OS details without secrets → compare approved manifest and CI image → inspect PATH/proxy/CA → reinstall verified tool → rerun tests → document change.

**Credential exposure:** revoke and rotate → audit activity → update secret store → validate least privilege → document RCA/COA.

**Unsafe infrastructure plan:** stop pipeline → confirm correct account/workspace/state → compare plan to intended ticket → involve resource owner/DBRE → regenerate approved plan.

## 13. Acceptance and evidence
- [ ] Windows WSL2 or native Linux environment verified
- [ ] Git and Python installed and versions recorded
- [ ] Terraform or OpenTofu installed and version recorded
- [ ] VS Code/Remote WSL tested if used
- [ ] Workstation audit passes; optional WARNs documented
- [ ] Unit tests pass
- [ ] Terraform/OpenTofu init, validate, apply, no-change plan and destroy complete
- [ ] No credentials, state or plan artifacts committed
- [ ] Screenshot/log of versions and sanitized test outputs retained locally

Publication of this chapter does **not** imply its labs have been executed on the learner's workstation.

## 14. Knowledge check
Why prefer short-lived credentials? What is the difference between CLI, provider and module versions? Why protect the dependency lockfile? Why must production plans run under approved CI identity? What does plan exit 2 mean? Why is WSL2 useful for Ansible? Why are saved plans sensitive? What evidence is needed before an SRE change?

### Further official references

- [Saved plans](https://developer.hashicorp.com/terraform/cli/commands/apply)
- [Plan exit codes](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Python subprocess timeouts](https://docs.python.org/3/library/subprocess.html)
- [WSL file placement](https://learn.microsoft.com/en-us/windows/wsl/filesystems)
- [Provider dependency lock file](https://developer.hashicorp.com/terraform/language/files/dependency-lock)

> **Operational check.** With detailed exit codes, Terraform plan returns 2 for a successful plan with changes. Treat 1 as failure. [Plan exit codes](https://developer.hashicorp.com/terraform/cli/commands/plan).

[← 005](005-enterprise-iac-architecture-operating-models-governance.md) · [Part 02](../README.md#part-02) · [Contents](../README.md) · [Lab 006](../labs/chapter-006/) · [007 →](007-iac-repository-structure-environment-isolation-workspace-standards.md)
