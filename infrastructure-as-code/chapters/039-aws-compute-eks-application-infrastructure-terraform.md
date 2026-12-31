# Chapter 039 — AWS Compute, EKS and Application Infrastructure with Terraform

[← 038](038-aws-iam-kms-secrets-secure-infrastructure-terraform.md) · [Part 08](../README.md#part-08) · [Contents](../README.md) · [Lab 039](../labs/chapter-039/) · [040 →](040-aws-stateful-data-storage-resilience-production-operations-capstone.md)

**Part 08 — AWS Infrastructure as Code · Chapter 039/120**  
**Audience:** Platform Engineering, SRE, DBRE, DevSecOps · **Prerequisites:** Chapters 001–038  
**Tools:** Terraform >=1.7 with plan JSON 1.2, Python >=3.9, Bash · **Default lab:** Offline, no AWS credentials required.

## 1. Mission and learning outcomes

Build a production-minded AWS compute and application infrastructure blueprint. Design EC2 launch templates and Auto Scaling Groups (ASGs), ALB target groups, EKS cluster and managed node group boundaries, pod/workload IAM, multi-AZ placement, encryption, deployment health, autoscaling and recovery. Validate architecture with executable Terraform contract resources and a fail-closed Python policy gate.

**Safety:** The runnable lab uses only Terraform's built-in `terraform_data` resource and creates **no AWS resources**. The AWS provider example is review-only; running it in a separate account may incur costs. No production deployment or operational acceptance is implied by publication.

## 2. Architecture and ownership boundaries

~~~text
Git + code review + CI OIDC + change approval
  |
  +-- network foundation: VPC, private/public subnets, routing, endpoints
  +-- identity foundation: IAM roles, KMS, secrets, state permissions
  |
  +-- application infrastructure Terraform root
        |
        +-- AWS provider (approved account, region, default tags)
        +-- EC2 Launch Template (IMDSv2, EBS encryption, hardened AMI)
        +-- Auto Scaling Group (multi-AZ private subnets)
        +-- Application Load Balancer (public or internal as approved)
        |     +-- HTTPS listener / target group / health checks
        +-- EKS cluster (private endpoint policy, logging, KMS)
              +-- managed node groups (private subnets, multi-AZ)
              +-- EKS Pod Identity or IRSA for workload permissions
              +-- metrics-server / HPA / Cluster Autoscaler or Karpenter
              +-- ingress / Gateway API / ALB Controller
        |
        +-- CloudWatch, CloudTrail, VPC Flow Logs, OpenTelemetry
        +-- SLOs, canaries, runbooks, incident evidence
~~~

**Boundary principle:** A network root owns subnets and security-group foundations; the EKS root owns cluster/node lifecycles; application delivery owns Deployments, Services and runtime configuration. Avoid overlapping ownership between Terraform, Helm and GitOps controllers.

## 3. EC2 and immutable instance lifecycle

The application launch template in this example has no connection to the managed node group. Its IMDSv2 setting and encrypted disk apply only to instances that actually use that template. Check a worker’s own launch configuration before attributing either safeguard to the cluster.

A launch template captures the AMI, instance type, block devices, security groups, instance profile, metadata options and user data. Pin a reviewed AMI identifier or controlled image-pipeline output, verify architecture compatibility and enforce encrypted EBS. Require IMDSv2 (`http_tokens = "required"`), least-privilege instance profile and no public IP for private workloads.

ASGs reconcile desired capacity. Spread instances across at least two AZs, respect capacity constraints and configure health checks, instance refresh, termination policies and warmup. An ASG can replace instances automatically; **Terraform apply success is not a healthy deployment**. Coordinate ASG rolling refresh with target deregistration, application readiness and DB connection budgets.

Changing a template alone leaves existing instances unchanged. Pin a numbered version and stage an instance refresh with checkpoints, spare capacity and rollback alarms. EC2 health checks are the default. Attach the target group and enable ELB health checks on the ASG to use its failures for replacement. Set the health check grace period from measured startup time. Configure warmup separately for scaling and refresh pacing.

## 4. ALB, listeners and target health

ALB distributes Layer 7 traffic; target groups use application-specific health endpoints, thresholds and deregistration delay. Terminate TLS with an approved ACM certificate and enforce current security policy. Redirect HTTP to HTTPS when applicable; limit listener exposure and ALB security groups. Evaluate internal ALBs for private applications.

Health check design must separate liveness from readiness: an endpoint that always returns 200 can hide broken database dependencies. Avoid expensive DB queries on every ALB health check. Monitor HTTP 5xx, target health, request latency and connection errors during deploys.

The healthy threshold counts consecutive successful checks for recovery (2–10). A newly registered target can enter service after one success. If all registered targets are unhealthy across enabled zones, ALB can fail open and route to unhealthy targets. Keep liveness local and readiness cheap. Monitor shared dependencies with a separate application canary to avoid fleet-wide replacement during a database incident. Test drain time against long requests and shutdown behavior.

## 5. EKS control plane and managed nodes

EKS manages Kubernetes control plane infrastructure, but the operator remains responsible for worker capacity, add-ons, networking, IAM, security and workloads. Choose supported Kubernetes/EKS platform versions and plan upgrades of control plane, VPC CNI, CoreDNS, kube-proxy, node AMIs and controllers. Configure control-plane logging, endpoint exposure, secrets encryption as applicable, network policies and private access patterns.

Managed node groups support node updates and scaling, but do not replace application PodDisruptionBudgets, topology spread constraints, probes or backup/recovery. Use managed node groups or Karpenter with clear ownership to avoid competing scaling loops. For IAM, prefer EKS Pod Identity where supported or IRSA with scoped service-account trust; never mount broad node credentials into pods.

- Enable private API access and disable public access for this design. Verify VPC DNS support, DNS hostnames, AmazonProvidedDNS, routes and control-plane security group access on TCP 443 from the runner. Test Kubernetes authorization separately. Private workers also need egress or endpoints for the services they consume.
- EKS 1.28 and later provides envelope encryption of Kubernetes API data by default with an AWS owned key unless configured otherwise. Check customer managed key requirements and grants separately from worker EBS encryption and external secrets.
- For conventional EC2 workers, install the Pod Identity Agent, associate the namespace and service account with the role, and verify trust for pods.eks.amazonaws.com including AssumeRole and TagSession. IRSA uses an IAM OIDC provider with scoped subject and audience. Use a supported SDK and restrict pod access to instance metadata. Verify the effective principal from a test pod.
- Review deprecated APIs and upgrade insights before advancing the control plane one minor release at a time. Verify component skew and add-on compatibility at every step. Plan a replacement cluster and traffic cutover if recovery requires an older version. A control plane downgrade in place is unavailable.
- Managed node rolling updates respect PDBs and may stall. Forced updates and direct reductions of managed node group desired capacity can bypass PDBs. Check eviction allowance, replacement capacity and volume placement before disruption.

## 6. Capacity, autoscaling and reliability

- **ASG:** min/desired/max capacities and instance refresh settings.
- **HPA:** application scaling from resource or custom metrics; requests and metrics availability matter.
- **Cluster Autoscaler/Karpenter:** node provisioning based on pending pods, instance offerings, topology and disruption.
- **AZ resilience:** distribute nodes and targets, configure topology spread, PDBs and sufficient spare capacity.
- **Cost:** idle nodes, NAT cross-AZ egress, ALB LCUs, EBS volumes and data transfer can dominate budgets.
- **DBRE coupling:** database max connections, query latency, pool sizing and rate limiting must be checked before scaling stateless replicas.

For an SLO, calculate availability and latency using real traffic measurements, not only Terraform resource counts. Define rollback triggers before rollout.

For CPU utilization HPA, set CPU requests on the relevant containers and verify metrics availability. Assign one writer per desired count. When an autoscaler owns desired capacity, review Terraform reconciliation of that field and retain bounds.

**Connection budget exercise.** A database allows 500 sessions. Reserve 80 for operations and 120 for other clients. With one 20-connection pool per pod, 300 remaining sessions support at most 15 simultaneous pods. With three surge pods and two terminating pods holding pools, cap steady replicas at 10. At 11 replicas the peak demand becomes 320. Include all processes and overlapping releases, then load-test latency and throughput before setting HPA limits.

## 7. State, modules and security

Pin provider and module versions, protect `.terraform.lock.hcl`, separate remote state by environment/account, and use CI OIDC. Use `allowed_account_ids` in the AWS provider and check `aws sts get-caller-identity` before planning. Treat cluster endpoint outputs, IAM policies, userdata, kubeconfig and state as potentially sensitive. Avoid plaintext secrets in Terraform or cloud-init.

Use dedicated module contracts for `compute`, `load_balancer`, `eks_cluster`, `node_group`, `workload_identity` and `observability`. Pass narrow identifiers and outputs; prohibit circular dependency chains.

## 8. Executable lab inventory

~~~text
labs/chapter-039/
  versions.tf, variables.tf, main.tf, outputs.tf
  environments/dev.tfvars, environments/prod.tfvars
  examples/aws-compute-eks.tf.example
  examples/aws-identity-check.sh.example
  compute-policy.json
  fixtures/compute-safe.json, compute-unsafe.json
  fixtures/plan-safe.json, plan-destructive.json
  compute_gate.py, test_compute_gate.py, run-preflight.sh
  runbook.md, acceptance.md, .gitignore
~~~

The lab models an EC2/ASG contract, ALB contract, EKS contract and audit contract using `terraform_data`. It intentionally does not install AWS providers or create AWS infrastructure.

## 9. Lab A — Offline Terraform plan/apply

Use one fresh Bash session starting at the repository root, with encrypted local storage and no Terraform overrides or AWS credentials. The account IDs below are fictional teaching values. They must never select a real deployment. Use the dev fixture only.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-039"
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
python3 "$lab/compute_gate.py" --initial-dev dev-plan.json
terraform show dev.tfplan
~~~

Inspect the saved plan and require four local creations, no AWS resources and the exact dev inputs. The initial-dev check covers JSON format 1.2, input values, addresses, provider and actions. Review actual attributes separately.

~~~bash
printf '%s\n' terraform_data.{alb,audit,compute,eks}_contract > expected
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

Expect a synthetic production update to pass. Unsafe compute metadata and destructive actions must be rejected independently. For full preflight, run the wrapper without the flag in a clean checkout. It also checks formatting, initializes the local root, validates and inspects a temporary initial dev plan. A missing CLI fails full preflight.

The synthetic plan permits only an EKS contract update and three no-ops. Its separate manifest declares production controls, including node bounds and workload IAM. The initial dev gate checks inputs and operations only. Neither gate verifies the resulting attributes or live infrastructure. Protect the policy and code independently. Confirm actual AZ availability, subnet placement, backend isolation and role permissions separately.

## 11. Lab C — Review-only AWS integration

The example contains an application launch template, cluster and node group. It omits the ASG and ALB. The workers do not use the application template. Verify their disk encryption, AMI and metadata controls independently. Check the application AMI root device name and minimum volume size. Supply a supported Kubernetes version. The example uses the AWS provider 5.x family for study. Check the locked version against current AWS APIs before any sandbox plan.

1. Obtain a dedicated sandbox AWS account and budget approval.
2. Review the profile-only identity script with AWS CLI v2. Set AWS_PROFILE, EXPECTED_AWS_ACCOUNT_ID and EXPECTED_AWS_ROLE using approved sandbox values. It checks the assumed role via STS in us-east-1 and us-west-2. Verify the actual backend and provider identities and region independently.
3. Review `examples/aws-compute-eks.tf.example`; replace placeholders and inspect current provider/EKS compatibility.
4. In a separate root, initialize approved provider and secure backend.
5. Run `terraform validate` and `terraform plan`; **do not apply automatically**.
6. Review IAM trust, subnet associations, endpoint access, EBS encryption, cluster logging, node refresh and cost.
7. For real acceptance, deploy only under an approved change and observe target health, EKS node readiness and application SLOs.

## 12. SRE/DBRE production scenarios

| System | Failure mode | Required verification |
|---|---|---|
| EC2/ASG | bad AMI or refresh replaces healthy fleet | launch failures, target health, error rate |
| ALB | health checks fail after rollout | 5xx, target deregistration, listener rules |
| EKS | node group upgrade drains stateful pods | PDBs, volumes, readiness, topology |
| EKS CNI | pod IP exhaustion | subnet free IPs, pending pods, CNI metrics |
| PostgreSQL/RDS | scaling app replicas saturates DB connections | connection pool, wait events, p99 latency |
| Redis | node disruption or DNS change | client reconnect, cache miss, failover |
| OpenSearch | request fan-out overload | heap, search latency, shard health |
| Kafka/MSK | consumer scaling changes broker pressure | lag, ISR, rebalances |
| Multi-AZ | one AZ or NAT path unavailable | endpoint reachability, failover and capacity |

## 13. Troubleshooting

| Symptom | Diagnostic focus | Safe response |
|---|---|---|
| ASG instances fail to launch | AMI, quotas, instance profile, subnet IPs | inspect activity and launch failures |
| ALB 503 | compare ALB and target status codes in access logs | for ALB-generated errors check empty or unused target groups and listener routing, for target 503 inspect application saturation |
| EKS nodes NotReady | CNI, IAM, DNS, bootstrap, kubelet | inspect nodes and cloud logs |
| Pods Pending | insufficient resources/IPs, taints, affinity | inspect events and scheduler |
| 403 from AWS API in pod | Pod Identity/IRSA trust and policy | verify scoped role, no wildcard escalation |
| EKS upgrade stuck | PDB, unhealthy node, incompatible add-on | stop and remediate safely |
| High DB latency after scaling | connection storm | throttle rollout and tune pools |
| Unexpected resource replacement | immutable Terraform argument | freeze, inspect plan and data impact |

## 14. Operational runbooks

**Deployment:** verify identity/state lock → policy and plan gates → ASG/EKS rollout budget → canary → monitor ALB target health and workload SLO → approve promotion.

**Failed ASG refresh** — Stop further promotions. Check refresh status, launch failures and healthy capacity by zone. For an eligible in-progress refresh started with a desired configuration, request rollback to the previous numbered template version. Avoid $Latest and $Default. Cancellation alone leaves replaced instances in place. For a completed refresh, review a new refresh using the known-good version. Verify fleet versions, healthy capacity, error rate and p99 before resuming.

**EKS node disruption:** cordon/drain only with PDB review, check CSI volumes and zone constraints, preserve service capacity, verify node/pod health and workload error budget.

**DB overload:** freeze replica growth, limit concurrency, inspect DB wait events and pool metrics, recover using rate limits or a reviewed scaling change; do not indiscriminately raise DB max connections.

**DR:** separately test EKS manifests, EBS snapshots, application data, database backups and KMS decryptability. A Terraform state restore is not a data restore.

## 15. 100-point acceptance

| Area | Points |
|---|---:|
| EC2/ASG lifecycle and security | 20 |
| ALB/TLS and health checks | 15 |
| EKS cluster/node architecture | 20 |
| Workload IAM, encryption and state isolation | 15 |
| Automated positive/negative tests | 15 |
| SRE/DBRE runbooks, SLO and DR evidence | 15 |

Pass >=85/100 and no critical failures: public worker exposure, missing IMDSv2, unencrypted EBS, open EKS public endpoint without approved restrictions, wildcard workload IAM, destructive plan without approval, or untested recovery.

## 16. Cleanup and review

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

Review: What does an ASG health check prove? Why can ALB report healthy while DB is failing? How do PodDisruptionBudgets affect EKS upgrades? Why must EKS node IAM differ from pod IAM? How do ASG/HPA/Karpenter scaling loops interact? What is the effect of an AZ outage on target capacity? Why is an approved plan not production acceptance?

> **Operational check.** An Application Load Balancer can fail open when all registered targets are unhealthy. Do not use health checks alone as a traffic fence. [ALB target health](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/target-group-health-checks.html).

## Official references

- [Instance refresh](https://docs.aws.amazon.com/autoscaling/ec2/userguide/instance-refresh-overview.html)
- [ASG health checks](https://docs.aws.amazon.com/autoscaling/ec2/userguide/health-checks-overview.html)
- [ALB target health](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/target-group-health-checks.html)
- [ALB troubleshooting](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/load-balancer-troubleshooting.html)
- [EKS API access](https://docs.aws.amazon.com/eks/latest/userguide/cluster-endpoint.html)
- [EKS encryption](https://docs.aws.amazon.com/eks/latest/userguide/envelope-encryption.html)
- [Managed node updates](https://docs.aws.amazon.com/eks/latest/userguide/update-managed-node-group.html)
- [Pod Identity](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html)
- [IRSA](https://docs.aws.amazon.com/eks/latest/userguide/iam-roles-for-service-accounts.html)
- [Cluster upgrades](https://docs.aws.amazon.com/eks/latest/userguide/update-cluster.html)
- [IMDS](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/configuring-instance-metadata-options.html)
- [Pod disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [HPA](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
- [Terraform JSON](https://developer.hashicorp.com/terraform/internals/json-format)
- [Terraform plan](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Refresh rollback](https://docs.aws.amazon.com/autoscaling/ec2/userguide/instance-refresh-rollback.html)

[← 038](038-aws-iam-kms-secrets-secure-infrastructure-terraform.md) · [Part 08](../README.md#part-08) · [Contents](../README.md) · [Lab 039](../labs/chapter-039/) · [040 →](040-aws-stateful-data-storage-resilience-production-operations-capstone.md)
