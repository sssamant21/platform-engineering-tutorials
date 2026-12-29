# Chapter 096 — Enterprise GitOps Final Project: Platform Architecture, Requirements and Production Design

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 20:** Final Enterprise GitOps Capstone  
**Chapter:** 096 / 100  
**Audience:** Platform Architects, SRE, DBRE, Security, Cloud Engineering and Release Engineering

> **Scope:** This is a design-first, hands-on reference project for an approved isolated lab. Do not execute production provisioning, credential changes or cluster mutations without environment-specific review and change authorization.

## 1. Project mission

Design a production-ready enterprise GitOps delivery platform from business requirements to architecture review. The reference system must support multi-environment deployments, protected GitLab CI/CD, signed immutable artifacts, Helm packaging, Argo CD reconciliation, least-privilege security, secrets, progressive delivery, SLO monitoring, cost governance and recoverable stateful services.

This chapter delivers the **blueprint**; Chapters 097–100 will implement, operate, stress-test and assess the platform.

## 2. Scenario and assumptions

A fictional enterprise deploys a stateless API plus PostgreSQL-backed transactional service across development, staging and production. Engineering teams require auditable approvals, environment isolation, reproducible releases, fast rollback, controlled infrastructure changes, reliable multi-AZ service and a tested secondary-region recovery plan.

Assumptions are illustrative, not claims about a real organization. Cloud provider and sizing must be selected using actual quotas, latency, compliance, workload profile and cost data.

## 3. Reference architecture

| Boundary | Authorized action | Evidence |
|---|---|---|
| Application repository → isolated GitLab runner | Test, scan, generate a software bill of materials and build once | Commit, pipeline ID and signed image digest |
| Runner → registry | Publish to the assigned repository using a short-lived identity | Digest, provenance and verification policy |
| Release owner → protected configuration repository | Propose the same digest for each environment through review | Merge request, independent approval and merged revision |
| Argo CD → target cluster | Reconcile the approved chart and values with a scoped identity | Destination, sync revision, rendered objects and running images |
| Private ingress → API → PostgreSQL | Route synthetic requests to the API and allow only authorized database clients | TLS checks, transaction ledger and independent probes |
| Database → recovery site | Archive backups and write-ahead logs independently of the primary | Restore transcript, recovery point and writer fencing proof |

Use separate production and nonproduction credentials and controllers in this design. CI has no production cluster write credential or right to merge its own changes. Bootstrap administrators own the Argo CD namespace, project policies, cluster registrations and allowed destinations. Separate the control plane from the application data path. If Git is unavailable, freeze releases and check existing user traffic independently.

## 4. Requirements matrix

| ID | Requirement | Acceptance test |
|---|---|---|
| FR-01 | Deploy approved image digest via GitOps | Commit traceable to running digest |
| FR-02 | Promote dev → staging → prod | Same digest in all stages, recorded independent approvals and rejected bypass test |
| FR-03 | Roll back failed release | Verified previous revision and data compatibility |
| FR-04 | Support multiple teams | Allowed deployment plus denied cross-team sync, API access and network probes |
| FR-05 | Provision reproducibly | Rebuild with pinned modules, provider locks, chart digest and tool versions. Compare rendered objects |
| NFR-01 | Availability and latency | Business-approved SLO and synthetic checks |
| NFR-02 | Security | Least privilege, secret isolation, provenance |
| NFR-03 | Auditability | Git, CI, Argo CD and cloud audit correlation |
| NFR-04 | Recoverability | Measured RPO/RTO, backup restore and fencing |
| NFR-05 | Cost | Capacity model and budget alert thresholds |

Record a named owner, test ID, evidence location, review date and status for every row. Agree targets with business owners. The following numbers are illustrative.

For NFR-01, define availability as correct responses divided by eligible order requests over a rolling 30 days. Count timeouts and server errors as bad. Exclude documented invalid requests and report probes separately. At 99.9% with 200,000 eligible requests, 200 failures exhaust the budget. Track p95 latency of successful orders against a separate 300 ms target. Missing telemetry or zero volume leaves the evaluation unknown. Page on sustained rapid budget consumption and assign an owner to missing-data alerts.

For NFR-04, use the [Chapter 095](../19-enterprise-reliability-disaster-recovery/095-enterprise-gitops-reliability-disaster-recovery-operational-resilience-capstone.md) example of a 20-minute recovery time objective and five-minute recovery point objective. Measure impact through stable transaction recovery and compare the last possible write with the verified consistent checkpoint. A backup timestamp alone cannot establish either result.

## 5. Recommended repository structure

```text
enterprise-gitops/
  README.md
  docs/
    architecture.md
    requirements.md
    threat-model.md
    slo-rpo-rto.md
    adr/
    runbooks/
  infrastructure/
    terraform/
      modules/
      environments/{dev,staging,prod}/
  platform/
    bootstrap/
    argocd/
      projects/
      applicationsets/
    policies/
    external-secrets/
    observability/
  applications/
    synthetic-api/
      chart/
      tests/
  environments/
    dev/
    staging/
    prod/
  .gitlab-ci.yml
  CODEOWNERS
```

Prefer a protected GitOps configuration repository and separate application source repositories where organizational controls require different write permissions. Protect production overlays from application build jobs.

## 6. Example AppProject boundary

```yaml
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: capstone-lab
  namespace: argocd
spec:
  description: Isolated synthetic API lab
  sourceRepos:
    - https://git.example.invalid/platform/enterprise-gitops.git
  destinations:
    - namespace: enterprise-gitops-lab
      server: https://kubernetes.default.svc
  clusterResourceWhitelist: []
  namespaceResourceWhitelist:
    - group: apps
      kind: Deployment
    - group: ""
      kind: Service
```

The identifiers match [Chapter 097](097-enterprise-gitops-final-project-infrastructure-provisioning-gitlab-cicd-argocd-implementation.md). The repository URL is a placeholder and the server points to the controller’s own cluster. Pre-create the namespace, service account, quotas, network controls and secret integration under platform ownership. The project permits a minimal Deployment and Service chart. Retain these restrictions when implementing the project. Review additional kinds individually against rendered manifests and the installed Argo CD CRD. An empty cluster resource allowlist grants no cluster-scoped kinds. Keep the default project and any inherited permissions under review.

Repository permission does not restrict a path or revision. Protect Application definitions, ApplicationSet generators and project selection. Reject extra sources, paths and destinations outside the approved release. Explicitly check every rendered namespace. Restrict the controller identity with Kubernetes RBAC. Admission must also constrain workload service accounts, secret references, host access, image provenance and Service exposure. The ability to create a Deployment can otherwise convey access to sensitive data through its Pods.

### Offline review of a proposed release

Use Python 3 and PyYAML with a trusted local review copy. Save the project as project.yaml. Supply a single Application as application.yaml and the rendered YAML stream as rendered.yaml. Use a trusted renderer that rejects duplicate keys. Pass the independently approved full Git SHA-1 as the argument to review.py. The unfilled revision placeholder in [Chapter 097](097-enterprise-gitops-final-project-infrastructure-provisioning-gitlab-cicd-argocd-implementation.md) should fail until pinned. Replace the placeholder repository consistently for a real lab. This limited check covers selected fields only. It cannot establish RBAC, admission, chart provenance or runtime isolation.

```python
import re
import sys
from pathlib import Path
import yaml

class FixtureLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        seen = set()
        for key, _ in node.value:
            if key.tag != "tag:yaml.org,2002:str" or key.value in seen:
                raise ValueError("expected unique string keys without YAML merges")
            seen.add(key.value)
        return super().construct_mapping(node, deep=deep)



def review(project, app, objects, revision):
    repo = "https://git.example.invalid/platform/enterprise-gitops.git"
    ns = "enterprise-gitops-lab"
    dest = {"namespace": ns, "server": "https://kubernetes.default.svc"}
    kinds = [{"group": "apps", "kind": "Deployment"}, {"group": "", "kind": "Service"}]
    for control in (project, app):
        if (set(control) != {"apiVersion", "kind", "metadata", "spec"}
                or set(control["metadata"]) != {"name", "namespace"}):
            raise ValueError("unexpected control fields, metadata or operation")
    boundary = project["spec"].copy()
    boundary.pop("description", None)
    if any(x["apiVersion"] != "argoproj.io/v1alpha1" for x in (project, app)):
        raise ValueError("unexpected control API")
    if (project["kind"] != "AppProject" or app["kind"] != "Application"
            or project["metadata"]["name"] != "capstone-lab"
            or any(x["metadata"]["namespace"] != "argocd" for x in (project, app))
            or boundary != {"sourceRepos": [repo], "destinations": [dest],
                            "clusterResourceWhitelist": [], "namespaceResourceWhitelist": kinds}):
        raise ValueError("unexpected project or control namespace")
    spec = app["spec"]
    src = spec["source"]
    if (app["metadata"]["name"] != "capstone-lab"
            or set(spec) != {"project", "destination", "source", "syncPolicy"}
            or spec["syncPolicy"] != {"syncOptions": ["CreateNamespace=false"]}
            or set(src) != {"repoURL", "path", "targetRevision", "helm"}
            or src["helm"] != {"releaseName": "capstone-lab"}):
        raise ValueError("unexpected source overrides or synchronization policy")
    if (spec["project"] != "capstone-lab" or spec["destination"] != dest
            or "sources" in spec or src["repoURL"] != repo
            or src["path"] != "applications/synthetic-api/chart"
            or not re.fullmatch("[0-9a-f]{40}", revision)
            or src["targetRevision"] != revision):
        raise ValueError("release does not match review")
    expected = {("apps/v1", "Deployment"), ("v1", "Service")}
    seen = set()
    for obj in objects:
        pair = obj["apiVersion"], obj["kind"]
        if (pair not in expected or pair in seen
                or obj["metadata"].get("namespace") != ns
                or obj["metadata"].get("name") != "synthetic-api"):
            raise ValueError("unexpected, duplicate or unscoped resource")
        seen.add(pair)
    if seen != expected:
        raise ValueError("incomplete render")


if __name__ == "__main__":
    project, app = [yaml.load(Path(f).read_text(encoding="utf-8"), Loader=FixtureLoader)
                    for f in ("project.yaml", "application.yaml")]
    docs = yaml.load_all(Path("rendered.yaml").read_text(encoding="utf-8"), Loader=FixtureLoader)
    review(project, app, (d for d in docs if d is not None), sys.argv[1])
    print("Selected release fields match")
```

Use the loader on the original files. A parser that silently keeps the last occurrence can hide an earlier duplicate key. This fixture requires unique string keys at every level and excludes YAML merge keys. Apply the same rule to the rendered objects in Chapter 097.

## 7. Architecture decisions and tradeoffs

| Decision | Option A | Option B | Choose based on |
|---|---|---|---|
| Argo CD topology | Central management | Per-cluster instances | Blast radius, tenancy, network |
| Environment isolation | Namespace | Dedicated cluster/account | Risk and compliance |
| Secrets | External Secrets | SOPS-encrypted Git | Key custody, audit, recovery |
| Rollout | Rolling update | Canary/blue-green | SLO, traffic control |
| Data DR | Backup and PITR | Add a replica to backup and PITR | RPO, consistency, budget |
| Artifact availability | Single registry | Replicated registry | Regional resilience |
| Cloud | EKS | AKS/GKE | Workload, compliance, skill, cost |

Replication can reduce recovery time but may copy an accidental deletion. Retain independent backups and verify point-in-time recovery (PITR) with a continuous WAL chain. Record the chosen option, rejected alternative, owner and review trigger for every decision.

## 8. Design lab preflight

Start offline with a reviewed release inventory and synthetic data. Record the exact Git, Helm, Kubernetes and Argo CD versions. Do not collect credential-bearing repository URLs, kubeconfigs or raw secrets. If an existing lab is available, use [Chapter 094](../19-enterprise-reliability-disaster-recovery/094-enterprise-gitops-operational-readiness-resilience-testing-recovery-automation.md) Section 5 with the reviewed context and enterprise-gitops-lab namespace substituted throughout. Verify the trusted API endpoint and namespace UIDs before inspection. An absent environment leaves live checks pending.

### Capacity example for NFR-05

Suppose 1,200 requests per second arrive at peak. One replica sustains 100 requests per second at the latency target under representative load. Limit planned traffic to 75% of that rate. Across three equally loaded zones, losing one must leave at least 16 ready replicas. Place eight per zone for 24 total. At 500 millicores and 512 MiB requested per replica this reserves 12 CPU cores and 12 GiB for the API alone. Add system overhead, rollout surge, storage constraints and room to reschedule before choosing node pools.

```python
def capacity(peak, rate, percent, zones):
    if any(type(x) is not int or x <= 0 for x in (peak, rate, percent, zones)):
        raise ValueError("positive integers required")
    if zones < 2 or percent > 100:
        raise ValueError("invalid zone count or utilization")
    denominator = rate * percent * (zones - 1)
    per_zone = (100 * peak + denominator - 1) // denominator
    return per_zone, zones * per_zone


assert capacity(1200, 100, 75, 3) == (8, 24)
assert capacity(1201, 100, 75, 3) == (9, 27)
```

This is a throughput lower bound. The two-replica example in Chapter 097 uses smaller requests and has no zone placement rule. It cannot demonstrate NFR-05. Measure throughput at the actual resource settings and record ready replicas per zone before and during a controlled zone-loss exercise. Validate spreading and available capacity with a load test. For a monthly estimate sum node-hours by pool times unit price, storage and backup GiB-months, I/O, egress, telemetry, CI minutes and standby costs. Document currency, region, rate date and utilization assumptions. Compare normal, surge and recovery scenarios.

## 9. Hands-on architecture labs (18)

For each artifact identify the reviewer, linked requirements, test fixture, expected result, rollback or containment action and evidence status. These are design exercises. Run integration tests only in an approved isolated environment.

### Lab 01 — Stakeholder and service inventory

**Service inventory.** Map order submission and lookup to customers, environments, data classification, dependencies and on-call owners. Reject a missing escalation path.

### Lab 02 — Functional requirements

**Traceability matrix.** Give each FR a positive test and a rejected change. Trace a release from commit through deployment and rollback.

### Lab 03 — Nonfunctional requirements

**Service objectives.** Apply the Section 4 denominator to 200 and 201 failures. Define latency, recovery, security, cost and compliance thresholds with owners.

### Lab 04 — GitOps repository design

**Repository ownership map.** Label every protected path in Section 5. Verify an application build identity cannot change the production overlay or its approval rules.

### Lab 05 — GitLab governance

**Access matrix.** Separate author, reviewer, merger and runner. Require protected branches, enforced approvals and no direct push for ordinary contributors. Check overlapping rules. CODEOWNERS alone cannot enforce review.

### Lab 06 — OCI and Helm supply chain

**Release inventory.** Record image digest, expected signer, provenance, SBOM, chart checksum and dependencies. For multi-platform images map the signed index to the selected platform manifest. Reject substitution.

### Lab 07 — Cluster topology

**Topology decision.** Compare provider quotas, upgrade paths, node pools and topology spread. Check the Section 8 zone-loss case against actual allocatable resources.

### Lab 08 — Network architecture

**Traffic matrix.** Record caller, destination, port and identity for ingress, DNS, registry, telemetry and database access. Verify an enforcing network plugin. Test new allowed and denied connections across all additive policies.

### Lab 09 — Identity and secrets

**Identity register.** Map users, controllers and workloads to separate roles and key grants. Test denied cross-team access, secret rotation, process adoption and secondary-region decryption.

### Lab 10 — Argo CD architecture

**Reconciliation map.** Assign one owner per managed object. Review generated destinations and apply Section 6 to the rendered fixture. Test a cross-namespace object. Verify readiness between independent Applications explicitly.

### Lab 11 — Environment promotion

**Promotion table.** Carry one immutable digest through development, staging and production. Define canary traffic, minimum sample count and abort thresholds. Block rollback if the old binary cannot read the migrated schema.

### Lab 12 — Observability and SLO

**Alert runbook.** Correlate release revisions with logs, traces, request metrics and independent orders. Specify who responds when reconciliation is stale but clients remain healthy.

### Lab 13 — Data and persistence

**Storage plan.** Record storage class, zone binding, reclaim behavior, base backup and WAL retention. Design a clean restore with ledger and consistency checks. Do not assume a volume snapshot supplies a database-consistent point.

### Lab 14 — DR and resilience

**Recovery sequence.** Reuse [Chapter 095](../19-enterprise-reliability-disaster-recovery/095-enterprise-gitops-reliability-disaster-recovery-operational-resilience-capstone.md). Simulate loss of Git, registry or regional keys. Require an enforceable writer fence, verified checkpoint, client validation and parity before failback.

### Lab 15 — Security threat model

**Threat register.** Model runner compromise, stolen Git credentials, signed artifact replacement and overprivileged sync. For each record prevention, detection, containment and a negative test.

### Lab 16 — FinOps and capacity

**Cost worksheet.** Calculate normal and one-zone-loss headroom. Model runner peaks and regional standby. Assign a budget owner and test alert routing at agreed thresholds.

### Lab 17 — Architecture decision records

**Decision records.** Write an ADR per Section 7 decision with assumptions, consequences and revisit criteria. Include who can reverse the choice.

### Lab 18 — Final design review

**Review minutes.** Have product, security, SRE, data and platform reviewers score Section 12 independently. Resolve discrepancies and assign outstanding tests before implementation.

## 10. Twenty design and implementation troubleshooting scenarios

| # | Risk or failure | Detection | Resolution design |
|---|---|---|---|
| 1 | Requirements conflict | Contradictory acceptance thresholds | Obtain a signed priority decision and rerun affected tests |
| 2 | Undefined SLO | Missing denominator or window | Define eligible events and replay known good and bad samples |
| 3 | Unowned dependency | No responder for a failed dependency | Assign primary and backup owners and test escalation |
| 4 | Git branch bypass | Direct push succeeds outside review | Restrict matching rules and repeat with a contributor identity |
| 5 | Untrusted image | Signer or subject mismatch | Quarantine digest and require verified provenance |
| 6 | Mutable Helm chart | Same version yields different bytes | Block promotion and verify the approved package digest |
| 7 | Single-AZ capacity | Insufficient ready capacity after zone loss | Rebalance replicas and validate load in surviving zones |
| 8 | Excessive node privilege | Node role can read application secrets | Remove unnecessary grants and test workload identity independently |
| 9 | Public API exposure | Unapproved API endpoint reachable | Restrict routing and verify both authorized and denied paths |
| 10 | DNS dependency loop | Resolver depends on an unavailable bootstrap service | Provide an independent bootstrap resolver and rehearse cold start |
| 11 | Missing network policy | Unexpected cross-team connection | Check enforcement and all applicable allow rules, then retest |
| 12 | Argo CD cross-tenant access | Foreign namespace in rendered objects | Reject release and verify project, controller RBAC and admission |
| 13 | ApplicationSet fan-out | Generated targets exceed inventory | Pause expansion and compare the complete generated set before sync |
| 14 | Secret leakage | Credential appears in job output | Restrict logs, revoke exposed credential and verify replacement |
| 15 | KMS region mismatch | Recovery role denied decryption | Verify regional key availability and test authorized synthetic decrypt |
| 16 | Pipeline runner compromise | Unexpected token use outside job | Isolate runner, revoke access and rebuild from trusted inputs |
| 17 | Database restore inconsistency | Ledger or checksum differs at checkpoint | Quarantine restore and verify WAL continuity before repeating |
| 18 | No writer fencing | Old primary can still acknowledge writes | Block promotion until independently verified fencing |
| 19 | Unmeasured DR RTO | Only sync time recorded | Measure from business impact through stable user recovery |
| 20 | Cost estimate omitted | Missing standby or egress line items | Reprice both steady and recovery workloads and obtain budget review |

## 11. Eight operational design runbooks

For each procedure record operator, approver, revision, UTC times, environment, decision, containment and verification. These guides describe later operations. Design approval grants no execution authority.

### RB-01 — Requirements and change control

**Procedure and control:** Collect signed business objectives, record traceability, resolve conflicting requirements and reject scope expansion without review.

### RB-02 — Repository and supply-chain governance

**Procedure and control:** Verify protected Git refs, CODEOWNERS, immutable artifacts, signing policy and least-privilege CI identities.

### RB-03 — Platform provisioning

**Procedure and control:** Validate IaC plan, cloud quotas, region/AZ design, network and storage prerequisites; invalidate the plan on drift and require a fresh review before any apply.

### RB-04 — Argo CD bootstrap

**Procedure and control:** Install version-pinned CRDs, controllers, identity, AppProjects and Applications in dependency order; test denied destinations before enabling sync.

### RB-05 — Environment promotion

**Procedure and control:** Enforce CI policy, test evidence, staged rollout, progressive delivery checks, rollback and audit trail.

### RB-06 — Security and secrets response

**Procedure and control:** Contain compromised credentials, rotate through approved vault, inspect audit evidence and verify workload identity boundaries.

### RB-07 — Backup and disaster recovery

**Procedure and control:** Validate restore point, Git mirror, registry and KMS availability; recover in isolated region and fence the old writer and verify final replay before promotion.

### RB-08 — Architecture acceptance

**Procedure and control:** Review scorecard, test matrix, SLOs, owners, residual risks, operational handoff and release signoff.


## 12. Architecture acceptance scorecard (100 points)

| Domain | Points |
|---|---:|
| Business requirements and traceability | 15 |
| GitLab CI/CD and supply-chain design | 15 |
| Kubernetes topology and networking | 15 |
| Argo CD and GitOps multi-tenancy | 15 |
| Identity, secrets and security controls | 10 |
| SLO observability and release governance | 10 |
| Data recovery and DR design | 10 |
| FinOps, ADRs and review evidence | 10 |
| **Total** | **100** |

**Pass criteria:** 90/100 or above, with mandatory approval of the threat model, GitOps production write boundary, workload identity and secrets design, data restore/fencing plan, and SLO/RPO/RTO ownership.

Award each row in full for complete reviewed design evidence or zero otherwise. Missing mandatory approval blocks acceptance even at 100 points. Record live validation separately.

## 13. Architecture review package

```text
Project and service owners:
Requirement ID / owner / test / expected result / evidence link / status:
Environments / accounts / regions:
Architecture and trust-boundary diagram:
GitLab permissions / runner isolation:
Repository ownership / promotion policy:
Artifact signing / provenance:
Argo CD AppProjects / cluster permissions:
Workload identity / KMS / secret recovery:
Availability SLO / RPO / RTO:
Capacity and FinOps assumptions:
Threat model and outstanding risks:
Backup / failover / failback plan:
ADRs / approvers / due dates:
Final score / design signoff:
```

## 14. Definition of done and next chapter

The final project blueprint is ready when requirements are traceable to design choices and tests; infrastructure, delivery, secrets, observability and recovery have named owners; critical risks have mitigations; and the review package passes the acceptance gates.

### Primary references

Review the authored manifests before submission. A top-level operation can request synchronization independently of the automatic sync setting. Reject it and unexpected metadata in this lab. Inspect pending operations and access rights separately on the live Application, which contains server-managed fields.

- [Requesting synchronization through the Application API](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-kubectl/)

- [Argo CD project controls](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [AppProject specification](https://argo-cd.readthedocs.io/en/stable/operator-manual/project-specification/)
- [GitLab Code Owners](https://docs.gitlab.com/user/project/codeowners/)
- [Kubernetes RBAC risks](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)
- [NetworkPolicy semantics](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Implementing SLOs](https://sre.google/workbook/implementing-slos/)
- [PostgreSQL backup and PITR](https://www.postgresql.org/docs/current/continuous-archiving.html)

---

[← Previous · 095](../19-enterprise-reliability-disaster-recovery/095-enterprise-gitops-reliability-disaster-recovery-operational-resilience-capstone.md) · [GitOps index](../README.md) · [Next · 097 →](097-enterprise-gitops-final-project-infrastructure-provisioning-gitlab-cicd-argocd-implementation.md)
