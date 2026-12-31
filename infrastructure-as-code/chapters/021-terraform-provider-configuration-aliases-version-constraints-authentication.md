# Chapter 021 — Terraform Provider Configuration, Aliases, Version Constraints and Authentication

[← 020](020-terraform-variables-expressions-defensive-configuration-production-capstone.md) · [Part 05](../README.md#part-05) · [Contents](../README.md) · [Lab 021](../labs/chapter-021/) · [022 →](022-terraform-provider-dependencies-implicit-explicit-resource-graphs-lifecycle-ordering.md)

**Part 05 — Providers and Dependencies** · **Audience:** SRE, DBRE, DevOps, Platform Engineering · **Core lab:** offline and no cloud credentials · **Status:** [See course evidence](../STATUS.md).

## Objectives

Explain Terraform Core versus provider plugins, source addresses and dependency resolution; distinguish required_providers from provider configurations; understand constraints and lock files; use aliases and explicit module provider wiring; implement least-privilege short-lived authentication; inspect a plan for destructive changes; and troubleshoot multi-account/region identity failures safely.

## 1. Provider architecture and execution lifecycle

~~~text
Git revision + root module + child modules
                  |
   terraform.required_providers
                  |
   terraform init -> dependency solver
                  |
 .terraform.lock.hcl + provider plugin verification
                  |
 provider configurations / aliases
                  |
 cloud identity / workload federation
                  |
 plan (refresh + diff) -> review -> apply
                  |
 cloud APIs / remote state / observability
~~~

Terraform Core evaluates HCL, constructs a dependency graph and orchestrates operations. External providers are separate plugins that implement resource and data-source schemas and CRUD/read behavior. A provider source address identifies a plugin (for example hashicorp/aws), while a provider configuration selects settings such as region, endpoint and credentials. Multiple aliases reference distinct configurations of the **same** provider source. The built-in Terraform provider ships with the CLI. All modules in one configuration must agree on a single version for each external provider source. Each module declares its own local name and source. Changing an alias cannot resolve incompatible constraints.

Provider configuration is typically declared in the root module; child modules declare requirements and receive provider instances via inheritance or explicit module providers maps. **Do not put credentials in provider blocks or Terraform variable files.** Provider configuration values and generated plans can be sensitive.

## 2. Provider source, versions and lock file

~~~hcl
terraform {
  required_version = ">= 1.5.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = "us-east-1"
}
~~~

This example uses an illustrative AWS 5.x range. It does not recommend a particular release for deployment. Terraform interprets the two-part source as `registry.terraform.io/hashicorp/aws`. The CLI constraint is independent of the provider constraint. A version floor does not pin the executable. Record the exact tested CLI build separately.

| Constraint | Eligible stable versions |
|---|---|
| `= 5.1.0` | Only 5.1.0 |
| `>= 5.0` | 5.0.0 and later, including later majors |
| `~> 5.0` | At least 5.0.0 and below 6.0.0 |
| `~> 5.0.0` | At least 5.0.0 and below 5.1.0 |

Reusable modules generally specify the minimum version supporting their features. The root constrains upgrades. Commit the root `.terraform.lock.hcl` to record external provider selections and checksums. It does not pin remote module versions or the CLI. Normal init reuses compatible locked selections. If a new constraint excludes a locked version, review the conflict before using `init -upgrade`. Deleting the lock discards evidence of the previous selection.

## 3. Aliases, default configuration and module wiring

Read the module map from left to right. In `aws.dr = aws.dr`, the left side is the name declared by the child and the right side selects the parent configuration. If every root provider block has an alias, an unqualified resource can select an implied empty default. Check each region and allowed account on the configuration the resource actually selects.

The following files form a separate illustration. Start a new project for them. Do not combine the repeated requirements with Section 2. The root configures the default provider and one alias for a single AWS account in two regions. Both use the same external credential chain.

Root file `main.tf`

~~~hcl
# Root module only. This illustration uses one account and two regions.
terraform {
  required_version = ">= 1.5.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

variable "approved_account_id" {
  type     = string
  nullable = false
  validation {
    condition     = can(regex("^[0-9]{12}$", var.approved_account_id))
    error_message = "Supply the reviewed 12-digit AWS account ID."
  }
}

provider "aws" {
  region              = "us-east-1"
  allowed_account_ids = [var.approved_account_id]
}

provider "aws" {
  alias               = "dr"
  region              = "us-west-2"
  allowed_account_ids = [var.approved_account_id]
}

module "replica" {
  source = "./modules/replica"
  providers = {
    aws    = aws
    aws.dr = aws.dr
  }
}
~~~

Child file `modules/replica/main.tf`

~~~hcl
# Child module only. Place in modules/replica/main.tf in an isolated project.
terraform {
  required_providers {
    aws = {
      source                = "hashicorp/aws"
      version               = ">= 5.0"
      configuration_aliases = [aws.dr]
    }
  }
}

data "aws_caller_identity" "primary" {
  provider = aws
}

data "aws_caller_identity" "dr" {
  provider = aws.dr
}

output "caller_arns" {
  value = {
    primary = data.aws_caller_identity.primary.arn
    dr      = data.aws_caller_identity.dr.arn
  }
  sensitive = true
}
~~~

In the providers map the left side names a child configuration and the right side selects a root configuration. The child declares its source and alias but does not configure credentials. The unaliased default can be inherited when no explicit mapping is supplied. Aliases must be passed explicitly. If all root configurations use aliases, Terraform implies an empty default. A resource missing a provider selection may fail or use unintended environment settings.

Provider references in Terraform are static. Keep provider configurations available while state still refers to them, including during destruction. Legacy child modules with their own provider configurations cannot be used with module-level count, for_each or depends_on. The caller identity reads illustrate selection. No replication or failover is configured.

## 4. Authentication and least privilege

**AWS:** Prefer IAM roles, OIDC federation, AWS SSO/Identity Center or workload identity. Use `aws sts get-caller-identity` to check the CLI caller. Terraform can assume another role or select a different profile. Compare each provider's effective account and ARN to the approved identity. The account allowlist checks only the account. Supply it from independently reviewed configuration. Matching ARN values across both regions can be correct. Avoid hardcoded access keys, committed profiles or long-lived CI credentials.

**Azure:** Prefer managed identity or workload identity federation. Verify tenant, subscription and RBAC scope; isolate provider and backend authentication. A successful az login is not proof that Terraform is targeting the intended subscription.

**GCP:** Prefer Workload Identity Federation and scoped service accounts. Verify project, impersonated identity and permissions. Avoid service-account JSON keys in repositories or CI variables.

**Kubernetes/Helm:** Prefer short-lived workload identity and bounded kubeconfig contexts. Verify API endpoint, trusted CA, context, user, namespace and effective RBAC permissions; avoid insecure token output.

**Snowflake:** Prefer supported key-pair or federated/service principal patterns as appropriate for the provider and organization; use least-privilege roles and avoid plaintext private keys in state, plans or CI logs.

Backend credentials and provider credentials are distinct trust domains. Protect remote state with encryption, scoped access, locking where supported, audit trails and retention. Secret values may still enter state even if marked sensitive.

## 5. Dependency lock and supply-chain controls

Pin a reviewed Terraform/OpenTofu version, provider source and acceptable version range; commit lock file. Use terraform providers to inspect dependency requirements and terraform providers lock for intended platforms when required. Review the publisher and signing key on first installation. A checksum match on later runs establishes consistency with the recorded artifact. A mirror may supply only platform-specific checksums. For example, in a separate external-provider project, run `terraform providers lock -platform=linux_amd64 -platform=windows_amd64` and review the signer and file changes before committing. In restricted networks, use a controlled provider mirror and document its trust boundary.

Review provider changelogs for schema changes, default changes, deprecated arguments, replacement behavior, API permissions and region support. Maintain an approved upgrade matrix for prod/staging.

## 6. Offline lab architecture and files

~~~text
labs/chapter-021/
  versions.tf
  variables.tf
  main.tf
  outputs.tf
  examples/aws-providers.tf.example
  examples/aws-child-module.tf.example
  examples/azure-auth.md
  examples/gcp-auth.md
  provider-policy.json
  provider-manifest-good.json
  provider-manifest-bad.json
  provider_policy.py
  test_provider_policy.py
  run-preflight.sh
  .gitignore
~~~

The runnable core uses only terraform_data (built into Terraform). The AWS example files are **illustrative** and deliberately use .example extensions so offline init does not download a cloud provider. No cloud credentials, account or charges required. Python 3.9+, Terraform >=1.5 or approved compatible OpenTofu, Bash/WSL2.

## 7. Lab A — Verify core and provider resolution

Run all lab commands in order in a disposable Bash session with fresh local state. The offline records contain fictional labels only. Do not enter tokens, real credentials or sensitive identifiers. The source string in the record is illustrative metadata. If using compatible OpenTofu, export IAC_CLI=tofu and substitute tofu throughout. Verify registry and lock selections independently.

~~~bash
set -euo pipefail
umask 077
cd infrastructure-as-code/labs/chapter-021
terraform version
bash run-preflight.sh
terraform init -input=false
terraform validate
terraform providers
terraform plan -input=false -out=chapter021.tfplan
terraform show -no-color chapter021.tfplan
~~~

Check the saved plan for exactly two creates, `terraform_data.identity_contract` and `terraform_data.audit`, with no updates, deletions or replacements. The audit references the first record's output, so its identity field may remain unknown until apply. Stop on an unexpected address or action. Terraform providers should report no external provider dependency. A saved plan applies without a second confirmation.

~~~bash
terraform apply chapter021.tfplan
terraform output -json
terraform state list
rc=0
terraform plan -input=false -detailed-exitcode || rc=$?
echo "plan exit=$rc"
[[ "$rc" == 0 ]] || exit 1
~~~

Expect two addresses and exit 0. Exit 1 means failure and exit 2 means proposed changes. The offline lab neither authenticates to AWS nor verifies the manifest against real cloud resources.

## 8. Lab B — Review aliased cloud configurations without applying

Read examples/aws-providers.tf.example and examples/aws-child-module.tf.example. Identify the unaliased default and the dr alias, required_providers, child configuration_aliases and the module providers map. Verify that authentication is delegated to the environment and no credential is embedded. Explain why AWS account verification is required **in addition to** the region argument.

The .example files are excluded from the offline CLI checks. For a separately authorized AWS exercise, create the layout in Section 3 using the two files. Use a clean directory and separate state. Review the source and version, install dependencies, validate the module and configure short-lived credentials before planning. Even a plan can issue cloud API calls. The Azure and GCP files are checklists only. No cloud apply is part of this lab.

## 9. Lab C — Manifest policy and negative tests

The JSON manifest describes only the fictional AWS production example. The offline Terraform records are a separate dev exercise. In the manifest, a null alias stands for the default configuration. The dr entry represents the explicitly aliased provider. Both use the same symbolic identity reference. This label does not configure OIDC.

~~~bash
python3 provider_policy.py provider-manifest-good.json provider-policy.json
rc=0
python3 provider_policy.py provider-manifest-bad.json provider-policy.json || rc=$?
[[ "$rc" == 1 ]] || exit 1
python3 -m unittest -v test_provider_policy.py
bash run-preflight.sh --policy-only
~~~

Exit 0 indicates a matching manifest, 1 a policy denial and 2 a file, decoding or usage error. An unreadable negative fixture must fail preflight. The full preflight also requires the selected CLI. The policy-only option runs the Python checks alone.

The checker enforces the exact source, constraint text, regions, alias pair and identity label of this exercise. The reviewed baseline in code prevents an edited JSON policy from silently changing the exercise. The checker rejects unexpected fields and duplicate JSON keys. It cannot find every secret embedded in a permitted value, resolve versions, verify ticket approval, parse HCL or authenticate a principal. Other providers and environments need separately designed review criteria.

## 10. Lab D — Lockfile and upgrade review

~~~bash
terraform providers
terraform init -lockfile=readonly -input=false
git diff -- .terraform.lock.hcl
git status --short -- .terraform.lock.hcl
~~~

The offline lab has no external providers and may not produce a lock file; a no-op diff is expected. For real provider dependencies, capture current selected versions and checksums, propose an upgrade in a dedicated branch, run init -upgrade only there, review the lockfile diff, run tests, inspect plan for replacements, and assess rollback before applying. Restoring code and the lock file can reverse a proposed selection before apply. After apply, older providers may be unable to read upgraded state or reverse API changes. Preserve a protected state snapshot and confirm compatibility before attempting a downgrade. Prefer a tested forward fix when necessary.

## 11. Lab E — Cleanup

~~~bash
terraform plan -destroy -input=false -out=cleanup.tfplan
terraform show -no-color cleanup.tfplan
~~~

Confirm only the two disposable records will be removed before continuing.

~~~bash
terraform apply cleanup.tfplan
terraform state list
rm -f chapter021.tfplan cleanup.tfplan
git status --short
~~~

Do not commit state, saved plans, .terraform, tokens, credentials or cloud CLI profiles.

## 12. Production SRE/DBRE scenarios

**RDS/Aurora:** Distinguish primary and DR AWS provider aliases; verify account, region, snapshot replication and KMS keys. Aliasing alone does not implement failover.

**PostgreSQL:** Verify RDS provider identity and subnet/region before parameter-group, storage or instance replacements; require backup and PITR evidence.

**Elasticsearch/OpenSearch:** Use distinct AWS/Azure provider configurations for each cluster; confirm storage tiers, encryption, node replacement and access policy.

**EKS:** Separate cluster bootstrap, workload and Helm/Kubernetes identities; ensure kubeconfig targets the intended cluster.

**AKS:** Validate Azure tenant/subscription and provider alias mapping before changing node pools or identities.

**Redis:** Confirm account/region and provider-supported topology before failover or resizing; review connection effects.

**Snowflake:** Separate administrative and workload roles; verify account/organization identifiers and grants before modifying warehouses.

**Kafka/MSK:** Confirm VPC/account and broker AZs; avoid applying provider upgrades alongside production broker changes.

## 13. Troubleshooting matrix

| Symptom | Likely cause | Safe response |
|---|---|---|
| Provider not found | Incorrect source or mirror | Check required_providers and registry |
| Failed to query versions | Network, constraint conflict | Inspect constraints, proxy and mirror |
| Lockfile inconsistent | Dependency changed without init | Re-run reviewed init; commit lock diff |
| Missing provider alias | Child configuration_aliases/wiring | Declare and pass alias |
| Wrong region/account | Default provider or stale credentials | Verify caller identity before plan |
| AccessDenied/403 | Insufficient or wrong principal | Inspect least-privilege grants |
| Expired token | Short-lived auth session | Renew federation; never commit token |
| Wrong Azure subscription | CLI/default selection mismatch | Explicitly verify tenant/subscription |
| Wrong GCP project | Project/impersonation mismatch | Verify project and service account |
| Kubernetes forbidden | Context/RBAC mismatch | Check context, identity and namespace |
| Unexpected replacement | Provider schema/default upgrade | Stop, review changelog and plan |
| State lock conflict | Concurrent change | Coordinate; do not force-unlock blindly |

## 14. Production runbooks

**Provider onboarding:** validate source/publisher, provider version matrix, registry trust and plugin mirror -> configure root provider and aliases -> bind workload identity -> verify target account -> test staging -> review plan -> approve production.

**Provider upgrade:** freeze unrelated changes -> snapshot state/backend metadata -> update constraint and lock in branch -> inspect changelog -> validate/tests/plan -> identify replacements -> DBRE approval -> controlled rollout -> observe and use a tested recovery path.

**Wrong account or region:** stop apply immediately -> record current caller identity and backend -> assess unintended changes -> preserve evidence -> recover through approved plan, not manual blind state edits.

**Authentication outage:** identify provider versus backend credentials -> renew federated session -> verify permissions and identity -> retry a fresh plan; never paste tokens into logs.

**Production DR region:** verify separate credentials, KMS/CMK, backup copy, networking and replication health; conduct a restore drill. Alias selection is not a DR strategy.

## 15. Acceptance rubric

| Dimension | Points |
|---|---:|
| Provider architecture and source/version reasoning | 20 |
| Aliases and module provider wiring | 20 |
| Secure authentication and identity verification | 20 |
| Offline lab and deterministic plan | 15 |
| Policy/unit tests and negative drills | 15 |
| Runbooks, cleanup and audit evidence | 10 |

Pass at 85/100 with zero critical failures. Critical: applying to unverified account, committing secrets/state, unapproved production replacement, bypassing state lock, or trusting a fake manifest as proof of live identity. Record CLI versions, policy results, plan exit code, reviewed provider/lockfile diff and sanitized approval evidence.

## 16. Knowledge check

What is the difference between provider source and provider configuration? Does an alias choose a different plugin version? Why is the lock file committed? What happens when child modules require aliases? How do AWS provider and backend identities differ? How do you prove Azure subscription scope? Why is a Kubernetes context dangerous? When should init -upgrade be used? Why is the offline manifest only an educational policy? What evidence is required before an RDS provider upgrade?

> **Operational check.** Child modules declare their own provider requirements even when they inherit a provider configuration. [Providers in modules](https://developer.hashicorp.com/terraform/language/modules/develop/providers).

## References

- [Provider configuration](https://developer.hashicorp.com/terraform/language/block/provider)
- [Provider requirements](https://developer.hashicorp.com/terraform/language/providers/requirements)
- [Providers in modules](https://developer.hashicorp.com/terraform/language/modules/develop/providers)
- [Version constraints](https://developer.hashicorp.com/terraform/language/expressions/version-constraints)
- [Dependency lock file](https://developer.hashicorp.com/terraform/language/files/dependency-lock)
- [Platform checksums](https://developer.hashicorp.com/terraform/cli/commands/providers/lock)
- [Initialization](https://developer.hashicorp.com/terraform/cli/commands/init)
- [Planning](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Built-in terraform_data](https://developer.hashicorp.com/terraform/language/resources/terraform-data)
- [AWS STS identity](https://docs.aws.amazon.com/cli/latest/reference/sts/get-caller-identity.html)
- [Azure authentication](https://learn.microsoft.com/en-us/azure/developer/terraform/authenticate-to-azure)
- [Google Cloud ADC](https://docs.cloud.google.com/docs/authentication/provide-credentials-adc)
- [Kubernetes contexts](https://kubernetes.io/docs/concepts/configuration/organize-cluster-access-kubeconfig/)
- [Snowflake key-pair authentication](https://docs.snowflake.com/en/user-guide/key-pair-auth)
- [AWS provider 5.100 configuration](https://github.com/hashicorp/terraform-provider-aws/blob/v5.100.0/website/docs/index.html.markdown)
- [AWS caller identity data source](https://github.com/hashicorp/terraform-provider-aws/blob/v5.100.0/website/docs/d/caller_identity.html.markdown)

[← 020](020-terraform-variables-expressions-defensive-configuration-production-capstone.md) · [Part 05](../README.md#part-05) · [Contents](../README.md) · [Lab 021](../labs/chapter-021/) · [022 →](022-terraform-provider-dependencies-implicit-explicit-resource-graphs-lifecycle-ordering.md)
