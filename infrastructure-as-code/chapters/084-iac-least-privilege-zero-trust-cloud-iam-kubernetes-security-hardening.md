# Chapter 084 — IaC Least Privilege, Zero Trust, Cloud IAM and Kubernetes Security Hardening

[← 083](083-iac-security-scanning-supply-chain-integrity-secrets-detection-continuous-compliance.md) · [Part 17](../README.md#part-17) · [Contents](../README.md) · [Lab 084](../labs/chapter-084/) · [085 →](085-enterprise-iac-security-policy-zero-trust-production-readiness-capstone.md)

**Part 17 — Security and Policy · Chapter 084/120 · Enterprise SRE/DevOps/DBRE**

## Outcomes

Design and test least-privilege and zero-trust controls for Terraform/OpenTofu, Pulumi, CloudFormation, Bicep, Ansible, EKS/AKS/GKE, Argo CD and Flux. Build threat-aware IAM policies, scoped workload identity, Kubernetes RBAC/admission/network boundaries, audit, secret rotation and stateful recovery safeguards. Distinguish **offline evidence simulation** from real IAM or Kubernetes enforcement.

## 1. Zero-trust and privilege architecture

A CI job needs to inspect one state object. A workload needs one configuration value. Giving the first identity write access to every environment or the second permission to list every ConfigMap grants more authority than either needs.

| Boundary | Required decision | Independent evidence |
|---|---|---|
| Pull request | Can this job run untrusted code without deployment credentials? | Workflow permissions and runner isolation |
| Federation | May this workload obtain this session for this target? | Issuer, audience, subject, expiry and effective principal |
| State | Can the preview read only its assigned object? | Backend policy, key permissions and access logs |
| Deployment | Can an independently approved job mutate only the reviewed target? | Target identity, approval, plan and audit receipt |
| Runtime | Can a specific workload perform a named operation? | Effective authorization, admission and connectivity tests |
| Recovery | Can a separate operator restore data if deployment access fails? | Isolated restore and verified service probes |

Zero trust means evaluating identity, context, target and requested operation even inside a trusted network. Keep policy administration, deployment and recovery under separate authority.

### Attack paths and trust boundaries

1. Malicious PR modifies workflow to read production secrets: separate untrusted PR validation from protected CD and never expose prod tokens to forked PR code.
2. Stolen OIDC token attempts role assumption for another repository: bind exact issuer, audience and subject plus environment protection and expiry.
3. Overprivileged IAM role deletes backups: independent cloud-side deny/retention protection and tested restore.
4. Compromised pod uses default ServiceAccount to list Secrets: dedicated service accounts, RBAC, token mount reduction and network boundaries.
5. GitOps controller with cluster-admin applies dangerous CRDs: scoped Argo CD AppProjects/Flux controllers, admission, signed source and audit.

## 2. AWS IAM for IaC

Separate the role trust policy, which governs who may assume the role, from permissions for the resulting session. Review applicable resource policies and explicit denies. Permissions boundaries and service control policies (SCPs) constrain permissions and do not grant them. An emergency role subject to an SCP deny cannot override it.

For GitHub Actions with the standard AWS audience, verify `sts.amazonaws.com` and the exact issuer and subject. The fixture models a name-based main-branch subject. Jobs referencing a GitHub environment normally use an environment subject. Protect the allowed branches there and check whether immutable IDs or customized claims are configured. Avoid logging bearer tokens.

The preview exercise permits only `s3:GetObject` on one synthetic key. This models a single operation. Real backends can require scoped bucket listing, object writes and encryption-key access. Terraform S3 native locking uses `use_lockfile` and requires get, put and delete permissions on the lock file. Keep state deletion separate. DynamoDB-based locking is deprecated for this backend.

The exercise excludes `iam:PassRole`. When a deployment service needs it, restrict the role ARN and destination service where supported. Review the execution role’s privileges and the service API call that received the role. PassRole is a permission check rather than a standalone API event.

## 3. Azure and GCP identity boundaries

Review the identity that actually reaches the resource. In Azure, record inherited assignments from parent scopes. In Google Cloud, trace whether the federated principal has direct access or impersonates a service account. For impersonation, review both the permission to assume that identity and its effective grants on the resource.

**Azure** — Entra workload identity federation, narrowly scoped service principals/managed identities, least-privilege Azure RBAC at resource group/resource level, Key Vault access policies or RBAC, Azure Policy and subscription/tenant verification. Avoid Owner on CI and uncontrolled role-assignment permissions. Protect AKS identity, Azure Disk/CSI permissions and restore keys.

**GCP** — Workload Identity Federation with constrained attribute mapping and principal selectors, service account impersonation with minimal roles, IAM Conditions, organization policies, Cloud Audit Logs, Secret Manager and Cloud KMS. Avoid persistent service-account JSON keys and project Owner for pipelines. Scope GKE workload identities to intended Kubernetes service accounts.

## 4. Kubernetes RBAC, admission and workload hardening

~~~yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: app-reader
  namespace: demo-security
automountServiceAccountToken: false
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: configmap-reader
  namespace: demo-security
rules:
  - apiGroups: [""]
    resources: ["configmaps"]
    resourceNames: ["app-settings"]
    verbs: ["get"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: configmap-reader-binding
  namespace: demo-security
subjects:
  - kind: ServiceAccount
    name: app-reader
    namespace: demo-security
roleRef:
  kind: Role
  name: configmap-reader
  apiGroup: rbac.authorization.k8s.io
~~~

The namespace and ConfigMap must already exist for a successful read. The Role grants only a named GET in the core API group. It grants no list, watch, Secret access or cross-namespace reads. RBAC grants are additive. Inspect all other bindings and group memberships before claiming an effective denial. A RoleBinding referencing a ClusterRole grants namespaced permissions in the binding namespace, while a ClusterRoleBinding can grant cluster-wide access.

The ServiceAccount setting disables automatic token mounting by default. A Pod setting can override it. RBAC grants authorization independently of token delivery. A workload that needs the API must have an approved authentication path, such as an explicit projected token with the appropriate audience. For configuration alone, consider a ConfigMap volume and remove unnecessary API access.

Evaluate Pod Security Admission at the Restricted level where compatible. Check non-root execution, seccomp and capabilities. A read-only root filesystem is an additional control. Verify admission separately from authorization. A successful authorization check cannot prove that a Pod will be admitted.

NetworkPolicy requires an enforcing network plugin. Test ingress and egress independently, including DNS and required service connections. Allow rules across selecting policies are additive. Verify health before expanding default-deny coverage.

## 5. GitOps and IaC tool privilege boundaries

**Argo CD** — AppProjects limit destinations, repositories and cluster-scoped resources. Restrict application-controller and repo-server identities. **Flux** — namespace-aware source and kustomization permissions, impersonation and controller isolation. **Terraform/OpenTofu** — distinct plan and apply roles, encrypted/versioned state and backend access separated from deployment rights. **Pulumi** — scoped organization/project/stack permissions and secret provider. **CloudFormation/Bicep** — narrowly scoped execution identity and independent cloud policy. **Ansible** — least-privilege SSH, constrained `become`, Vault and host inventories.

## 6. Stateful SRE/DBRE considerations

| Service | Least-privilege requirement | Reliability gate |
|---|---|---|
| PostgreSQL/RDS/Aurora | distinct migration/app/admin roles, scoped IAM DB auth | PITR, backup isolation, replication lag |
| MongoDB | database-scoped roles, avoid root | quorum, TLS, backup/restore |
| Redis | ACL command/key/channel scopes | connection rotation, failover |
| Kafka/MSK | topic/group ACL, IAM/SASL scopes | ISR and consumer lag |
| Elasticsearch/OpenSearch | index-scoped API keys, snapshot permissions | shard health and snapshot restore |
| Snowflake | task-specific roles, avoid ACCOUNTADMIN | audit and pipeline recovery |
| EKS/AKS/GKE | service-account identity and namespace RBAC | PDB, CSI snapshot and SLO |

Privilege reductions can cause production outages. Simulate credential rotation, IAM deny and Kubernetes API denial. Monitor application SLO and verify backup access before deployment.

## 7. Hands-on labs

### Lab A — Check the complete evidence package

Start at the repository root with Python 3.10+ and Bash. Continue the offline examples in the [lab directory](../labs/chapter-084/).

~~~bash
cd infrastructure-as-code/labs/chapter-084
bash run-preflight.sh
~~~

Expect an initial pass, a deliberate rejection and 95 passing tests. Exit 1 means a policy denial. An invocation or primary JSON parsing failure exits 2 and fails preflight. The gate compares the IAM and RBAC fixtures and the [Kubernetes manifest](../labs/chapter-084/fixtures/reader.json) with their reviewed constraints and digests. All 32 control flags remain declarations. A local digest cannot establish who produced the files.

### Lab B — Test the state reader

~~~bash
python3 - <<'LAB'
from identity_gate import ROOT, read
import iam
policy = read((ROOT / "iam-safe.json").read_bytes())
assert not iam.assess(policy)
assert iam.assess(dict(policy, resource="arn:aws:s3:::iac-lab-state/*"))
assert iam.assess(dict(policy, actions=["s3:GetObject", "s3:PutObject"]))
assert iam.assess(dict(policy, passrole=True))
LAB
~~~

The helper returns an empty error list only for the exact preview contract. A broader grant fails even when the requested read would still work. The helper cannot evaluate AWS policy precedence.

### Lab C — Test the named ConfigMap

~~~bash
python3 - <<'LAB'
from identity_gate import ROOT, read
from rbac import permits
binding = read((ROOT / "rbac-safe.json").read_bytes())
request = dict(namespace="demo-security", subject="system:serviceaccount:demo-security:app-reader",
               verb="get", resource="configmaps", name="app-settings", api_group="")
assert permits(binding, **request)
for change in [dict(name="other"), dict(resource="secrets"), dict(verb="list"), dict(namespace="default")]:
    assert not permits(binding, **dict(request, **change))
LAB
~~~

The model evaluates one grant. It neither authenticates the caller nor discovers other grants.

### Lab D — Expiration and emergency access

~~~bash
python3 - <<'LAB'
from identity_gate import ROOT, read, validate
e = read((ROOT / "safe.json").read_bytes())
p = read((ROOT.parent / "policy.json").read_bytes())
assert not validate(e, p, now=1899)
assert validate(e, p, now=1900) == ["invalid exercise session"]
LAB
~~~

The synthetic session lasts from second 1000 up to but excluding 1900. This 900-second limit is an exercise choice. For planned credential rotation, test fresh connections before retiring the old credential when overlap is safe. For compromised credentials prioritize containment. Verify emergency access, expiration and recovery independently of the failing pipeline.

### Lab E — Staging verification plan

Use a separately reviewed staging target. Confirm the cluster endpoint and namespace and use an approved identity with ServiceAccount impersonation rights. These commands are for staging only. They assume the reviewed binding exists and `STAGING_CONTEXT` is set.

~~~sh
ctx=${STAGING_CONTEXT:?Set a verified staging context}
sa=system:serviceaccount:demo-security:app-reader
kubectl --context "$ctx" auth can-i get configmaps/app-settings -n demo-security --as="$sa"
kubectl --context "$ctx" auth can-i get configmaps/other -n demo-security --as="$sa"
kubectl --context "$ctx" auth can-i list configmaps -n demo-security --as="$sa"
kubectl --context "$ctx" auth can-i get secrets -n demo-security --as="$sa"
kubectl --context "$ctx" auth can-i get configmaps/app-settings -n default --as="$sa"
~~~

Expect yes only for the first request in an isolated setup. Record each separately because a negative answer can return a nonzero status. An impersonation error, timeout or unreachable API is inconclusive. Check actual workload group memberships and repeat under the workload identity. Test admission, DNS, egress, cloud federation, key access and restore independently. Stop on an unexpected grant or loss of required access.

## 8. Production SRE/DBRE incident scenarios

| # | Scenario | Immediate containment |
|---|---|---|
| 1 | AWS role trust accepts wildcard subject | Restrict the subject and inventory sessions issued during exposure. |
| 2 | AWS IAM PassRole unrestricted | Review allowed role ARNs and destinations in service events. |
| 3 | AWS AdministratorAccess on CI role | Replace broad grants with reviewed task permissions and retest. |
| 4 | AWS STS session lacks source identity | Correlate the session with the workflow and enforce required attribution. |
| 5 | AWS S3 state bucket publicly readable | Block public access and audit state reads and versions. |
| 6 | AWS KMS key policy too permissive | Review key users, grants and decryption events. |
| 7 | AWS IAM Access Analyzer flags cross-account access | Identify external principals and confirm intended access. |
| 8 | AWS SCP absent from prod OU | Inspect inherited policies and effective permissions before changing attachments. |
| 9 | Overbroad Azure federation rule | Disable overbroad trust and review sign-in records. |
| 10 | Azure Owner assigned to pipeline | Review inherited assignments and remove unnecessary role administration. |
| 11 | Azure subscription target mismatch | Verify tenant and subscription before regenerating the preview. |
| 12 | Azure Key Vault broad secret access | Restrict secret reads and inspect affected versions. |
| 13 | Azure managed identity scope drift | Check inherited role assignments and attached workloads. |
| 14 | Azure Policy exemption unbounded | Review affected resources and require a documented expiry. |
| 15 | GCP workload identity principal wildcard | Constrain pool attributes and review impersonation bindings. |
| 16 | GCP service account key downloaded | Disable the affected key and inspect recent use. |
| 17 | GCP project IAM owner overgrant | Replace Owner with scoped roles after dependency review. |
| 18 | GCP org policy bypass | Inspect the effective constraint and inherited exceptions. |
| 19 | GCP KMS decrypter too broad | Restrict decryption grants while preserving tested restore access. |
| 20 | GKE Workload Identity mismatch | Verify the Kubernetes subject and cloud principal mapping. |
| 21 | Kubernetes default ServiceAccount token mounted | Check Pod overrides and remove unnecessary token mounts. |
| 22 | Kubernetes cluster-admin binding in namespace | Identify binding kind and namespace before replacing excessive grants. |
| 23 | Kubernetes wildcard verbs and resources | Enumerate required operations and replace wildcard rules. |
| 24 | Kubernetes admission webhook fail-open | Restore webhook readiness and inspect changes admitted during failure. |
| 25 | Kubernetes privileged container | Isolate affected workloads and check namespace enforcement. |
| 26 | Kubernetes hostPath to host root | Restrict host mounts and assess node integrity. |
| 27 | Kubernetes unrestricted egress | Map service dependencies and introduce tested egress restrictions. |
| 28 | Kubernetes API server audit disabled | Restore audit collection and identify the evidence gap. |
| 29 | Argo CD AppProject allows all clusters | Restrict destination clusters and namespaces. |
| 30 | Argo CD repo credential shared globally | Rotate credentials and narrow repository scope. |
| 31 | Flux controller cluster-admin | Review controller identity and reconciliation impersonation. |
| 32 | Flux source points to mutable ref | Review the resolved revision and protect the source reference. |
| 33 | Terraform provider uses admin access key | Disable the exposed key and review provider activity. |
| 34 | Terraform state exposes RDS password | Restrict state versions and rotate the database login. |
| 35 | OpenTofu backend role can delete state | Separate lock cleanup from state deletion rights. |
| 36 | Pulumi secrets provider key lost | Preserve the checkpoint and invoke key recovery. |
| 37 | CloudFormation execution role overly broad | Limit role privileges and review stacks that reuse it. |
| 38 | Bicep deployment principal subscription Owner | Review deployment scope and inherited role assignments. |
| 39 | Ansible become unrestricted sudo | Restrict privileged tasks and inventory affected hosts. |
| 40 | Ansible Vault key leaked in runner | Contain the runner and assess encrypted files for exposure. |
| 41 | PostgreSQL admin role used by app | Move clients to a scoped application role and test transactions. |
| 42 | MongoDB root credentials in CI | Rotate the credential and review administrative operations. |
| 43 | Redis ACL user allows all commands | Restrict commands, keys and channels and test clients. |
| 44 | Kafka MSK SCRAM secret overexposed | Rotate the affected principal and verify consumer lag. |
| 45 | OpenSearch API key has all privileges | Revoke the key and review access to indexes. |
| 46 | Snowflake ACCOUNTADMIN used by automation | Replace the automation role and inspect query history. |
| 47 | OIDC token replay from compromised runner | Isolate the runner, block new exchanges and contain active sessions. |
| 48 | Break-glass role not time bounded | Set an expiry and verify emergency access removal. |
| 49 | Network perimeter allows public database ingress | Restrict ingress and audit database connections. |
| 50 | Pod service account cross-namespace escalation | Inspect binding subjects in every affected namespace. |
| 51 | Secrets rotation breaks database connection pools | Test new connections and refresh stale pools. |
| 52 | PITR restore fails due to KMS denial | Check restore identity, key policy and backup region. |
| 53 | SRE on-call locked out during IAM rollback | Invoke the independently tested recovery path and log access. |
| 54 | Privileged GitOps reconciliation undoes security fix | Coordinate a scoped pause and commit the fix to the owning source. |
| 55 | Cloud audit logs disabled by deploy role | Restore independent logging and remove deployment control of audit settings. |

## 9. Production runbooks

Assign an incident owner and preserve redacted evidence. Use the [standalone checklist](../labs/chapter-084/runbook.md) and record the effective permissions before and after repair.

**R1 — AWS overprivilege** — isolate role, inspect trust, PassRole, boundaries, SCP, CloudTrail.

**R2 — OIDC mismatch** — compare exact issuer/audience/subject and protected branch/environment.

**R3 — AWS SCP outage** — identify the effective deny and escalate to authorized organization administrators. An affected role cannot bypass the deny.

**R4 — Azure federation** — inspect tenant, subject, scope, RBAC and Key Vault.

**R5 — GCP WIF compromise** — revoke bindings, inspect principal attributes and audit.

**R6 — Kubernetes RBAC** — test namespace scope, ServiceAccount and admission.

**R7 — NetworkPolicy incident** — verify CNI, DNS, service egress and health before rollback.

**R8 — GitOps escalation** — quarantine controller, inspect AppProjects/Flux impersonation.

**R9 — State/KMS** — preserve encrypted state, audit reads, rotate compromised credentials.

**R10 — DBRE rotation** — test fresh connections, verify revocation and monitor pools, PITR and restore.

**R11 — Break-glass** — two-person approval, time-box, scope, audit and expiry.

**R12 — Postmortem** — record affected identities, blast radius, SLO, restore and controls.

## 10. Troubleshooting

| Symptom | Likely cause | Safe response |
|---|---|---|
| AWS AssumeRole denied | audience/subject or trust mismatch | verify exact OIDC claims, never wildcard |
| Azure deployment unauthorized | RBAC scope/tenant mismatch | correct narrowly scoped assignment |
| GCP service account impersonation denied | WIF attribute or IAM binding | inspect principal and condition |
| Kubernetes 403 | RBAC, ServiceAccount token, admission | `kubectl auth can-i` in staging. Scope role |
| NetworkPolicy breaks DNS | missing DNS egress | add narrowly scoped DNS rules |
| Argo CD/Flux cannot reconcile | controller scope, AppProject, RBAC | inspect ownership. Do not grant cluster-admin |
| DB connections fail after rotation | stale pool/overlap | restore service, complete staged rotation |
| PITR restore denied | KMS/backup IAM missing | invoke tested break-glass and recovery |

## 11. 100-point assessment

| Domain | Points |
|---|---:|
| Zero-trust architecture and threat modeling | 15 |
| AWS/Azure/GCP IAM and workload identity | 25 |
| Kubernetes RBAC, admission and GitOps hardening | 20 |
| Executable offline tests and negative cases | 15 |
| SRE/DBRE incident response and recovery | 15 |
| Audit, break-glass and operational handover | 10 |
| **Total** | **100** |

Pass >=85 and zero critical findings with independent security/SRE/DBRE sign-off. Critical failures: wildcard production identity, CI administrator access, cluster-admin workload, leaked secret, unsafe state backend, missing DB restore or uncontrolled break-glass. **Publication is not production security acceptance.**

> **Operational check.** Review role binding and escalation privileges together. Permission to bind a powerful role can undermine an otherwise narrow grant. [RBAC good practices](https://kubernetes.io/docs/concepts/security/rbac-good-practices/).

## 12. Official references

- [Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [RBAC good practices](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)
- [Service account configuration](https://kubernetes.io/docs/tasks/configure-pod-container/configure-service-account/)
- [NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [kubectl auth can-i](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)
- [AWS PassRole](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_passrole.html)
- [Terraform S3 backend](https://developer.hashicorp.com/terraform/language/backend/s3)
- [GitHub OIDC with AWS](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws)
- [Azure RBAC scope](https://learn.microsoft.com/en-us/azure/role-based-access-control/scope-overview)
- [Google Cloud workload federation](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines)
- [Pod Security Standards](https://kubernetes.io/docs/concepts/security/pod-security-standards/)
- [AWS policy evaluation](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_evaluation-logic.html)

[← 083](083-iac-security-scanning-supply-chain-integrity-secrets-detection-continuous-compliance.md) · [Part 17](../README.md#part-17) · [Contents](../README.md) · [Lab 084](../labs/chapter-084/) · [085 →](085-enterprise-iac-security-policy-zero-trust-production-readiness-capstone.md)
