# Chapter 092 — Policy as Code with Kyverno and Gatekeeper

**Track:** Kubernetes Administration · **Part 19 — GitOps and Platform Automation**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** Kubernetes administrators, SREs, platform and security engineers  
**Prerequisites:** Chapters 041–045 and 091; PowerShell, Git, kubectl, Kyverno CLI and Gator. Live exercises require an approved disposable cluster.

## Learning outcomes

Explain admission control; compare Kyverno and OPA Gatekeeper; create, audit, enforce, test and troubleshoot policies; integrate policy changes with GitOps; manage exceptions and recovery safely.

## 1. Architecture and operational boundaries

A release adds an empty team label to every Pod. The key exists, but incident routing has no owner. The goal is to reject both missing and empty values while admitting a valid Pod in one lab namespace. A nonempty label does not prove the team exists or is authorized.

For a typical create request, the API server authenticates and authorizes the caller, runs mutating admission, then validates the resulting object before persistence. A successful server dry run exercises compatible admission handlers without storing the object. A denied Pod may leave a Deployment accepted but its ReplicaSet unable to create replicas.

| Question | Kyverno | Gatekeeper |
|---|---|---|
| Where is the rule? | ValidatingPolicy using CEL | ConstraintTemplate with Rego and an instance of its generated constraint kind |
| How is scope chosen? | Resource rules and match conditions | Constraint match and controller configuration |
| How do we observe first? | Audit with policy reporting | dryrun with audit status |
| How do we block? | Deny | deny |

A webhook's failurePolicy handles call errors such as timeouts. Ignore permits processing to continue on those errors. Fail rejects the affected request. A reachable webhook can explicitly deny a request in either case. Review actual registration, exclusions and other controls including Pod Security Admission.

**Safety.** Test one engine per disposable cluster. The policies are cluster-scoped even though their intended target is only policy-lab. Do not grant lab users general policy administration. Use offline evaluation first. Mark unexecuted live checks Not run.

## 2. Prepare a staging environment (Lab 01)

Use the local files and CLIs in sections 4, 7 and 8 for offline work. Skip all cluster commands in that mode. For a live run use a fresh PowerShell session, a trusted dedicated kubeconfig with TLS verification and an independent record of the approved endpoint and identity. Reserve a new namespace. Never relabel an existing one.

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$kube = Read-Host 'Absolute path to approved kubeconfig'
$ctx = Read-Host 'Approved disposable context'
$server = Read-Host 'Expected staging API URL'
$subject = Read-Host 'Expected Kubernetes username'
if (!(Test-Path -LiteralPath $kube -PathType Leaf) -or !$ctx -or !$subject -or $server -notlike 'https://*') { throw 'Check inputs' }
function Invoke-Ch092Kube {
    kubectl --kubeconfig $kube --context $ctx @args
    if ($LASTEXITCODE -ne 0) { throw 'kubectl failed' }
}
function Confirm-Ch092Target {
    $view = Invoke-Ch092Kube config view --minify -o json | ConvertFrom-Json
    $remote = $view.clusters[0].cluster
    if ($remote.'insecure-skip-tls-verify') { throw 'TLS certificate verification is disabled' }
    $url = $remote.server
    if ($url -cne $server) { throw 'Wrong endpoint' }
    $identity = Invoke-Ch092Kube auth whoami -o 'jsonpath={.status.userInfo.username}'
    if ($identity -cne $subject) { throw 'Wrong identity' }
}
Confirm-Ch092Target
Invoke-Ch092Kube version
Invoke-Ch092Kube get 'validatingwebhookconfigurations,mutatingwebhookconfigurations'
```

**Approved staging change.** Stop on any error. Retain this session and record the namespace UID. Before introducing any policy verify there are no competing controllers, exemptions or shared resources in scope.

```powershell
Confirm-Ch092Target
$nsUid = Invoke-Ch092Kube create namespace policy-lab -o 'jsonpath={.metadata.uid}'
function Confirm-Ch092Lab {
    Confirm-Ch092Target
    $actual = Invoke-Ch092Kube get namespace policy-lab -o 'jsonpath={.metadata.uid}'
    if (!$nsUid -or $actual -cne $nsUid) { throw 'Namespace changed' }
}
$ids = @{}
function New-Ch092Object($name,$file) {
    Confirm-Ch092Lab
    Invoke-Ch092Kube create '--dry-run=server' -f $file
    $ids[$name] = Invoke-Ch092Kube create '--save-config' -f $file -o 'jsonpath={.metadata.uid}'
    if (!$ids[$name]) { throw 'Missing identity' }
}
function Confirm-Ch092Object($name) {
    Confirm-Ch092Lab
    $actual = Invoke-Ch092Kube get $name -o 'jsonpath={.metadata.uid}'
    if (!$actual -or $ids[$name] -cne $actual) { throw 'Object changed' }
}
```

These helpers assume exclusive access, reviewed single-object policy files and no concurrent GitOps writer. Use only the chosen engine's path. Do not rerun a partial creation blindly.

## 3. Install Kyverno (Lab 02)

Use a platform-managed installation or have the platform owner install the approved exact chart and values in the disposable cluster using the [official installation guide](https://kyverno.io/docs/installation/installation/). Record the chart version, controller image digests, Kubernetes version, reports configuration and rollback owner. Chart and application versions differ. Inspect the rendered CRDs, webhook selectors, certificates, RBAC and availability settings before installation. Keep installation separate from policy rollout.

```powershell
Confirm-Ch092Lab
Invoke-Ch092Kube -n kyverno get 'deployments,pods,services,endpointslices'
Invoke-Ch092Kube get crd validatingpolicies.policies.kyverno.io
Invoke-Ch092Kube explain validatingpolicy.spec.validationActions '--api-version=policies.kyverno.io/v1'
Invoke-Ch092Kube api-resources -o name | Select-String 'policyreports|openreports'
```

Substitute actual controller namespaces throughout. Require healthy admission endpoints and the indicated v1 API. This exercise uses Kyverno's CEL ValidatingPolicy. Its fields differ from legacy ClusterPolicy and the Kubernetes built-in ValidatingAdmissionPolicy. Do not copy validationFailureAction into this policy.

## 4. Audit required labels with Kyverno (Lab 03)

Save `kyverno-require-team.yaml`. The match condition limits evaluation to the lab namespace. The expression first checks the map and key before accessing the value.

```yaml
apiVersion: policies.kyverno.io/v1
kind: ValidatingPolicy
metadata:
  name: ch092-require-team
spec:
  validationActions: [Audit]
  matchConstraints:
    resourceRules:
      - apiGroups: [""]
        apiVersions: ["v1"]
        operations: ["CREATE", "UPDATE"]
        resources: ["pods"]
  matchConditions:
    - name: lab-only
      expression: "object.metadata.namespace == 'policy-lab'"
  validations:
    - expression: "has(object.metadata.labels) && 'team' in object.metadata.labels && object.metadata.labels.team != ''"
      message: "ch092 requires a nonempty team label"
```

Save `missing.yaml`. The scheduling gate keeps the persisted audit fixture unscheduled on a supported cluster. Use Kubernetes 1.30 or newer with scheduling gates supported, no controller that removes this gate and an approved image digest substituted for the illustrative tag before live use for all fixtures. Never remove the gate during this exercise.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: ch092-missing
  namespace: policy-lab
spec:
  automountServiceAccountToken: false
  schedulingGates:
    - name: lab.example.com/hold
  restartPolicy: Never
  securityContext:
    runAsNonRoot: true
    runAsUser: 10001
    seccompProfile: {type: RuntimeDefault}
  containers:
    - name: check
      image: busybox:1.36
      command: ["sh", "-c", "exit 0"]
      securityContext:
        allowPrivilegeEscalation: false
        capabilities: {drop: ["ALL"]}
      resources:
        requests: {cpu: 10m, memory: 16Mi}
        limits: {cpu: 50m, memory: 32Mi}
```

Make independent copies using this matrix. Change only the specified metadata. Retain the same Pod specification. Keep the outside fixture offline.

| File | metadata.name | metadata.labels | Namespace | Expected rule evaluation |
|---|---|---|---|---|
| missing.yaml | ch092-missing | omitted | policy-lab | Violation |
| unrelated.yaml | ch092-unrelated | {app: demo} | policy-lab | Violation |
| empty.yaml | ch092-empty | {team: ""} | policy-lab | Violation |
| valid.yaml | ch092-valid | {team: platform} | policy-lab | Pass |
| outside.yaml | ch092-outside | omitted | other-lab | Outside scope |

Run each file separately. Review the policy message and counters even on a nonzero exit. In Kyverno CLI v1.20.0 an Audit violation can return exit 1. This is an offline rule result.

```powershell
kyverno apply kyverno-require-team.yaml --resource missing.yaml
$LASTEXITCODE
```

**Approved staging change.** Before policy creation preview each in-scope fixture with `Invoke-Ch092Kube -n policy-lab create '--dry-run=server' -f .\missing.yaml`, substituting each file. Resolve unrelated denials first. Create the policy only after scope review.

```powershell
$ky = 'validatingpolicies.policies.kyverno.io/ch092-require-team'
New-Ch092Object $ky '.\kyverno-require-team.yaml'
Invoke-Ch092Kube get $ky -o yaml
```

Wait for current policy readiness and webhook configuration. Verify the namespace is included. Only then run this shared audit step once for the selected engine. For Gatekeeper run it after creating the dryrun constraint in section 8.

```powershell
Confirm-Ch092Lab
$podUid = Invoke-Ch092Kube -n policy-lab create -f '.\missing.yaml' -o 'jsonpath={.metadata.uid}'
Invoke-Ch092Kube -n policy-lab get pod ch092-missing -o yaml
```

Expect admission, a retained gate and no node assignment. Confirm a mutator did not supply the label. For Kyverno inspect `Invoke-Ch092Kube -n policy-lab get policyreports.wgpolicyk8s.io -o yaml` or the configured OpenReports equivalent. Match the resource, policy, failure result and fresh timestamp. Reports are asynchronous and may disappear after deletion. Preserve sanitized evidence first. Missing evidence blocks promotion.

## 5. Enforce after verifying scope (Lab 04)

**Approved staging change.** After capturing the audit result, use this shared removal step for either engine. It frees the fixture name for CREATE tests. An AlreadyExists response cannot prove enforcement.

```powershell
Confirm-Ch092Lab
$currentPod = Invoke-Ch092Kube -n policy-lab get pod ch092-missing -o 'jsonpath={.metadata.uid}'
if (!$podUid -or $podUid -cne $currentPod) { throw 'Fixture changed' }
Invoke-Ch092Kube -n policy-lab delete pod ch092-missing '--timeout=90s'
```

For Kyverno only, copy the reviewed audit file to `kyverno-deny.yaml` and change only `validationActions: [Audit]` to `validationActions: [Deny]`. Retain the original file for rollback.

```powershell
Confirm-Ch092Object $ky
Invoke-Ch092Kube apply '--dry-run=server' -f '.\kyverno-deny.yaml'
Confirm-Ch092Object $ky
Invoke-Ch092Kube apply -f '.\kyverno-deny.yaml'
Confirm-Ch092Object $ky
$activePolicy = $ky
Invoke-Ch092Kube get $ky -o yaml
```

Wait for the current configuration to propagate. Repeat the valid request after the denial matrix. If either control fails or the policy changes, discard the run and investigate. For either engine first test the positive control and then run the negative cases individually. Use the explicit context for the expected failures so a nonzero exit remains available for inspection.

```powershell
if (!$activePolicy -or !$ids.ContainsKey($activePolicy)) { throw 'Unknown policy' }
function Test-Ch092Control {
    Confirm-Ch092Object $activePolicy
    Invoke-Ch092Kube -n policy-lab create '--dry-run=server' -f '.\valid.yaml'
}
Test-Ch092Control
foreach ($file in @('missing.yaml','unrelated.yaml','empty.yaml')) {
    Confirm-Ch092Object $activePolicy
    $response = kubectl --kubeconfig $kube --context $ctx -n policy-lab create '--dry-run=server' -f $file 2>&1
    $code = $LASTEXITCODE
    if ($code -eq 0) { throw "Unexpected admission of $file" }
    $message = $response | Out-String
    $message
    if (!$message.Contains('ch092 requires a nonempty team label')) { throw 'Inconclusive denial' }
    "$file returned $code. Confirm the intended policy identity in the response or audit event."
}
Test-Ch092Control
```

Require the intended policy or constraint identity and `ch092 requires a nonempty team label` for each denial. A timeout, RBAC failure, unsupported dry run or different webhook denial is inconclusive. Save the actual response. Denied creates do not persist a Pod. Repeat separately for updates and controller-created Pods before claiming coverage. Enforcement does not evict existing violations.

## 6. Gatekeeper installation (Lab 05)

Start a separate run using section 2 and the Gatekeeper path only. Have the platform owner verify the pinned chart and values using the [Gatekeeper installation guide](https://open-policy-agent.github.io/gatekeeper/website/docs/install/). Require a release supporting Rego v1 in ConstraintTemplate code blocks (introduced in Gatekeeper 3.19). Check audit enablement, monitored resources, webhook operations, exemptions, timeout and actual failure policy.

```powershell
Confirm-Ch092Lab
Invoke-Ch092Kube -n gatekeeper-system get 'deployments,pods,services,endpointslices'
Invoke-Ch092Kube get crd constrainttemplates.templates.gatekeeper.sh
Invoke-Ch092Kube explain constrainttemplate.spec.targets '--api-version=templates.gatekeeper.sh/v1'
```

Verify healthy webhook endpoints and a working audit controller. A registered CRD alone cannot establish either. Use section 4's fixture matrix and baseline previews without creating the Kyverno policy.

## 7. Write a ConstraintTemplate (Lab 06)

Save `template-required-team.yaml`. The template defines a new constraint kind. Its name is the lowercase form of that kind. The Rego v1 code uses an empty map for missing labels and an empty string for a missing key. This also rejects a present but empty team value. Use the versioned code block for Rego v1.

```yaml
apiVersion: templates.gatekeeper.sh/v1
kind: ConstraintTemplate
metadata:
  name: ch092requiredteam
spec:
  crd:
    spec:
      names:
        kind: Ch092RequiredTeam
      validation:
        openAPIV3Schema:
          type: object
          properties: {}
  targets:
    - target: admission.k8s.gatekeeper.sh
      code:
        - engine: Rego
          source:
            version: "v1"
            rego: |
              package ch092requiredteam

              violation contains {"msg": "ch092 requires a nonempty team label"} if {
                input.review.kind.kind == "Pod"
                obj := input.review.object
                labels := object.get(obj.metadata, "labels", {})
                object.get(labels, "team", "") == ""
              }
```

Run section 8's offline tests before installation. **Approved staging change.** Check that the kind and template name are unused. Creation registers a cluster-wide API. Inspect template status for compilation errors and wait for the generated CRD to appear before waiting on its Established condition.

```powershell
$tpl = 'constrainttemplates.templates.gatekeeper.sh/ch092requiredteam'
New-Ch092Object $tpl '.\template-required-team.yaml'
Invoke-Ch092Kube get $tpl -o yaml
```

```powershell
$allCrds = Invoke-Ch092Kube get crds -o json | ConvertFrom-Json
$found = @($allCrds.items | Where-Object {
    $_.spec.group -eq 'constraints.gatekeeper.sh' -and $_.spec.names.kind -ceq 'Ch092RequiredTeam'
})
if ($found.Count -ne 1) { throw 'Check template status and CRD registration' }
$resource = $found[0].metadata.name
Invoke-Ch092Kube wait '--for=condition=Established' "crd/$resource" '--timeout=120s'
Invoke-Ch092Kube api-resources '--api-group=constraints.gatekeeper.sh'
```

Confirm the actual plural, served v1beta1 version and matching kind before continuing. If the generated name differs use the discovered name consistently.

## 8. Audit and enforce Gatekeeper constraints (Lab 07)

Save `constraint-required-team.yaml`. This instance supplies the namespace and enforcement mode. Gatekeeper dryrun evaluates violations without denying requests. Kubernetes server dry run is a separate request option that prevents persistence.

```yaml
apiVersion: constraints.gatekeeper.sh/v1beta1
kind: Ch092RequiredTeam
metadata:
  name: ch092-team
spec:
  enforcementAction: dryrun
  match:
    scope: Namespaced
    kinds:
      - apiGroups: [""]
        kinds: ["Pod"]
    namespaces: ["policy-lab"]
```

Run Gator once per section 4 fixture and inspect the message even when the exit code is zero. For both engines, retest each matrix row with the blocking variant. For Kyverno use the Deny copy described in section 5. For Gatekeeper repeat with a copy named `constraint-deny.yaml` changing only `enforcementAction: dryrun` to `enforcementAction: deny`. In Gator v3.24.0 a dryrun violation prints a finding with exit 0. A deny violation returns nonzero. An empty result alone cannot distinguish valid from out of scope.

```powershell
gator test -f template-required-team.yaml -f constraint-required-team.yaml -f missing.yaml
$LASTEXITCODE
```

**Approved staging change after section 7.** Create the dryrun constraint.

```powershell
$con = "$resource/ch092-team"
New-Ch092Object $con '.\constraint-required-team.yaml'
Invoke-Ch092Kube get $con -o yaml
```

Check enforcement status and errors on the serving replicas. Execute the shared audit Pod creation in section 4. Recheck constraint status after a fresh audit cycle. Inspect auditTimestamp, totalViolations and the bounded violations sample. Match the namespace, name and message. A stale zero is inconclusive. Save evidence, then use the shared Pod removal in section 5.

```powershell
Confirm-Ch092Object $con
Invoke-Ch092Kube apply '--dry-run=server' -f '.\constraint-deny.yaml'
Confirm-Ch092Object $con
Invoke-Ch092Kube apply -f '.\constraint-deny.yaml'
Confirm-Ch092Object $con
$activePolicy = $con
Invoke-Ch092Kube get $con -o yaml
```

Wait for the updated constraint to propagate and repeat the positive and negative server dry runs in section 5. Review webhook operations separately. Audit coverage and update admission coverage can differ.

## 9. Image registry controls (Lab 08)

Extend the fixture matrix before writing a registry rule. Parse the image reference using a compatible parser and compare the normalized registry host and optional port exactly. Define handling of implicit registries, paths, mirrors, tags and digests.

| Case | Expected decision for a private digest-only policy |
|---|---|
| Approved host, approved repository and valid digest | Eligible for signature and provenance checks |
| Approved host with a mutable tag only | Reject |
| Lookalike host ending in a different domain | Reject |
| Unqualified image | Reject unless resolved through an explicitly approved convention |
| Valid application image and unapproved init image | Reject the Pod |

Cover containers, init containers and ephemeral container updates via the appropriate subresource. Verify controller templates separately. The label policies above do not inspect images. A digest identifies content but does not attest to the publisher.

## 10. Security context and resource governance (Lab 09)

Compare the fixture with Pod Security Admission and actual namespace defaults. Inspect the admitted object, since mutation or LimitRange defaults can supply fields omitted by the author.

- Check effective non-root settings, privilege escalation, capabilities, seccomp, privileged containers and hostPath volumes. Test container overrides of Pod defaults.
- Review CPU and memory requests against scheduler capacity. Decide CPU limits using measured throttling and latency. Evaluate memory limits against working set and OOM history. ResourceQuota controls aggregate consumption.
- Submit a compliant and a violating Deployment, Job and CronJob in a separate approved test. Follow ReplicaSet and Job events. A Pod-only rule may reject the child while the parent persists. Confirm actual generated rules before claiming template coverage.

## 11. GitOps promotion and change control (Lab 10)

Follow [Chapter 091](091-gitops-with-argo-cd-and-flux.md). Store platform-owned controller versions and CRDs separately from templates, policy instances, fixtures and incident runbooks. Restrict writes to each protected path.

1. Pin matching CLI and controller versions. Render overlays and test every fixture against both observation and blocking variants. Compare messages, scope and exit status.
2. Verify controller readiness before policy creation. For Gatekeeper, gate the constraint on successful template compilation and generated API discovery. Ordering files alphabetically cannot prove readiness.
3. Review the audit baseline with affected owners. Promote the exact tested revision through a scoped PR. Confirm the active revision, rollout status and client outcomes.
4. Keep one writer. The direct commands above are for a stand-alone lab. In GitOps change the source and reconcile through its owner. Prevent automatic pruning of shared templates and CRDs.

## 12. Exceptions and emergency recovery (Lab 11)

Document the requester, approver, exact workload identity and namespace, rationale, compensating control, expiry and removal owner. Protect any selector used to grant an exception from workload self-approval. Test an adjacent workload that must remain denied. Track expiry with an alert and a verified removal change.

| Failure | First action | Recovery evidence |
|---|---|---|
| Explicit denial by a healthy policy | Inspect the rendered request and recent policy change. Restore the previous reviewed rule or fix the workload. | Correct request admitted and an unrelated guard still active |
| Webhook timeout or TLS failure | Check endpoints, service routing, CA bundle, certificate and API server reachability. Restore the serving path. | Webhook responds and scoped admission tests agree with policy |
| Missing or stale audit | Check controller health, permissions, exclusions and timestamps. | Fresh results for a known fixture |

A Git revert may itself be blocked by an unavailable webhook. Use only the pre-approved emergency path for the affected component, record any period of reduced enforcement and revalidate after restoration. Never delete all webhooks or disable protections across the cluster.

## 13. Troubleshooting commands (Lab 12)

Set the namespace to the selected installation. Inspect actual names and selectors before requesting logs. Keep output in the restricted incident workspace and redact request data.

```powershell
Confirm-Ch092Lab
$engineNs = Read-Host 'Verified policy controller namespace'
if ($engineNs -cnotmatch '^[a-z0-9][a-z0-9-]*$') { throw 'Check namespace' }
Invoke-Ch092Kube get 'validatingwebhookconfigurations,mutatingwebhookconfigurations'
Invoke-Ch092Kube -n $engineNs get 'deployments,pods,services,endpointslices'
Invoke-Ch092Kube -n policy-lab get events '--sort-by=.metadata.creationTimestamp'
```

Correlate UTC time, API operation, caller, target kind, namespace, policy revision and admission response. Directly rejected creates may have no corresponding object or Event. Check API audit records where available. If a bad Pod passes, verify rule scope, operation, mutation, exceptions, webhook selectors and failure behavior before blaming the expression.

## 14. Incident simulation (Lab 13)

Reuse the narrowly scoped denials from sections 5 or 8. Avoid inducing a webhook outage. Assume the missing label came from a release regression. Record the first failed create, alert time, policy revision and affected owner. Correct the template and repeat the valid test while preserving the negative control.

**Approved rollback rehearsal for the stand-alone lab.** Select exactly one path. Check the saved audit file against the reviewed original before applying it.

```powershell
$engine = Read-Host 'Selected engine (kyverno or gatekeeper)'
if ($engine -eq 'kyverno') {
    Confirm-Ch092Object $ky
    Invoke-Ch092Kube apply -f '.\kyverno-require-team.yaml'
} elseif ($engine -eq 'gatekeeper') {
    Confirm-Ch092Object $con
    Invoke-Ch092Kube apply -f '.\constraint-required-team.yaml'
} else { throw 'Unknown engine' }
```

After propagation, rerun the individual missing and valid server previews. Both should now be admitted by this rule. Record actual elapsed time to recovery. Server previews alone cannot verify a fresh background report. Track restored blocking separately if required by the exercise owner.

## 15. Operational acceptance (Lab 14)

Record Pass, Fail or Not run for each check per engine with UTC time, version, revision, expected result, observed result and evidence location. Offline evaluation, API admission and asynchronous audit are separate results.

- [ ] Controller readiness, supported APIs, versions and ownership recorded.
- [ ] Missing, unrelated, empty, valid and outside-scope fixtures evaluated offline.
- [ ] Baseline admission and persisted audit evidence verified.
- [ ] Blocking mode rejects the intended requests and permits the positive control.
- [ ] Operations, controller-created workloads and exception boundaries verified.
- [ ] Webhook availability and recovery procedures separately exercised.
- [ ] GitOps promotion, rollback and reconciliation tested.
- [ ] Cleanup and residual risks reviewed.
- [ ] Runtime validation and independent technical review completed before changing status.

## Cleanup and safeguards

Use the original exclusive session and prior disposal approval. Reconcile partial runs with the owner. Remove any remaining audit fixture using the UID check in section 5. Confirm no parent controller will recreate objects, no policy has changed and no unreviewed dependent resources exist. UID checks cannot prevent concurrent replacement.

```powershell
Confirm-Ch092Lab
Invoke-Ch092Kube -n policy-lab get 'pods,services,deployments,pvc'
$engine = Read-Host 'Engine approved for cleanup (kyverno or gatekeeper)'
if ($engine -eq 'kyverno') {
    Confirm-Ch092Object $ky
    Invoke-Ch092Kube delete $ky '--timeout=90s'
} elseif ($engine -eq 'gatekeeper') {
    Confirm-Ch092Object $con
    Invoke-Ch092Kube delete $con '--timeout=90s'
    Invoke-Ch092Kube get $resource
} else { throw 'Unknown engine' }
```

For Gatekeeper, require a successful empty cluster-wide inventory of that constraint kind and template-owner approval before separate template retirement. Removing a template can remove its generated API and dependent constraints. Never directly delete the generated CRD. Leave namespace retirement to the owner after a complete inventory and UID check. Preserve shared controllers and webhook configurations.

## References

- [Kyverno ValidatingPolicy](https://kyverno.io/docs/policy-types/validating-policy/)
- [Kyverno policy reports](https://kyverno.io/docs/guides/reports/)
- [Kyverno installation](https://kyverno.io/docs/installation/installation/)
- [Gatekeeper ConstraintTemplates](https://open-policy-agent.github.io/gatekeeper/website/docs/constrainttemplates/)
- [Gatekeeper constraints](https://open-policy-agent.github.io/gatekeeper/website/docs/howto/)
- [Gatekeeper audit](https://open-policy-agent.github.io/gatekeeper/website/docs/audit/)
- [Gator CLI](https://open-policy-agent.github.io/gatekeeper/website/docs/gator/)
- [Kubernetes admission webhooks](https://kubernetes.io/docs/reference/access-authn-authz/extensible-admission-controllers/)
- [Gatekeeper installation](https://open-policy-agent.github.io/gatekeeper/website/docs/install/)
- [Kyverno CLI apply](https://kyverno.io/docs/kyverno-cli/reference/kyverno_apply/)
- [Pod scheduling readiness](https://kubernetes.io/docs/concepts/scheduling-eviction/pod-scheduling-readiness/)

**Status — Draft.** Runtime validation and independent technical review remain pending.

---

[← Previous · 091](091-gitops-with-argo-cd-and-flux.md) · [Chapter index](../README.md) · [Next · Chapter 093 — Multi-Tenancy and Namespace Governance →](093-multi-tenancy-and-namespace-governance.md)
