# Chapter 042 — Azure Virtual Networks, Subnets, NSGs, Routing and Private Connectivity with Terraform

[← 041](041-azure-iac-foundations-terraform-azurerm-provider.md) · [Part 09](../README.md#part-09) · [Contents](../README.md) · [Lab 042](../labs/chapter-042/) · [043 →](043-azure-identity-key-vault-managed-identities-secure-infrastructure-terraform.md)

**Part 09 — Azure Infrastructure as Code · Chapter 042/120**  
**Audience:** Platform Engineers, Cloud Network SREs, DBREs, Security Engineers  
**Prerequisites:** Chapter 041, Terraform 1.12.2 (tested plan JSON 1.2), Python >=3.9, Bash<br>
**Execution boundary:** The default lab is fully offline and uses only Terraform's built-in `terraform_data`. AzureRM examples are **review-only**; never apply to a production subscription without approvals and network impact analysis.

## 1. Learning objectives

Design and validate a production Azure network foundation: address-space allocation, VNet/subnet boundaries, NSGs, route tables, NAT, Azure Firewall, hub-and-spoke peering, Private Link/private endpoints, Private DNS, service endpoints, DNS forwarding, AKS integration and private data access. Build executable contract labs and automated network policy tests; prepare incident response for private PostgreSQL, Azure SQL, AKS, Redis and state backend connectivity.

**Success:** verify IPAM, access, routing, service delegation and DNS from each client network; all critical changes reviewed and recoverable.

## 2. Reference architecture and data paths

| Client | Destination | Path to verify |
|---|---|---|
| AKS nodes or pods | App | Source address after any SNAT, app subnet NSG, TCP 443 and return path |
| App | Storage Blob | Normal service name, private DNS, approved endpoint NIC in its own subnet |
| App | PostgreSQL Flexible Server | Server FQDN, private DNS and dedicated delegated subnet for VNet integration |
| On-premises | Spoke | VPN or ExpressRoute, hub routing, peering and return route |
| App | Internet | Explicit egress through the reviewed hub firewall |

A private endpoint connects to a PaaS resource through a private IP in your VNet; a delegated subnet enables a service to manage resources within that subnet. These are different constructs and often have different subnet requirements. Do not place PostgreSQL Flexible Server VNet-injected resources in an arbitrary private-endpoint subnet.

## 3. Address planning and subnet boundaries

Check the network creation API version before diagnosing missing egress. [Microsoft documents a change to the subnet default](https://learn.microsoft.com/en-us/azure/virtual-network/ip-services/default-outbound-access) for new virtual networks using the API released after March 31, 2026. Their subnets start private. Inspect the actual subnet setting and configure an explicit outbound path for updates. A successful Blob private endpoint lookup proves nothing about internet egress.

Choose RFC1918 ranges using enterprise IPAM and account for on-premises, peered VNets, DR regions, AKS pod/service CIDRs and future growth. Azure reserves **five IP addresses per subnet**; capacity calculations must subtract these and allow upgrade headroom. Azure VNets support multiple address prefixes, but connected networks must not overlap. Peering does not automatically enable transitive routing.

~~~text
Example only (not globally reserved):
  VNet       10.42.0.0/16
  AKS nodes  10.42.0.0/22
  App        10.42.4.0/24
  Private EP 10.42.5.0/24
  Database   10.42.6.0/24
  Firewall   dedicated hub subnet, not inside app spoke
~~~

Subnet delegation is a control-plane contract; review required delegation names for each Azure service. Plan private endpoints, private DNS and policy rules together.

**Capacity exercise.** In a classic Azure CNI configuration with node and pod IPs allocated from the same subnet, 20 maximum nodes plus one surge node at 30 pods each need 21 × 31 = 651 addresses. The /22 provides 1,019 usable addresses, leaving 368 before other consumers. A /23 provides only 507. Recalculate for overlay or separate pod subnets. Reserve service CIDRs separately.

The offline Terraform root pins the illustrated dev layout. Prod uses 10.52.0.0/16 and staging uses 10.62.0.0/16 with the same offsets. The separate manifest gate models an RFC1918 spoke and hub 10.10.0.0/16. Its usable minima of 651, 100, 27 and 27 are exercise requirements. Check every connected range against authoritative IPAM.

## 4. NSGs and effective security rules

NSGs attach to subnets or NICs. Rules evaluate priority (lower number first), direction, protocol, source/destination and ports. Stateful return traffic is tracked. Azure default rules permit some VNet and Azure Load Balancer traffic; do not assume an NSG with no custom rules means default-deny. Define explicit least-privilege allow rules and deny exposure for SSH 22, RDP 3389, PostgreSQL 5432, SQL 1433, Redis 6379 and administrative ports.

Prefer Azure Bastion, approved private access and just-in-time controls for management. Review effective NSG rules, application security groups and Azure Firewall policies. A service's own firewall and private endpoint configuration can still deny access even if the NSG permits it.

For inbound flows check the subnet NSG first and then the NIC NSG. Outbound evaluation reverses that order. Both must allow the flow when both are attached. Test with a new connection after changing rules because existing flows may persist. The synthetic app rule permits TCP 443 from the AKS subnet at priority 100 and denies other inbound traffic at 4096. In a real design verify observed source addresses and add narrowly scoped probe or service exceptions before the deny. Confirm the actual cache product and TLS port instead of assuming port 6379.

## 5. Routes, UDRs, peering and NAT

System routes exist by default. User-defined routes (UDRs) can steer egress to Azure Firewall or a network virtual appliance. Verify next-hop type, propagation, peering gateway transit and symmetric return paths. `0.0.0.0/0` to a firewall is a forced-tunnel design, not proof of security unless the firewall is available and inspecting traffic. Avoid UDR loops and black holes.

NAT Gateway provides managed outbound SNAT for associated subnets; it is **not** an inbound load balancer or an Azure Firewall substitute. Consider SNAT port exhaustion, scale, zone placement and NAT data-processing costs. Azure Firewall, VPN Gateway, ExpressRoute, private DNS resolver and NAT incur costs.

Inspect the selected route for the actual destination. Azure generally prefers the longest matching prefix and then a UDR over BGP over a system route for equal prefixes, with platform exceptions. Check service endpoint routes and private endpoint host routes explicitly. A default route alone cannot force private endpoint traffic through an appliance. Check the endpoint subnet network policy for NSGs and UDRs and the required prefix specificity.

The exercise routes app internet traffic via a VirtualAppliance at 10.10.0.4. Confirm peering, forwarded traffic settings, appliance reachability, inspection and return routes. A spoke NAT gateway cannot supply SNAT for traffic routed to the appliance. Plan outbound translation at the actual egress point. New VNets using APIs released after March 31, 2026 default to private subnets. Set outbound behavior explicitly and verify older deployments independently.

## 6. Private Link, endpoints and DNS

A private endpoint NIC is created in a subnet; private DNS zones map service FQDNs to private endpoint IPs. Configure zone links to the correct VNets and conditional forwarding for on-premises clients. Use the **service-specific** private DNS zone (for example, Storage Blob commonly uses `privatelink.blob.core.windows.net`; other services differ). Azure Database for PostgreSQL Flexible Server with VNet injection has distinct private DNS requirements from Private Link configurations; check the chosen networking mode.

Private endpoints may require approval depending on resource ownership and service settings. Disabling public network access is a separate service-level configuration, not guaranteed by endpoint creation. Validate resolution and TCP/TLS from each client network.

- A service endpoint extends subnet identity to a supported service public endpoint. Private Link uses a private endpoint IP. Test public access restrictions separately.
- Connect to the normal Blob name such as mystorage.blob.core.windows.net to preserve TLS hostname checks. Link the private zone to the resolving VNet. For hybrid clients forward the public service suffix blob.core.windows.net to an Azure DNS Private Resolver inbound endpoint or approved Azure forwarder. Check the returned address against the endpoint NIC, including after failover.
- For VNet-integrated Flexible Server, delegate the dedicated subnet to Microsoft.DBforPostgreSQL/flexibleServers. The service minimum is /28. For Terraform use a private zone ending in .postgres.database.azure.com, such as data.postgres.database.azure.com, with a suitable VNet link. Review service dependencies and HA traffic before restricting NSGs or routes. The Blob endpoint and delegated database in this example are separate destinations.

## 7. AzureRM module design and state boundaries

Split network ownership by foundation modules: `vnet`, `subnets`, `nsg`, `routes`, `nat`, `private_endpoints`, `dns`, `diagnostics`. Export IDs and prefixes; avoid broad cross-module state dependencies. Version and pin providers; use an explicit subscription and tenant from Chapter 041, and separate state for hub, spokes and workloads where operational ownership differs.

For production, maintain a staged plan: IPAM approval → hub and DNS → spoke → NSG/UDR → private endpoints → service configuration → end-to-end probes. Review `delete`/`replace` actions carefully: network replacement can disconnect databases and workloads even if application resources are unchanged.

For new deployments, configure virtual network flow logs. Azure no longer accepts new NSG flow logs. Migrate existing ones before [Microsoft retires them on September 30, 2027](https://learn.microsoft.com/en-us/azure/network-watcher/nsg-flow-logs-overview). Verify actual log delivery, retention and workload coverage. Correlate effective rules, next hop and fresh application probes. Terraform replacements appear as delete plus create in either order. Also inspect in-place changes to associations, routes and DNS links.

## 8. Executable lab layout

~~~text
labs/chapter-042/
  versions.tf, variables.tf, main.tf, outputs.tf
  environments/dev.tfvars, environments/prod.tfvars
  examples/azurerm-network.tf.example
  examples/azure-network-diagnostics.sh.example
  network-policy.json
  fixtures/network-safe.json, network-unsafe.json
  fixtures/plan-safe.json, plan-destructive.json
  network_gate.py, test_network_gate.py, run-preflight.sh
  runbook.md, acceptance.md, .gitignore
~~~

## 9. Lab A — Offline network contracts

Start a fresh Bash session at the repository root with private local storage, a clean Terraform environment and no cloud credentials. All IDs are fictional. The offline root requires Terraform 1.8.0 or later within the configured version range. Use 1.12.2 to reproduce the reference run. Terraform 1.7.5 omits `complete` and `applyable` from this plan. The gate requires both flags and compares planned contract values with the reviewed inputs.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-042"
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
printf '%s\n' terraform_data.{observability,private_connectivity,security,vnet}_contract > expected
terraform apply dev.tfplan
terraform state list | LC_ALL=C sort | diff - expected
terraform output
terraform plan -input=false -var-file=dev.tfvars -detailed-exitcode
~~~

Require exit 0. Stop on 1 (error) or 2 (changes). Keep the session for cleanup.

## 10. Lab B — Policy gate and negative tests

~~~bash
bash "$lab/run-preflight.sh"
~~~

The wrapper independently rejects unsafe metadata and a replacement, runs Python tests and verifies a fresh local dev plan. Use --policy-only to skip Terraform explicitly. The synthetic positive fixture permits a security update and three no-ops. Change just the app route next-hop IP in a private copy of the safe manifest and expect exit 1 when paired with the safe plan. Exit 2 indicates unreadable input or bad invocation.

The Python checks pin the teaching policy and exact input set. Protect the code and fixtures together. The dev gate checks inputs, addresses, provider and actions. Review actual attributes separately. Synthetic claims cannot demonstrate live Azure compliance, effective access or recovery.

## 11. Lab C — Optional AzureRM plan-only review

The AzureRM 4.50.0 example creates a resource group, VNet, app subnet and associated NSG with default rules only. Default outbound access is disabled. It omits custom rules, routing, explicit egress, other subnets, endpoints and DNS. Use the Chapter 041 OIDC setup and an isolated sandbox backend. Verify existing provider registrations. The synthetic policy cannot authorize an AzureRM plan.

1. Use an approved sandbox subscription, identity and cost budget.
2. Verify Azure tenant/subscription and selected region.
3. Inspect `examples/azurerm-network.tf.example` in a separate root, supply approved CIDRs.
4. Run `terraform init`, `terraform validate`, `terraform plan` without automatic apply.
5. Confirm network provider registrations, peering and delegated subnet compatibility, NSG rule precedence, private DNS zone links and public access settings.
6. Record the reviewed plan digest, IPAM approval, rollback, SRE/DBRE owner and change ticket before any live deployment.

For a separately provisioned sandbox with a single IPv4 Blob endpoint, set EXPECTED_AZURE_TENANT_ID and EXPECTED_AZURE_SUBSCRIPTION_ID to the approved lowercase UUIDs, PRIVATE_FQDN to the normal Blob hostname and EXPECTED_PRIVATE_IP to the endpoint NIC address. Export these variables and run the diagnostics example with Bash from the client network using a verified Azure CLI session. It checks the CLI context and local resolver result. Verify TLS on 443 and an authorized read separately. Record the client, timestamp, answers and outcome. Use an approved address set for multi-endpoint designs.

## 12. SRE/DBRE production failure scenarios

| Workload | Failure | Signal | Recovery |
|---|---|---|---|
| Azure PostgreSQL | delegated subnet/DNS misconfiguration | connection timeout, NXDOMAIN | verify delegation, private DNS and NSG |
| Azure SQL | Private Link DNS points to public endpoint | unexpected IP, connection deny | repair zone link and client DNS |
| AKS | pod/node subnet IP exhaustion | Pending pods, CNI errors | expand capacity via reviewed network design |
| Redis | route or NSG breaks cache connectivity | timeouts, retries | inspect effective routes and allowed ports |
| Storage backend | firewall denies Terraform blob | init 403, lease errors | restore approved network and RBAC |
| Hub firewall | UDR next hop unavailable | widespread outbound failures | route/failover incident response |
| NAT Gateway | SNAT port pressure | intermittent outbound failures | review connections, scale and architecture |
| On-prem DR | missing conditional forwarder | private FQDN resolution fails | repair DNS forwarding and test |

## 13. Troubleshooting decision matrix

| Symptom | First diagnostic | Avoid |
|---|---|---|
| Private FQDN resolves publicly | DNS zone and VNet links | exposing PaaS public endpoint |
| NSG denies traffic | effective security rules | broad Any/Any allow |
| Traffic takes wrong path | effective routes / next hop | unreviewed 0/0 route |
| AKS networking fails | subnet capacity, CNI, routes | shrinking subnets blindly |
| PostgreSQL cannot connect | DNS, delegation, NSG, TLS | disabling TLS |
| Peering exists but no connectivity | route propagation and NSG | assuming transitive peering |
| Terraform network replacement | immutable attribute/plan | applying destructive changes |
| Private endpoint Pending | connection approval and service policy | enabling public network as shortcut |

## 14. Production runbooks

**Pre-change:** validate IPAM/CIDRs, effective rules, route symmetry, DNS, service private access and recovery → run tests/plan → obtain network, security and DBRE approvals → canary → observe flow logs, DNS, health and SLO.

**DNS outage:** query FQDN from AKS, VM and on-prem; compare expected private IP; inspect private zone, links and resolver forwarding; fix scoped DNS configuration and retest TLS.

**Route black hole:** freeze route deployments, inspect effective routes, firewall/NVA status and peering; restore last reviewed route under incident command; validate both directions.

**DB connectivity:** inspect database subnet delegation, NSG, private DNS, endpoint mode and DB firewall; test TCP/TLS and real query; coordinate with DBRE before any public access change.

**State backend outage:** preserve state and leases, restore Storage private endpoint/DNS/RBAC path; never force-unlock without verifying writer ownership.

## 15. 100-point acceptance

| Domain | Points |
|---|---:|
| IPAM, VNet and subnet architecture | 20 |
| NSGs, routes and egress controls | 20 |
| Private endpoints, DNS and PaaS access | 20 |
| Terraform tests and policy gates | 15 |
| Network observability and incident drills | 15 |
| SRE/DBRE sign-off and change evidence | 10 |

Pass >=85 with no critical failures: overlapping networks, public data exposure, unapproved management ports, destructive plan, missing private DNS validation, or untested DB connectivity.

## 16. Cleanup and review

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

Questions: Why does VNet peering not imply transit? How does a private endpoint differ from subnet delegation? What are the reserved Azure subnet addresses? Why can NSG and DNS each block a healthy PostgreSQL service? What causes asymmetric routing? Why is a Terraform network plan insufficient to prove connectivity?

> **Operational check.** Azure network security groups track connection state. Test a new connection when verifying a changed rule. [NSG processing](https://learn.microsoft.com/en-us/azure/virtual-network/network-security-groups-overview).

## Official references

- [VNet FAQ](https://learn.microsoft.com/en-us/azure/virtual-network/virtual-networks-faq)
- [NSG processing](https://learn.microsoft.com/en-us/azure/virtual-network/network-security-groups-overview)
- [Route selection](https://learn.microsoft.com/en-us/azure/virtual-network/virtual-networks-udr-overview)
- [NAT Gateway](https://learn.microsoft.com/en-us/azure/nat-gateway/nat-overview)
- [Default egress](https://learn.microsoft.com/en-us/azure/virtual-network/ip-services/default-outbound-access)
- [Service endpoints](https://learn.microsoft.com/en-us/azure/virtual-network/virtual-network-service-endpoints-overview)
- [Private DNS integration](https://learn.microsoft.com/en-us/azure/private-link/private-endpoint-dns-integration)
- [Endpoint network policies](https://learn.microsoft.com/en-us/azure/private-link/disable-private-endpoint-network-policy)
- [Flexible Server networking](https://learn.microsoft.com/en-us/azure/postgresql/network/concepts-networking-private)
- [AKS address planning](https://learn.microsoft.com/en-us/azure/aks/concepts-network-ip-address-planning)
- [NSG flow logs](https://learn.microsoft.com/en-us/azure/network-watcher/nsg-flow-logs-overview)
- [VNet flow logs](https://learn.microsoft.com/en-us/azure/network-watcher/vnet-flow-logs-overview)
- [Storage endpoints](https://learn.microsoft.com/en-us/azure/storage/common/storage-private-endpoints)
- [VNet peering](https://learn.microsoft.com/en-us/azure/virtual-network/virtual-network-peering-overview)

[← 041](041-azure-iac-foundations-terraform-azurerm-provider.md) · [Part 09](../README.md#part-09) · [Contents](../README.md) · [Lab 042](../labs/chapter-042/) · [043 →](043-azure-identity-key-vault-managed-identities-secure-infrastructure-terraform.md)
