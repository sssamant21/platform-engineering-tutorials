# Chapter 009 — Provider Installation, Plugin Caching, Registries and Network Troubleshooting

[← 008](008-terraform-opentofu-version-management-provider-lockfiles-reproducible-toolchains.md) · [Part 02](../README.md#part-02) · [Contents](../README.md) · [Lab 009](../labs/chapter-009/) · [010 →](010-iac-development-tooling-ci-preflight-environment-readiness-capstone.md)

**Part 02 — Development Environment and Tooling** · **Audience:** SRE/DBRE, DevOps, Platform Engineering · **Level:** Intermediate/Advanced · **Local cost:** $0

## Outcomes
Understand how Terraform/OpenTofu resolve providers, authenticate to registries, verify checksums, and install plugins; configure safe plugin caches and approved filesystem/network mirrors; troubleshoot TLS, DNS, proxies, registry outages and architecture mismatch; execute reproducible labs and automated policy tests.

## 1. Provider installation architecture
```text
Git root module + required_providers + .terraform.lock.hcl
                     |
               terraform init
                     |
         provider source resolution
                     |
         registry discovery / mirror rules
                     |
        version constraint + lock selection
                     |
        checksum / platform verification
                     |
     per-working-directory .terraform/ plugins
                     |
              plan / apply runtime
```
A provider **source address** (e.g. `registry.terraform.io/hashicorp/random`) identifies the registry host, namespace and provider type; a **version constraint** expresses allowed versions; `.terraform.lock.hcl` records selected versions and checksums. Terraform/OpenTofu CLI versions and reusable module revisions are managed separately. Never manually fabricate lockfile hashes.

### Three installation locations
1. **Working directory:** `.terraform/` is transient installation metadata, excluded from Git.
2. **Shared plugin cache:** `TF_PLUGIN_CACHE_DIR` can reduce repeated downloads; directory must exist and be writable. Cache is not an authoritative lockfile or secure provider mirror.
3. **Provider installation mirror:** explicit `provider_installation` configuration in CLI configuration can restrict installation to a controlled filesystem or network mirror. Trust and checksum verification remain essential.

Keep the cache and filesystem mirror in separate directories. Terraform does not guarantee concurrent cache safety. OpenTofu documents best-effort locking that depends on the platform and filesystem. Use per-job caches on concurrent runners unless the setup is independently verified.

**Critical:** do not share a writable plugin cache between untrusted users or concurrently write to the same cache without validated locking behavior. Provider installation settings belong in the CLI configuration, not in `main.tf`.

## 2. Registry and trust boundaries
Provider discovery normally contacts the public or configured registry to discover available versions and package metadata. Enterprises may use approved mirrors, internal registries, proxy allowlists and artifact attestations. Ensure the correct registry hostname, provider namespace, platform package and checksum. A provider binary is executable code: malicious or tampered packages can compromise the runner and cloud credentials.

### Registry identity and authentication

Terraform expands `hashicorp/random` to `registry.terraform.io/hashicorp/random`. OpenTofu defaults to `registry.opentofu.org`. Installation filters match the resolved address. The Terraform mirror rule below will not cover an OpenTofu address with a different hostname. Choose one engine per clean working directory and review its effective source addresses before use.

For a private registry, configure the approved credential helper or host-specific credentials for that registry in the selected CLI environment. Restrict credentials to the intended host and runner. Cloud provider authentication is a separate operation. A TLS handshake alone cannot establish registry authorization.

### Provider version selection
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
This is a **networked optional example**. `terraform init` downloads `hashicorp/random` and writes `.terraform.lock.hcl`. Subsequent `terraform init -lockfile=readonly` should reuse approved selections; `terraform init -upgrade` may select a newer allowed version and requires review. The exact provider version available changes over time.

## 3. Environment setup
Use approved Terraform or OpenTofu, Python 3.9+, Git, and optional curl/openssl. Use a fresh shell and a private cache with no concurrent writers. Close the shell after the exercise. Start each lab from the repository root unless specified. Linux/WSL2 commands follow.
```bash
terraform version
python3 --version
git --version
cache_dir=$(mktemp -d) && export TF_PLUGIN_CACHE_DIR="$cache_dir"
```
For PowerShell:
```powershell
$cache = Join-Path ([System.IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $cache -ErrorAction Stop | Out-Null
$env:TF_PLUGIN_CACHE_DIR = $cache
terraform version
```
The following registry and mirror commands target Terraform. For OpenTofu, verify the [installation settings](https://opentofu.org/docs/cli/config/config-file/) and the resolved provider source before adapting them. An exclusion matching `registry.terraform.io/hashicorp/*` does not cover `registry.opentofu.org/hashicorp/*`. Update both the mirror include and direct exclusion together and repeat the missing-package test in a separate directory. Avoid exposing proxy passwords or registry tokens in terminal transcripts. CLI configuration locations differ by tool and OS; consult vendor documentation.

## 4. Lab A — Offline built-in provider smoke test
The supplied `labs/chapter-009/offline/main.tf` uses built-in `terraform_data`; no external provider is downloaded. It verifies CLI initialization and state lifecycle but **does not validate registry or plugin-cache downloads**.
```bash
cd infrastructure-as-code/labs/chapter-009/offline
terraform init
terraform fmt -check
terraform validate
terraform plan -out=offline.tfplan
terraform show -no-color offline.tfplan
```

Confirm only `terraform_data.offline` will be created. Stop if anything else is planned. A saved plan executes without another confirmation. After review, run these commands with the synthetic lab data.

```bash
terraform apply offline.tfplan
terraform output -json
terraform plan -detailed-exitcode
```

Check `echo $?` or PowerShell `$LASTEXITCODE` immediately. Expect 0, investigate 2 for changes or 1 for an error. Approve only the single lab resource during cleanup.

```bash
terraform destroy
terraform state list
```
Expected: one local resource, no changes on second plan (exit 0), and empty state list after destroy. Remove the saved plan. For OpenTofu, substitute `tofu` in Lab A. Labs B and C use Terraform-specific examples.

## 5. Lab B — Online provider download and plugin cache
Use an approved connected Terraform environment for the following commands. The default `providers lock` command queries origin registries even when installation uses a mirror. If origin access is forbidden, use the disconnected workflow below. Adjust the target platforms for your runners.
```bash
cd infrastructure-as-code/labs/chapter-009/online
terraform init
terraform providers
terraform providers lock -platform=linux_amd64 -platform=windows_amd64
```

Inspect the selected source, version, signer and package hashes. Review the new file directly if Git has not tracked it yet. Stop if trust cannot be established.

```bash
terraform init -lockfile=readonly
terraform validate
terraform plan
```
The `online/main.tf` uses `hashicorp/random` and a `random_pet` resource, with no cloud credentials. Observe `.terraform.lock.hcl` and the cache directory. Commit the reviewed lockfile for this root if you choose to track the online lab; never commit `.terraform/`, `*.tfstate`, or plan files. Expect a proposed create for `random_pet.demo`. This exercise ends at plan. No resource was applied, so there is nothing to destroy.

**Disconnected workflow.** Have an approved connected build prepare the reviewed lockfile and mirror packages for each target platform. Transfer them through a controlled channel and use the mirror configuration in Lab C with readonly initialization. For mirror-only providers, `terraform providers lock -fs-mirror=/approved/path` or `-net-mirror=https://mirror.example.invalid/providers/` can record mirror-supplied hashes. Replace placeholders with approved locations. Such hashes do not establish upstream publisher identity. Verify provenance independently.

**Cache validation:** copy only `main.tf` and the reviewed lockfile into a fresh directory. Keep the same cache setting and run `terraform init -lockfile=readonly`. Inspect the installation messages for actual reuse. For example, Terraform 1.12.2 reports `from the shared cache directory` when it reuses the cached provider in a fresh root. A message about a previously installed provider in the same working directory only demonstrates local reuse. Timing alone is inconclusive because cache hits depend on the selected version, architecture, platform and mirror configuration. Do not claim a cache hit solely because `TF_PLUGIN_CACHE_DIR` is set.

## 6. Lab C — Filesystem mirror configuration (advanced)
The example `terraformrc.example` illustrates provider installation routing. **Do not enable it until the mirror contains legitimate, checksum-verified packages for the intended platform.** Copy it to a disposable CLI configuration and adjust the absolute mirror path. `direct { exclude = [...] }` is used to prevent fallback for mirrored providers; test in a nonproduction environment. The example still allows direct access for other namespaces. In a mirror-only environment, omit the direct block entirely and explicitly include every approved source. Test a missing package using a fresh working directory, an empty private cache and a disposable empty mirror. Expect initialization to fail for the covered source. Never empty a shared mirror.

```hcl
provider_installation {
  filesystem_mirror {
    path    = "/opt/company/terraform-providers"
    include = ["registry.terraform.io/hashicorp/*"]
  }
  direct {
    exclude = ["registry.terraform.io/hashicorp/*"]
  }
}
```
On Linux, use `TF_CLI_CONFIG_FILE` to point to the reviewed configuration. On Windows, adapt paths to Windows syntax. Provider mirror directory structure must follow the vendor's documented packed/unpacked layout; copying an arbitrary binary into a directory is insufficient. Use `terraform providers mirror <directory>` from an online, approved environment to create a proper mirror for configured providers.

For example, from the approved online root use `terraform providers mirror -platform=linux_amd64 -platform=windows_amd64 /approved/staging-mirror` with a new writable destination separate from the cache. Review artifacts before publishing. In a fresh copy of the root containing only the configuration and reviewed lockfile, run `TF_CLI_CONFIG_FILE=/absolute/path/lab.tfrc terraform init -lockfile=readonly` in Bash with the reviewed configuration. Confirm the expected provider origin address and version.

For a network mirror, replace the filesystem block with the following alternative and retain the same direct exclusions. The URL must use HTTPS and end in a slash. The address below is a placeholder. A network mirror must implement the provider network mirror protocol.

```hcl
network_mirror {
  url     = "https://mirror.example.invalid/providers/"
  include = ["registry.terraform.io/hashicorp/*"]
}
```

## 7. Lab D — Automated registry policy and tests
`registry-policy.json` is a fictional policy inventory. `validate_registry.py` validates source addresses, explicit version constraints, lockfile requirement, checksum verification, allowed registries, and cache/mirror trust rules. It is a **teaching validator**, not a real binary attestation or Terraform lockfile parser.
```bash
cd infrastructure-as-code/labs/chapter-009
python3 validate_registry.py registry-policy.json
python3 -m unittest -v test_validate_registry.py
```
Expect PASS and all tests passing. This inventory is independent of the online root. It includes an additional AWS example. The lab accepts lowercase DNS registry names, lowercase hyphenated namespace and type segments, and a small version subset such as `~> 3.6`, `~> 3.6.0` or `= 3.6.1`. These are exercise conventions. Approval flags must be JSON booleans. A passing document cannot prove that an actual provider, mirror or lockfile is trusted. Protect the allowlist independently in CI. Negative drills: duplicate provider source, set `verify_checksums=false`, enable an untrusted mirror, or remove `lockfile_committed`; each must fail with exit 1. Run negative drills on copies, not the committed policy.

## 8. Lab E — Read-only network diagnostics
From `infrastructure-as-code/labs/chapter-009`, run the offline tests first. They simulate network outcomes without contacting a registry.

```bash
python3 -m unittest -v test_network_diagnostics.py
```

Only on an approved network, run the optional direct test against an authorized DNS hostname. The helper accepts multi-label ASCII hostnames without a scheme, port or path.
```bash
python3 network_diagnostics.py registry.terraform.io
```
The helper resolves DNS and attempts a TLS connection on port 443, reporting protocol/certificate status without transmitting credentials. It does not install providers or bypass TLS verification. The five-second socket timeout does not bound DNS lookup or the full run. This direct socket test does not exercise HTTP proxy settings, registry discovery, authentication or package downloads. Corporate proxies can prevent direct TLS checks; report the limitation rather than disabling validation. Network results are environment-dependent and may fail in an offline lab.

## 9. Production SRE/DBRE scenarios
**A — AWS EKS pipeline blocked by registry outage:** A warm cache alone does not guarantee initialization during an outage. The installer can still need metadata from a configured source. Use an approved mirror; do not bypass checksum verification.

**B — Azure AKS WSL vs Windows mismatch:** Provider package downloaded for Windows cannot run inside Linux WSL2. Verify `terraform version`, `uname -m`, platform checksums and CLI path.

**C — RDS provider upgrade proposes replacement:** Freeze production apply. Review provider diff, state schema, backup/PITR and DBRE-approved migration/rollback plan. A successful `init` does not imply safe `apply`.

**D — Elasticsearch storage incident:** A provider update changes disk configuration behavior while manual emergency IOPS adjustments exist. Preserve incident mitigation and reconcile code only after SLO recovery.

**E — CI proxy intercepts TLS:** Investigate corporate CA trust, proxy variables, DNS and allowlists. Install organization-approved CA; never use insecure TLS flags or ignore checksum mismatch.

**F — Poisoned shared plugin cache:** Quarantine cache, revoke affected runner credentials if compromise is suspected, rebuild from verified artifacts and audit supply-chain exposure.

**G — Multi-cloud DR with disconnected network:** Test offline mirror, state/backend access, provider packages, credentials and encryption keys before declaring DR readiness.

## 10. Troubleshooting decision table
| Error | Likely cause | Safe response |
|---|---|---|
| Failed to query provider packages | DNS/proxy/registry outage | Verify DNS/TLS and approved mirror |
| x509 certificate signed by unknown authority | Missing corporate CA or interception | Install trusted CA; no insecure bypass |
| Provider checksum mismatch | Corruption/platform/tampering | Stop, quarantine, verify hashes |
| No available releases match constraints | Overly narrow constraint or lock | Review constraint and upgrade plan |
| Failed to install provider | Cache permission/disk | Fix ownership/capacity; retry |
| Provider binary exec format error | Wrong OS/CPU architecture | Download correct platform package |
| `-lockfile=readonly` fails | Lockfile out of sync | Controlled regeneration and PR |
| Mirror provider not found | Wrong layout or absent version | Rebuild mirror using approved command |
| Proxy timeout | Routing/firewall/proxy | Check approved proxy and allowlists |
| Unexpected resource replacement | Provider schema or config drift | Stop, owner/DBRE review |

## 11. Operational runbooks
**New provider onboarding:** approve source/publisher → define version constraint → initialize in sandbox → review lockfile and checksums → test supported platforms → register mirror/cache → run security review → stage rollout → approve prod.

**Registry outage:** confirm incident scope → check DNS/proxy/TLS → assess cache/mirror availability → preserve lockfile → use verified mirror → record recovery evidence → do not force upgrade.

**Checksum/security incident:** halt CI applies → quarantine package/cache → validate upstream signatures/checksums → rotate exposed credentials as needed → rebuild runners → document RCA/COA.

**Unexpected plan after provider update:** compare CLI/provider/module versions and backend identity → inspect lockfile diff → confirm state integrity → assess destructive actions → replan under approval.

## 12. Security and FinOps
Pin versions and immutable CI images, commit reviewed lockfiles, isolate cache write permissions, verify checksums, maintain approved mirrors, monitor registry dependencies, and retain audit logs. A mirror improves availability but adds storage, patching and provenance responsibilities. Never log tokens, proxy credentials or sensitive plan/state data.

## 13. Acceptance
- [ ] Offline `terraform_data` lab validates and cleans up
- [ ] Online provider lab installs verified package and generates real lockfile
- [ ] Readonly lockfile initialization succeeds
- [ ] Cache/mirror behavior tested without weakening trust
- [ ] Python registry policy tests pass; negative cases fail closed
- [ ] DNS/TLS diagnostics run or offline limitation documented
- [ ] No credentials, plan, state or `.terraform/` committed
- [ ] SRE owner and incident recovery procedure identified

## 14. Knowledge check
What is the difference between a plugin cache and mirror? Does `.terraform.lock.hcl` pin CLI version? What does `init -upgrade` change? Why do platform checksums matter? What should happen when a mirror lacks a package? How do you diagnose TLS interception safely? Why is an RDS replacement risk independent of successful provider installation?

### Official references

- [Terraform CLI installation settings](https://developer.hashicorp.com/terraform/cli/config/config-file)
- [Provider locking](https://developer.hashicorp.com/terraform/cli/commands/providers/lock)
- [Building provider mirrors](https://developer.hashicorp.com/terraform/cli/commands/providers/mirror)
- [Terraform initialization](https://developer.hashicorp.com/terraform/cli/commands/init)
- [Dependency lockfile](https://developer.hashicorp.com/terraform/language/files/dependency-lock)
- [Saved plan execution](https://developer.hashicorp.com/terraform/cli/commands/apply)
- [Network mirror protocol](https://developer.hashicorp.com/terraform/internals/provider-network-mirror-protocol)
- [OpenTofu CLI settings](https://opentofu.org/docs/cli/config/config-file/)
- [OpenTofu provider addresses](https://opentofu.org/docs/language/providers/requirements/)
- [Python TLS verification](https://docs.python.org/3/library/ssl.html)

> **Operational check.** Keep the plugin cache separate from the filesystem mirror directory. [Terraform CLI installation settings](https://developer.hashicorp.com/terraform/cli/config/config-file).

[← 008](008-terraform-opentofu-version-management-provider-lockfiles-reproducible-toolchains.md) · [Part 02](../README.md#part-02) · [Contents](../README.md) · [Lab 009](../labs/chapter-009/) · [010 →](010-iac-development-tooling-ci-preflight-environment-readiness-capstone.md)
