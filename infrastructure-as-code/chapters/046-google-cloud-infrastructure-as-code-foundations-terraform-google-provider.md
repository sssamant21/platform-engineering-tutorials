# Chapter 046 — Google Cloud Infrastructure as Code Foundations and Terraform Google Provider

[← 045](045-azure-stateful-data-storage-resilience-production-operations-capstone.md) · [Part 10](../README.md#part-10) · [Contents](../README.md) · [Lab 046](../labs/chapter-046/) · [047 →](047-gcp-vpc-subnets-routing-firewall-rules-private-connectivity-terraform.md)

**Part 10 — Google Cloud Platform · Chapter 046/120**  
**Audience:** SRE, DBRE, platform engineering, cloud security and DevOps  
**Prerequisites:** Chapters 001–045; Terraform 1.12.2 (tested plan JSON 1.2); Python >=3.9, Bash. Google Cloud CLI for optional integration.

> **Safety:** Required labs use only built-in `terraform_data` and run offline without cloud credentials. The Google provider example is review-only and must not be applied without approved project, billing, IAM, API enablement, quota, network and change controls. All project IDs and numbers are fictitious.

## 1. Outcomes

Understand Google Cloud organization, folders, projects, billing accounts, regions/zones, IAM and organization policy; distinguish resource-level from project-level boundaries; authenticate Terraform securely; pin and configure the `hashicorp/google` provider; design a protected GCS backend; validate enabled service APIs, quotas and operational telemetry; and run automated positive/negative policy tests.

## 2. Enterprise architecture

| Boundary | Decision to verify |
|---|---|
| Organization and folders | Inherited IAM, deny policies and organization constraints |
| Workload project | Project ID, immutable number, linked billing account, APIs, quota and region |
| Identity project | Pool and provider resource names, issuer, audience and permitted CI claims |
| State storage | Independently bootstrapped bucket, prefix, encryption and recovery access |
| Execution | Backend identity, provider principal and the resource project on each operation |

Project isolation is the primary billing, API enablement, quota and IAM boundary, but hierarchical IAM grants and organization policies can span projects. Terraform state is a separate sensitive asset. Use different projects, service accounts and state prefixes/buckets for environments. Folders provide hierarchy; they are not automatic network or security boundaries.

## 3. Resource hierarchy, regions and billing

Check the Terraform provider, Application Default Credentials and the GCS backend independently. Record the identity and quota project each operation actually uses.

For the optional direct gcloud session, export EXPECTED_GCP_ACCOUNT, EXPECTED_GCP_PROJECT_ID and EXPECTED_GCP_PROJECT_NUMBER from trusted inventory. Use a clean profile without impersonation or [credential overrides](https://docs.cloud.google.com/sdk/docs/authenticate).

Organizations contain folders and projects; projects own most resources and are attached to billing accounts. Evaluate location policies, data residency, region/zone availability, service-specific quotas and price differences. A regional service is not necessarily multi-region DR. Design budget alerts and labels (`environment`, `owner`, `managed-by`, `cost-center`) from the start. Google Cloud labels have syntax restrictions and are not equivalent to IAM controls.

A Cloud Billing account links to projects separately from resource hierarchy. Alerts-only budgets can notify after usage and do not cap spending. A separate [spend cap budget](https://docs.cloud.google.com/billing/docs/how-to/budgets-spend-caps) can pause new usage of an eligible service in a project. Check service eligibility and the impact of a pause before enabling enforcement. Assign owners and test notifications. Distinguish the project paying for resources from the quota project used for applicable client API requests. Verify serviceusage.services.use on the selected quota project where required. The teaching policy uses lowercase ASCII label values of at most 63 characters and requires a nonempty owner.

## 4. Terraform Google provider

~~~hcl
terraform {
  required_version = ">= 1.7.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "= 6.50.0"
    }
  }
}
variable "project_id" { type = string }
variable "region" { type = string }
provider "google" {
  project = var.project_id
  region  = var.region
}
~~~

Provider version is illustrative; validate supported releases and resource compatibility before a real deployment. Commit `.terraform.lock.hcl`, keep provider constraints deliberate and use `terraform init -upgrade` only under review. Configure provider aliases for cross-project operations, with explicit IAM and state boundaries. `google-beta` is a separate provider with potentially different API maturity and upgrade risk; do not adopt beta resources casually.

## 5. Authentication: local, CI and workload identity

Use `gcloud auth application-default login` only for approved developer workflows; distinguish ADC from `gcloud auth login` and from the active `gcloud config set project` setting. For CI, prefer Workload Identity Federation with a narrow issuer/audience/subject trust, service-account impersonation when appropriate, and short-lived credentials. For GKE, use Workload Identity Federation for GKE rather than distributing JSON service-account keys. Disable or tightly govern key creation. Never commit credential JSON, access tokens or private keys; `sensitive = true` does not prevent state exposure.

**Identity preflight:** verify active account, target project ID and numeric project number, quota/billing project, token source, principal, roles and trust constraints. `roles/owner` and `roles/editor` are not acceptable default deployment roles. Grant narrowly scoped permissions; use IAM Conditions where supported and test effective access.

### Trace a deployment identity

1. Inspect the credential source without printing tokens. ADC searches GOOGLE_APPLICATION_CREDENTIALS, then the local ADC file, then the attached identity through the metadata server. Check provider and backend overrides separately.
2. In the fixture, workload project 222222222222 uses a pool hosted by project 444444444444. Build the provider audience with the **pool project number**. The declared OIDC audience is the full HTTPS provider URL. Distinguish it from the token exchange target resource name beginning with //iam.googleapis.com/. Pool and provider IDs must be 4–32 characters. The example uses ci-pool and github.
3. Configure the provider to map and restrict trusted claims. Check the issuer and exact subject and constrain assertion.repository_owner_id and assertion.repository_id to approved numeric IDs. Match the protected environment and restrict permitted workflows. GitHub.com can include immutable IDs in the subject. The name-based example must match the actual repository settings before use.
4. For direct federation grant the approved principal only the required resource permissions. For service account impersonation grant the narrowly scoped federated principal roles/iam.workloadIdentityUser on the selected service account and grant workload permissions to that account. Verify the effective principal in audit evidence.

The lab checks synthetic claim values. It does not validate a token signature or configure the live trust policy.

## 6. API enablement and service dependencies

Google Cloud services commonly require enabling APIs such as `compute.googleapis.com`, `container.googleapis.com`, `sqladmin.googleapis.com`, `storage.googleapis.com`, `iam.googleapis.com`, and `serviceusage.googleapis.com`. Enabling an API may create service agents or dependencies and can be restricted by organization policy. Service Usage API permissions are distinct from resource creation permissions. A disabled API, pending service agent, or quota exhaustion can resemble provider failure. Plan retries for eventual consistency and observe API quota/throttling.

**Bootstrap dependency.** The Google provider resource google_project_service requires serviceusage.googleapis.com to be available first. Have the platform owner verify it before planning. The separate example manages only compute.googleapis.com in an existing project. Check serviceusage.services.enable and read permissions, billing and prior Terraform ownership. The example sets disable_on_destroy to false so removing the resource from management leaves the API enabled. Record remaining service ownership. Never disable a shared API as an automatic rollback.

## 7. Remote state and drift

The `gcs` backend is configured separately from the Google provider and uses Google credentials. Bootstrap a dedicated state bucket with uniform bucket-level access, public access prevention, versioning, encryption, logging, IAM least privilege and retention/recovery design. The GCS backend uses object generation preconditions for state locking; never delete lock objects or force-unlock without checking for an active writer. Design state isolation by project/environment; audit access and test restore from previous state object versions. A Terraform state backup does not restore Cloud SQL data.

For an approved, existing sandbox bucket, configure a separate root with a partial backend declaration. Never add this to the offline lab.

~~~hcl
terraform {
  backend "gcs" {}
}
~~~

Supply the reviewed bucket and prefix during initialization, for example `terraform init -backend-config="bucket=$STATE_BUCKET" -backend-config="prefix=foundation/dev"`. Keep credential material out of backend arguments. Confirm the expected bucket owner and workspace before proceeding. Grant the backend identity Storage Object Admin on a dedicated state bucket as documented by HashiCorp. A prefix alone cannot isolate identities with bucket-wide access.

Terraform 1.12.2 creates the lock object only when absent and deletes it only at the matching generation. A retention policy that prevents lock deletion can strand the lock. Test acquire and release in isolation. Keep immutable audit records separately. For recovery, freeze writers, preserve the latest generation, inspect a prior version in isolation and compare lineage, serial and actual resources before an authorized restore. Review the resulting plan before resuming delivery.

## 8. Security and networking baseline

Apply organization policy constraints, deny public buckets, restrict external IPs where appropriate, use VPC and firewall policy, private service connectivity, Cloud NAT and DNS as designed. Cloud KMS customer-managed keys introduce availability and recovery dependencies. Use Secret Manager with IAM and rotation; avoid writing secret payloads into Terraform state. Collect Cloud Audit Logs, Cloud Monitoring metrics, billing alerts and service-specific logs with retention and access controls. Review VPC Service Controls where data exfiltration requirements justify them.

Enable Cloud Storage Data Access logs explicitly for state reads and writes. Verify delivery using a controlled sandbox operation. Admin Activity alone does not establish who read state. Test recovery of an older generation and review lifecycle expiry, soft delete, recovery key access and storage costs.

## 9. SRE/DBRE production use cases

**Cloud SQL for PostgreSQL:** private IP or supported private connectivity, TLS, HA, PITR, backup retention, connection pools, query latency and restore validation. **GKE:** node pool quotas, workload identity, private control plane, upgrades and database connection storms. **Compute Engine:** instance templates, managed instance groups, autoscaling, disk performance and zone failures. **GCS:** access policies, lifecycle, versioning, recovery and cost. **Pub/Sub:** retry and backlog behavior; **Memorystore:** availability and connection health. IaC only provisions infrastructure: live application and data-plane acceptance remain separate.

## 10. Executable hands-on labs

Files: `infrastructure-as-code/labs/chapter-046/`.

### Lab A — Offline Terraform foundation contract

Start a fresh Bash session at the repository root with private local storage, a clean Terraform environment and no cloud credentials. All IDs are fictional. The offline root requires Terraform 1.8.0 or later within the configured version range. Use 1.12.2 to reproduce the reference run. Terraform 1.7.5 omits `complete` and `applyable` from this plan. The gate requires both flags and compares planned contract values with the reviewed inputs.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-046"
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
python3 "$lab/gcp_gate.py" --initial-dev dev-plan.json
terraform show dev.tfplan
~~~

Review all four local creations, their attributes and outputs. Stop if the provider, inputs or operations are unexpected.

~~~bash
printf '%s\n' terraform_data.{identity,operations,project,state}_contract > expected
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

### Lab C — Optional approved GCP plan review

The JSON manifest uses fictional projects and an exact, ordered API list for this exercise. The offline dev plan gate checks the four local creations. Neither check interprets a live Google provider plan. Use independently approved project values in the separate root and review changes to IAM and API settings, including in-place modifications.

1. Verify organization/folder, project, billing, region, quota, IAM and organization policy.
2. Inspect `examples/google-foundation.tf.example` as a **separate root** and `examples/gcp-identity-preflight.sh.example`; do not apply the example blindly.
3. Bootstrap secure GCS state and short-lived identity. Enable only approved APIs.
4. Run `terraform init`, `terraform validate`, `terraform plan` in a sandbox; review every new API, IAM grant, state change and cost.
5. Obtain change and security approval before any optional apply; validate audit logs, labels, service availability and cleanup.

## 11. Failure scenarios and troubleshooting

| Failure | Diagnosis | Response |
|---|---|---|
| Wrong project deployment | ADC project vs provider project vs billing project | stop apply, verify project number and state |
| WIF 403 | issuer/audience/subject, impersonation, IAM | repair exact trust; no key fallback |
| API disabled | Service Usage error | enable only approved service, wait for readiness |
| Org policy deny | constraint and audit log | correct compliant design, do not bypass |
| Quota exhausted | quota metrics, region, project | request approved quota or rightsize |
| GCS state 403 | bucket IAM, VPC-SC, identity | restore scoped access and audit |
| State lock conflict | active writer / generation | coordinate; avoid force unlock |
| Cloud SQL private DNS failure | resolver, route, private service | repair connectivity without public access |
| Unexpected replacement | plan address drift/immutable field | block change, design migration |
| Cost spike | billing export, labels, egress | halt runaway workload, review budget |

For a direct interactive profile, export EXPECTED_GCP_ACCOUNT, EXPECTED_GCP_PROJECT_ID and EXPECTED_GCP_PROJECT_NUMBER from independent approval records. Start at the repository root in a separate session. This helper rejects configured service account impersonation. Review impersonated CI identities through their own trust chain.

~~~bash
set -euo pipefail
bash infrastructure-as-code/labs/chapter-046/examples/gcp-identity-preflight.sh.example
gcloud services list --enabled --project="$EXPECTED_GCP_PROJECT_ID"
~~~

Compare the result with approved APIs. Inspect Compute quotas only if that API is already enabled. Check region-specific quotas separately. Verify the backend and provider principals independently of the active gcloud account.

## 12. Production runbooks

**Pre-change:** confirm project ID/number, organization policy, billing, WIF, approved APIs, quotas, secure GCS state, monitoring and owner. Run policy gate, test suite, plan and peer review.  
**IAM outage:** preserve logs, verify principal/token/trust, restore least privilege, test API access, avoid long-lived keys.  
**State lock or corruption:** freeze writers, preserve object versions, check lock ownership, restore a reviewed version, run drift inspection.  
**Cloud SQL connectivity incident:** correlate IAM, DNS, private service connection, TLS, pool saturation and DB health; recover without opening public access.  
**Region failure:** recover identity, network, KMS and data using a tested DR plan; measure actual RPO/RTO, not estimated figures.  
**Unplanned deletion:** stop apply, preserve plan/state/audit evidence, assess data impact and escalate to service owner/DBRE.

## 13. Acceptance and review

| Gate | Points |
|---|---:|
| GCP organization, project and billing design | 20 |
| IAM, federation, organization policy and service APIs | 20 |
| GCS state security and environment isolation | 20 |
| Terraform labs and automated negative tests | 15 |
| SRE/DBRE incidents, recovery and rollback | 15 |
| Monitoring, costs, change approvals and audit | 10 |

**Pass >=85/100 with zero critical failures** (wrong production project, service-account keys in source, public state, unapproved delete/replace, missing restore evidence). Attach sanitized test logs, plan, project/identity proof, API and quota evidence, security review and DBRE sign-off. Authored tests are not executed tests; publication is not production acceptance.

### Offline cleanup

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

> **Operational check.** Application Default Credentials check the environment variable before the local ADC file and attached service account. Verify which identity won. [ADC search order](https://docs.cloud.google.com/docs/authentication/application-default-credentials).

## Official references

- [Resource hierarchy](https://docs.cloud.google.com/resource-manager/docs/cloud-platform-resource-hierarchy)
- [Project identifiers](https://docs.cloud.google.com/resource-manager/docs/creating-managing-projects)
- [Labels](https://docs.cloud.google.com/resource-manager/docs/labels-overview)
- [Budgets](https://docs.cloud.google.com/billing/docs/how-to/budgets)
- [ADC search order](https://docs.cloud.google.com/docs/authentication/application-default-credentials)
- [Deployment pipeline federation](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines)
- [Federation best practices](https://docs.cloud.google.com/iam/docs/best-practices-for-using-workload-identity-federation)
- [Service Usage](https://docs.cloud.google.com/service-usage/docs/enable-disable)
- [Quota projects](https://docs.cloud.google.com/docs/quotas/set-quota-project)
- [Uniform access](https://docs.cloud.google.com/storage/docs/uniform-bucket-level-access)
- [Public access prevention](https://docs.cloud.google.com/storage/docs/public-access-prevention)
- [Object versions](https://docs.cloud.google.com/storage/docs/object-versioning)
- [Audit logging](https://docs.cloud.google.com/logging/docs/audit)
- [GKE federation](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity)
- [Terraform authentication](https://docs.cloud.google.com/docs/terraform/authentication)
- [GCS backend](https://developer.hashicorp.com/terraform/language/backend/gcs)
- [GitHub OIDC](https://docs.github.com/en/actions/reference/security/oidc)
- [Pool identifiers](https://docs.cloud.google.com/iam/docs/reference/rest/v1/projects.locations.workloadIdentityPools/create)
- [Provider identifiers](https://docs.cloud.google.com/iam/docs/reference/rest/v1/projects.locations.workloadIdentityPools.providers/create)
- [Project service resource](https://github.com/hashicorp/terraform-provider-google/blob/v6.50.0/website/docs/r/google_project_service.html.markdown)
- [GCS locking implementation](https://github.com/hashicorp/terraform/blob/v1.12.2/internal/backend/remote-state/gcs/client.go)

[← 045](045-azure-stateful-data-storage-resilience-production-operations-capstone.md) · [Part 10](../README.md#part-10) · [Contents](../README.md) · [Lab 046](../labs/chapter-046/) · [047 →](047-gcp-vpc-subnets-routing-firewall-rules-private-connectivity-terraform.md)
