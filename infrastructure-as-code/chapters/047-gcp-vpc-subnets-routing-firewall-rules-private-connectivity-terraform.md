# Chapter 047 — GCP VPC, Subnets, Routing, Firewall Rules and Private Connectivity with Terraform

[← 046](046-google-cloud-infrastructure-as-code-foundations-terraform-google-provider.md) · [Part 10](../README.md#part-10) · [Contents](../README.md) · [Lab 047](../labs/chapter-047/) · [048 →](048-gcp-iam-cloud-kms-secret-manager-secure-infrastructure-terraform.md)

**Part 10 — Google Cloud Platform | Chapter 047/120**  
**Audience:** Platform engineers, SREs, DBREs, network security, incident responders  
**Prerequisites:** Chapters 046, 026–035; Terraform 1.12.2 (tested plan JSON 1.2), Python >=3.9, Bash. Approved GCP project for optional cloud work.

> **Execution boundary:** Required exercises use only built-in Terraform `terraform_data` resources and JSON policy fixtures; no cloud credentials or billable infrastructure required. `examples/google-vpc.tf.example` is **review-only**, not a complete production network. Live connectivity, packet traces, IAM and security acceptance remain pending.

## 1. Learning objectives

Explain GCP global VPCs and regional subnets, IPv4 allocation, dual-stack considerations, Shared VPC, peering, Private Service Connect (PSC), Private Google Access, Cloud NAT, Cloud Router, Cloud DNS, Cloud VPN, Interconnect, firewall rules/policies, hierarchical policies and route selection. Design secure GKE/Cloud SQL/VM access without indiscriminate internet exposure. Implement an offline Terraform network contract and fail-closed security gate, simulate network failures and prepare SRE/DBRE runbooks.

## 2. Enterprise network architecture

| Traffic | Path to verify |
|---|---|
| Private nodes to supported Google APIs | API DNS, subnet Private Google Access, suitable routes and egress rules |
| Internal IPv4 VM to an internet destination | Matching route to the default internet gateway, permitted egress and regional Public NAT coverage |
| Workload to Cloud SQL | Supported private services access or PSC endpoint, DNS, TLS and database credentials |
| On-premises to app VM | VPN or Interconnect, route exchange using Cloud Router, scoped firewall allow and return path |

The Shared VPC host owns network resources. Service projects attach authorized workloads. These are separate traffic paths.

**Critical distinctions:** A GCP VPC is a **global** logical network; subnets are **regional**. VPC peering does not automatically provide transitive routing. PSC connects consumers to supported services; private services access (service networking) is a distinct pattern used by some managed services. Private Google Access enables internal-only VM access to supported Google APIs, while Cloud NAT supports outbound translation for workloads without external IPs. Neither implies that an arbitrary public SaaS endpoint is privately reachable.

## 3. VPC modes and IP address design

On Shared VPC, distinguish the host project that owns the network from the service project that owns the workload. Run the network inventory against the approved host project. Check DNS ownership separately.

For the optional direct gcloud session, export EXPECTED_GCP_ACCOUNT, EXPECTED_GCP_PROJECT_ID and EXPECTED_GCP_PROJECT_NUMBER from trusted inventory. Use a clean profile without impersonation or [credential overrides](https://docs.cloud.google.com/sdk/docs/authenticate).

Use custom-mode VPCs for explicit subnet ownership. Avoid auto-mode in regulated multi-environment platforms: automatic subnets can collide with hybrid ranges. Allocate CIDRs from a central registry; validate overlaps across GCP regions, AWS VPCs, Azure VNets, data centers and Kubernetes Pod/Service secondary ranges. IPv6 support and dual-stack constraints vary by resource; confirm before enabling.

| Layer | Example CIDR | Owner | Constraint |
|---|---|---|---|
| Production subnet | 10.84.0.0/20 | Network platform | no overlap |
| GKE Pods secondary | 10.88.0.0/16 | GKE platform | distinct from subnet/Services |
| GKE Services secondary | 10.89.0.0/20 | GKE platform | distinct from Pods |
| Hybrid on-prem | 10.200.0.0/16 | Enterprise network | route-advertisement review |

All ranges above are illustrative. Reserve room for node growth, alias IP allocation and future regions. For VPC-native GKE, subnet secondary IP ranges and Pod density affect scale. Readdressing production ranges can be disruptive.

**Capacity exercise.** Google Cloud reserves four addresses in a primary IPv4 subnet. A /20 therefore has 4,092 usable addresses before workload allocations. Secondary ranges follow different reservation rules. With the example VPC-native GKE allocation of one /24 per node, a /16 Pod range contains 256 blocks. At 240 nodes plus 20 surge nodes, 260 blocks are needed. Four blocks are missing even though the primary subnet has room. Recalculate using the actual maximum Pods per node, surge settings and Service address model.

| Lab environment | Primary | Pods | Services |
|---|---|---|---|
| Dev | 10.64.0.0/20 | 10.68.0.0/16 | 10.69.0.0/20 |
| Staging | 10.74.0.0/20 | 10.78.0.0/16 | 10.79.0.0/20 |
| Prod | 10.84.0.0/20 | 10.88.0.0/16 | 10.89.0.0/20 |

Reserve 10.100.0.0/16 separately for private services access in this exercise. The lab pins a fictional RFC1918 inventory for connected environments. Google Cloud supports additional address models. Compare all allocations with real IPAM before any use.

## 4. Routing and egress

GCP route selection considers applicable routes, destinations, priorities and next-hop types; never infer an exact path solely from a Terraform route block. Cloud Router dynamically exchanges routes using BGP with supported hybrid connectivity; it is not an ordinary packet-forwarding VM. Cloud NAT translates outbound traffic and does not permit unsolicited inbound connections. Configure sufficient NAT IP/port capacity and monitor port exhaustion during batch ingestion or Kubernetes scale-outs. Private Google Access is configured at subnet level where applicable, and API DNS choices (e.g., restricted/private Google API VIPs) require explicit DNS and route design.

Use route advertisements, firewall policies and Cloud DNS resolution as a coordinated design. GCP routes and firewall rules are separate: reachability requires both a path and permission.

For [Google Cloud Public NAT](https://docs.cloud.google.com/nat/docs/public-nat), check the actual source after any Pod masquerading. Verify gateway region, primary or secondary range coverage, port allocation and an applicable static route with default internet gateway next hop. A more specific route through a hybrid appliance can bypass this path. Public NAT does not require a BGP session. Dynamic routing mode affects the regional scope of learned routes. Inspect routes in both directions and check policy-based routing before comparing prefix lengths and priorities.

## 5. Firewall rules and hierarchical policy

GCP VPC firewall rules are stateful, with direction, priority, action, protocol/ports and targets (network tags or service accounts). Evaluate implied rules and hierarchical/global/regional network firewall policies in the actual organization. Prefer explicit source ranges, destination service identities and approved port sets; never use `0.0.0.0/0` ingress to SSH, RDP, PostgreSQL, Elasticsearch, Redis, MongoDB or Kafka. Logging for relevant allow/deny decisions supports incident reconstruction, but log availability/coverage must be validated.

**Least-privilege baseline:** ingress only from approved ingress/load-balancer health-check and application tiers; database port access only from approved workloads; egress to Google APIs and approved services, with DNS and NTP dependencies understood. Firewall policies should be versioned and tested before promotion.

Within classic VPC firewall rules, lower priority numbers take precedence. A deny wins over an allow at equal priority for the same traffic. The implied rules deny ingress and allow egress at 65535. Review policy evaluation order and delegation before interpreting local rules. Check IPv6 independently.

The sample allows TCP 443 from 10.200.10.0/28 to VMs using the dedicated application service account. Its separate TCP deny at 1000 matches all IPv4 sources, including private addresses, on the listed ports across VM targets. It can block intended internal administration and self-managed database access. It cannot configure a managed Cloud SQL firewall. Review exceptions before deployment. Retest with fresh connections after changes.

## 6. Shared VPC and environment boundaries

Shared VPC separates network ownership (host project) from workload ownership (service projects). IAM roles for attaching resources to shared subnets and network administration must be scoped carefully. Use separate dev/staging/prod projects and state backends, explicit subnet attachments and cross-project firewall ownership. VPC peering can connect distinct networks but is not transitive and has overlapping CIDR restrictions. PSC and Cloud VPN/Interconnect solve different problems.

Grant Compute Network User on only the required shared subnets where feasible. Check the workload service agents separately. A service project admin does not automatically own host-project routes or firewall policies. In a Shared VPC incident, collect host network evidence and service-project application evidence under their respective identities.

## 7. Private connectivity to data services

For Cloud SQL for PostgreSQL, choose supported private IP / private services access or PSC design based on engine, edition, location and service support. Verify DNS, service networking, IP range allocation, TLS and IAM database authentication where supported. For GKE, account for control-plane endpoint mode, authorized networks/private access, Pod secondary ranges, Cloud NAT and Artifact Registry connectivity. For Memorystore and managed search or message systems, verify the product's actual private connectivity pattern rather than assuming a generic private endpoint exists.

**Private services access (PSA).** Reserve an allocated producer range outside workload subnets and establish the Service Networking connection. Check free address space, peering and hybrid route exchange. A peered client cannot assume transit through another VPC.

**Private Service Connect (PSC).** For a supported Cloud SQL instance, verify the allowed consumer project, regional forwarding rule, reserved consumer IP and accepted connection. Check the service DNS name from the actual client. A successful endpoint connection alone does not establish database authentication. Verify TLS and run a read-only application query.

## 8. Observability, reliability and costs

Enable VPC Flow Logs at appropriate sampling/metadata settings and retention, firewall logs, Cloud NAT logs/metrics, VPN/Interconnect/BGP health and Cloud DNS telemetry. Alert on packet drops, denied connections, NAT port allocation errors, DNS SERVFAIL/NXDOMAIN, route changes, BGP down, PSC endpoint errors and unexpected egress spend. Flow Logs are sampled/aggregated and are **not** a complete packet capture. Include cross-region and cross-zone egress, NAT, Cloud VPN, Interconnect and logging charges in FinOps review.

## 9. Terraform architecture

Separate network foundations, shared service projects, firewall policy, hybrid connectivity and workload attachments into modules. Pin provider version and Terraform CLI; use separate GCS state and identities per environment. Review `terraform plan` for subnet replacement, route withdrawal, firewall policy removal, PSC endpoint recreation and secondary range changes. Do not rely on `prevent_destroy` alone for data-plane safety.

~~~text
network-foundation/
  project-api-enablement/
  shared-vpc-host/
  subnets-and-secondary-ranges/
  firewall-and-hierarchical-policies/
  nat-router-dns/
  private-service-connect/
  service-project-attachments/
  observability-and-runbooks/
~~~

## 10. Executable hands-on labs

Directory: `infrastructure-as-code/labs/chapter-047/`.

### Lab A — Offline network architecture contract

Start a fresh Bash session at the repository root with private local storage, a clean Terraform environment and no cloud credentials. All IDs are fictional. The offline root requires Terraform 1.8.0 or later within the configured version range. Use 1.12.2 to reproduce the reference run. Terraform 1.7.5 omits `complete` and `applyable` from this plan. The gate requires both flags and compares planned contract values with the reviewed inputs.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-047"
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
python3 "$lab/network_gate.py" --initial-dev dev-plan.json
terraform show dev.tfplan
~~~

Review all four local creations, their attributes and outputs. Stop if the provider, inputs or operations are unexpected.

~~~bash
printf '%s\n' terraform_data.{connectivity,firewall,operations,vpc}_contract > expected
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

The wrapper independently rejects unsafe metadata and a replacement, runs Python tests and verifies a fresh local dev plan. Use --policy-only to skip Terraform explicitly. The synthetic positive fixture permits a firewall update and three no-ops. Change just the firewall source range to 0.0.0.0/0 in a private copy of the safe manifest and expect exit 1 when paired with the safe plan. Exit 2 indicates unreadable input or bad invocation.

The Python checks pin the teaching policy and exact input set. Protect the code and fixtures together. The dev gate checks inputs, addresses, provider and actions. Review actual attributes separately. Synthetic claims cannot demonstrate live Google Cloud compliance, effective access or recovery.

### Lab C — Optional approved GCP sandbox plan

The offline gate compares a declared HTTPS allow rule, project mapping, CIDR inventory and Public NAT path. It cannot evaluate live packet flows or arbitrary provider plans. The Google 6.50.0 example models a standalone IPv4 VPC, primary and secondary ranges, flow logging and two firewall rules. Supply an approved existing app_service_account email. The example uses the production-shaped fictional ranges. Replace them with approved sandbox allocations before any plan. It omits workload attachment, hybrid links, NAT, DNS and managed service connections.

1. Verify GCP project ID/number, billing, API enablement, IAM, Shared VPC ownership and organization policy.
2. Inspect `examples/google-vpc.tf.example` as a **separate Terraform root**; its review-only resources can be billable if applied.
3. Confirm subnet/secondary ranges, route overlap, approved firewall targets, DNS, NAT capacity, Private Google Access and connectivity to downstream services.
4. Run `terraform init`, `terraform validate`, `terraform plan` and peer-review all changes; never auto-apply.
5. With change approval, validate isolated sandbox connectivity using non-sensitive workloads, record flow logs and route decisions, and clean up after acceptance.

## 11. Production SRE/DBRE incident scenarios

| Incident | Symptoms | Investigation | Recovery |
|---|---|---|---|
| Subnet CIDR overlap | peering/hybrid connection fails | IP registry, routes, allocated ranges | redesign before apply |
| Firewall regression | new TCP connections time out | firewall logs, rule priority/targets | restore narrow known-good policy |
| Cloud SQL inaccessible | DB connection timeout | DNS, PSC/PSA, TLS, network path | recover private service path |
| GKE image pulls fail | ImagePullBackOff | Google API DNS, Private Google Access, registry IAM and any required public egress | restore approved egress |
| NAT exhaustion | intermittent outbound failures | NAT port metrics, VM/POD scaling | increase ports/IP capacity |
| DNS outage | SERVFAIL / NXDOMAIN | Cloud DNS zones, forwarders, resolvers | rollback DNS and verify queries |
| Hybrid BGP flap | on-prem connectivity loss | Cloud Router/BGP, tunnel status | fail over and validate routes |
| PSC endpoint unavailable | private service errors | endpoint status, producer acceptance | restore service attachment/path |
| Unexpected public egress | cost/security alert | routes, NAT, firewall, flow logs | quarantine and remediate |
| Terraform subnet replace | destructive plan | state drift, immutable arguments | block, plan migration |

## 12. Troubleshooting command examples

In a separate authorized session confirm the active principal and project numbers as in Chapter 046. Export the approved host project, DNS project, network, region and router names. Use only the commands relevant to the installed services. Protect output containing network inventory.

~~~bash
set -euo pipefail
: "${HOST_PROJECT:?}" "${NETWORK:?}" "${REGION:?}" "${ROUTER:?}" "${DNS_PROJECT:?}"
gcloud compute networks describe "$NETWORK" --project="$HOST_PROJECT"
gcloud compute networks subnets list --project="$HOST_PROJECT"
gcloud compute routes list --project="$HOST_PROJECT"
gcloud compute networks get-effective-firewalls "$NETWORK" --project="$HOST_PROJECT"
gcloud compute routers get-status "$ROUTER" --region="$REGION" --project="$HOST_PROJECT"
gcloud compute routers nats list --router="$ROUTER" --region="$REGION" --project="$HOST_PROJECT"
gcloud compute vpn-tunnels list --project="$HOST_PROJECT"
gcloud dns managed-zones list --project="$DNS_PROJECT"
~~~

Filter results to the incident VPC. Route inventory alone cannot establish the selected path. Compare router status, workload interface rules and Connectivity Tests with fresh probes. For an HTTP 403 inspect the responding proxy or service and its authorization logs. A direct VPC packet drop cannot generate an HTTP response.

**Sandbox exercise.** Record an expected working HTTPS connection and an expected denial from a separate unapproved test source. Confirm the target identity and exact rule that matched. If DNS returns an unexpected IP, stop before connecting. Revert only the reviewed test change and verify service health.

## 13. Runbooks

**Pre-change:** record project, network owner, source/destination, subnet CIDRs, secondary ranges, firewall policy priority, DNS, routes, NAT, private service endpoints, ticket and rollback. Block overlap or delete/replace changes.

**Database unreachable:** coordinate DBRE; verify client DNS resolution, VPC/PSC/PSA routing, firewall and service health; test TLS and authenticated queries; do not open public DB access as a shortcut.

**NAT port exhaustion:** inspect metrics, connections per VM/pod and autoscaling; expand NAT capacity under approval and validate downstream API latency and error budgets.

**Firewall incident:** preserve change/audit evidence; identify effective policy and target; restore narrowly scoped prior rule and monitor traffic.

**Hybrid outage:** assess BGP sessions, tunnel status, advertisements and route priorities; fail over approved path, measure recovery and application connectivity.

**DNS failure:** verify authoritative zones, private zone attachment, forwarding, TTL and resolver logs; roll back offending record/zone link and confirm DB/GKE access.

**Disaster recovery:** validate network, identity, DNS, KMS and data dependencies together; record measured RPO/RTO. Recreating VPCs does not restore database contents.

## 14. Acceptance (100 points)

| Domain | Points |
|---|---:|
| VPC, subnet, IP and route architecture | 20 |
| Firewall, IAM and environment isolation | 20 |
| Private services, NAT, DNS and hybrid connectivity | 20 |
| Terraform labs and automated negative tests | 15 |
| SRE/DBRE troubleshooting and recovery | 15 |
| Observability, FinOps, approvals and audit | 10 |

Pass >=85/100 with zero critical failures: overlapping production CIDRs, public database ingress, unreviewed destructive subnet changes, missing private connectivity validation or absent DBRE sign-off. Publication and authored tests **do not** constitute live network acceptance.

### Cleanup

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

## 15. Review questions

Why is a GCP VPC global but a subnet regional? How do Cloud NAT and Private Google Access differ? Why can peering not be treated as transitive? Which controls prevent private Cloud SQL exposure? What metrics reveal NAT exhaustion? Why can a successful Terraform apply still leave an application disconnected?

> **Operational check.** VPC Network Peering is non-transitive. Do not assume two peers of the same hub can reach each other. [Peering](https://docs.cloud.google.com/vpc/docs/vpc-peering).

## Official references

- [VPC networks](https://docs.cloud.google.com/vpc/docs/vpc)
- [Subnet address rules](https://docs.cloud.google.com/vpc/docs/subnets)
- [Route selection](https://docs.cloud.google.com/vpc/docs/routes)
- [VPC firewall rules](https://docs.cloud.google.com/firewall/docs/firewalls)
- [Firewall policies](https://docs.cloud.google.com/firewall/docs/firewall-policies-overview)
- [Shared VPC](https://docs.cloud.google.com/vpc/docs/shared-vpc)
- [Peering](https://docs.cloud.google.com/vpc/docs/vpc-peering)
- [Private Google Access](https://docs.cloud.google.com/vpc/docs/private-google-access)
- [Public NAT](https://docs.cloud.google.com/nat/docs/public-nat)
- [Cloud Router](https://docs.cloud.google.com/network-connectivity/docs/router/concepts/overview)
- [Cloud SQL PSA](https://docs.cloud.google.com/sql/docs/postgres/configure-private-services-access)
- [Cloud SQL PSC](https://docs.cloud.google.com/sql/docs/postgres/configure-private-service-connect)
- [GKE alias IPs](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/alias-ips)
- [Flow logs](https://docs.cloud.google.com/vpc/docs/flow-logs)
- [Connectivity Tests](https://docs.cloud.google.com/network-intelligence-center/docs/connectivity-tests/concepts/overview)
- [Effective firewalls](https://docs.cloud.google.com/sdk/gcloud/reference/compute/networks/get-effective-firewalls)
- [Router status](https://docs.cloud.google.com/sdk/gcloud/reference/compute/routers/get-status)
- [Terraform network](https://github.com/hashicorp/terraform-provider-google/blob/v6.50.0/website/docs/r/compute_network.html.markdown)
- [Terraform subnet](https://github.com/hashicorp/terraform-provider-google/blob/v6.50.0/website/docs/r/compute_subnetwork.html.markdown)
- [Terraform firewall](https://github.com/hashicorp/terraform-provider-google/blob/v6.50.0/website/docs/r/compute_firewall.html.markdown)

[← 046](046-google-cloud-infrastructure-as-code-foundations-terraform-google-provider.md) · [Part 10](../README.md#part-10) · [Contents](../README.md) · [Lab 047](../labs/chapter-047/) · [048 →](048-gcp-iam-cloud-kms-secret-manager-secure-infrastructure-terraform.md)
