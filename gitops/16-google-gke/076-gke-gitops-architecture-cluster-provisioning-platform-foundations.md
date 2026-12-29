# Chapter 076 — Google Kubernetes Engine GitOps Architecture, Cluster Provisioning and Platform Foundations

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 16:** Google Kubernetes Engine (GKE)  
**Chapter:** 076 / 100  
**Audience:** Platform Engineers, SREs, DBREs, DevSecOps and Cloud Architects

> **Safety:** All commands and labs target a dedicated, budget-controlled staging Google Cloud project with synthetic workloads. GKE, Cloud NAT, private connectivity, logging and VM nodes may incur charges. Never delete a production cluster, alter shared VPC routes, or expose a private control plane to troubleshoot access. Confirm the active project and kubectl context before writes.

## 1. Learning objectives

After this chapter you will:

1. Explain GKE control-plane and node responsibility boundaries.
2. Compare GKE Standard and Autopilot operational models.
3. Design regional clusters, private nodes, control-plane access and VPC-native networking.
4. Provision a reviewed GKE foundation with Terraform.
5. Configure IAM, Kubernetes RBAC and Workload Identity Federation for GKE.
6. Connect Artifact Registry with scoped node/workload identities.
7. Bootstrap Argo CD and GitLab CI/CD without static privileged kubeconfigs.
8. Configure observability, backup, upgrade and DR foundations.
9. Troubleshoot GKE provisioning, networking, identity and image-pull failures.
10. Complete enterprise operational acceptance.

## 2. Reference architecture

| Path | Responsibility |
| --- | --- |
| Protected GitLab job → Terraform → Google Cloud | Provision the regional cluster, network, IAM and pools |
| Argo CD → Git → Kubernetes API | Read approved revisions and reconcile delegated objects |
| Node → Artifact Registry | Pull a verified image using the node identity |
| Pod → GKE metadata server → Google APIs | Access a scoped resource using workload identity |
| Client → internal load balancer → backend Pods | Serve application traffic independently of image distribution |

**Ownership:** Terraform manages GCP resources, cluster settings and node pools. Argo CD owns delegated Kubernetes resources. GKE owns the managed control plane and supported managed controllers. Never assign overlapping Terraform and Argo CD ownership of the same Kubernetes object.

## 3. GKE Standard versus Autopilot

| Dimension | Standard | Autopilot |
| --- | --- | --- |
| Node administration | User manages node pools | GKE manages node provisioning |
| Capacity control | Cluster autoscaler/node pools | Autopilot workload-driven provisioning |
| Workload constraints | Broad supported configuration | Autopilot admission and workload rules |
| Billing | Cluster/node resources and services | Autopilot-specific pricing model |
| Platform add-ons | Greater node-level flexibility | Must satisfy Autopilot restrictions |
| Typical choice | Detailed SRE node control | Reduced node-management burden |

Choose based on workload compatibility, security controls, cost and operational responsibilities. This chapter's Terraform and node-pool labs focus on **GKE Standard**. Autopilot requires its own supported configuration and should not be treated as a drop-in equivalent.

## 4. GKE regional architecture

Prefer a regional cluster for critical environments where supported and justified by cost. A regional control plane offers stronger availability than a single-zone control-plane design; application availability still requires resilient node pools, replicas and zone-aware storage.

Validate regional VM quota, zones, network ranges and disaster recovery dependencies. Regional does not automatically mean multi-region DR.

## 5. Prerequisites

- Google Cloud project with billing, quotas and approved IAM.
- Organization policies and VPC design approved.
- gcloud, gke-gcloud-auth-plugin, Terraform, kubectl and Helm installed.
- GitLab protected repository and approved CI identity federation.
- Argo CD bootstrap and AppProject governance.
- Artifact Registry repository, signing and scanning workflow.
- Private control-plane connectivity and Cloud DNS design.
- Cloud Logging, Monitoring and cost budget plan.

Run Sections 5, 6, 19 and 20 in order in one dedicated Bash script with jq and an authenticated staging observer. Supply the APPROVED_* values from the change record. Use a clean gcloud configuration without credential overrides or impersonation. Independently verify the Terraform application default credentials, backend and input values.

~~~bash
set -euo pipefail
project=${APPROVED_PROJECT_ID:?}
account=${APPROVED_ACCOUNT:?}
region=${APPROVED_REGION:?}
cluster=gke-staging
[[ $(gcloud auth list --filter=status:ACTIVE --format='value(account)') == "$account" ]]
impersonation=$(gcloud config get-value auth/impersonate_service_account 2>/dev/null)
[[ -z "$impersonation" || "$impersonation" == "(unset)" ]]
gc=(gcloud --account="$account" --project="$project")
"${gc[@]}" projects describe "$project" --format=json |
  jq -se --arg id "$project" --arg number "${APPROVED_PROJECT_NUMBER:?}" 'if length != 1 then error("expected one JSON document") else .[0] end |
    .projectId == $id and (.projectNumber|tostring) == $number and
    .lifecycleState == "ACTIVE"' >/dev/null
gcloud version
terraform version
kubectl version --client
~~~

Stop if the project, organization, region or cluster differs from the approved change.

## 6. Google Cloud APIs and quotas

Required services vary with architecture, but commonly include Kubernetes Engine, Compute Engine, IAM, Artifact Registry, Cloud Logging, Cloud Monitoring and Service Usage.

~~~bash
"${gc[@]}" services list --enabled --format='value(config.name)'
~~~

Check for container, compute, iam, iamcredentials, artifactregistry, logging, monitoring and serviceusage under googleapis.com. Stop on missing dependencies. Enabling APIs is a project-level change and requires appropriate authorization. Review quota and billing before provisioning.

## 7. VPC-native networking

This lab uses IPv4. IPv4 and dual-stack VPC-native clusters use alias IP ranges for IPv4. Single-stack IPv6 clusters use direct address allocation, so the IPv4 capacity calculation below does not apply to them. This example explicitly allocates both secondary ranges. Newer clusters can use a GKE-managed Service range. With the Standard default of 110 Pods per node and default allocation, each node reserves a /24. The /16 provides 256 such blocks before other consumers. Allow space for upgrades and replacement pools.

~~~text
VPC:                  vpc-gke-staging
Subnet primary:       10.50.0.0/20
Pod secondary:        10.60.0.0/16
Service secondary:    10.70.0.0/20
Private services:     dedicated ranges as required
~~~

Ranges are illustrative. Validate overlap with on-premises, peered VPCs, Cloud VPN, Interconnect and recovery regions. Understand GKE IP allocation per node and expected max Pods before selecting secondary ranges.

## 8. Private nodes and control-plane access

Private nodes lack external IPs. Their outbound access to required APIs, registries and approved destinations may rely on Private Google Access, Cloud NAT, firewall rules and DNS.

GKE control-plane access modes and supported private endpoint options vary by cluster configuration and release. Use the currently supported private endpoint/DNS-based access method and authorized management networks. A private node cluster does not automatically imply that every control-plane endpoint is private.

## 9. Cloud NAT and egress

Cloud NAT can provide outbound connectivity for private nodes without public node IPs. Design NAT port capacity, firewall policies, egress logging and cost controls.

Do not assume Cloud NAT is needed for every Google API endpoint; Private Google Access and supported private endpoint patterns may satisfy some access paths. Verify actual traffic and DNS before introducing NAT.

## 10. Firewall rules and DNS

Restrict ingress to approved load balancers, health checks and management paths. Avoid blanket ingress rules. Use Cloud DNS private zones where appropriate and test Kubernetes DNS resolution independently from VPC DNS.

Private API access must be tested from the operator network or approved GitLab runner before a change window.

## 11. Terraform layout

~~~text
gke-foundations/
  terraform/
    versions.tf
    providers.tf
    variables.tf
    project-services.tf
    network.tf
    identities.tf
    gke.tf
    nodepools.tf
    observability.tf
    outputs.tf
    environments/staging.tfvars
  gitops/
    bootstrap/argocd/
    clusters/gke-staging/
      platform/
      applications/
  ci/
    validate-terraform.sh
    validate-manifests.sh
    verify-artifacts.sh
  runbooks/
    cluster-access.md
    workload-identity.md
    network-egress.md
    nodepool-recovery.md
~~~

Use a secure remote Terraform backend such as a dedicated GCS bucket with versioning, encryption, access controls and locking behavior validated for your Terraform version. Never commit state or sensitive plan artifacts.

## 12. Terraform providers and variables

~~~hcl
terraform {
  backend "gcs" {}
  required_version = ">= 1.7.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "= 6.49.2"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

variable "project_id" { type = string }
variable "region" { type = string }
variable "zones" {
  type = list(string)
  validation {
    condition     = length(distinct(var.zones)) == 3 && length(var.zones) == 3
    error_message = "Supply three distinct zones."
  }
}
variable "management_cidr" {
  type = string
  validation {
    condition     = can(cidrnetmask(var.management_cidr)) && try(tonumber(split("/", var.management_cidr)[1]) >= 24, false)
    error_message = "Use an approved IPv4 management range of /24 or narrower for this lab."
  }
}
~~~

Combine Sections 12–16 in one root. Supply an existing restricted bucket and unique prefix at init, commit the reviewed lock file and check provider support before changing versions. Supply project_id, region, zones and management_cidr via reviewed staging inputs. Confirm the actual management source after routing or NAT. The prefix length check alone cannot establish trust.

## 13. Terraform VPC and subnet

~~~hcl
resource "google_compute_network" "gke" {
  name                    = "vpc-gke-staging"
  auto_create_subnetworks = false
}

resource "google_compute_subnetwork" "nodes" {
  name          = "snet-gke-staging"
  region        = var.region
  network       = google_compute_network.gke.id
  ip_cidr_range = "10.50.0.0/20"

  secondary_ip_range {
    range_name    = "gke-pods"
    ip_cidr_range = "10.60.0.0/16"
  }

  secondary_ip_range {
    range_name    = "gke-services"
    ip_cidr_range = "10.70.0.0/20"
  }

  private_ip_google_access = true
}
~~~

Add reviewed firewall, routes, NAT and DNS resources to the complete module. This fragment alone is not a hardened landing zone.

## 14. Terraform GKE Standard regional cluster

~~~hcl
resource "google_container_cluster" "gke" {
  name           = "gke-staging"
  depends_on     = [google_project_iam_member.node_runtime]
  node_locations = var.zones
  lifecycle {
    precondition {
      condition     = alltrue([for z in var.zones : startswith(z, "${var.region}-")])
      error_message = "All zones must belong to the selected region."
    }
  }
  location = var.region

  network    = google_compute_network.gke.id
  subnetwork = google_compute_subnetwork.nodes.id

  networking_mode = "VPC_NATIVE"

  ip_allocation_policy {
    cluster_secondary_range_name  = "gke-pods"
    services_secondary_range_name = "gke-services"
  }

  private_cluster_config {
    enable_private_nodes    = true
    enable_private_endpoint = true
    master_ipv4_cidr_block  = "172.16.0.0/28"
  }
  master_authorized_networks_config {
    private_endpoint_enforcement_enabled = true
    cidr_blocks {
      cidr_block   = var.management_cidr
      display_name = "staging-management"
    }
  }
  node_config {
    service_account = google_service_account.nodes.email
    oauth_scopes    = ["https://www.googleapis.com/auth/cloud-platform"]
    workload_metadata_config { mode = "GKE_METADATA" }
  }

  workload_identity_config {
    workload_pool = "${var.project_id}.svc.id.goog"
  }

  release_channel {
    channel = "REGULAR"
  }

  remove_default_node_pool = true
  initial_node_count       = 1

  deletion_protection = true
}
~~~

Reserve a nonoverlapping control-plane /28. Verify private IP routing from an authorized same-region management host and independently audit DNS endpoint access. The private endpoint setting disables external IP access. Review dataplane, network policy enforcement, telemetry, maintenance and egress separately. Provisioning temporarily creates one default node per zone before removing that pool. Expect a scheduling gap until the separate pools are ready.

## 15. Terraform node pool

~~~hcl
resource "google_container_node_pool" "platform" {
  name           = "platform"
  location       = var.region
  cluster        = google_container_cluster.gke.name
  node_locations = var.zones
  node_count     = 1
  node_config {
    machine_type    = "e2-standard-4"
    service_account = google_service_account.nodes.email
    oauth_scopes    = ["https://www.googleapis.com/auth/cloud-platform"]
    workload_metadata_config { mode = "GKE_METADATA" }
    labels = { workload_tier = "platform" }
  }
  management {
    auto_repair  = true
    auto_upgrade = true
  }
}

resource "google_container_node_pool" "apps" {
  name               = "apps"
  location           = var.region
  cluster            = google_container_cluster.gke.name
  node_locations     = var.zones
  initial_node_count = 1

  autoscaling {
    min_node_count = 1
    max_node_count = 4
  }

  node_config {
    machine_type    = "e2-standard-4"
    service_account = google_service_account.nodes.email
    oauth_scopes = [
      "https://www.googleapis.com/auth/cloud-platform"
    ]
    labels = {
      workload_tier = "applications"
    }
    workload_metadata_config { mode = "GKE_METADATA" }
    metadata = {
      disable-legacy-endpoints = "true"
    }
  }

  management {
    auto_repair  = true
    auto_upgrade = true
  }
}
~~~

The fixed platform pool has three nodes. The application pool starts with three and targets 1–4 per zone, or 3–12 across three zones. Budget for 6–15 steady-state nodes plus surge and replacement capacity. Avoid setting node_count on the autoscaled pool. The platform label has no special scheduling privileges. Select it for controllers and enforce tenant placement through admission policy. OAuth scopes alone grant no IAM permissions.

## 16. GKE node service account

~~~hcl
resource "google_service_account" "nodes" {
  account_id   = "gke-staging-nodes"
  display_name = "GKE staging node identity"
}
resource "google_project_iam_member" "node_runtime" {
  project = var.project_id
  role    = "roles/container.defaultNodeServiceAccount"
  member  = "serviceAccount:${google_service_account.nodes.email}"
}
~~~

The provisioning identity needs iam.serviceAccounts.actAs on this account. Coordinate project IAM ownership and allow for propagation. Grant only required roles for node operation, telemetry and Artifact Registry pulls. Google Cloud IAM roles, GKE workload identities and Kubernetes RBAC are separate trust boundaries.

## 17. Workload Identity Federation for GKE

Workload Identity Federation for GKE allows Kubernetes ServiceAccounts to access Google Cloud APIs without exporting long-lived service account keys. Supported identity principal forms and optional Kubernetes-to-IAM service account linking patterns vary by use case.

Prefer direct resource IAM grants to the Kubernetes workload principal where supported. When using IAM service account impersonation, configure the approved annotation and principal binding precisely.

For the next example, bind a resource-specific read role to the following principal on a disposable target. Use the numeric project number first and the textual project ID in the pool. Identical namespace and ServiceAccount names in clusters sharing a project pool can share this identity. Isolate trust domains and restrict who can create Pods using the account.

~~~text
principal://iam.googleapis.com/projects/PROJECT_NUMBER/locations/global/workloadIdentityPools/PROJECT_ID.svc.id.goog/subject/ns/demo-staging/sa/demo-reader
~~~

## 18. Workload ServiceAccount example

~~~yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: demo-reader
  namespace: demo-staging
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo-reader
  namespace: demo-staging
spec:
  replicas: 2
  selector:
    matchLabels:
      app: demo-reader
  template:
    metadata:
      labels:
        app: demo-reader
    spec:
      serviceAccountName: demo-reader
      nodeSelector:
        workload_tier: applications
        iam.gke.io/gke-metadata-server-enabled: "true"
      securityContext:
        runAsNonRoot: true
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: app
          image: REGION-docker.pkg.dev/PROJECT_ID/demo/app@sha256:REPLACE_WITH_REAL_DIGEST
          securityContext:
            allowPrivilegeEscalation: false
            capabilities:
              drop: ["ALL"]
          resources:
            requests:
              cpu: 100m
              memory: 128Mi
            limits:
              memory: 256Mi
~~~

Precreate demo-staging and use an image with a numeric nonroot user. Replace registry, project and digest placeholders. Grant the exact workload principal minimum IAM permissions to its target resource; no static service account key is required.

## 19. Kubernetes authentication and authorization

~~~bash
umask 077
work=$(mktemp -d)
readonly work
trap 'rm -f -- "$work/config" "$work/config.lock" "$work/info" && rmdir -- "$work"' EXIT
export KUBECONFIG="$work/config"
"${gc[@]}" container clusters describe "$cluster" --region="$region" --format=json > "$work/info"
jq -se --arg p "$project" --arg r "$region" --arg c "$cluster" 'if length != 1 then error("expected one JSON document") else .[0] end |
  .name == $c and .location == $r and .status == "RUNNING" and
  .workloadIdentityConfig.workloadPool == ($p + ".svc.id.goog") and
  .privateClusterConfig.enablePrivateNodes == true and
  .privateClusterConfig.enablePrivateEndpoint == true and
  (.privateClusterConfig.privateEndpoint | strings | length > 0) and
  (.masterAuth.clusterCaCertificate | strings | length > 0)' "$work/info" >/dev/null
"${gc[@]}" container clusters get-credentials "$cluster" --region="$region" --internal-ip
ctx="gke_${project}_${region}_${cluster}"
# Trust only this freshly generated configuration. Inspect plugin arguments and environment separately.
[[ $(kubectl config current-context) == "$ctx" ]]
k=(kubectl --kubeconfig="$KUBECONFIG" --context="$ctx" --namespace=demo-staging)
"${k[@]}" config view --minify --raw -o json |
  jq -se --arg ctx "$ctx" --slurpfile info "$work/info" 'if length != 1 then error("expected one JSON document") else .[0] end |
    .clusters[0].cluster as $c |
    ."current-context" == $ctx and (.contexts|length) == 1 and
    .contexts[0].name == $ctx and (.clusters|length) == 1 and (.users|length) == 1 and
    .contexts[0].context.cluster == .clusters[0].name and
    .contexts[0].context.user == .users[0].name and
    ($info | length) == 1 and $c["certificate-authority"] == null and
    $c["tls-server-name"] == null and $c["proxy-url"] == null and
    $c.server == ("https://" + $info[0].privateClusterConfig.privateEndpoint) and
    $c["certificate-authority-data"] == $info[0].masterAuth.clusterCaCertificate and
    ($c["insecure-skip-tls-verify"] != true) and
    .users[0].user.exec.command == "gke-gcloud-auth-plugin"' >/dev/null
"${k[@]}" auth can-i list pods
rc=0
answer=$("${k[@]}" auth can-i get secrets) || rc=$?
[[ $rc == 1 && $answer == no ]]
~~~

Run without shell tracing. Keep raw config out of logs. This observer should list Pods and receive an explicit denial for getting Secrets. A connection error fails the test. Check list and watch permissions separately. Verify the actual Kubernetes subject against the approved observer before relying on results. Authentication success does not imply authorization. Apply least-privilege Kubernetes RoleBindings and review GKE IAM permissions.

## 20. Artifact Registry integration

Use Artifact Registry repositories with restricted writer identities and approved pull permissions for nodes. Deploy immutable digests, scan images and enforce signed artifacts through a supported admission control mechanism.

~~~bash
"${gc[@]}" artifacts repositories list --location="$region"
"${k[@]}" get pods -o wide
~~~

Grant roles/artifactregistry.reader to the node account on the specific repository, including across projects. Never embed Artifact Registry credentials in Git. Distinguish node image-pull identity from the application workload identity used for Google APIs.

## 21. Argo CD bootstrap

Install a pinned Argo CD release through an approved bootstrap process, configure SSO, restricted AppProjects and trusted repositories, and place controllers on stable capacity.

~~~text
Terraform -> VPC / GKE / IAM / node pools
      |
Approved bootstrap -> Argo CD
      |
Platform AppProject -> policy, ingress, CSI, observability
      |
Application AppProjects -> workloads and namespaces
      |
GitLab CI -> verified digest -> protected GitOps MR
      |
Argo CD -> desired Kubernetes state
~~~

Avoid Terraform and Argo CD managing the same Kubernetes resources.

## 22. GitLab CI example

~~~yaml
workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true"'
stages: [validate, policy, plan]

terraform_validate:
  rules:
    - when: on_success
  stage: validate
  image: registry.example.internal/ci/terraform-gcp@sha256:REPLACE_WITH_VERIFIED_DIGEST
  script:
    - terraform -chdir=terraform fmt -check
    - terraform -chdir=terraform init -backend=false -lockfile=readonly
    - terraform -chdir=terraform validate

policy:
  rules:
    - when: on_success
  stage: policy
  image: registry.example.internal/ci/policy-tools@sha256:REPLACE_WITH_VERIFIED_DIGEST
  script:
    - ./ci/check-gke-security.sh
    - ./ci/check-gke-networking.sh

plan:
  stage: plan
  rules:
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true"'
  image: registry.example.internal/ci/terraform-gcp@sha256:REPLACE_WITH_VERIFIED_DIGEST
  script:
    - ./ci/create-reviewed-plan.sh
~~~

Internal images/scripts are placeholders. Run validation and policy checks without cloud credentials on isolated runners. Require protected runners for plans and restrict federation by project, audience and protected ref. The plan script must initialize the approved backend with the locked provider, verify inputs and bind the reviewed plan to the commit. Use GitLab-to-Google Cloud Workload Identity Federation for short-lived CI access where supported; protect plan artifacts and require independent apply approval.

## 23. GKE security baseline

- Organization Policy and project isolation.
- Private nodes and approved control-plane endpoint access.
- Least-privilege Google Cloud IAM and Kubernetes RBAC.
- Workload Identity Federation for GKE.
- Shielded GKE Nodes where supported.
- NetworkPolicy enforcement and restricted egress.
- Pod Security Admission and approved policy controller.
- Artifact Registry scanning and signed image admission.
- Secret Manager/CSI or approved external secret delivery.
- Audit logs and protected GitOps repositories.

Feature availability differs between Standard and Autopilot. Test admission policy against platform add-ons before enforcement.

## 24. Observability and upgrades

Configure Cloud Logging, Cloud Monitoring, Managed Service for Prometheus and SRE dashboards. Monitor node readiness, unschedulable Pods, DNS, ingress, persistent storage, workload identity, Argo CD reconciliation and cost.

Select a GKE release channel and maintenance windows. Review supported Kubernetes versions, node image compatibility, deprecated APIs and backup/restore before upgrades. Do not assume control-plane downgrades are a standard recovery mechanism.

## 25. Lab A — GCP project and IAM preflight

1. Verify organization, project, billing and region.
2. Inspect enabled APIs and quota.
3. Review project IAM and Organization Policy.
4. Verify approved cost budget and labels.
5. Confirm network ownership.
6. Save redacted evidence.

**Pass:** staging changes are limited to approved project.

## 26. Lab B — Terraform VPC foundation

1. Create custom VPC and node subnet.
2. Define secondary Pod and Service ranges.
3. Validate no overlap with connected networks.
4. Review firewall and Cloud NAT plan.
5. Run Terraform plan and protected approval.
6. Verify created network.

**Pass:** VPC-native networking is repeatable.

## 27. Lab C — Regional GKE Standard cluster

1. Pin Terraform provider and approved GKE release channel.
2. Provision regional private-node GKE cluster.
3. Configure workload pool and approved endpoint access.
4. Verify control-plane status.
5. Verify node pools and zone placement.
6. Record baseline.

**Pass:** cluster is healthy and securely accessible.

## 28. Lab D — Private node egress

1. Inspect node external IPs.
2. Validate Private Google Access.
3. Test approved Google API and Artifact Registry access.
4. Simulate restricted egress in isolated test.
5. Inspect NAT/firewall/DNS.
6. Restore required connectivity.

**Pass:** private nodes function without broad public ingress.

## 29. Lab E — GKE authentication and RBAC

1. Install gke-gcloud-auth-plugin.
2. Obtain cluster credentials.
3. Verify read-only namespace access.
4. Check denial with auth can-i get secrets without retrieving sensitive data.
5. Confirm denial and audit.
6. Revoke temporary test access.

**Pass:** authentication and authorization are separate.

## 30. Lab F — Workload Identity Federation

1. Create synthetic Kubernetes ServiceAccount.
2. Grant scoped Google API permission to exact workload principal.
3. Deploy synthetic workload.
4. Test authorized read.
5. Check denied write permission via testIamPermissions on a supported target and verify a different account cannot read it.
6. Remove test permission.

**Pass:** no service account key file is required.

## 31. Lab G — Artifact Registry pull

1. Create private staging repository.
2. Grant node identity required pull permission.
3. Push synthetic digest-pinned image.
4. Deploy it to GKE.
5. Use a separate disposable repository without pull permission and a fresh uncached digest.
6. Grant scoped reader access there, verify successful pull and remove the disposable grant after cleanup.

**Pass:** image pull is identity-controlled.

## 32. Lab H — Node pool placement

1. Create separate user pool.
2. Apply workload node selectors.
3. Verify placement and AZ distribution.
4. Introduce invalid selector in test namespace.
5. Observe Pending scheduler event.
6. Restore valid placement.

**Pass:** scheduling constraints are diagnosable.

## 33. Lab I — Cluster Autoscaler

1. Configure safe autoscaling bounds.
2. Deploy synthetic workload with CPU requests.
3. Scale replicas beyond current capacity.
4. Observe autoscaler events and new nodes.
5. Reduce replicas.
6. Verify scale-down and cost.

**Pass:** scaling operates within approved bounds.

## 34. Lab J — DNS and Service connectivity

1. Deploy synthetic API and Service.
2. Verify addresses of ready endpoints in EndpointSlices and identify the configured DNS provider, such as kube-dns or Cloud DNS.
3. Resolve internal DNS from test Pod.
4. Test inter-namespace access.
5. Simulate wrong Service name.
6. Restore and record evidence.

**Pass:** service discovery is reliable.

## 35. Lab K — Ingress and TLS

1. Verify the supported managed Ingress or Gateway controller is enabled and select an internal class.
2. Deploy internal synthetic endpoint.
3. Configure test DNS and TLS.
4. Verify backend health.
5. Simulate wrong backend selector.
6. Restore healthy routing.

**Pass:** ingress is private where required and functional.

## 36. Lab L — Persistent storage baseline

1. Verify Persistent Disk CSI driver.
2. Create disposable StorageClass and PVC.
3. Deploy synthetic stateful Pod.
4. Write test data and checksum.
5. Restart Pod and verify integrity.
6. Document topology and reclaim behavior.

**Pass:** storage survives Pod restart.

## 37. Lab M — Argo CD bootstrap

1. Install pinned Argo CD release.
2. Configure SSO and restricted AppProjects.
3. Register approved GitOps repository.
4. Sync synthetic application.
5. Test denied cluster-scoped resource.
6. Capture revision and health evidence.

**Pass:** GitOps scope is enforced.

## 38. Lab N — GitLab protected promotion

1. Build and test synthetic image.
2. Generate SBOM, scan and sign digest.
3. Propose GitOps MR.
4. Obtain CODEOWNERS approval.
5. Verify Argo CD reconciliation.
6. Revert via reviewed MR.

**Pass:** promotion and rollback are traceable.

## 39. Lab O — Monitoring and incident response

1. Enable approved Cloud Logging and Monitoring.
2. Validate node/Pod metrics and audit events.
3. Trigger synthetic Pod failure.
4. Confirm alert delivery and runbook link.
5. Restore application.
6. Measure detection and recovery.

**Pass:** operational events are observable.

## 40. Troubleshooting — eighteen scenarios

| # | Symptom | Likely cause | Safe remediation |
| --- | --- | --- | --- |
| 1 | GKE creation fails | API/quota/IAM | Inspect GCP operation |
| 2 | VPC secondary range conflict | CIDR overlap | Correct approved ranges |
| 3 | Private endpoint unreachable | DNS/network | Restore authorized path |
| 4 | gcloud auth plugin fails | Missing plugin/identity | Repair client auth |
| 5 | kubectl Forbidden | IAM or RBAC | Verify subject and both authorization paths |
| 6 | Nodes cannot pull images | Artifact Registry IAM/egress | Repair pull path |
| 7 | Private nodes lack egress | NAT/Private Google Access | Fix approved egress |
| 8 | Workload API denied | WIF principal IAM | Correct resource role |
| 9 | Workload uses wrong identity | KSA/annotation/config | Repair trust |
| 10 | Pods Pending | Affinity/taints/resources | Inspect scheduler |
| 11 | Autoscaler not scaling | Quota/limits/constraints | Restore capacity |
| 12 | Service DNS failures | Upstream/network | Restore DNS |
| 13 | Ingress backend unhealthy | Selector/health checks | Restore endpoints |
| 14 | PVC Pending | CSI/topology | Inspect provisioning |
| 15 | Admission denies workload | Pod policy | Fix compliant manifest |
| 16 | Argo CD OutOfSync | Drift/permission | Reconcile Git |
| 17 | Audit logs missing | Logging configuration | Restore collection |
| 18 | Upgrade stalls | PDB/API compatibility | Restore headroom |

## 41. Runbook — GKE cluster provisioning failure

1. Verify project, region, APIs and billing.
2. Inspect Terraform plan and GCP operation.
3. Check IAM, quotas and VPC secondary ranges.
4. Validate private endpoint and node service account.
5. Repair approved dependencies.
6. Reconcile partial resources with state, generate a fresh plan and obtain approval before retrying.
7. Document RCA and cost.

## 42. Runbook — private control-plane connectivity outage

1. Confirm GKE cluster status in Google Cloud.
2. Verify operator identity and auth plugin.
3. Inspect endpoint access mode, DNS and routes.
4. Test from approved management network.
5. Restore private access without broad public exposure.
6. Validate kubectl and Argo CD.
7. Record evidence.

## 43. Runbook — Workload Identity Federation incident

1. Identify Kubernetes ServiceAccount and workload principal.
2. Review workload pool, annotations if used and IAM bindings.
3. Inspect Google API authorization and audit logs.
4. Restore exact principal trust and scoped permissions.
5. Test allowed and denied operations.
6. Remove obsolete keys and permissions.
7. Document preventive checks.

## 44. Runbook — node pool or networking incident

1. Identify affected nodes, AZs and workloads.
2. Inspect scheduler, autoscaler and quota.
3. Review Pod/Service secondary ranges and firewall.
4. Validate private node egress and Artifact Registry.
5. Restore approved node/network capacity.
6. Confirm SLO and data integrity.
7. Update capacity forecast.

## 45. Runbook — GitOps bootstrap recovery

1. Confirm GKE cluster and system capacity.
2. Restore pinned Argo CD controllers and CRDs.
3. Reapply approved repositories and AppProjects.
4. Reconcile platform components before apps.
5. Verify Workload Identity, ingress and storage.
6. Confirm Git revision and SLO.
7. Archive incident evidence.

## 46. Evidence template

~~~text
Change / lab ID:
GCP organization, project, region and cluster:
Terraform state and plan references only, version:
GKE mode, release channel and Kubernetes version:
VPC, node subnet, Pod/Service secondary ranges:
Private endpoint, DNS and egress:
Node pools, AZs, quota and autoscaling:
Google IAM and Kubernetes RBAC:
Workload Identity Federation principal:
Artifact Registry repository and image digest:
GitLab pipeline and GitOps MR:
Argo CD project, revision and health:
Cloud Logging/Monitoring evidence:
Persistent storage and backup:
SLO, recovery time and budget:
Owner and reviewer:
~~~

## 47. Scored operational readiness

| Domain | Points | Evidence |
| --- | ---: | --- |
| GCP project, IAM and Terraform | 20 | Approved IaC and roles |
| Regional GKE and node pools | 20 | Healthy nodes, autoscaling |
| VPC-native network and private access | 20 | CIDR, DNS and egress tests |
| Workload identity and Artifact Registry | 15 | Allowed/denied access |
| GitLab and Argo CD governance | 10 | Protected promotion/rollback |
| Observability and recovery | 10 | Alerts and runbooks |
| FinOps and documentation | 5 | Budget and evidence |
| **Total** | **100** | |

**Pass:** at least 85/100 with no critical failure: wrong project, unauthorized public API exposure, unscoped privileged access, static service account keys in workloads, unreviewed GitOps promotion or missing cluster recovery plan.

## 48. Final acceptance checklist

- [ ] Approved project, region, APIs and budget confirmed.
- [ ] Terraform state secured and plan reviewed.
- [ ] GKE Standard versus Autopilot choice documented.
- [ ] Regional availability and node pools validated.
- [ ] VPC-native secondary ranges nonoverlapping.
- [ ] Private endpoint access and node egress tested.
- [ ] Google IAM and Kubernetes RBAC scoped.
- [ ] Workload Identity Federation positive/negative tests passed.
- [ ] Artifact Registry pull and signed digest verified.
- [ ] Argo CD AppProjects and GitLab MR protections tested.
- [ ] Persistent storage and backup approach reviewed.
- [ ] Cloud Logging/Monitoring and alerts operational.
- [ ] Fifteen hands-on labs completed.
- [ ] Eighteen troubleshooting scenarios reviewed.
- [ ] Five production runbooks validated.
- [ ] Evidence and operational owners accepted.

After assessment, suspend reconciliation for disposable targets before removing them. Confirm backups and reclaim policies, remove test load balancers and volumes through their owners and check for residual charges. For approved cluster retirement, separately review and apply a change setting deletion_protection to false before reviewing a scoped teardown plan. Preserve shared resources and audit evidence.

## 49. Knowledge check

1. What are the operational differences between GKE Standard and Autopilot?
2. How does this design allocate Pod and Service addresses?
3. Why do private nodes require explicit egress planning?
4. How do Google IAM and Kubernetes RBAC differ?
5. What does Workload Identity Federation for GKE replace?
6. Why is Artifact Registry pull identity distinct from workload identity?
7. Why does a regional cluster not guarantee multi-region DR?
8. How should Terraform and Argo CD resource ownership be divided?
9. What can block GKE node autoscaling?
10. Which evidence demonstrates production readiness?

**Answer guide**

1. Standard exposes pool configuration. Autopilot manages underlying capacity and enforces workload constraints.
2. Pods receive addresses from per-node alias blocks. This design reserves a separate Service range for virtual IPs.
3. Nodes need permitted DNS and outbound paths for pulls and APIs.
4. IAM controls Google resources and can authorize Kubernetes operations. RBAC grants permissions on Kubernetes objects. Audit both.
5. Federation replaces exported keys with short-lived credentials.
6. The kubelet pulls before the application runs.
7. The control plane still depends on one region. Test restoring data and traffic in a second region.
8. Assign cloud infrastructure to Terraform and delegated manifests to Argo CD.
9. Check scheduler constraints, requests, pool limits, quota, address space and zonal availability.
10. Use redacted plans, identity denials, placement, rollout, alert and timed restore evidence. A restart alone cannot demonstrate backup recovery.

## 50. References

- [GitLab job rules and merge request defaults](https://docs.gitlab.com/ci/jobs/job_rules/)
- [Google Kubernetes Engine documentation](https://docs.cloud.google.com/kubernetes-engine/docs)
- [Kubernetes EndpointSlice conditions](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [GKE cluster architecture](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/cluster-architecture)
- [GKE Autopilot overview](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/autopilot-overview)
- [GKE VPC-native networking](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/alias-ips)
- [GKE private nodes](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/latest/network-isolation)
- [Workload Identity Federation for GKE](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity)
- [GKE IAM](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/access-control)
- [GKE Cluster Autoscaler](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/cluster-autoscaler)
- [Artifact Registry](https://docs.cloud.google.com/artifact-registry/docs)
- [GKE Observability](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/observability)
- [Terraform Google Provider](https://registry.terraform.io/providers/hashicorp/google/6.49.2/docs)
- [Argo CD](https://argo-cd.readthedocs.io/en/stable/)
- [GitLab CI/CD](https://docs.gitlab.com/ci/)
- [Configure workload identity](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/workload-identity)
- [Node service accounts](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/service-accounts)
- [Service discovery](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/about-service-discovery)
- [Regional clusters](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/regional-clusters)
- [Pod address allocation](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/flexible-pod-cidr)
- [Cluster credentials](https://docs.cloud.google.com/sdk/gcloud/reference/container/clusters/get-credentials)
- [GKE image pulls](https://docs.cloud.google.com/artifact-registry/docs/integrate-gke)
- [GCS backend](https://developer.hashicorp.com/terraform/language/backend/gcs)

---

[Chapter 075](../15-azure-aks/075-aks-enterprise-gitops-production-operations-disaster-recovery-capstone.md) · [Chapter 077](077-gke-node-pools-autoscaling-scheduling-production-capacity-management.md)

**Chapter 076 complete — Part 16: Google Kubernetes Engine started.**
- [jq input handling and slurp mode](https://jqlang.org/manual/)

---

[← Previous · 075](../15-azure-aks/075-aks-enterprise-gitops-production-operations-disaster-recovery-capstone.md) · [GitOps index](../README.md) · [Next · 077 →](077-gke-node-pools-autoscaling-scheduling-production-capacity-management.md)
