# Chapter 048 — GCP IAM, Cloud KMS, Secret Manager and Secure Infrastructure with Terraform

[← 047](047-gcp-vpc-subnets-routing-firewall-rules-private-connectivity-terraform.md) · [Part 10](../README.md#part-10) · [Contents](../README.md) · [Lab 048](../labs/chapter-048/) · [049 →](049-gcp-compute-gke-application-infrastructure-terraform.md)

**Part 10 — GCP Infrastructure as Code | Chapter 048/120**  
**Audience:** SRE, DBRE, security engineering, platform engineering and incident commanders  
**Prerequisites:** Chapters 046–047, Terraform 1.12.2 (tested plan JSON 1.2), Python >=3.9, Bash. Approved GCP sandbox for optional integration.

> **Safety and evidence boundary:** Mandatory labs use Terraform built-in `terraform_data` only, with no GCP resources or credentials. GCP provider snippets are review-only. Do not commit service-account keys, secret values or access tokens. Terraform's `sensitive` marking does not remove values from state. Authored tests are not evidence of executed tests or live cloud acceptance.

## 1. Learning outcomes

Design least-privilege IAM across organization/folder/project/resource hierarchy; distinguish IAM allow, deny, principal access boundaries, organization policy and conditional bindings; implement secure service accounts and Workload Identity Federation (WIF); design Cloud KMS key rings, CryptoKeys, key versions, rotation, CMEK, Secret Manager, VPC Service Controls and Cloud Audit Logs; protect Terraform state; rehearse revocation, lost access, key disablement and recovery with production change controls.

## 2. Reference architecture

| Actor | Required access | Independent evidence |
|---|---|---|
| Federated CI job | Approved workload identity pool in the identity project, optional impersonation of the deployment service account | Issuer, audience, mapped subject and effective grants |
| Terraform backend | Object access in the dedicated state bucket | Lock release, Data Access logs and generation recovery |
| Application runtime | Read one approved secret | Authorized synthetic read and denied unrelated read |
| Managed service agent | Use the designated customer-managed encryption key (CMEK) | Service-mediated recovery of test data encrypted under an older version |
| Incident operator | Time-limited emergency permissions | Approval, audit event, expiry and revocation |

IAM roles are permission collections. IAM bindings grant a role to a principal at a scope, with inheritance and optional conditions. IAM Deny policies, principal access boundaries and organization policies address different control planes; none automatically makes a broad grant safe. Prefer service-specific predefined roles or carefully maintained custom roles over primitive Owner/Editor. Review Google-managed service agents before granting CMEK permissions.

## 3. IAM and identity fundamentals

In the example, 7,776,000 seconds between KMS rotations equals 90 days. The 2,592,000-second key destruction delay and the equally long secret version destruction delay are separate 30-day windows. A scheduled rotation notification still needs a consumer to replace and distribute the credential.

For the optional direct gcloud session, export EXPECTED_GCP_ACCOUNT, EXPECTED_GCP_PROJECT_ID and EXPECTED_GCP_PROJECT_NUMBER from trusted inventory. Use a clean profile without impersonation or [credential overrides](https://docs.cloud.google.com/sdk/docs/authenticate).

- **Principals:** users, groups, service accounts, federated identities and supported workforce identities. Use groups for human access and workload identity for applications.
- **Allow policy:** evaluate inherited project/folder/organization grants; use conditional bindings when supported. Avoid IAM policy resources that unintentionally replace unrelated bindings.
- **IAM Deny:** check supported permissions, inherited rules and exception scope. Assess impact in a sandbox and test the recovery path before rollout.
- **Organization policy:** constrain key creation, allowed regions, public access and other supported service settings; evaluate effective constraints.
- **Service accounts:** separate CI deployer, Terraform state accessor, GKE workload and database operators; disable service-account key creation by default; do not grant project-wide token creation.
- **Privileged access:** just-in-time, approval, short TTL, audit and independently recoverable break-glass account. Test the break-glass path without bypassing logging.

An allow binding grants permissions. An applicable deny can block an otherwise allowed action. A principal access boundary limits eligible resources for supported permissions without granting access. Organization policies constrain supported service behaviors. VPC Service Controls add perimeter restrictions for supported services. Diagnose each layer separately.

For example, a runtime identity granted roles/secretmanager.secretAccessor on a single secret can still inherit a broader project grant. Inspect the full ancestry. Test one permitted synthetic secret and a different secret that must remain inaccessible. Record principal, permission, resource and outcome without recording values.

## 4. Workload Identity Federation and impersonation

CI OIDC -> Google Security Token Service -> scoped federated principal -> optional service-account impersonation -> short-lived Google API access. Pin issuer, audience and subject mapping; restrict repository, branch/environment and workload attributes. Do not trust an arbitrary repository owner or wildcard subject. Keep provider credential configuration separate from Terraform state and avoid token exposure in debug logs.

For GKE, Workload Identity Federation for GKE allows Kubernetes workloads to use IAM identities without JSON keys. Review Kubernetes namespace/service account binding, pod identity, metadata server, token audience and permission scope.

**CI example.** The production workload project number is 222222222222 and the fictional pool host is 444444444444. The OIDC audience in this lab is `https://iam.googleapis.com/projects/444444444444/locations/global/workloadIdentityPools/ci-pool/providers/github`. The pool ID must have 4–32 characters. Use the host project number in the provider path.

Match the GitHub issuer and exact emitted subject. The fixture uses a name-based environment subject. GitHub.com repositories may use immutable owner and repository IDs in the subject. Map the required claims and constrain assertion.repository_owner_id and assertion.repository_id to approved values. Require protected environment controls independently. For impersonation, bind roles/iam.workloadIdentityUser on the specific service account to the narrow federated principal. Grant resource permissions to that service account separately. Never record the raw token.

## 5. Cloud KMS and CMEK

A key ring contains CryptoKeys, and keys contain versions. A key's rotation schedule does not guarantee old data has been re-encrypted or that old versions can be destroyed. Validate service-specific CMEK integration, service agent permissions, supported locations, protection levels and recovery dependencies. Disabling or destroying a key version can make protected Cloud SQL, GCS or disks unavailable. Key-version destruction is especially sensitive: use multi-person approval, retention and recovery drills.

Use Cloud HSM/EKM only where required and supported; account for latency, external dependencies, service availability and cost. Encryption at rest does not replace least-privilege data access, TLS or audit logging.

### Recovery decisions for a symmetric software key

| Observed condition | Response |
|---|---|
| Service agent denied | Check the actual service project and agent. Restore only the approved key-level grant. |
| Version disabled | Verify the affected version and incident authority before re-enabling it. |
| Destruction scheduled | Record the deadline. Authorized restoration before the deadline returns the version to disabled. Re-enable only after separate review. |
| Key material destroyed | Escalate permanent loss. A new version cannot decrypt ciphertext requiring the lost material. Assess independently recoverable copies. |

For Cloud SQL, verify the service agent has roles/cloudkms.cryptoKeyEncrypterDecrypter on the intended regional key. For Cloud Storage verify the bucket location and its own service agent. Check older backups and object generations before retiring versions. Rotation creates a new primary for future encryption. Test old and new data through the consuming service. The 90-day rotation interval and 30-day destruction window below are exercise choices.

## 6. Secret Manager design

Store secret **payloads** through a separate approved delivery process, not as Terraform `google_secret_manager_secret_version` payload arguments. Terraform can manage metadata, replication, IAM and labels, but reading or writing a secret value through Terraform can place it in state. Configure rotation ownership, application refresh, expiry/incident response, least-privilege accessor bindings and audit logs. Use Secret Manager version states carefully: disabling an active version may break all workloads. Prefer workload identity and runtime retrieval; avoid embedding secrets in Pod manifests or startup scripts.

**Rotation exercise.** A Secret Manager schedule publishes a Pub/Sub notification. The rotation worker must update the upstream system, create a new version and handle retries safely. Prefer overlapping credentials where supported. Test newly opened client connections before retiring the old credential. If the previous credential is compromised, revoke it promptly and use an approved replacement.

Delayed destruction disables the affected secret version and schedules permanent deletion. Check the deadline and upstream credential validity before recovery. After permanent destruction, replace the credential. The version delay does not protect deletion of the whole secret. Test diagnostic delivery for Secret Manager reads and KMS operations using Data Access logs in the relevant projects.

## 7. Terraform security patterns

Separate foundational IAM, workload identity, KMS, secret metadata and security telemetry states. Protect GCS backend with uniform bucket-level access, public access prevention, object versioning, encryption, state locking and narrowly scoped identities. Pin provider versions and module sources. Terraform plan output and state are sensitive artifacts; redact logs and control retention.

**Review-only provider resource types:** `google_service_account`, `google_project_iam_member`, `google_iam_workload_identity_pool`, `google_iam_workload_identity_pool_provider`, `google_kms_key_ring`, `google_kms_crypto_key`, `google_secret_manager_secret`, `google_project_organization_policy` or relevant v2 organization policy resources. Provider schema/version and service support must be checked before deployment.

Review how Terraform owns IAM. google_project_iam_policy replaces the project allow policy. google_project_iam_binding owns membership for its role, while google_project_iam_member manages an individual grant. Avoid mixing authoritative and additive management of the same role. Review in-place grant changes as carefully as deletions. Removing a resource block can also remove its prevent_destroy safeguard.

## 8. Secure change lifecycle

1. Establish approved project ID/number, billing, organization/folder policy and owner.
2. Review permission graph, inheritance, impersonation and cross-project trust.
3. Validate CI OIDC issuer, audience, subject and WIF attribute conditions.
4. Verify KMS key location, rotation, service agent permissions, recovery and planned deletion protection.
5. Verify Secret Manager metadata only, no payloads in Terraform inputs/state.
6. Run policy gate, unit tests, Terraform validate and peer-reviewed plan.
7. Reject destructive actions, IAM privilege escalation, broad grants, disabled audit or unsafe key operations.
8. Apply only with security/DBRE approval, then test runtime access and record evidence.

## 9. Offline security contracts

### Lab A — Validate and apply local contracts

Start a fresh Bash session at the repository root with private local storage, a clean Terraform environment and no cloud credentials. All IDs are fictional. The offline root requires Terraform 1.8.0 or later within the configured version range. Use 1.12.2 to reproduce the reference run. Terraform 1.7.5 omits `complete` and `applyable` from this plan. The gate requires both flags and compares planned contract values with the reviewed inputs.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-048"
work=$(mktemp -d)
cd "$work"
cp "$lab"/{main,variables,versions,outputs}.tf .
cp "$lab/environments/dev.tfvars" dev.tfvars
terraform fmt -check
terraform init -input=false
terraform validate
[[ $(terraform workspace show) == default ]]
terraform plan -input=false -var-file=dev.tfvars -out=dev.tfplan
terraform show -json dev.tfplan > dev-plan.json
python3 "$lab/security_gate.py" --initial-dev dev-plan.json
terraform show dev.tfplan
~~~

Review all four local creations, their attributes and outputs. Stop if the provider, inputs or operations are unexpected.

~~~bash
printf '%s\n' terraform_data.{iam,kms_secrets,operations,wif}_contract > expected
terraform apply dev.tfplan
terraform state list | LC_ALL=C sort | diff - expected
terraform output
terraform plan -input=false -var-file=dev.tfvars -detailed-exitcode
~~~

Require exit 0. Stop on 1 (error) or 2 (changes). Keep the session for cleanup.

### Lab B — Policy gate and negative tests

~~~bash
bash "$lab/run-preflight.sh"
~~~

The wrapper independently rejects unsafe metadata and a replacement, runs Python tests and verifies a fresh local dev plan. Use --policy-only to skip Terraform explicitly. The synthetic positive fixture permits an operations update and three no-ops. Change just the repository ID in a private copy of the safe manifest and expect exit 1 when paired with the safe plan. Exit 2 indicates unreadable input or bad invocation.

The Python checks pin the teaching policy and exact input set. Protect the code and fixtures together. The dev gate checks inputs, addresses, provider and actions. Review actual attributes separately. Synthetic claims cannot demonstrate live Google Cloud compliance, effective access or recovery.

The synthetic fixture checks the exact workload principal, secret path, role, identity claims, state destination, enabled key version and recovery settings. It rejects extra fields and all key destruction requests. The exercise excludes destruction even if an approval flag is set. Keep real secrets out of every input. A schema check cannot find a credential disguised as an ordinary string. The offline gate cannot authorize a Google provider plan.

### Lab C — Optional sandbox GCP plan review

The Google 6.50.0 sketch creates a service account, key ring, symmetric key and secret metadata. It omits IAM grants, federation, payloads, service integration and rotation automation. Automatic secret replication is independent of the provider region. Review residency policy. Secret deletion protection and key lifecycle protection can block cleanup. Estimate retained costs and agree on ownership before any apply.

1. Review `examples/google-security.tf.example` as a **separate root**. Verify service API enablement and quotas.
2. For a direct human CLI profile, export EXPECTED_GCP_ACCOUNT, EXPECTED_GCP_PROJECT_ID and EXPECTED_GCP_PROJECT_NUMBER from the sandbox approval. Run `bash examples/gcp-security-preflight.sh.example` from the lab directory. It rejects configured impersonation. Verify ADC, CI impersonation and backend identity separately.
3. Plan service-account, key ring, CryptoKey and Secret Manager **metadata** with no secret payloads or production IAM grants.
4. Inspect policy changes and affected principals; validate WIF trust with a non-production OIDC token.
5. With explicit approval, perform least-privilege access checks, key recovery drill and secret metadata access tests; preserve sanitized evidence and cleanup.

## 10. SRE/DBRE production incident scenarios

| Incident | Signals | First action | Recovery validation |
|---|---|---|---|
| WIF subject drift | STS/impersonation 403 | verify issuer/audience/claims | CI identity obtains only scoped token |
| Accidental broad IAM grant | audit policy change | revoke grant, preserve logs | effective permissions review |
| Key version disabled | CMEK data unavailable | freeze key changes, inspect versions | decrypt and application read/write |
| KMS service-agent access revoked | storage/DB error | restore exact grant | service operation succeeds |
| Secret version disabled | application auth failures | identify version/consumer | controlled version recovery |
| Secret payload in state | state leak alert | restrict state, rotate secret | verify rotation and state remediation |
| GCS state 403 | Terraform backend failure | verify IAM and org perimeter | state read/lock and drift |
| VPC Service Controls deny | perimeter error | inspect access level/ingress rules | approved request succeeds |
| Break-glass inaccessible | recovery blocked | invoke alternate approved path | audited, time-limited access |
| Audit log gap | missing security events | restore sinks/retention | new events observed |

## 11. Troubleshooting commands

Use an approved read-only session and verify the workload, pool and key projects separately before running this block. The secret and service account lists below refer to the workload project. The log query shows only event times and method names from that project. Inspect the key project separately for KMS events.

~~~bash
set -euo pipefail
: "${WORKLOAD_PROJECT:?}" "${POOL_PROJECT:?}" "${KEY_PROJECT:?}" "${KEY_LOCATION:?}"
gcloud projects get-iam-policy "$WORKLOAD_PROJECT" --format='value(bindings.role)'
gcloud iam service-accounts list --project="$WORKLOAD_PROJECT"
gcloud iam workload-identity-pools list --location=global --project="$POOL_PROJECT"
gcloud kms keyrings list --location="$KEY_LOCATION" --project="$KEY_PROJECT"
gcloud secrets list --project="$WORKLOAD_PROJECT" --format='value(name)'
gcloud logging read 'protoPayload.methodName:*' --project="$WORKLOAD_PROJECT" --limit=20 --format='table(timestamp,protoPayload.methodName)'
~~~

Commands require scoped permissions and may expose sensitive metadata. Avoid `gcloud secrets versions access` in shared logs or terminals. Use Cloud Audit Logs and Policy Troubleshooter/Policy Analyzer where supported to diagnose effective access, not just a single IAM binding.

## 12. Production runbooks

**Pre-change:** confirm target project/number, security owner, WIF trust, IAM diff, KMS/secret dependencies, state backup, audit, rollback and ticket; block privileged or destructive changes.

**IAM lockout:** preserve audit evidence, verify inherited/deny policies and principal scope, use audited break-glass under approval, restore least-privilege access, revoke emergency privilege.

**WIF failure:** inspect OIDC claims, provider attribute mapping and service-account impersonation; correct narrowly. Never fall back to JSON keys.

**CMEK outage:** identify affected service/key version, check service-agent IAM, restore authorized key access/version if recoverable, validate decrypt and data integrity. Never destroy versions during incident response.

**Secret exposure:** restrict access, rotate upstream credential, update consumers, revoke the upstream credential and disable the old version, audit state/history and affected applications. Do not print the secret.

**State leak or outage:** freeze writers, protect state versions and logs, rotate compromised credentials, repair bucket IAM/perimeter, verify lock ownership and drift before resuming.

**Disaster recovery:** test restoration of identity, KMS, DNS and database dependencies together. Record observed RPO/RTO and explicit security sign-off.

## 13. Assessment — 100 points

| Domain | Points |
|---|---:|
| IAM hierarchy, conditions, deny and least privilege | 20 |
| WIF, service accounts and identity recovery | 20 |
| Cloud KMS, CMEK, Secret Manager and state protection | 20 |
| Terraform labs and negative policy tests | 15 |
| SRE/DBRE incident response and recovery | 15 |
| Audit, monitoring, cost and approvals | 10 |

**Pass >=85/100 with zero critical failures:** primitive production Owner/Editor, static keys, secrets in state, destructive KMS changes, unreviewed IAM escalation, missing recovery or absent security approval. Publication is not production acceptance.

## 14. Cleanup and review

In the same shell, verify the disposable local inventory.

~~~bash
cd "$work"
[[ $(terraform workspace show) == default ]]
terraform state list | LC_ALL=C sort | diff - expected
terraform plan -destroy -input=false -var-file=dev.tfvars -out=cleanup.tfplan
terraform show cleanup.tfplan
~~~

Proceed only if the plan removes exactly the four local contracts.

~~~bash
terraform apply cleanup.tfplan
terraform state list > remaining
[[ ! -s remaining ]]
cd "$lab"
~~~

Dispose of the temporary directory and its state backups according to your storage policy.

Review: Why can `sensitive` still leak into state? What happens when a CMEK version is disabled? How do IAM Deny and org policy differ? Why must WIF subject mapping be specific? What evidence proves secret rotation succeeded?

> **Operational check.** Key rotation creates a new primary version for symmetric encryption. Existing ciphertext still depends on its original key version until rewritten. [Key rotation](https://docs.cloud.google.com/kms/docs/key-rotation).

## Official references

- [IAM policies](https://docs.cloud.google.com/iam/docs/policy-types)
- [Deny policies](https://docs.cloud.google.com/iam/docs/deny-overview)
- [Principal access boundaries](https://docs.cloud.google.com/iam/docs/principal-access-boundary-policies)
- [Deployment federation](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines)
- [Pool IDs](https://docs.cloud.google.com/iam/docs/reference/rest/v1/projects.locations.workloadIdentityPools/create)
- [GKE workload identity](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity)
- [Key rotation](https://docs.cloud.google.com/kms/docs/key-rotation)
- [Key destruction and recovery](https://docs.cloud.google.com/kms/docs/destroy-restore)
- [Key version states](https://docs.cloud.google.com/kms/docs/key-states)
- [Secret rotation](https://docs.cloud.google.com/secret-manager/docs/secret-rotation)
- [Delayed secret destruction](https://docs.cloud.google.com/secret-manager/docs/delay-destruction-of-secret-versions)
- [Secret permissions](https://docs.cloud.google.com/secret-manager/docs/access-control)
- [Audit logs](https://docs.cloud.google.com/logging/docs/audit)
- [VPC Service Controls](https://docs.cloud.google.com/vpc-service-controls/docs/overview)
- [Cloud SQL CMEK](https://docs.cloud.google.com/sql/docs/postgres/configure-cmek)
- [Cloud Storage CMEK](https://docs.cloud.google.com/storage/docs/encryption/customer-managed-keys)
- [Sensitive data](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [GitHub OIDC](https://docs.github.com/en/actions/reference/security/oidc)
- [Google provider IAM](https://github.com/hashicorp/terraform-provider-google/blob/v6.50.0/website/docs/r/google_project_iam.html.markdown)
- [CryptoKey resource](https://github.com/hashicorp/terraform-provider-google/blob/v6.50.0/website/docs/r/kms_crypto_key.html.markdown)
- [Secret metadata resource](https://github.com/hashicorp/terraform-provider-google/blob/v6.50.0/website/docs/r/secret_manager_secret.html.markdown)

[← 047](047-gcp-vpc-subnets-routing-firewall-rules-private-connectivity-terraform.md) · [Part 10](../README.md#part-10) · [Contents](../README.md) · [Lab 048](../labs/chapter-048/) · [049 →](049-gcp-compute-gke-application-infrastructure-terraform.md)
