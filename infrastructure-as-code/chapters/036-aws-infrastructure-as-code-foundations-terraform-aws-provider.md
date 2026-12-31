# Chapter 036 — AWS Infrastructure as Code Foundations and Terraform AWS Provider

[← 035](035-terraform-reusable-modules-production-engineering-capstone.md) · [Part 08](../README.md#part-08) · [Contents](../README.md) · [Lab 036](../labs/chapter-036/) · [037 →](037-aws-vpc-subnets-routing-network-security-terraform.md)

**Part 08 — AWS Infrastructure as Code · Chapter 036/120**  
**Audience:** Platform Engineering, SRE, DBRE, DevSecOps · **Prerequisites:** Chapters 001–035  
**Safety:** Offline lab by default. AWS examples are opt-in and may incur cost. Publication is not proof of live execution.

## 1. Mission and outcomes

Engineer a secure, repeatable AWS Terraform foundation. Understand AWS accounts, organizations, IAM roles, STS, regional boundaries, provider configuration and aliases, remote state, tagging, network and data-plane ownership, and safe plan/apply workflows. Build an offline contract lab, review a real-provider example without applying it, and enforce an automated AWS configuration policy.

## 2. Enterprise architecture

~~~text
Git repository + code owners + signed release
  -> CI OIDC federation -> AWS STS AssumeRoleWithWebIdentity (short-lived)
  -> Terraform root configuration
       |-- aws provider: primary region, allowed account, default tags
       |-- aws provider alias: DR region, same sandbox account
       |-- version-constrained modules: network, data, application
       |-- S3 remote state + versioning + encryption + lockfile
  -> Plan JSON + policy gate + approval + state lock
  -> VPC / subnets / routing / SG / KMS / RDS / EKS
  -> CloudTrail, Config, CloudWatch, cost allocation, DBRE/SRE SLO
~~~

AWS provider authentication is an **identity boundary**, not a guarantee of safe infrastructure. A successful Terraform plan does not validate production recovery, workload health or budget. Use separate accounts and identities for dev/staging/prod, and separate state keys and backends. Use organizational guardrails (SCPs, IAM permissions boundaries, session conditions) in addition to IaC policy.

## 3. AWS foundations

Use the two regional lookups as separate checks of the selected provider configurations. STS returns the caller identity. The region data sources check region selection. Neither result proves the role can change a resource or read the backend. Keep both optional sandbox command blocks in the same separate shell.

**Organizations/accounts:** separate security/logging, shared services and workload accounts. Treat account ID, partition and region as explicit deployment parameters; never rely on the default AWS profile in production. AWS commercial, GovCloud and China partitions differ.

**Regions/AZs:** regions isolate API endpoints and resources; AZ names can map to different physical zones across accounts. Compare AZ IDs when coordinating placement. A second provider alias does not replicate data or make an application multi-region.

**IAM/STS:** prefer CI OIDC federation and short-lived STS sessions. Require least privilege, trust-policy audience/subject restrictions, session audit and approved role chains. Do not embed AWS keys in HCL, environment files or CI logs. Use `aws sts get-caller-identity` to inspect the caller. The result identifies the account and principal. It cannot establish permissions, the provider region or backend identity.

**Networking:** VPC CIDR, public/private subnet placement, routes, NAT, security groups, VPC endpoints and DNS have availability, security and cost implications. Avoid public database access.

**DBRE/SRE:** RDS/Aurora backups and PITR, KMS key lifecycle, EKS node lifecycle, OpenSearch snapshots, ElastiCache persistence, MSK broker health, quotas and cloud costs require workload-specific verification.

## 4. Terraform AWS provider architecture

The separate sandbox example uses two provider configurations in one approved commercial AWS account. Both receive the same default tags. The following excerpt depends on the variables and locals in the full example.

~~~hcl
# Separate, read-only sandbox root for a commercial AWS account.
terraform {
  required_version = ">= 1.7.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  profile             = var.profile
  region              = "us-east-1"
  allowed_account_ids = [var.aws_account_id]
  default_tags {
    tags = local.tags
  }
}

provider "aws" {
  alias               = "dr"
  profile             = var.profile
  region              = "us-west-2"
  allowed_account_ids = [var.aws_account_id]
  default_tags {
    tags = local.tags
  }
}
~~~

The example targets AWS provider 5.x. This constraint excludes 6.x. Review the provider version and checksums selected in the root lock file before planning. Review upgrades separately. Default tags apply to supported resources and can be overridden. Check effective tags and exceptions such as Auto Scaling groups. Pass aliases explicitly to child modules. Neither an alias nor an account allowlist enforces the caller role or creates replication.

## 5. Authentication and account guardrails

For human access use a reviewed IAM Identity Center profile. For CI, exchange the OIDC token with STS using `AssumeRoleWithWebIdentity`. Restrict the trust policy to the intended issuer, audience and subject, including the approved repository and branch or environment. A subsequent role chain can use `AssumeRole`. Never use root credentials.

Lab C checks an assumed role by name and account in a dedicated profile session. The shell calls STS with explicit region arguments. The Terraform example separately reads caller and region data through both provider configurations. Set expected values from a trusted account inventory before login. Never derive them from the session being checked.

## 6. State, locking and disaster recovery

Use a separate protected S3 bucket or approved prefix per environment. Bootstrap it independently with versioning, encryption, Block Public Access, a TLS-only policy, audit logging and a tested restore path. Authenticate the backend separately. Provider account restrictions do not guard backend operations.

The offline configuration requires Terraform 1.7+. The separate S3 template requires Terraform 1.10+ for `use_lockfile = true`. DynamoDB locking is deprecated. Scope bucket listing to the required prefix. For the default workspace grant GetObject and PutObject on state and GetObject, PutObject and DeleteObject on the corresponding .tflock object. Review workspace-specific paths separately. For SSE-KMS verify key policy and scoped KMS permissions including Encrypt, Decrypt and GenerateDataKey. Replace all placeholders before initialization. Backend blocks cannot use ordinary input variables. Do not place credentials in backend arguments, plans or Git.

State recovery restores mappings. Test database recovery and regional failover independently.

## 7. Hands-on lab layout

~~~text
labs/chapter-036/
  versions.tf, variables.tf, main.tf, outputs.tf
  environments/dev.tfvars, environments/prod.tfvars
  examples/aws-provider.tf.example, examples/s3-backend.tf.example
  examples/aws-identity-preflight.sh.example
  aws-foundation-policy.json
  fixtures/foundation-safe.json, fixtures/foundation-unsafe.json
  fixtures/plan-safe.json, fixtures/plan-destructive.json
  aws_foundation_gate.py, test_aws_foundation_gate.py
  run-preflight.sh, .gitignore
~~~

The executable root uses only `terraform_data` resources. It models account, region, tags and workload controls without provisioning AWS resources.

## 8. Lab A — Offline Terraform foundations

Use one fresh Bash session starting at the repository root, with encrypted local storage and no Terraform overrides or AWS credentials. The account IDs below are fictional teaching values. They must never select a real deployment. Use the dev fixture only.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-036"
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
python3 "$lab/aws_foundation_gate.py" --initial-dev dev-plan.json
terraform show dev.tfplan
~~~

Inspect the saved plan and require three local creations, no AWS resources and the exact dev inputs. The initial-dev check covers JSON format 1.2, input values, addresses, provider and actions. Review actual attributes separately.

~~~bash
printf '%s\n' terraform_data.{aws_identity,region,workload}_contract > expected
terraform apply dev.tfplan
terraform state list | LC_ALL=C sort | diff - expected
terraform output
terraform plan -input=false -var-file=inputs.tfvars -detailed-exitcode
~~~

Require exit 0. Stop on 1 (error) or 2 (changes). Do not reuse this state for another environment.

## 9. Lab B — Positive and negative policy gates

~~~bash
bash "$lab/run-preflight.sh" --policy-only
~~~

Expect a synthetic production update to pass. Unsafe foundation metadata and destructive actions must be rejected independently. For full preflight, run the wrapper without the flag in a clean checkout. It also checks formatting, initializes the local root, validates and inspects a temporary initial dev plan. A missing CLI fails full preflight.

The policy binds three simulated environments to separate account IDs and checks regions, tags, state namespace and declared controls. A matching namespace cannot prove backend isolation. The synthetic plan allows a workload update and two no-ops. The exercise uses a strict three-replica minimum for prod. This is an example policy. RDS Multi-AZ DB instances and Multi-AZ DB clusters have different standby and read capabilities. Verify the actual service topology, replication and restore behavior.

## 10. Lab C — Optional sandbox inspection without apply

Skip this entire block for offline work. In a separate clean Bash session at the repository root, use AWS CLI v2 and a dedicated IAM Identity Center profile. Confirm the sandbox budget, expected 12-digit account and exact assumed role name independently. Review profile endpoints, credential sources and region support. Do not copy the backend template into this inspection root.

~~~bash
set -euo pipefail
umask 077
examples="$PWD/infrastructure-as-code/labs/chapter-036/examples"
: "${AWS_PROFILE:?set the approved sandbox profile}"
: "${EXPECTED_AWS_ACCOUNT_ID:?set the approved sandbox account}"
: "${EXPECTED_AWS_ROLE:?set the exact assumed role name}"
export AWS_PROFILE EXPECTED_AWS_ACCOUNT_ID EXPECTED_AWS_ROLE
aws sso login --profile "$AWS_PROFILE"
bash "$examples/aws-identity-preflight.sh.example"
sandbox=$(mktemp -d)
cd "$sandbox"
cp "$examples/aws-provider.tf.example" main.tf
terraform init -input=false
terraform providers
terraform validate
~~~

Review the selected provider and lock file. Continue only with the expected profile, account and role. Planning performs API reads. The data source postconditions check both provider instances.

~~~bash
bash "$examples/aws-identity-preflight.sh.example"
terraform plan -input=false -var="profile=$AWS_PROFILE" \
  -var="aws_account_id=$EXPECTED_AWS_ACCOUNT_ID" -var="expected_role=$EXPECTED_AWS_ROLE"
~~~

Stop on failed reads, mismatches or any managed resource action. Never apply this inspection root. End the temporary session under your access policy and dispose of restricted artifacts. Return to the offline session for cleanup.

## 11. Production SRE/DBRE scenarios

| Service | Terraform risks | Operational checks |
|---|---|---|
| RDS / Aurora / PostgreSQL | storage/engine replacement, KMS loss, subnet change | PITR, backups, Multi-AZ, replication lag, queries |
| OpenSearch | domain replacement, endpoint/security policy | snapshots, shard health, p99 latency |
| EKS | cluster/node replacement, IAM and CNI | PDBs, rollout, nodes, storage, API health |
| ElastiCache / Redis | subnet/replication changes | failover, persistence, client reconnect |
| MSK / Kafka | broker/network/ACL changes | ISR, lag, broker health |
| S3 | public access, lifecycle deletion, KMS policy | access audit, version recovery, cost |
| Cross-region DR | alias does not copy data | replication, RPO/RTO, failover tests |

## 12. Troubleshooting matrix

| Symptom | Root cause | Response |
|---|---|---|
| `NoCredentialProviders` / no valid credential sources | missing profile/OIDC role | verify identity and approved auth |
| `AccessDenied` | IAM/SCP/KMS policy | inspect denied API and principal, least-privilege fix |
| Account ID mismatch | wrong role/profile | stop; verify STS identity |
| Provider version conflict | incompatible constraints | inspect provider graph and lockfile |
| Region unsupported | wrong endpoint/partition | verify allowed regions and service support |
| S3 backend init failure | bucket, IAM, KMS, lockfile | validate backend separately |
| State lock contention | concurrent apply | wait; do not force unlock without incident approval |
| Unexpected replacement | immutable AWS argument | freeze, review plan and DBRE impact |
| RDS failover/lag | workload issue after apply | invoke DBRE service recovery runbook |
| High NAT/endpoint cost | architecture/capacity | inspect traffic, optimize with approval |

## 13. Production runbooks

**AWS onboarding:** create approved account and organizational policies → CI OIDC role → scoped permissions → CloudTrail/Config/CloudWatch → state bucket and KMS → tagging/budget → sandbox test.

**Pre-deployment:** verify STS caller and provider regions → validate source/lockfile → inspect backend key and lock → run tests/policy → protect saved plan → review sanitized summary and exact artifact → owner and DBRE approvals.

**Unexpected replacement:** freeze apply → preserve state version/plan securely → inspect change → verify RDS snapshots/PITR → plan reviewed migration or rollback.

**Credential compromise:** revoke sessions/trust, rotate impacted credentials, inspect CloudTrail, quarantine CI artifacts and notify security.

**Regional incident:** declare incident → verify data replication and backup freshness → invoke tested failover plan → validate data integrity, DNS, clients and RPO/RTO; Terraform alone does not restore data.

## 14. Acceptance rubric (100 points)

| Area | Points |
|---|---:|
| AWS account/IAM/region design | 20 |
| Terraform provider, alias and lockfile governance | 20 |
| State encryption, locking and separation | 15 |
| Automated positive/negative policy tests | 20 |
| SRE/DBRE operations and DR runbooks | 15 |
| Audit evidence, tagging and cost guardrails | 10 |

Pass >=85 and zero critical failures: wrong account, static secret exposure, unapproved destructive plan, missing state isolation, disabled production backup/encryption, unverified CI role or false DR claim.

## 15. Cleanup and review questions

In the original offline session confirm the dev workspace and inventory.

~~~bash
cd "$work/dev"
[[ $(terraform workspace show) == default ]]
terraform state list | LC_ALL=C sort | diff - expected
terraform plan -destroy -input=false -var-file=inputs.tfvars -out=cleanup.tfplan
terraform show cleanup.tfplan
~~~

Proceed only after confirming the three expected local deletions.

~~~bash
terraform apply cleanup.tfplan
terraform state list > remaining
[[ ! -s remaining ]]
cd "$lab"
~~~

Dispose of the private offline directory, including saved plans and state backups, under your storage policy.

Questions: What is an AWS account boundary? Why verify STS before apply? What does `allowed_account_ids` prevent? What does a provider alias *not* provide? Why can't backend configuration use input variables? What does the provider lockfile pin? What does S3 state restore not restore? Why is OIDC preferable to static CI keys? What is the DBRE acceptance gate for RDS? How do you distinguish an IaC plan from an operational recovery test?

> **Operational check.** GetCallerIdentity identifies the caller even without an explicit allow. It does not establish deployment permission. [STS caller identity](https://docs.aws.amazon.com/cli/latest/reference/sts/get-caller-identity.html).

## Official references

- [STS caller identity](https://docs.aws.amazon.com/cli/latest/reference/sts/get-caller-identity.html)
- [Web identity federation](https://docs.aws.amazon.com/STS/latest/APIReference/API_AssumeRoleWithWebIdentity.html)
- [CLI environment settings](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-envvars.html)
- [Availability Zone IDs](https://docs.aws.amazon.com/ram/latest/userguide/working-with-az-ids.html)
- [RDS Multi-AZ options](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZ.html)
- [S3 backend permissions](https://developer.hashicorp.com/terraform/language/backend/s3)
- [Provider alias configuration](https://developer.hashicorp.com/terraform/language/block/provider)
- [Dependency lock file](https://developer.hashicorp.com/terraform/language/files/dependency-lock)
- [Plan options](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Plan JSON](https://developer.hashicorp.com/terraform/internals/json-format)
- [AWS provider 5.x reference](https://github.com/hashicorp/terraform-provider-aws/blob/v5.100.0/website/docs/index.html.markdown)
- [OIDC trust policies](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_create_for-idp_oidc.html)
- [Terraform 1.10 release notes](https://github.com/hashicorp/terraform/blob/v1.10.0/CHANGELOG.md)

[← 035](035-terraform-reusable-modules-production-engineering-capstone.md) · [Part 08](../README.md#part-08) · [Contents](../README.md) · [Lab 036](../labs/chapter-036/) · [037 →](037-aws-vpc-subnets-routing-network-security-terraform.md)
