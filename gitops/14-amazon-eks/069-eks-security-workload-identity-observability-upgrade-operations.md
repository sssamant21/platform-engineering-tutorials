# Chapter 069 — EKS Security, Workload Identity, Observability and Upgrade Operations

**Track:** GitLab CI/CD, Helm, GitOps & Argo CD — Enterprise Tutorial Series  
**Part 14:** Amazon EKS  
**Chapter:** 069 / 100  
**Audience:** Platform Engineers, SREs, DevSecOps, Cloud Security, Kubernetes Administrators and Incident Commanders

> **Safety:** All labs use a disposable staging cluster and synthetic data and short-lived, scoped staging credentials. Do not modify production access entries, delete system DaemonSets, rotate live credentials, disable admission enforcement or upgrade production clusters without approved change control. Plan forward recovery before upgrades. Section 19 explains when EKS can roll back the control plane.

## 1. Learning objectives

By completing this chapter you will:

1. Apply defense in depth to AWS IAM, EKS authentication and Kubernetes RBAC.
2. Compare EKS access entries, IRSA and EKS Pod Identity.
3. Enforce Pod security, image verification, secrets protection and network boundaries.
4. Configure EKS control-plane logging, CloudTrail and workload observability.
5. Define SLOs and alerts for EKS API, nodes, add-ons and Argo CD.
6. Inventory Kubernetes API deprecations and add-on compatibility.
7. Execute controlled staging upgrade rehearsals and node rotation.
8. Investigate IAM failures, audit anomalies, telemetry gaps and failed upgrades.
9. Produce security and operational acceptance evidence.

## 2. Reference architecture

| Request | Enforcement and evidence |
| --- | --- |
| Operator → Kubernetes API | IAM authentication → EKS access entry → RBAC or EKS access policy → admission for applicable writes → Kubernetes audit |
| Pod → AWS service | ServiceAccount → IRSA or Pod Identity → temporary credentials → AWS authorization → configured CloudTrail events |
| GitLab → Git → Argo CD | Protected review → approved revision → project restrictions → controller RBAC and admission → sync and health evidence |

AWS CloudTrail records relevant AWS API operations; Kubernetes audit logs provide Kubernetes API activity when EKS control-plane audit logging is enabled. They are complementary, not interchangeable.

## 3. Shared responsibility

| Layer | AWS responsibility | Platform responsibility |
| --- | --- | --- |
| EKS control plane | Managed API availability/infrastructure | Access, logging, versions, configuration |
| IAM | IAM service | Role trust, least privilege, lifecycle |
| Nodes | Managed node group orchestration | AMIs, workloads, security, rollout |
| Add-ons | Distribution/managed options | Compatibility, configuration, permissions |
| Network | VPC services | Routing, subnet IPs, SGs, network policy |
| Workloads | — | Image security, RBAC, secrets, observability |
| GitOps | — | AppProjects, credentials, review and rollback |

## 4. Security threat model

Evaluate:

- Compromised AWS SSO session or CI identity.
- Overprivileged cluster-admin access.
- Workload privilege escalation through Pod permissions.
- Misconfigured IRSA trust or Pod Identity association.
- Exposed instance metadata credentials.
- Unverified container images and vulnerable dependencies.
- Secrets in Git, CI logs or Kubernetes audit output.
- Unauthorized Argo CD AppProject changes.
- Insecure API endpoint exposure.
- Missing audit logs during a security incident.
- Upgrade failures caused by deprecated APIs or incompatible controllers.

Controls should be preventive, detective and recoverable.

## 5. EKS access entries and authentication

EKS access entries associate IAM principals with EKS cluster access. EKS access policies and Kubernetes RBAC are distinct authorization mechanisms.

Use the private, API-mode staging cluster from [Chapter 066](066-amazon-eks-gitops-architecture-cluster-bootstrap-platform-foundations.md). Repeat its read-only identity, endpoint and temporary kubeconfig setup and define check67 from [Chapter 067](067-eks-managed-node-groups-karpenter-production-capacity-automation.md) in the same Bash session. Use a dedicated operator role, turn off tracing and stop on any mismatch. These helpers intentionally stop outside ACTIVE status or when the endpoint, CA or authentication mode differs.

~~~bash
set -eu -o pipefail
check67 || exit 1
aws66 eks describe-cluster --name "$cluster" --query 'cluster.accessConfig'
aws66 eks list-access-entries --cluster-name "$cluster"
observer_arn="arn:aws:iam::${account}:role/EKSStagingObserver"
aws66 eks describe-access-entry --cluster-name "$cluster" --principal-arn "$observer_arn" \
  --query 'accessEntry.{Type:type,Groups:kubernetesGroups}'
aws66 eks list-associated-access-policies --cluster-name "$cluster" --principal-arn "$observer_arn"
~~~

Run the final two reads after creating the lab entry. Use a STANDARD entry for the permanent IAM role ARN with group platform-staging-observers. For the RBAC-only test expect no associated policies. EKS access policies and RBAC grants add together. A narrower Role cannot cancel another grant. For legacy clusters first inventory aws-auth and use API_AND_CONFIG_MAP during migration where supported. Enabling the access entry API cannot be reversed to ConfigMap-only. Verify every identity before retiring mappings.

Choose supported authentication mode deliberately. Migrating from legacy aws-auth ConfigMap must preserve node access and tested emergency administrator recovery. Access entries do not automatically grant all permissions; inspect associated access policies or Kubernetes groups.

## 6. Least-privilege Kubernetes RBAC

~~~yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: staging-observer
  namespace: demo-staging
rules:
  - apiGroups: [""]
    resources: ["pods", "services", "events"]
    verbs: ["get", "list", "watch"]
  - apiGroups: ["apps"]
    resources: ["deployments"]
    verbs: ["get", "list", "watch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: staging-observer
  namespace: demo-staging
subjects:
  - kind: Group
    name: platform-staging-observers
    apiGroup: rbac.authorization.k8s.io
roleRef:
  kind: Role
  name: staging-observer
  apiGroup: rbac.authorization.k8s.io
~~~

The IAM-to-Kubernetes group mapping must be configured explicitly using the chosen EKS authentication mechanism. Avoid granting secrets read access to general observers.

In a separate shell repeat the verified setup with role=EKSStagingObserver and its own profile, allowing the observer only the necessary AWS identity and DescribeCluster reads. Omit the operator-only list-access-entries, node inventory and other privileged probes. Return to the operator shell for section 8 onward. Do not impersonate the observer. The --list summary omits EKS access-policy grants.

~~~bash
set -eu -o pipefail
[[ "$role" == EKSStagingObserver ]] || exit 1
check67 || exit 1
expect69() {
  local expected=$1 reply rc=0
  shift
  reply=$(k66 auth can-i "$@") || rc=$?
  case "$expected:$rc:$reply" in
    yes:0:yes|no:1:no) return 0 ;;
    *) echo "Unexpected authorization result or API error" >&2; return 1 ;;
  esac
}
expect69 yes list pods -n demo-staging
expect69 yes get deployments.apps -n demo-staging
expect69 no get secrets -n demo-staging
expect69 no create pods --subresource=exec -n demo-staging
expect69 no patch deployments.apps -n demo-staging
expect69 no list pods -n kube-system
~~~

This check expects plain yes/no output from an English kubectl client. Investigate any additional reason text manually. A timeout, missing credentials or authentication error is inconclusive. The checks submit authorization reviews without retrieving Secret data. A review event alone does not prove an actual forbidden resource request reached the API.

## 7. IRSA architecture

IRSA uses an IAM OIDC provider and a Kubernetes ServiceAccount subject to authorize AWS role assumption via web identity. Review the trust policy's audience and exact namespace/ServiceAccount subject.

~~~yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: demo-s3-reader
  namespace: demo-staging
  annotations:
    eks.amazonaws.com/role-arn: arn:aws:iam::111122223333:role/demo-eks-staging-s3-reader
~~~

For the commercial AWS partition use the cluster issuer without the https:// prefix as the IAM provider path. Match the exact issuer in the federated principal and both condition keys. Replace the example issuer ID and account everywhere.

~~~json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": {"Federated": "arn:aws:iam::111122223333:oidc-provider/oidc.eks.us-east-1.amazonaws.com/id/EXAMPLE"},
    "Action": "sts:AssumeRoleWithWebIdentity",
    "Condition": {"StringEquals": {
      "oidc.eks.us-east-1.amazonaws.com/id/EXAMPLE:aud": "sts.amazonaws.com",
      "oidc.eks.us-east-1.amazonaws.com/id/EXAMPLE:sub": "system:serviceaccount:demo-staging:demo-s3-reader"
    }}
  }]
}
~~~

The trust relationship determines who can assume the role. A separate permissions policy determines what that role can read. The ARN is illustrative. Restrict IAM to the required S3 bucket/prefix or API actions, and confirm the trust policy cannot be used by unrelated namespaces.

## 8. EKS Pod Identity architecture

EKS Pod Identity uses a cluster association among ServiceAccount, IAM role and the EKS Pod Identity agent. It is distinct from IRSA and uses a different IAM role trust relationship.

~~~bash
set -eu -o pipefail
check67 || exit 1
k66 -n kube-system get daemonset eks-pod-identity-agent
aws66 eks list-pod-identity-associations --cluster-name "$cluster" \
  --namespace demo-staging --service-account demo-pi-reader
~~~

For standard Linux EC2 workers, create a separate unannotated demo-pi-reader ServiceAccount in demo-staging. Associate it with a dedicated role in the cluster account. Trust the pods.eks.amazonaws.com service principal for sts:AssumeRole and sts:TagSession. Scope trust to expected cluster, namespace and ServiceAccount using supported request tags with session tags enabled. Restrict who can pass the role, edit associations or launch Pods using this account.

Verify the association details and agent coverage on the actual worker. Verify connectivity to EKS Auth and use a supported SDK default credential chain. Earlier credential sources can override Pod Identity. Restart the disposable test Pod after changing configuration and confirm the actual caller before testing an allowed and a denied synthetic object. Never log tokens or credentials.

Review the Pod Identity agent health, association status, IAM trust and service availability. Not every controller supports every identity mode or EKS deployment configuration; verify the supported mechanism for the installed add-on.

## 9. Workload identity decision table

| Question | IRSA | EKS Pod Identity |
| --- | --- | --- |
| Requires cluster IAM OIDC provider | Yes | No |
| Role binding | ServiceAccount annotation | EKS association |
| Trust policy | Federated OIDC subject | Pod Identity service principal |
| Agent dependency | No Pod Identity agent | Requires agent on standard EC2 workers |
| Migration | Explicit identity redesign | Explicit association redesign |
| Recommended action | Verify installed controller support | Verify installed controller support |

Do not assume an IRSA annotation creates an EKS Pod Identity association. Both require scoped IAM policies and independent authorization tests.

## 10. IMDS and credential isolation

Reduce risk of Pods reaching EC2 instance-profile credentials. Review IMDSv2, hop limit, hostNetwork Pods, node role scope, CNI behavior and workload identity controls. A Kubernetes ServiceAccount token setting alone does not guarantee Pods cannot access instance metadata.

## 11. Pod security and admission

Use Pod Security Admission restricted/baseline policies where compatible, and apply native ValidatingAdmissionPolicy, Gatekeeper or Kyverno for organization-specific rules.

Use a dedicated disposable namespace and select the policy minor that matches the approved test version. This example evaluates v1.33 rules for reproducibility. Preserve existing labels and enforcement on any managed namespace.

~~~yaml
apiVersion: v1
kind: Namespace
metadata:
  name: admission-lab
  labels:
    pod-security.kubernetes.io/warn: restricted
    pod-security.kubernetes.io/warn-version: v1.33
    pod-security.kubernetes.io/audit: restricted
    pod-security.kubernetes.io/audit-version: v1.33
~~~

Warnings and audit annotations alone allow admission. Compare server-side dry runs of actual Pod objects before and after adding restricted enforce and enforce-version labels through review. Verify the rejection reason. A workload controller may be admitted while its Pods are rejected. Signature verification needs a separate image admission mechanism.

Start in warn/audit; validate system add-ons and workloads before enforcement. Require non-root, least capabilities, privilege-escalation restrictions, signed digest-pinned images and safe host access as appropriate.

## 12. Secrets and encryption

Use AWS Secrets Manager or SSM Parameter Store with scoped ESO workload identity, or approved encrypted Git workflows (SOPS/Sealed Secrets). EKS 1.28 and later provides default envelope encryption for Kubernetes API data. Verify the actual key configuration and any customer-managed key requirements. Configure EBS and EFS encryption separately. Restrict workload creation, exec, service account use and Secret access. Anyone able to mount the Secret may read it indirectly.

Encryption at rest does not replace Kubernetes RBAC, secret rotation or avoidance of plaintext in logs.

## 13. GitOps security boundaries

Use separate Argo CD AppProjects for privileged platform add-ons and application namespaces. Restrict source repositories, destination clusters/namespaces, permitted resource kinds and repository credentials.

Protect GitLab branches, enforce CODEOWNERS review and require signed/digest-pinned images. CI should open reviewed GitOps MRs rather than receiving cluster-admin kubeconfig.

## 14. EKS control-plane logging

EKS can export control-plane log types such as api, audit, authenticator, controllerManager and scheduler to CloudWatch Logs.

~~~bash
set -eu -o pipefail
check67 || exit 1
aws66 eks describe-cluster --name "$cluster" --query 'cluster.logging.clusterLogging'
aws66 logs describe-log-groups --log-group-name-prefix "/aws/eks/$cluster/cluster"
~~~

Enable appropriate log categories using approved Terraform or AWS configuration. Configure retention, access control, encryption and cost budgets. Audit logs may contain sensitive metadata and must not be made public.

## 15. CloudTrail and AWS API audit

CloudTrail provides evidence for EKS, IAM, EC2, KMS and other AWS API activity. Correlate AWS API calls with Kubernetes audit logs, Argo CD revisions and GitLab change records.

S3 object reads such as GetObject need matching CloudTrail data event selection. Verify that coverage before Labs C and D. Event history alone does not demonstrate object access. Preserve UTC timestamps, principal, region and request IDs without storing sensitive payloads.

Investigate suspicious events such as new EKS access entries, changes to IAM role trust, security group exposure, KMS key policy modifications and unapproved node provisioning.

## 16. Metrics and logs architecture

~~~text
EKS control-plane logs -> CloudWatch Logs -> security/SRE analytics
AWS API activity -> CloudTrail -> central audit archive
kube-state-metrics -> Prometheus -> Grafana/alerts
node exporter/kubelet -> Prometheus -> capacity dashboards
VPC CNI/CoreDNS/CSI -> logs + metrics -> platform dashboards
Argo CD -> metrics/events -> deployment health alerts
Applications -> OpenTelemetry/logs -> service SLO dashboards
~~~

Metrics names and availability vary by add-on versions. Discover real series before deploying alert rules.

## 17. Suggested EKS SLOs

| Service | Indicator | Example objective |
| --- | --- | --- |
| Kubernetes API | Successful authorized requests | Define from critical client probes |
| Pod scheduling | Time Pending to scheduled | Target by workload tier |
| CoreDNS | DNS success and latency | Alert on sustained errors |
| CNI | Pod IP allocation success | No sustained allocation failures |
| Nodes | Ready capacity | Maintain N+1 capacity |
| Argo CD | Reconciliation freshness | Detect stale/failed sync |
| Workload identity | Authorized token/role use | No unexplained AccessDenied |
| Storage | PVC provision/attach latency | Alert on abnormal tail latency |

Avoid claiming universal numerical SLOs; derive targets from application availability and recovery requirements.

## 18. Alerting and dashboards

At minimum alert on:

- EKS API access or audit log ingestion failure.
- Node NotReady and critical system Pod unavailable.
- CoreDNS saturation and sustained SERVFAIL.
- VPC CNI IP exhaustion and network allocation failures.
- EBS CSI provisioning/attach errors.
- AWS Load Balancer Controller reconciliation failures.
- Argo CD Application Degraded/OutOfSync beyond grace period.
- Unusual IAM AccessDenied and role assumption anomalies.
- Expiring certificates, secrets and key rotation deadlines.
- Kubernetes deprecated API usage before planned upgrade.

Route alerts by ownership, severity and runbook. Avoid paging on every transient Pod restart.

### Example Prometheus rules

Assume one cluster per Prometheus, a one-minute evaluation interval and kube-state-metrics exporting the Ready condition. Preserve cluster identity in selectors and aggregations when combining clusters. A zero on the Ready=true series means the node is not reporting Ready. The minimum across reporting replicas preserves that signal when another exporter still reports one. Investigate stale or conflicting exporters before diagnosing a node failure. The second detects sustained absence of the entire series set. Track individual missing nodes against inventory and scrape failures separately.

~~~yaml
groups:
  - name: eks-staging
    interval: 1m
    rules:
      - alert: EKSNodeNotReady
        expr: min by (node) (kube_node_status_condition{condition="Ready",status="true"}) == 0
        for: 5m
        labels: {severity: warning}
      - alert: EKSReadyMetricsMissing
        expr: absent(kube_node_status_condition{condition="Ready",status="true"})
        for: 5m
        labels: {severity: warning}
~~~

The five-minute timer starts at the first matching evaluation. A scrape gap can leave an older sample visible until it goes stale. Check the file with promtool check rules. Test healthy, brief and sustained failure, recovery and absent series with promtool test rules. Route both alerts to the platform team. Check node conditions for the first and exporter health for the second.

## 19. Upgrade strategy

EKS upgrade planning includes:

1. Review AWS-supported Kubernetes versions and support windows.
2. Inventory deprecated APIs and admission webhooks.
3. Check compatibility of VPC CNI, CoreDNS, kube-proxy, EBS CSI, ALB Controller, Karpenter and Argo CD.
4. Validate workload manifests, CRDs and Helm charts.
5. Confirm backups and tested restore.
6. Bring managed nodes and Fargate nodes to the current control-plane minor first. Check self-managed workers and version skew. Apply any prerequisite controller updates compatible with both releases. Advance staging by one supported control-plane minor.
7. Update managed add-ons in a compatible order.
8. Rotate managed node groups or Karpenter AMIs.
9. Run application and platform smoke tests.
10. Approve production rollout after staging evidence.

### Rollback decision

- Record the UTC completion time and update ID. Within seven days of a completed in-place upgrade, an eligible ACTIVE cluster can initiate rollback by one minor to its previous supported version. Check for concurrent operations and incompatible features. Clusters created at the current version and automatic upgrades at the end of extended support are ineligible. A target in extended support requires the EXTENDED policy.
- Review ROLLBACK_READINESS insights, resolve blockers and check workload APIs, webhooks and add-ons against the previous version. Prepare compatible workers first. Managed node groups require their own rollback, and Karpenter capacity needs a compatible AMI and controlled replacement. Review Auto Mode separately.
- Rollback preserves etcd data and persistent volumes. It does not undo application writes. Reconcile Terraform, GitOps and actual state before resuming automation. If blocked or outside the window, use forward repair or a rehearsed replacement cluster. Never treat a Git revert as an EKS version change.

## 20. Version and add-on inventory

~~~bash
set -eu -o pipefail
check67 || exit 1
current=$(aws66 eks describe-cluster --name "$cluster" --query cluster.version --output text)
[[ "$current" =~ ^1\.([1-9][0-9]*)$ ]] || exit 1
next_minor="1.$((BASH_REMATCH[1]+1))"
[[ "${APPROVED_TARGET:?supply reviewed next minor}" == "$next_minor" ]] || exit 1
aws66 eks list-insights --cluster-name "$cluster"
aws66 eks list-nodegroups --cluster-name "$cluster"
addons=$(aws66 eks list-addons --cluster-name "$cluster" --output json |
  jq -ser 'select(length == 1) | .[0].addons | select(type == "array" and all(.[]; type == "string" and length > 0)) |
    select((unique | length) == length) |
    select((["vpc-cni","coredns","kube-proxy","eks-pod-identity-agent"] - .) == []) | .[]') || exit 1
[[ -n "$addons" ]] || exit 1
while IFS= read -r addon; do
  aws66 eks describe-addon --cluster-name "$cluster" --addon-name "$addon" \
    --output json |
    jq -ser --arg name "$addon" --arg cluster "$cluster" '
      select(length == 1) | .[0] |
      .addon | select(.addonName == $name and .clusterName == $cluster and
        .status == "ACTIVE" and .health.issues == [] and
        (.addonVersion | type == "string" and length > 0)) |
      [.addonName,.addonVersion] | @tsv' || exit 1
  aws66 eks describe-addon-versions --addon-name "$addon" --kubernetes-version "$next_minor" \
    --output json | jq -ser --arg name "$addon" --arg minor "$next_minor" '
      select(length == 1) | .[0] |
      [.addons[] | select(.addonName == $name) | .addonVersions[] |
       select(any(.compatibilities[]?; .clusterVersion == $minor)) |
       .addonVersion | select(type == "string" and length > 0)] |
      unique | select(length > 0)' || exit 1
done <<< "$addons"
k66 version
k66 get nodes -o custom-columns=NAME:.metadata.name,KUBELET:.status.nodeInfo.kubeletVersion
k66 get apiservices
k66 get validatingwebhookconfigurations,mutatingwebhookconfigurations
~~~

The loop requires unique names, a single JSON response per lookup and all four managed add-ons from the lab baseline, ACTIVE status, an explicit empty issue list and a named target-version match. Adapt the expected inventory to the approved installation before testing. This inventory assumes the [Chapter 066](066-amazon-eks-gitops-architecture-cluster-bootstrap-platform-foundations.md) managed add-ons. Empty results require investigation. A nonempty catalog does not establish installed compatibility. Compare each pinned build, architecture, compute type, configuration and platform version. Inventory Helm and GitOps components separately. Review insight timestamps and status, including unknown results, and check actual deprecated clients as well as manifests.

Use AWS EKS upgrade insights where supported to identify deprecated API use and upgrade blockers. Review current AWS compatibility documentation rather than hard-coding a version matrix in a long-lived tutorial.

## 21. Managed node group upgrade

Use a controlled node rotation strategy with PodDisruptionBudgets, topology spread, capacity headroom, readiness probes and validated workload rollback. Managed node group upgrades may drain nodes and can fail when Pods cannot be evicted. Check disruptionsAllowed, replacement capacity and workload readiness before starting another batch. Avoid forced eviction as an automatic retry.

Karpenter node replacement uses NodePool/EC2NodeClass drift and disruption controls. Do not assume the same update process applies to both managed groups and Karpenter-managed nodes.

## 22. Add-on upgrade order and dependencies

Upgrade sequencing is compatibility-dependent. Ensure VPC CNI and kube-proxy/CoreDNS versions remain supported for the target Kubernetes release, and validate storage/ingress controllers before updating workloads that depend on them.

Avoid simultaneous cluster, CNI, CSI, Karpenter and Argo CD upgrades. Isolate changes so rollback or forward repair remains diagnosable.

## 23. Terraform and GitOps ownership

Terraform should own EKS infrastructure, IAM, core networking and selected managed add-ons. Argo CD should own approved Kubernetes add-ons and applications. If ownership is delegated, document a handoff to prevent Terraform and Argo CD from repeatedly overwriting the same resource.

Use protected MRs for both infrastructure and GitOps changes; require a plan diff and security review for IAM or network modifications.

## 24. GitLab upgrade validation pipeline

The workflow admits merge requests and default-branch pushes. Explicit job rules include these checks in both pipelines. Use isolated runners without deployment credentials and verify the job list in GitLab CI Lint.

~~~yaml
workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
stages: [validate, compatibility, report]

validate:
  rules:
    - when: on_success
  stage: validate
  image: registry.example.internal/ci/kubernetes-tools@sha256:REPLACE_WITH_APPROVED_DIGEST
  script:
    - ./ci/validate-kubernetes-manifests.sh
    - ./ci/check-deprecated-apis.sh
  artifacts:
    paths: [validation.json]
    expire_in: 1 day

compatibility:
  rules:
    - when: on_success
  stage: compatibility
  image: registry.example.internal/ci/aws-tools@sha256:REPLACE_WITH_APPROVED_DIGEST
  script:
    - ./ci/check-eks-addon-compatibility.sh
    - ./ci/check-karpenter-argocd-compatibility.sh
  artifacts:
    paths: [compatibility.json]
    expire_in: 1 day

readiness_report:
  rules:
    - when: on_success
  stage: report
  needs: [validate, compatibility]
  image: registry.example.internal/ci/report-tools@sha256:REPLACE_WITH_APPROVED_DIGEST
  script:
    - test -s validation.json && test -s compatibility.json
    - ./ci/generate-upgrade-readiness-report.sh > readiness.md
    - test -s readiness.md
  artifacts:
    paths: [readiness.md]
    expire_in: 1 day
~~~

Use a trusted, redacted inventory snapshot for untrusted merge requests. Keep AWS credentials out of those jobs. Each check stage must produce its named JSON file and fail on missing, stale or incompatible evidence. Bind the report to commit, target version, inventory timestamp and cluster. Verify the evidence independently before promotion. All images/scripts are placeholders requiring approved implementation. This pipeline validates readiness; it does not authorize a production control-plane upgrade without independent change approval.

For each lab record expected outcomes, change owner, stop conditions and a recovery revision. Stop on unexpected access, loss of audit evidence or SLO breach. Remove test mappings and associations, confirm fresh sessions no longer receive access and account for already-issued temporary credentials. Keep missing evidence pending.

## 25. Lab A — EKS security inventory

1. Verify AWS account, cluster, region and endpoint mode.
2. Inventory EKS access entries and cluster authentication mode.
3. Review API public access CIDRs and private connectivity.
4. Inventory node IAM roles and system ServiceAccounts.
5. Record admission policies and audit logging.
6. Identify least-privilege gaps.

**Pass:** security boundaries and privileged identities are documented.

## 26. Lab B — Access entry and RBAC denial

1. Create a staging read-only IAM principal through approved IaC.
2. Map the role to the exact group through a STANDARD access entry and apply the section 6 Role and RoleBinding.
3. Confirm permitted Pod read access.
4. Run the section 6 checks. For a real 403 audit fixture request a harmless pre-created ConfigMap containing only synthetic data that the observer cannot get. Discard the response body.
5. Verify denial and audit event.
6. Revoke test access.

**Pass:** authorization is limited to intended operations.

## 27. Lab C — IRSA workload identity

1. Create a staging IAM role with scoped read-only AWS permissions.
2. Configure OIDC trust for exact ServiceAccount subject.
3. Annotate synthetic test ServiceAccount.
4. Verify authorized AWS read.
5. Attempt unauthorized action and verify AccessDenied.
6. Inspect CloudTrail evidence.

**Pass:** no static AWS credentials and trust is namespace-specific.

## 28. Lab D — EKS Pod Identity

1. Verify Pod Identity agent availability.
2. Create a staging-only IAM role and association.
3. Run a synthetic workload using the associated ServiceAccount.
4. Test authorized AWS API operation.
5. Verify unrelated ServiceAccount cannot use role.
6. Remove association after lab.

**Pass:** association and least privilege are enforced.

## 29. Lab E — Pod security and admission

1. Enable restricted Pod Security Admission warnings in staging.
2. Test compliant non-root Pod.
3. Test privileged or hostNetwork Pod using dry-run.
4. Review admission warnings.
5. Add policy-as-code tests.
6. Enforce only in approved disposable namespace.

**Pass:** risky Pod settings are detected without impacting system components.

## 30. Lab F — Secret exposure prevention

1. Configure synthetic ExternalSecret or encrypted Git secret.
2. Verify only intended workload can consume it.
3. Confirm GitLab logs and Argo CD manifests do not print plaintext.
4. Verify get, list and watch denials through authorization reviews without fetching any Secret.
5. Rotate synthetic credential.
6. Verify application reload behavior.

**Pass:** secrets remain scoped and rotation is observable.

## 31. Lab G — Control-plane audit logs

1. Enable EKS audit/authenticator logs in staging.
2. Generate a synthetic permitted and denied Kubernetes API request.
3. Locate corresponding CloudWatch log events.
4. Verify retention and access controls.
5. Correlate timestamps with GitLab and Argo CD.
6. Record evidence without exposing tokens.

**Pass:** API access decisions can be reconstructed.

## 32. Lab H — CloudTrail IAM anomaly

1. Perform a scoped staging IAM operation.
2. Locate its CloudTrail record.
3. Test alert detection for unauthorized role/trust changes in a safe simulation.
4. Validate event delivery latency.
5. Confirm incident owner receives alert.
6. Record audit trail.

**Pass:** sensitive AWS IAM changes are detectable.

## 33. Lab I — Prometheus/Grafana platform dashboards

1. Deploy approved metrics collectors.
2. Verify kube-state-metrics, node and controller targets.
3. Build node readiness, Pod Pending and Argo CD dashboards.
4. Generate a synthetic failure.
5. Confirm alert and dashboard correlation.
6. Review label cardinality and retention.

**Pass:** failure is visible through monitoring without manual kubectl polling.

## 34. Lab J — Workload identity failure injection

1. Use an isolated test role and synthetic object. Prepare independent timed recovery before temporarily removing one permission. Never alter a shared controller role.
2. Run an authorized-operation test that now fails.
3. Inspect workload logs, IAM trust and CloudTrail.
4. Restore only the required permission.
5. Verify recovery.
6. Document failure signatures.

**Pass:** IAM AccessDenied is resolved without granting administrator permissions.

## 35. Lab K — Deprecated API detection

1. Inventory workload manifests and installed CRDs.
2. Run schema/deprecation scanners for the target EKS version.
3. Inspect EKS upgrade insights where available.
4. Introduce a synthetic deprecated API manifest fixture.
5. Verify CI rejects it.
6. Replace with supported API and rerun.

**Pass:** deprecated API usage is caught before cluster upgrade.

## 36. Lab L — Managed add-on compatibility

1. Inventory VPC CNI, CoreDNS, kube-proxy, EBS CSI and ALB Controller.
2. Check target Kubernetes compatibility.
3. Pin tested add-on versions.
4. Upgrade one disposable staging add-on at a time.
5. Validate DNS, networking, storage and ingress.
6. Record rollback/forward-repair plan.

**Pass:** no incompatible add-on remains after upgrade.

## 37. Lab M — Managed node group rolling upgrade

1. Verify application replicas, PDBs and capacity headroom. Match the existing control-plane minor here. Perform the target-minor rotation only after the control plane advances in Lab N.
2. Create approved node group update.
3. Observe cordon/drain and replacement nodes.
4. Validate new kubelet/AMI versions.
5. Confirm service health and storage mounts.
6. Record upgrade duration and disruption.

**Pass:** workload SLO remains within staging target.

## 38. Lab N — EKS control-plane upgrade rehearsal

1. Confirm supported target version and upgrade insights.
2. Verify backups, admission webhooks and add-on compatibility.
3. Approve staging control-plane upgrade.
4. Monitor the exact update ID in the verified AWS console while the cluster is UPDATING. Wait for Successful and ACTIVE, then repeat target checks.
5. Upgrade compatible add-ons/nodes as planned.
6. Validate GitOps, DNS, CNI, storage, ingress and application health.
7. Record completion time, rollback eligibility, readiness insights and forward recovery procedures.

**Pass:** staging upgrade completes without unresolved blockers.

## 39. Lab O — Security incident and recovery capstone

1. Simulate a staging IAM trust misconfiguration.
2. Confirm workload identity failures and audit alerting.
3. Simulate a separate Argo CD policy denial.
4. Correlate AWS and Kubernetes evidence.
5. Restore IAM and reviewed GitOps policy.
6. Verify workload readiness and security controls.
7. Measure detection/recovery time.

**Pass:** the incident is diagnosable, recoverable and auditable.

## 40. Troubleshooting — eighteen scenarios

| # | Symptom | Likely cause | Response |
| --- | --- | --- | --- |
| 1 | kubectl Unauthorized | Wrong IAM identity/access entry | Verify caller and mapping |
| 2 | kubectl Forbidden | RBAC or EKS policy scope | Check both grants and intended identity before changing access |
| 3 | EKS access entry missing | IaC drift/auth mode | Restore approved entry |
| 4 | IRSA AccessDenied | OIDC trust/audience/subject | Correct exact trust |
| 5 | Pod Identity credentials unavailable | Agent/association/trust | Inspect agent and association |
| 6 | Pod reaches node IAM role | IMDS exposure | Restrict node/Pod access |
| 7 | Privileged Pod accepted | PSA/policy scope gap | Fix enforcement and test |
| 8 | Argo CD sync denied | Admission policy | Correct GitOps manifest |
| 9 | EKS audit logs missing | Log type disabled/permissions | Restore logging pipeline |
| 10 | CloudTrail event not found | Wrong account/region/delay | Check trail and event source |
| 11 | Prometheus target down | Service discovery/network | Restore scrape reachability |
| 12 | Alert storm | Noisy threshold/cardinality | Tune rules and ownership |
| 13 | Upgrade blocked | Deprecated APIs | Migrate APIs before retry |
| 14 | Add-on crash after upgrade | Version/config mismatch | Restore compatible release |
| 15 | Managed node upgrade stalls | PDB or capacity | Restore headroom/evictions |
| 16 | Karpenter nodes churn | AMI drift/disruption | Review NodePool budgets |
| 17 | EBS fails after upgrade | CSI mismatch/IAM | Repair driver and topology |
| 18 | Workload degraded after upgrade | Runtime/API incompatibility | Forward repair or migrate |

## 41. Production runbook — IAM and access incident

1. Identify affected IAM principal, EKS access entry and Kubernetes namespace.
2. Confirm caller identity, authentication mode and role trust.
3. Inspect EKS access policy associations and Kubernetes RBAC.
4. Correlate CloudTrail and Kubernetes audit events.
5. Restore least-privilege access through approved IaC.
6. Validate authorized operations and denied excessive permissions.
7. Record access impact and incident evidence.

## 42. Production runbook — workload identity failure

1. Identify affected ServiceAccount, namespace and AWS API.
2. Determine whether IRSA or Pod Identity is in use.
3. Validate OIDC trust or Pod Identity association and agent.
4. Check permissions and KMS grants where relevant. Verify STS connectivity for IRSA or agent and EKS Auth connectivity for Pod Identity.
5. Restore only required permission or trust.
6. Validate workload functionality and CloudTrail.
7. Record blast radius and preventive tests.

## 43. Production runbook — missing audit/telemetry

1. Determine which log stream or metric source is missing.
2. Check EKS control-plane log configuration, collector health and IAM.
3. Verify CloudWatch ingestion, retention and encryption.
4. Check Prometheus scrape targets and alert evaluation.
5. Restore pipeline without exposing sensitive data.
6. Test a synthetic event and measure delivery delay.
7. Document any audit coverage gap.

## 44. Production runbook — failed EKS upgrade

1. Freeze concurrent platform and workload changes.
2. Identify EKS update phase and failed component.
3. Inspect AWS update status, control-plane health and compatibility.
4. Restore add-on/controller compatibility and node capacity.
5. Address deprecated API and admission webhook blockers.
6. Validate critical workloads and Argo CD reconciliation.
7. Distinguish a failed update from a completed upgrade followed by regression. Confirm actual version and use section 19 only for an eligible completed upgrade. Otherwise repair forward or migrate.
8. Record impact, evidence, recovery owner and follow-up.

## 45. Production runbook — node rollout disruption

1. Identify impacted node group, AZs, Pods and PDBs.
2. Check available capacity and pending replacement nodes.
3. Inspect drain events and application readiness.
4. Hold subsequent rollout batches if SLO is threatened.
5. Restore capacity or correct PDB/topology constraints.
6. Validate stateful volume attachments and application consistency.
7. Resume rollout only after stability checks.

## 46. Evidence template

~~~text
Change / incident ID:
AWS account, region and EKS cluster:
Control-plane and node versions:
EKS access entries and IAM principal:
IRSA/Pod Identity association:
RBAC and admission policy revision:
EKS control-plane log categories:
CloudTrail event references:
Prometheus targets and alerts:
Add-on version compatibility:
Deprecated API scan result:
GitLab/Argo CD revision:
Upgrade and node rotation duration:
Observed application SLO:
Recovery path and owner:
Audit archive:
~~~

## 47. Scored operational assessment

| Domain | Points | Evidence |
| --- | ---: | --- |
| EKS access, IAM and RBAC | 20 | Scoped access and denial tests |
| Workload identity and secret security | 20 | IRSA/Pod Identity, rotation |
| Pod security and GitOps controls | 15 | Admission and reviewed MR |
| Logging, monitoring and incident response | 20 | Audit events and alerts |
| Upgrade compatibility and recovery | 20 | Rehearsal and node rotation |
| Evidence and ownership | 5 | Complete audit packet |
| **Total** | **100** | |

**Pass:** at least 85/100 and no critical failure: uncontrolled cluster-admin, unauthorized secret access, absent incident audit trail, unsigned image admission in enforced scope, or unsupported upgrade without a recovery plan.

## 48. Final acceptance checklist

- [ ] EKS access entries and Kubernetes RBAC reviewed.
- [ ] Break-glass access is tested and audited.
- [ ] IRSA/Pod Identity roles follow least privilege.
- [ ] Pod IMDS exposure and node IAM scope reviewed.
- [ ] Pod Security Admission and policy enforcement tested.
- [ ] Secret encryption, access and rotation verified.
- [ ] EKS control-plane logs and CloudTrail operational.
- [ ] Prometheus/Grafana and alerts cover critical services.
- [ ] Deprecated API scan and compatibility matrix approved.
- [ ] EKS control-plane staging upgrade rehearsed.
- [ ] Managed node and Karpenter rotation plans validated.
- [ ] GitOps security and change governance enforced.
- [ ] Fifteen hands-on labs have evidence.
- [ ] Five production runbooks reviewed.

## 49. Knowledge check

1. How do EKS access entries and Kubernetes RBAC differ?
2. Why is IRSA trust scoped to a namespace and ServiceAccount?
3. What additional component does EKS Pod Identity use?
4. Why can a Pod still access node IAM credentials if IMDS is exposed?
5. What is the difference between CloudTrail and Kubernetes audit logs?
6. Why must NetworkPolicy and admission controls be tested?
7. Which EKS components need compatibility checks before upgrade?
8. Why is control-plane downgrade not a standard EKS recovery method?
9. How can PDBs block a managed node group upgrade?
10. What evidence demonstrates successful security and upgrade readiness?

### Answer guide

1. Access entries map IAM identities into EKS. RBAC grants permissions through bindings. Associated access policies can independently allow requests.
2. Exact issuer, audience and subject constraints prevent unintended service accounts assuming the role.
3. Standard EC2 workers use the Pod Identity agent with EKS Auth.
4. Node metadata can supply credentials separately from the workload identity chain.
5. CloudTrail records configured AWS events. Audit logs record Kubernetes requests and decisions.
6. Accepted objects do not prove network enforcement or rejection of unsafe requests.
7. Include API clients, CRDs, webhooks, kubelets, managed add-ons, CSI, CNI, controllers and GitOps tooling.
8. Rollback depends on the previous version, eligibility window and compatibility. Data changes persist.
9. Insufficient healthy replicas can leave no permitted evictions during drain.
10. Retain scoped grant and denial results, correlated audit events, tested alerts, compatibility evidence and timed recovery results.

## 50. References

- [jq input streams and exit status](https://jqlang.org/manual/)

- [Prometheus absent function](https://prometheus.io/docs/prometheus/latest/querying/functions/)

- [Add-on health](https://docs.aws.amazon.com/cli/latest/reference/eks/describe-addon.html)

- [Add-on compatibility results](https://docs.aws.amazon.com/cli/latest/reference/eks/describe-addon-versions.html)

- [GitLab job rules](https://docs.gitlab.com/ci/jobs/job_rules/)

- [Access policies and authorization review limits](https://docs.aws.amazon.com/eks/latest/userguide/access-policies.html)
- [Pod Identity trust](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-role.html)
- [Default envelope encryption](https://docs.aws.amazon.com/eks/latest/userguide/envelope-encryption.html)
- [EKS rollback eligibility and sequence](https://docs.aws.amazon.com/eks/latest/userguide/rollback-cluster.html)
- [IAM OIDC provider](https://docs.aws.amazon.com/eks/latest/userguide/enable-iam-roles-for-service-accounts.html)
- [Authentication mode migration](https://docs.aws.amazon.com/eks/latest/userguide/setting-up-access-entries.html)
- [Association inventory CLI](https://docs.aws.amazon.com/cli/latest/reference/eks/list-pod-identity-associations.html)
- [CloudTrail data events](https://docs.aws.amazon.com/awscloudtrail/latest/userguide/logging-data-events-with-cloudtrail.html)
- [Pod Identity session tags](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-abac.html)
- [IRSA trust conditions](https://docs.aws.amazon.com/eks/latest/userguide/associate-service-account-role.html)
- [Prometheus rule tests](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/)

- [Amazon EKS Security](https://docs.aws.amazon.com/eks/latest/userguide/security.html)
- [EKS Access Entries](https://docs.aws.amazon.com/eks/latest/userguide/access-entries.html)
- [IAM Roles for Service Accounts](https://docs.aws.amazon.com/eks/latest/userguide/iam-roles-for-service-accounts.html)
- [EKS Pod Identity](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html)
- [EKS Control Plane Logging](https://docs.aws.amazon.com/eks/latest/userguide/control-plane-logs.html)
- [EKS Kubernetes Version Upgrades](https://docs.aws.amazon.com/eks/latest/userguide/update-cluster.html)
- [EKS Add-ons](https://docs.aws.amazon.com/eks/latest/userguide/eks-add-ons.html)
- [Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [Kubernetes Pod Security Admission](https://kubernetes.io/docs/concepts/security/pod-security-admission/)
- [Argo CD](https://argo-cd.readthedocs.io/en/stable/)
- [GitLab CI/CD](https://docs.gitlab.com/ci/)

---

[← Previous · 068](068-eks-networking-aws-load-balancer-controller-storage-integration-gitops.md) · [GitOps index](../README.md) · [Next · 070 →](070-eks-enterprise-gitops-production-operations-disaster-recovery-capstone.md)
