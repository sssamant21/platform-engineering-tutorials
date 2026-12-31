# Chapter 038 — AWS IAM, KMS, Secrets and Secure Infrastructure with Terraform

[← 037](037-aws-vpc-subnets-routing-network-security-terraform.md) · [Part 08](../README.md#part-08) · [Contents](../README.md) · [Lab 038](../labs/chapter-038/) · [039 →](039-aws-compute-eks-application-infrastructure-terraform.md)

**Part 08 — AWS Infrastructure as Code · Chapter 038/120**  
**Audience:** SRE, DBRE, Cloud Security, Platform Engineering, DevSecOps  
**Prerequisites:** Chapters 001–037 · **Tools:** Terraform >=1.7, Python >=3.9, Bash  
**Lab posture:** Offline by default; built-in `terraform_data` only. AWS examples are **review-only** and never automatically deployed. Published content and authored tests are not execution or security-acceptance evidence.

## 1. Learning objectives and threat model

Design identity, encryption, secret lifecycle and deployment controls as first-class infrastructure contracts. By completion, you can distinguish identity-based policies, trust policies, resource policies, permissions boundaries, service control policies (SCPs), KMS key policies and grants; safely configure Terraform provider authentication; reason about secret material in state; test dangerous privilege patterns; and respond to credential or key incidents.

**Threats:** compromised CI token, confused-deputy AssumeRole, overbroad IAM wildcard actions, privilege escalation through PassRole, unrestricted KMS decrypt, public secrets access, secrets written to Terraform state, cross-environment state access, unapproved key deletion, and unverified key/secret recovery.

## 2. Architecture

~~~text
Git pull request + CODEOWNERS + branch protection
       |
       +-- format / validate / policy / plan JSON / review
       |
CI OIDC token (short lived, audience and subject restricted)
       |
AWS STS AssumeRoleWithWebIdentity
       |
IAM deployment role (permissions boundary + scoped policy)
       |
       +--> Terraform AWS provider (allowed_account_ids, region)
       +--> encrypted, versioned, locked remote state (separate role)
       +--> workload IAM roles (no static keys)
       +--> Customer managed KMS keys and tightly scoped grants
       +--> Secrets Manager (runtime retrieval via workload identity)
       |
CloudTrail + AWS Config + CloudWatch + GuardDuty / Security Hub
       |
SRE/DBRE evidence: auth health, decrypt failures, rotation, backup restore
~~~

Separate the **deployment role**, **state access role**, **workload role**, **break-glass role** and **security audit role**. Avoid sharing a powerful Terraform role with runtime applications.

## 3. IAM evaluation and least privilege

The local plan can legitimately defer a generated KMS contract ID. A control such as `rotation_enabled` must already be known to pass the dev gate. In the AWS example, enabling key rotation and setting a secret recovery window do not configure Secrets Manager credential rotation. Verify a separate rotation schedule and a successful consumer reconnect.

IAM evaluates applicable identity policies, resource policies, permissions boundaries, SCPs, session policies and explicit denies; the exact intersection/union behavior depends on principal type and resource-policy grants. **An explicit deny overrides an allow.** Never assume an SCP grants access: it is a guardrail, not a grant. Permissions boundaries constrain permissions; they do not grant them.

Design narrowly scoped `Action`, `Resource` and `Condition` fields. Evaluate service-specific resource support and condition keys. Use `iam:PassRole` restrictions to specific role ARNs and approved services. `AdministratorAccess`, `iam:*`, `kms:*`, `secretsmanager:*` and `Resource: "*"` require exceptional scrutiny; some discovery/list actions legitimately require a wildcard resource, so a production policy should distinguish allowed read-only exceptions.

**Role trust policy** controls who can assume the role. **Permissions policy** controls what the role can do after assumption. For GitHub OIDC, constrain `token.actions.githubusercontent.com:aud` and `token.actions.githubusercontent.com:sub` to the expected repository and environment/ref. For GitLab, validate the issuer, audience and subject for the exact GitLab instance and pipeline identity.

## 4. STS, OIDC and Terraform provider authentication

Prefer ephemeral credentials via IAM Identity Center for humans and OIDC federation for CI. Do not store AWS access keys in Terraform variables, state, source control or CI artifacts. Use provider `allowed_account_ids` to reduce wrong-account mistakes; verify the actual caller via `aws sts get-caller-identity` before planning.

Use the reviewed profile check in Lab C only for an authorized human sandbox. STS identifies a caller. Confirm the configured region, provider role and backend session independently. A CI job using web identity follows a different credential path.

The fictional fixtures use `repo:example-org/platform-infra:environment:prod` and corresponding dev and staging subjects. Match the actual subject format exactly. GitHub.com repositories created after July 15, 2026 or opted into immutable subjects include owner and repository IDs, for example `repo:example-org@123456/platform-infra@456789:environment:prod`. Review the issuer and approved configuration without printing a token. An environment subject does not identify the branch. Enforce deployment branch restrictions and reviewers on the GitHub environment. Grant token issuance only to the intended job.

AWS session duration and token scope must match pipeline operations; long applies need carefully managed credential refresh. Never print the environment or debug credential-bearing requests in shared logs.

## 5. KMS fundamentals and key governance

Understand symmetric encryption keys, envelope encryption, AWS-managed versus customer-managed keys, aliases, key policies, grants and encryption context. **KMS key policies are essential to authorization**; IAM policy alone may not be sufficient. Limit decrypt and data-key generation by workload identity and service context, and review `kms:ViaService` and encryption-context conditions when supported.

With envelope encryption, a data key encrypts the payload. The service stores a protected copy of that data key. The KMS key policy can grant use directly or enable IAM delegation. For cross-account use, review both the key's authorization and the caller account permissions. Encryption context can appear in audit logs. Never use it for confidential values.

Key rotation changes backing key material for supported keys; it does **not** re-encrypt all historical data or migrate ciphertext to a new KMS key. The [KMS deletion waiting period](https://docs.aws.amazon.com/kms/latest/developerguide/deleting-keys.html) is 7–30 days, with a default of 30 days. This lab restricts deletion requests to 14–30 days in every environment. The [rotation period](https://docs.aws.amazon.com/kms/latest/developerguide/rotate-keys.html) is a separate setting. For a single-Region key, pending deletion already prevents cryptographic use. Cancel an unintended schedule before deletion under incident approval. Cancellation leaves the key disabled. Re-enable only after authorization and verify access using the recovery role. Plan recovery for disabled keys, revoked grants, inaccessible backups, cross-region key design and multi-region replica limitations. A Terraform rollback cannot restore a deleted KMS key.

## 6. Secrets Manager and state safety

Secrets Manager manages encrypted secret values, versions and rotation integrations. Store secret metadata, resource policies and rotation schedules in Terraform where appropriate, but **do not put production secret values in `aws_secretsmanager_secret_version.secret_string`** unless your design explicitly accepts state exposure and has approved controls. Even sensitive Terraform values may be retained in state or plan files. Prefer application runtime retrieval using workload identity and an SDK, with scoped resource policies and rotation.

For runtime access, scope `secretsmanager:GetSecretValue` to the intended secret and authorize `kms:Decrypt` for its customer managed key where required. Check the key and resource policies as well as identity permissions. Use BlockPublicPolicy when attaching a resource policy and review other grants separately.

Secret rotation requires testing consumers, connection pools, replicas, database credentials, cache TTLs, failover and rollback. A rotated password can break DB clients before IaC drift appears. Use dual-credential or staged rotation where the backend supports it.

## 7. Terraform architecture and change controls

Child modules publish narrow outputs: role ARN, key ARN, secret ARN, and contract version. Do not output secret plaintext. Keep the provider configuration at the root, pin provider versions in the lockfile and module releases independently. Use separate accounts, backends and CI identities by environment.

Review `terraform plan` for changes to role trust, wildcard IAM actions, KMS key policy, key deletion window, secret resource policies and secret rotation settings. Apply via a locked backend and approved change ticket. Use `prevent_destroy` selectively for critical keys/secrets, but understand that it does not prevent out-of-band deletion and may impede emergency recovery. Removing the resource block also removes its lifecycle protection. Restrict destructive permissions in AWS independently.

## 8. Executable lab layout

~~~text
labs/chapter-038/
  versions.tf, variables.tf, main.tf, outputs.tf
  environments/dev.tfvars, environments/prod.tfvars
  examples/{aws-iam-kms-secrets.tf.example,oidc-trust-policy.json.example,identity-preflight.sh.example}
  security-policy.json
  fixtures/{security-safe.json,security-unsafe.json,plan-safe.json,plan-destructive.json}
  security_gate.py, test_security_gate.py, run-preflight.sh
  runbook.md, acceptance.md, .gitignore
~~~

The root models IAM, KMS, secret metadata and audit contracts with `terraform_data`. It **does not** create an IAM role, key or secret. The policy gate validates declared JSON evidence and plan actions; it does not parse AWS IAM JSON policy documents or prove live AWS security.

## 9. Lab A — Offline contract plan

Use one fresh Bash session starting at the repository root, with encrypted local storage and no Terraform overrides or AWS credentials. The account IDs below are fictional teaching values. They must never select a real deployment. Use the dev fixture only.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-038"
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
python3 "$lab/security_gate.py" --initial-dev dev-plan.json
terraform show dev.tfplan
~~~

Inspect the saved plan and require four local creations, no AWS resources and the exact dev inputs. The initial-dev check covers JSON format 1.2, input values, addresses, provider and actions. Review actual attributes separately.

~~~bash
printf '%s\n' terraform_data.{audit,identity,kms,secrets}_contract > expected
terraform apply dev.tfplan
terraform state list | LC_ALL=C sort | diff - expected
terraform output
terraform plan -input=false -var-file=inputs.tfvars -detailed-exitcode
~~~

Require exit 0. Stop on 1 (error) or 2 (changes). Do not reuse this state for another environment.

## 10. Lab B — Positive and negative policy gates

~~~bash
bash "$lab/run-preflight.sh" --policy-only
~~~

Expect a synthetic production update to pass. Unsafe security metadata and destructive actions must be rejected independently. For full preflight, run the wrapper without the flag in a clean checkout. It also checks formatting, initializes the local root, validates and inspects a temporary initial dev plan. A missing CLI fails full preflight.

The dev plan check inspects all four planned contract inputs and rejects unknown required values. It accepts missing computed IDs until apply. The separate synthetic production fixture permits one KMS contract update and three no-ops. Neither mode evaluates effective AWS permissions or scans arbitrary files for secrets. Only use dummy metadata. The policy also checks environment-specific account IDs, namespace, exact repository and subject, identity controls, KMS governance, rotation and audit declarations.

## 11. Lab C — Review-only AWS integration

The AWS example defines a key, alias and secret metadata only. It does not provision IAM roles, a secret value, rotation or a custom key policy. The default programmatic key policy enables IAM delegation. Review a service-specific policy, grants and an independent recovery administrator before any real deployment. The KMS deletion window and Secrets Manager recovery window are separate controls.

1. Use an approved commercial AWS sandbox and a separate clean session. Obtain the expected account and role from trusted records. Review the selected profile and endpoints. Keep the offline root isolated.
2. For the optional IAM Identity Center profile check, set AWS_PROFILE, EXPECTED_AWS_ACCOUNT_ID and EXPECTED_AWS_ROLE. After login, run `bash examples/identity-preflight.sh.example` from the lab directory. The script checks the assumed role and account with two STS calls. It cannot verify the effective permissions or the Terraform region.
3. Inspect the OIDC trust template separately. Replace the account and entire subject with reviewed values. Verify the federated principal, audience, exact subject, environment protections and effective role permissions. Keep the template out of the human profile flow.
4. Copy only the AWS Terraform example into an isolated root as main.tf. Review backend identity and permissions separately. Configure profile, expected_role, account_id, region and owner. Initialize with the reviewed AWS 5.x constraint, inspect the provider lock and validate.
5. Inspect a sandbox plan only. Never apply this example. Use IAM Access Analyzer and supported policy simulation checks as supplemental evidence. Independently test allowed and denied operations, rotation, audit delivery and an encrypted restore in a separately authorized environment.

## 12. SRE/DBRE production scenarios

| Service | Security change | Reliability check |
|---|---|---|
| RDS / Aurora / PostgreSQL | secret rotation, KMS grants | authentication, PITR, read/write, failover |
| EKS / IRSA / Pod Identity | role trust or service account | workload startup, STS exchange, least privilege |
| OpenSearch | domain IAM policy or KMS key | query access, snapshot restore, encryption |
| ElastiCache / Redis | auth token and TLS | reconnect, replication, failover |
| MSK / Kafka | IAM authentication or TLS | producer/consumer auth, ISR, lag |
| S3 backups | KMS decrypt / bucket policy | restore from independent role |
| Snowflake integration | external ID or IAM role | ingestion auth, audit, data freshness |

## 13. Troubleshooting matrix

| Symptom | Possible cause | Safe response |
|---|---|---|
| `AccessDenied` on AssumeRole | trust, subject, audience or caller mismatch | inspect STS principal and exact claim conditions |
| KMS `AccessDeniedException` | key policy, grant, context | inspect CloudTrail, key policy and context |
| Secret retrieval fails | resource policy, KMS decrypt, VPC endpoint | verify path without logging secret value |
| Database auth fails after rotation | stale pool, old credential | staged rotation and consumer refresh |
| Provider targets wrong account | profile/role drift | stop, verify STS and account allowlist |
| Plan replaces KMS key | immutable argument change | freeze, impact and decrypt/backup review |
| Key disabled | incident or policy error | security approval, inspect dependent resources |
| CI logs contain credentials | debug output or artifact leak | contain, revoke, rotate, audit |
| State lock contention | concurrent run | wait, investigate; do not blindly force-unlock |

## 14. Production runbooks

**Secure deployment:** verify identity and account → code owner approval → least-privilege and trust review → KMS/secret policy review → test and plan gate → state backup and lock → deploy → validate audit, decrypt and application auth.

**Credential compromise:** revoke affected sessions/keys, disable malicious trust paths, preserve CloudTrail and CI evidence, rotate secrets, verify downstream systems and report through security incident command.

**KMS incident:** freeze key changes, identify affected ciphertext and services, verify key state/policy/grants, restore authorized access under dual control, validate database backups and application reads. Never delete a key as a quick fix.

**Secret rotation failure** — Follow runbook.md to reconcile version stages with the database credential before refreshing clients. Validate connection pools, replication and service health before resuming rotation.

**DR:** separately test state recovery, key availability, encrypted backup decryptability, secret access and actual data restore. RPO/RTO acceptance requires observed evidence.

## 15. 100-point acceptance

| Domain | Points |
|---|---:|
| IAM trust, permissions, SCP/boundary design | 25 |
| OIDC/STS identity and state isolation | 15 |
| KMS key policies, grants and recovery | 20 |
| Secrets lifecycle and state hygiene | 15 |
| Automated security gates and negative tests | 15 |
| SRE/DBRE incident and audit evidence | 10 |

Pass >=85 with **zero critical failures**: leaked production secret, unbounded CI trust, public secret policy, unreviewed KMS deletion, production wildcard admin policy, wrong account, missing backup decryptability or bypassed tests. Record real evidence in `acceptance.md`; authored fixtures do not constitute approval.

## 16. Cleanup and knowledge check

In the original offline session confirm the dev workspace and inventory.

~~~bash
cd "$work/dev"
[[ $(terraform workspace show) == default ]]
terraform state list | LC_ALL=C sort | diff - expected
terraform plan -destroy -input=false -var-file=inputs.tfvars -out=cleanup.tfplan
terraform show cleanup.tfplan
~~~

Proceed only after confirming the four expected local deletions.

~~~bash
terraform apply cleanup.tfplan
terraform state list > remaining
[[ ! -s remaining ]]
cd "$lab"
~~~

Dispose of the private offline directory, including saved plans and state backups, under your storage policy.

Why do trust and permission policies differ? Does an SCP grant access? Why does `sensitive = true` not remove secrets from state? How does KMS retain access to older ciphertext after rotation? What breaks after Secrets Manager rotation? How does OIDC subject scoping prevent confused-deputy access? Why must encrypted backups be restore-tested?

> **Operational check.** An explicit deny overrides an allow in AWS IAM. Before approving key deletion, check the effective policy for the recovery role too. [IAM policy evaluation](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_evaluation-logic.html).

## Official references

- [IAM policy evaluation](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_evaluation-logic.html)
- [PassRole](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_passrole.html)
- [OIDC role trust](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_create_for-idp_oidc.html)
- [KMS key policies](https://docs.aws.amazon.com/kms/latest/developerguide/key-policies.html)
- [Key rotation](https://docs.aws.amazon.com/kms/latest/developerguide/rotate-keys.html)
- [Key deletion](https://docs.aws.amazon.com/kms/latest/developerguide/deleting-keys.html)
- [Cancel key deletion](https://docs.aws.amazon.com/kms/latest/APIReference/API_CancelKeyDeletion.html)
- [Encryption context](https://docs.aws.amazon.com/kms/latest/developerguide/encrypt_context.html)
- [Secrets Manager rotation](https://docs.aws.amazon.com/secretsmanager/latest/userguide/rotate-secrets_lambda-functions.html)
- [Secret resource policies](https://docs.aws.amazon.com/secretsmanager/latest/userguide/auth-and-access_resource-policies.html)
- [Secret encryption](https://docs.aws.amazon.com/secretsmanager/latest/userguide/security-encryption.html)
- [STS identity](https://docs.aws.amazon.com/cli/latest/reference/sts/get-caller-identity.html)
- [GitHub subject formats](https://docs.github.com/en/actions/reference/security/oidc)
- [GitHub federation with AWS](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws)
- [Sensitive Terraform values](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [Resource lifecycle](https://developer.hashicorp.com/terraform/language/meta-arguments/lifecycle)
- [Plan JSON](https://developer.hashicorp.com/terraform/internals/json-format)
- [Deletion windows](https://docs.aws.amazon.com/kms/latest/APIReference/API_ScheduleKeyDeletion.html)
- [Revoking role sessions](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_revoke-sessions.html)

[← 037](037-aws-vpc-subnets-routing-network-security-terraform.md) · [Part 08](../README.md#part-08) · [Contents](../README.md) · [Lab 038](../labs/chapter-038/) · [039 →](039-aws-compute-eks-application-infrastructure-terraform.md)
