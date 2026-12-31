# Chapter 037 — AWS VPC, Subnets, Routing and Network Security with Terraform

[← 036](036-aws-infrastructure-as-code-foundations-terraform-aws-provider.md) · [Part 08](../README.md#part-08) · [Contents](../README.md) · [Lab 037](../labs/chapter-037/) · [038 →](038-aws-iam-kms-secrets-secure-infrastructure-terraform.md)

**Part 08 — AWS Infrastructure as Code · Chapter 037/120**  
**Audience:** Platform Engineers, SRE, DBRE, Cloud Security, Network Engineering  
**Prerequisites:** Chapters 001–036 · **Tools:** Terraform >=1.7, Python >=3.9, Bash  
**Safety:** The executable lab is **offline**, using only `terraform_data`; it creates no AWS networking resources. AWS provider snippets are review-only examples. Live AWS integration and security acceptance remain pending.

## 1. Objectives

Design a multi-AZ, segmented VPC with predictable CIDR allocations, explicit public/private routing, private databases, least-privilege security groups, layered network ACLs, VPC endpoints, flow logs, and auditable change controls. Translate the architecture into Terraform contracts, test unsafe scenarios, and run SRE/DBRE troubleshooting and recovery procedures.

## 2. Enterprise reference architecture

Use the following paths for this two-zone exercise. Compare AZ IDs across accounts because zone names can map differently.

| Traffic | Path | Required checks |
|---|---|---|
| Inbound HTTPS | Internet gateway → internet-facing ALB → private application | Listener, target health, ALB and application security groups |
| PostgreSQL | Application → database over the VPC local route | Application egress and database ingress on TCP 5432, authentication and TLS |
| Outbound IPv4 | Application → same-zone public NAT gateway → internet gateway | Explicit subnet associations, public NAT address and return path |
| S3 | Application subnet route table → gateway endpoint | Service prefix list, endpoint policy, IAM and bucket policy |

This lab uses zonal NAT. Regional NAT gateways also exist and can expand across zones. Review support, pricing and the selected provider schema before choosing that design. Database subnets have no internet default route. Flow Logs observe traffic independently of the forwarding path.

## 3. VPC and subnet CIDR planning

In the dev plan, the key in `terraform_data.subnet_contract["db_a"]` must match the JSON index. The routing contract may still be waiting for subnet IDs. The database default route and security rules must already be known. Check the unknown-value mask as well as the supplied input before accepting them.

A VPC defines an isolated IPv4/IPv6 routing domain. Choose nonoverlapping address space across peered VPCs, Transit Gateway attachments, VPNs and on-premises networks. For the standard AWS IPv4 ranges used here, VPC and subnet prefix lengths are /16 through /28. AWS reserves the first four and last address per subnet. A /24 leaves 251 usable addresses before allocations. Budget for ENIs, scaling and failover. The offline example uses `10.80.0.0/16` and six `/24` subnets:

| AZ | Public | Private application | Private database |
|---|---|---|---|
| a | 10.80.0.0/24 | 10.80.10.0/24 | 10.80.20.0/24 |
| b | 10.80.1.0/24 | 10.80.11.0/24 | 10.80.21.0/24 |

For IPv6, explicitly consider egress-only internet gateways, security group rules, DNS and dual-stack application compatibility. Never assume IPv4 NAT protects IPv6 routes.

## 4. Routing and gateways

- **Public route table:** `0.0.0.0/0 → igw`; an internet-facing resource also needs appropriate addressing and security controls.
- **Private application route table:** `0.0.0.0/0 → same-AZ NAT gateway` if outbound internet is approved; otherwise omit the internet default route and configure the required service endpoints. An endpoint is not a catch-all default route.
- **Private database route table:** local VPC routes only, plus explicitly approved service endpoints or private transit routes. No internet default route.
- **Gateway endpoints:** S3/DynamoDB route table integration; endpoint policies and IAM still matter.
- **Interface endpoints:** private IPs in subnets, private DNS and endpoint security groups; review hourly and data-processing costs.
- **Transit Gateway / peering:** route propagation, asymmetric paths, overlapping CIDRs and security boundaries need independent review.

A subnet without an explicit association uses its VPC main route table. Check the most specific matching route first, including any more-specific routes that bypass the expected default. A route table only chooses a path; it does not replace security groups, NACLs, IAM or TLS.

## 5. Security groups and NACLs

Security groups are **stateful** and attach to ENIs. Prefer explicit source security-group references, tightly scoped ports, and dedicated groups for ALB, application and database tiers. Rules from every attached group combine. A restrictive group cannot cancel a broad allow in another group. A permitted request gets stateful return traffic. Security group rules alone do not authenticate the application.

NACLs are **stateless**, subnet-scoped and require both directions, including ephemeral return ports. Use them as coarse guardrails, not a substitute for security groups. Rules are processed by ascending number and the first match wins. Check ephemeral return ports for each client and intermediary. Neither security groups nor NACLs block the Amazon-provided Route 53 Resolver. Use Resolver DNS Firewall for that traffic. Custom DNS servers still need reachable paths. Avoid open database ports such as 5432, 3306, 27017, 6379 and 9200 from `0.0.0.0/0` or `::/0`.

## 6. Terraform AWS network design

The production-oriented snippets in `examples/aws-network.tf.example` illustrate `aws_vpc`, `aws_subnet`, `aws_internet_gateway`, `aws_route_table`, `aws_route_table_association`, `aws_security_group`, and a PostgreSQL security group reference in each direction of the initiating path. The snippet covers one public subnet. It omits endpoints, NAT, private subnets, custom NACLs, Flow Logs and workloads. A route to an internet gateway makes the subnet public even with automatic public IPv4 assignment disabled. Review the selected AWS 5.x provider schema and lock file.

Use stable `for_each` keys such as `public_a` and `db_b` rather than `count` indexes for long-lived subnets. Separate network foundations from DB/application roots and pass minimal outputs (subnet IDs, security group IDs). Protect route and subnet address changes with plan review and stateful-service impact analysis.

## 7. Hands-on lab directory

~~~text
labs/chapter-037/
  versions.tf, variables.tf, main.tf, outputs.tf
  environments/dev.tfvars, environments/prod.tfvars
  examples/aws-network.tf.example, examples/network-diagnostics.sh.example
  network-policy.json
  fixtures/network-safe.json, fixtures/network-unsafe.json
  fixtures/plan-safe.json, fixtures/plan-destructive.json
  network_gate.py, test_network_gate.py, run-preflight.sh, .gitignore
~~~

The offline Terraform root models VPC CIDR, AZ/subnet allocation, route intents, SG ingress, logging and endpoint controls. It does **not** provision VPCs or enforce AWS-side policy.

## 8. Lab A — Offline topology contracts

Use one fresh Bash session starting at the repository root, with encrypted local storage and no Terraform overrides or AWS credentials. The fixed lab allocations are dev 10.80.0.0/16, staging 10.85.0.0/16 and prod 10.90.0.0/16. Only dev and prod have variable files. Use the dev fixture only.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-037"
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
python3 "$lab/network_gate.py" --initial-dev dev-plan.json
terraform show dev.tfplan
~~~

Inspect the saved plan and require nine local creations, no AWS resources and the exact dev inputs. The initial-dev check covers JSON format 1.2, input values, addresses, provider, actions and planned routing and security inputs. Review actual attributes separately.

~~~bash
{
  printf '%s\n' terraform_data.{vpc,routing,security}_contract
  printf 'terraform_data.subnet_contract["%s"]\n' public_a public_b app_a app_b db_a db_b
} | LC_ALL=C sort > expected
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

Expect a synthetic production update to pass. Unsafe network metadata and destructive actions must be rejected independently. For full preflight, run the wrapper without the flag in a clean checkout. It also checks formatting, initializes the local root, validates and inspects a temporary initial dev plan. A missing CLI fails full preflight.

The six subnet instances plus VPC, routing and security produce nine addresses. The separate production fixture allows only a routing contract update and eight no-ops. It checks canonical IPv4 ranges, containment, overlap, named tiers in both zones, a same-zone NAT map or endpoint-only mode with an empty NAT map, and the single application-to-PostgreSQL rule. These checks model the exercise. They cannot establish actual reachability or verify AWS controls.

Run the game-day mutations offline. Each test passes when the gate rejects the injected fault.

~~~bash
(
  cd "$lab"
  python3 -m unittest -v test_network_gate.IntegrationChecks.test_missing_edge test_network_gate.NetworkGateTests.test_nat_wrong_az test_network_gate.IntegrationChecks.test_cidr_sources test_network_gate.NetworkGateTests.test_destructive
)
~~~

## 10. Lab C — Optional AWS network plan review

1. Obtain an approved sandbox account, region and budget.
2. Verify `aws sts get-caller-identity`, IAM role and account allowlist.
3. Review the example file; adapt subnet AZ names, tags, cost controls, NAT and endpoints.
4. Use a separate root and remote backend; run `terraform init`, `terraform validate`, `terraform plan`.
5. Inspect all routes, subnet associations, security group ingress/egress and endpoint policies.
6. Reject destructive changes. Stop after plan review. Do not apply the partial example.

For an existing approved us-east-1 sandbox VPC only, the optional read-only script expects AWS_PROFILE, EXPECTED_AWS_ACCOUNT_ID, EXPECTED_AWS_ROLE and VPC_ID from the reviewed inventory. Verify the profile and endpoints first. Protect the output. The script checks caller and VPC ownership before listing configuration. Its VPC-scoped Flow Logs query omits separate subnet and ENI subscriptions.

Reachability Analyzer models configured paths without sending traffic. Pair the analysis with authorized application connectivity checks, TLS verification and workload metrics. Flow Logs can omit traffic or skip records and cannot establish a successful database transaction.

## 11. Production SRE/DBRE scenarios

| Scenario | Failure mode | Acceptance evidence |
|---|---|---|
| RDS/Aurora PostgreSQL | DB subnet route/SG blocks replicas or clients | connection tests, replication lag, Multi-AZ failover |
| EKS | CNI IP exhaustion, node route/NAT issue | free IPs, pod scheduling, API and node health |
| OpenSearch | cross-AZ traffic or SG blocks transport | shard allocation, node health, query p99 |
| Redis | client/replica port blocked | failover and reconnect |
| MSK/Kafka | broker DNS/port path blocked | ISR, consumer lag, produce/consume |
| S3 endpoints | route/policy denies backup | backup and restore checks |
| Hybrid routing | asymmetric TGW/VPN path | bidirectional traceroute, flow logs, route tables |

## 12. Troubleshooting and incident simulations

| Symptom | Likely cause | Safe action |
|---|---|---|
| Private instances cannot reach package repositories | NAT route, NACL or DNS | inspect route association, zonal NAT and resolver |
| Database suddenly reachable from internet | SG/route/public address regression | contain access, audit and rotate exposed credentials |
| One AZ fails while another works | NAT/AZ route mismatch | inspect AZ-specific route tables |
| Cross-VPC traffic fails | overlap or TGW route propagation | verify CIDRs, attachment tables and return path |
| S3 access denied through endpoint | endpoint policy or IAM | compare identity, bucket and endpoint policies |
| TLS handshake fails | SG/NACL/MTU/DNS | collect flow logs and packet/connection evidence |
| High NAT bill | cross-AZ egress or endpoint absence | review flow and billing metrics |
| Terraform wants to replace subnet | immutable CIDR/AZ argument | freeze, assess DB/EKS impact and migration |

**Game day 1:** remove a required app→DB SG edge in a disposable environment and prove detection/recovery.  
**Game day 2:** point a private AZ route at another AZ's NAT and detect resilience/cost risk.  
**Game day 3:** model a public DB ingress rule and prove the policy gate rejects it.  
**Game day 4:** model an unapproved subnet replacement and verify CI blocks it.

## 13. Production runbooks

**Network deployment:** verify account/region and backend → CIDR overlap review → route and SG diff → network/security approval → plan-policy gate → deploy in maintenance window → connectivity, DNS, Flow Logs and DBRE acceptance.

**Network outage:** declare incident → identify blast radius by AZ/tier → preserve route/SG changes and flow logs → verify DNS, NAT, NACL and return path → rollback only reviewed change → validate application and DB health.

**Unexpected exposure:** isolate offending SG/route → inspect CloudTrail and flow logs → rotate credentials as appropriate → notify security → preserve audit evidence → implement least-privilege fix.

**Subnet migration:** inventory ENIs, EKS nodes, RDS subnet groups and IP demand → create new subnets → stage workloads → drain/replicate safely → cut over and observe → decommission only after data/service acceptance.

**DR:** verify cross-region address allocation, routing, endpoints, DNS, replication and RPO/RTO. Terraform state recovery does not restore databases.

## 14. 100-point acceptance rubric

| Domain | Points |
|---|---:|
| CIDR/subnet/AZ architecture | 20 |
| Routes, NAT and endpoints | 20 |
| SG/NACL least privilege | 20 |
| Automated negative tests and plan gates | 20 |
| Observability, troubleshooting and DBRE runbooks | 15 |
| Change/audit evidence | 5 |

Pass >=85, with zero critical failures: internet-exposed DB port, overlapping production CIDR, missing required AZ isolation, unauthorized delete/replace, unverified route change or false DR claim.

## 15. Cleanup and review

In the original offline session confirm the dev workspace and inventory.

~~~bash
cd "$work/dev"
[[ $(terraform workspace show) == default ]]
terraform state list | LC_ALL=C sort | diff - expected
terraform plan -destroy -input=false -var-file=inputs.tfvars -out=cleanup.tfplan
terraform show cleanup.tfplan
~~~

Proceed only after confirming the nine expected local deletions.

~~~bash
terraform apply cleanup.tfplan
terraform state list > remaining
[[ ! -s remaining ]]
cd "$lab"
~~~

Dispose of the private offline directory, including saved plans and state backups, under your storage policy.

Review: Why are NACLs stateless? What does a route table not protect? Why use same-AZ NAT? What makes a subnet public? Why avoid `count` for stable subnets? How do endpoint policies interact with IAM? What can Flow Logs establish? Why can a network plan be correct but database recovery fail?

> **Operational check.** Network ACLs are stateless. Check return traffic rules as well as the initiating direction. [Network ACLs](https://docs.aws.amazon.com/vpc/latest/userguide/vpc-network-acls.html).

## Official references

- [Subnet sizing](https://docs.aws.amazon.com/vpc/latest/userguide/subnet-sizing.html)
- [VPC address ranges](https://docs.aws.amazon.com/vpc/latest/userguide/vpc-cidr-blocks.html)
- [NAT gateways](https://docs.aws.amazon.com/vpc/latest/userguide/vpc-nat-gateway.html)
- [Regional NAT gateways](https://docs.aws.amazon.com/vpc/latest/userguide/nat-gateways-regional.html)
- [Security group rules](https://docs.aws.amazon.com/vpc/latest/userguide/security-group-rules.html)
- [Network ACLs](https://docs.aws.amazon.com/vpc/latest/userguide/vpc-network-acls.html)
- [Route selection](https://docs.aws.amazon.com/vpc/latest/userguide/route-tables-priority.html)
- [Flow Log limitations](https://docs.aws.amazon.com/vpc/latest/userguide/flow-logs-limitations.html)
- [Internet gateways](https://docs.aws.amazon.com/vpc/latest/userguide/VPC_Internet_Gateway.html)
- [Gateway endpoints](https://docs.aws.amazon.com/vpc/latest/privatelink/gateway-endpoints.html)
- [Interface endpoints](https://docs.aws.amazon.com/vpc/latest/privatelink/create-interface-endpoint.html)
- [Reachability Analyzer](https://docs.aws.amazon.com/vpc/latest/reachability/what-is-reachability-analyzer.html)
- [Availability Zone IDs](https://docs.aws.amazon.com/ram/latest/userguide/working-with-az-ids.html)
- [Terraform plan JSON](https://developer.hashicorp.com/terraform/internals/json-format)
- [Terraform plan options](https://developer.hashicorp.com/terraform/cli/commands/plan)

[← 036](036-aws-infrastructure-as-code-foundations-terraform-aws-provider.md) · [Part 08](../README.md#part-08) · [Contents](../README.md) · [Lab 037](../labs/chapter-037/) · [038 →](038-aws-iam-kms-secrets-secure-infrastructure-terraform.md)
