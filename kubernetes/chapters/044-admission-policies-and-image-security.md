# Chapter 044 — Admission Policies and Image Security

**Track:** Kubernetes Administration · **Part 09 — Kubernetes Security**  
**Status:** Draft — documentation and offline checks complete, live validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, platform engineers  
**Prerequisites:** Chapters 041–043; PowerShell 7.3+, Docker Desktop with Buildx, kind, kubectl and an isolated cluster serving the stable Kubernetes 1.30+ policy API

## 1. Production scenario

An application Deployment exists, but its ReplicaSet cannot create Pods because the image uses a mutable tag. The platform team also needs the same image rule to apply when someone submits a Pod directly. The SRE must determine which admission layer denied the request, test the policy safely, apply a compliant manifest and ensure existing workloads remain available.

This chapter demonstrates Kubernetes native **ValidatingAdmissionPolicy (VAP)** using CEL, Pod Security Admission, image provenance controls and the operational boundaries of admission enforcement.

### Learning objectives

1. Trace Kubernetes API requests through authentication, authorization, mutation and validation.
2. Understand ValidatingAdmissionPolicy and ValidatingAdmissionPolicyBinding.
3. Write CEL expressions that reject unapproved image references.
4. Test enforcement safely with namespace scoping and dry-run.
5. Distinguish direct Pods from Deployment Pod templates and controller-created Pods.
6. Explain image digests, scanning, signatures and policy engines.
7. Complete seven labs and a production admission-incident acceptance exercise.

## 2. Admission and supply-chain architecture

After authentication and authorization, mutating admission can change the proposed object. Validating admission evaluates the resulting request before persistence. A policy written in Common Expression Language (CEL) runs inside the API server. A binding selects where the policy applies and how to handle validation failures. Both objects are cluster-scoped.

A Deployment submission and the later Pod creation are separate requests. The Pod rule below covers both direct and controller-created Pods. It does not evaluate Deployment templates at submission, continuously rescan running containers or fetch registry metadata.

### Security control comparison

| Control | What it checks | What it does not guarantee |
|---|---|---|
| Registry allowlist | Registry named in the reference | Registry contents are safe |
| Digest pinning | Immutable content reference | Content is trusted or vulnerability-free |
| Vulnerability scanner | Known vulnerability findings | Runtime behavior or full provenance |
| Signature/attestation verification | Signed artifact and identity policy | Application correctness |
| Pod Security Admission | Pod security settings | Image provenance |
| Runtime security | Observed container activity | Prevention of all malicious code |

## 3. Lab prerequisites and isolation

Use only a fresh kind cluster. The operator must be allowed to manage cluster-scoped admission policies and bindings. Never run these changes against a shared cluster. The lab uses one minimal Linux pause image to test admission, not application health. No registry credentials are required for this public image.

Use PowerShell on Windows with Docker Desktop in Linux container mode, kind and kubectl. Confirm the local Docker engine and use one session throughout the exercise. Keep the working folder private and outside Git. Use a disposable single-node cluster with access to `registry.k8s.io`. Record resolved image IDs because tags may change. Use PowerShell 7.3+ for native argument passing.

```powershell
docker context show
docker version
docker buildx version
kind version
kubectl version --client
```

Run one block at a time and stop on unexpected errors.

```powershell
# Use a fresh PowerShell session. Close it after cleanup to drop the provider setting.
if ($env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Use a local Docker context without environment overrides' }
$env:KIND_EXPERIMENTAL_PROVIDER = 'docker'
$labEndpoint = docker context inspect --format '{{.Endpoints.docker.Host}}'
if ($LASTEXITCODE -ne 0 -or !$labEndpoint -or $labEndpoint -notmatch '^(npipe:////[.]/pipe/|unix:///)') {
     throw 'Check the local Docker Desktop pipe or Unix socket before creating lab resources'
}
$labEndpoint
if ((Read-Host 'Verify the displayed endpoint belongs to your local Docker Desktop. Type LOCAL to continue') -cne 'LOCAL') {
     throw 'Local engine not confirmed'
}
$engine = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine) { throw 'Check Docker context' }
$existing = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch044') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch044 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
@'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
'@ | Set-Content -Encoding ascii .\kind-config.yaml
kind create cluster --name k8s-admin-ch044 --config .\kind-config.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch044-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch044Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch044 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch044Kubectl wait --for=condition=Ready nodes --all --timeout=180s
Invoke-Ch044Kubectl get nodes -o wide
Invoke-Ch044Kubectl version
$clusterUid = Invoke-Ch044Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify `kind-k8s-admin-ch044`, one control plane and no workers. Use the default IPv4 kind network and cluster.local DNS domain. Stop if Docker lacks capacity, images are inaccessible, or the topology differs. Keep this session open through cleanup.

```powershell
$node = 'k8s-admin-ch044-control-plane'
$inventory = Invoke-Ch044Kubectl get nodes -o json | ConvertFrom-Json
if ($inventory.items.Count -ne 1 -or $inventory.items[0].metadata.name -ne $node) { throw 'Unexpected nodes' }
Invoke-Ch044Kubectl create namespace ch044
$nsUid = Invoke-Ch044Kubectl get namespace ch044 -o jsonpath='{.metadata.uid}'
if (!$nsUid) { throw 'Missing namespace identity' }
New-Item -ItemType Directory -Path .\evidence -ErrorAction Stop | Out-Null
```

## 4. Lab 1 — Establish the baseline and resolve an image

```powershell
$policyType = 'validatingadmissionpolicies.admissionregistration.k8s.io'
$bindingType = 'validatingadmissionpolicybindings.admissionregistration.k8s.io'
$policyName = 'ch044-image-policy'
$bindingName = 'ch044-image-policy-binding'
Invoke-Ch044Kubectl api-resources --api-group=admissionregistration.k8s.io
foreach ($resource in @($policyType, $bindingType)) {
    Invoke-Ch044Kubectl get $resource
    foreach ($verb in @('create','get','patch','delete')) {
        Invoke-Ch044Kubectl auth can-i $verb $resource
    }
}
Invoke-Ch044Kubectl get namespace ch044 --show-labels
```

Confirm both resources are served at admissionregistration.k8s.io/v1, the two lab names are unused and the immutable namespace label kubernetes.io/metadata.name equals ch044. Discovery alone cannot prove that the admission plugin is enforcing requests.

Resolve the top-level digest once. The tag is a discovery input only. Do not substitute a sample hash, a local image ID or a platform descriptor from a different image.

```powershell
$tag = 'registry.k8s.io/pause:3.10'
$inspection = @(docker buildx imagetools inspect $tag)
if ($LASTEXITCODE -ne 0) { throw 'Check Buildx and registry access' }
$inspection
$digests = @($inspection | Where-Object { $_ -cmatch '^Digest:\s+sha256:[0-9a-f]{64}\s*$' })
if ($digests.Count -ne 1) { throw 'Expected one top-level SHA-256 digest' }
$digest = ($digests[0] -split '\s+')[1]
$approved = "registry.k8s.io/pause@$digest"
$approved
```

Review the registry, repository and Linux platform support in the inspection output. Record the digest and UTC time. For this exercise, use the reviewed reference as the sole allowed value. In production, obtain that value from an independently approved and verified release record. Looking up a tag cannot establish who signed an artifact.

Save `ch044-candidate.yaml`. The explicit Linux security settings reduce interference from unrelated Pod Security Admission checks.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: image-check
  namespace: ch044
spec:
  automountServiceAccountToken: false
  securityContext:
    runAsNonRoot: true
    runAsUser: 65532
    seccompProfile:
      type: RuntimeDefault
  containers:
    - name: app
      image: registry.k8s.io/pause:3.10
      securityContext:
        allowPrivilegeEscalation: false
        capabilities:
          drop: ["ALL"]
```

```powershell
Invoke-Ch044Kubectl create --dry-run=server --validate=strict -f .\ch044-candidate.yaml
```

Expect success before binding the rule. Stop if another control already rejects the candidate. Never create this direct tag-based Pod for real.

## 5. Lab 2 — Define a narrow policy and warning binding

Save `ch044-policy-template.yaml`. The placeholder below is a CEL string literal. The script replaces it with the full reviewed reference before creating the policy.

```yaml
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingAdmissionPolicy
metadata:
  name: ch044-image-policy
spec:
  failurePolicy: Fail
  matchConstraints:
    resourceRules:
      - apiGroups: [""]
        apiVersions: ["v1"]
        operations: ["CREATE", "UPDATE"]
        resources: ["pods"]
        scope: Namespaced
      - apiGroups: [""]
        apiVersions: ["v1"]
        operations: ["UPDATE"]
        resources: ["pods/ephemeralcontainers"]
        scope: Namespaced
  variables:
    - name: approved
      expression: "'APPROVED_REFERENCE'"
  validations:
    - expression: "object.spec.containers.all(c, c.image == variables.approved)"
      message: "CH044 regular image must match the reviewed reference"
    - expression: "!has(object.spec.initContainers) || object.spec.initContainers.all(c, c.image == variables.approved)"
      message: "CH044 init image must match the reviewed reference"
    - expression: "!has(object.spec.ephemeralContainers) || object.spec.ephemeralContainers.all(c, c.image == variables.approved)"
      message: "CH044 ephemeral image must match the reviewed reference"
```

Each all expression checks every entry. The presence guards handle omitted optional lists. Ephemeral containers are added through a separate subresource, so matching pods alone is insufficient. This intentionally strict rule also rejects tag-plus-digest aliases and any injected sidecar with a different reference. Consider the impact on debugging, sidecars and updates to older Pods before using a similar rule.

Save `ch044-binding.yaml`.

```yaml
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingAdmissionPolicyBinding
metadata:
  name: ch044-image-policy-binding
spec:
  policyName: ch044-image-policy
  validationActions: ["Warn", "Audit"]
  matchResources:
    namespaceSelector:
      matchLabels:
        kubernetes.io/metadata.name: ch044
```

```powershell
$template = Get-Content .\ch044-policy-template.yaml -Raw -ErrorAction Stop
if ([regex]::Matches($template, 'APPROVED_REFERENCE').Count -ne 1 -or
    $approved -cnotmatch '^registry[.]k8s[.]io/pause@sha256:[0-9a-f]{64}$') { throw 'Check template and reference' }
$template.Replace('APPROVED_REFERENCE', $approved) | Set-Content .\ch044-policy.yaml -Encoding utf8 -ErrorAction Stop
Invoke-Ch044Kubectl create --dry-run=server --validate=strict -f .\ch044-policy.yaml
$createdPolicy = Invoke-Ch044Kubectl create -f .\ch044-policy.yaml -o json | ConvertFrom-Json
$limit = (Get-Date).AddSeconds(90)
do {
    $policy = Invoke-Ch044Kubectl get $policyType $policyName -o json | ConvertFrom-Json
    if (!$createdPolicy.metadata.uid -or $policy.metadata.uid -ne $createdPolicy.metadata.uid -or
        $policy.metadata.deletionTimestamp -or $policy.metadata.generation -ne $createdPolicy.metadata.generation) {
        throw 'Policy replaced, terminating or changed during type checking'
    }
    $checked = $policy.status.observedGeneration -eq $policy.metadata.generation -and $null -ne $policy.status.typeChecking
    if ($checked) { break }
    Start-Sleep -Seconds 3
} while ((Get-Date) -lt $limit)
if (!$checked) { throw 'Type checking has not completed. Inspect policy status' }
if ($policy.status.typeChecking.expressionWarnings) {
    $policy.status.typeChecking.expressionWarnings
    throw 'Review CEL warnings before binding'
}
$policyUid = $policy.metadata.uid
$createdBinding = Invoke-Ch044Kubectl create -f .\ch044-binding.yaml -o json | ConvertFrom-Json
$bindingUid = $createdBinding.metadata.uid
$bindingGeneration = $createdBinding.metadata.generation
if (!$policyUid -or !$bindingUid) { throw 'Missing admission resource identity' }
```

Type checking provides diagnostics. A clean status cannot prove the expected decisions. A false validation follows the binding's actions. With failurePolicy Fail, evaluation errors also follow those actions. Ignore can skip evaluation errors but does not turn a false rule into a pass.

## 6. Lab 3 — Verify warning, denial and namespace scope

```powershell
$warningSeen = $false
$deadline = (Get-Date).AddSeconds(90)
do {
    $output = & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch044 create --dry-run=server -f .\ch044-candidate.yaml 2>&1
    $code = $LASTEXITCODE
    $message = $output -join ' '
    if ($code -ne 0) { throw "Warning preflight failed. $message" }
    if ($message.Contains($policyName) -and $message.Contains($bindingName) -and
        $message.Contains('CH044 regular image') -and $message -match 'Warning:') {
        $message
        $warningSeen = $true
        break
    }
    Start-Sleep -Seconds 2
} while ((Get-Date) -lt $deadline)
if (!$warningSeen) { throw 'Expected image warning missing. Do not promote.' }
```

Expect a successful dry run and the CH044 regular image warning. The loop allows up to 90 seconds for propagation. If it stops without confirming the warning, inspect the binding and namespace selector before retrying. Audit requests an audit annotation. Confirm capture only if you have access to an appropriate audit backend. Warn and Deny cannot share one binding's validationActions.

Promote the same binding only after the warning is confirmed. The patch checks the binding identity and resource version. Keep the policy unchanged throughout the test because the two objects cannot be updated atomically. This occurs before any Deployment is created.

```powershell
$PSNativeCommandArgumentPassing = 'Standard'
$currentPolicy = Invoke-Ch044Kubectl get $policyType $policyName -o json | ConvertFrom-Json
$currentBinding = Invoke-Ch044Kubectl get $bindingType $bindingName -o json | ConvertFrom-Json
if (!$policyUid -or !$bindingUid -or $currentPolicy.metadata.uid -ne $policyUid -or
    $currentPolicy.metadata.generation -ne $policy.metadata.generation -or
    $currentBinding.metadata.uid -ne $bindingUid -or $currentBinding.spec.policyName -ne $policyName -or
    $currentBinding.metadata.generation -ne $bindingGeneration -or
    $currentPolicy.metadata.deletionTimestamp -or $currentBinding.metadata.deletionTimestamp) {
    throw 'Policy or binding changed. Repeat the warning review.'
}
$promotion = @(
    @{op='test'; path='/metadata/uid'; value=$bindingUid}
    @{op='test'; path='/metadata/resourceVersion'; value=$currentBinding.metadata.resourceVersion}
    @{op='replace'; path='/spec/validationActions'; value=@('Deny','Audit')}
)
ConvertTo-Json -InputObject $promotion -Depth 5 | Set-Content .\promotion.json -Encoding utf8 -ErrorAction Stop
Invoke-Ch044Kubectl patch $bindingType $bindingName --type=json --patch-file .\promotion.json
Invoke-Ch044Kubectl get $bindingType $bindingName -o yaml
function Test-Ch044Denial($file, $reason) {
    $PSNativeCommandUseErrorActionPreference = $false
    $deadline = (Get-Date).AddSeconds(90)
    do {
        $output = & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch044 create --dry-run=server -f $file 2>&1
        $code = $LASTEXITCODE
        $message = $output -join ' '
        if ($code -ne 0) {
            if (!$message.Contains($policyName) -or !$message.Contains($bindingName) -or
                !$message.Contains($reason) -or $message -notmatch 'denied request') {
                throw "Unexpected dry-run error. $message"
            }
            $message
            return
        }
        Start-Sleep -Seconds 2
    } while ((Get-Date) -lt $deadline)
    throw 'The expected policy denial was not confirmed within 90 seconds'
}
Test-Ch044Denial .\ch044-candidate.yaml 'CH044 regular image'
```

A successful dry run during propagation is inconclusive. The function retries successful responses for up to 90 seconds. If it times out, stop and inspect the live binding before repeating the check. An unrelated denial, a malformed manifest or a transport error cannot satisfy this test.

```powershell
$candidate = Get-Content .\ch044-candidate.yaml -Raw -ErrorAction Stop
$candidate.Replace('namespace: ch044','namespace: default') | Set-Content .\control.yaml -Encoding utf8 -ErrorAction Stop
Invoke-Ch044Kubectl create --dry-run=server -f .\control.yaml
```

The same request in the fresh cluster's default namespace should pass this binding's scope check. This is a dry run only. Never persist the control.

## 7. Lab 4 — Test a matched reference and a mismatched init container

Generate a positive Pod and two additional negative cases. Use distinct names to avoid confusing an AlreadyExists error with policy rejection. The unapproved registry example is for server dry run only.

```powershell
if ([regex]::Matches($candidate, [regex]::Escape($tag)).Count -ne 1) { throw 'Check candidate image' }
$ok = $candidate.Replace('name: image-check','name: approved-image').Replace($tag, $approved)
$ok | Set-Content .\ch044-approved.yaml -Encoding utf8 -ErrorAction Stop
$ok.Replace('name: approved-image','name: wrong-origin').Replace('registry.k8s.io/', 'example.invalid/') |
    Set-Content .\wrong-origin.yaml -Encoding utf8 -ErrorAction Stop
$initTest = Invoke-Ch044Kubectl create --dry-run=client -f .\ch044-approved.yaml -o json | ConvertFrom-Json
$initTest.metadata.name = 'wrong-init'
$init = @{ name = 'setup'; image = $tag; securityContext = $initTest.spec.containers[0].securityContext }
$initTest.spec | Add-Member -NotePropertyName initContainers -NotePropertyValue @($init)
$initTest | ConvertTo-Json -Depth 40 | Set-Content .\wrong-init.json -Encoding utf8 -ErrorAction Stop
Test-Ch044Denial .\wrong-origin.yaml 'CH044 regular image'
Test-Ch044Denial .\wrong-init.json 'CH044 init image'
Invoke-Ch044Kubectl create --dry-run=server --validate=strict -f .\ch044-approved.yaml -o yaml
```

Confirm the allowed image equals the reviewed reference and no unexpected containers were injected. Only then persist the approved Pod.

```powershell
Invoke-Ch044Kubectl create -f .\ch044-approved.yaml
Invoke-Ch044Kubectl -n ch044 wait --for=condition=Ready pod/approved-image --timeout=180s
Invoke-Ch044Kubectl -n ch044 get pod approved-image -o jsonpath='{.spec.containers[0].image}'
Invoke-Ch044Kubectl -n ch044 get pod approved-image -o jsonpath='{.status.containerStatuses[0].imageID}'
```

The requested image may identify a multi-platform index. The runtime can report an identifier for a selected platform or other runtime-specific representation. Investigate differences using the registry inspection and node architecture. An admitted Pod can still fail scheduling or image retrieval. This lab does not submit a live ephemeral container update. Record that path as untested.

## 8. Lab 5 — Trace a controller-created Pod rejection

Generate a Deployment from the same tag-based Pod specification. Its label is distinct from the approved standalone Pod. The API server receives the Deployment first. The ReplicaSet controller later submits a separate Pod request.

```powershell
$inputPod = Invoke-Ch044Kubectl create --dry-run=client -f .\ch044-candidate.yaml -o json | ConvertFrom-Json
$selector = @{ app = 'ch044-rollout' }
$deployment = @{
    apiVersion = 'apps/v1'
    kind = 'Deployment'
    metadata = @{ name = 'ch044-rollout'; namespace = 'ch044' }
    spec = @{
        replicas = 1
        selector = @{ matchLabels = $selector }
        template = @{ metadata = @{ labels = $selector }; spec = $inputPod.spec }
    }
}
$deployment | ConvertTo-Json -Depth 40 | Set-Content .\rollout.json -Encoding utf8 -ErrorAction Stop
Test-Ch044Denial .\ch044-candidate.yaml 'CH044 regular image'
Invoke-Ch044Kubectl apply --dry-run=server --validate=strict -f .\rollout.json
```

Proceed only after confirming the direct Pod denial and successful Deployment dry run. If a separate policy rejects the Deployment, record the earlier rejection and leave the policy intact.

```powershell
Invoke-Ch044Kubectl apply -f .\rollout.json
Invoke-Ch044Kubectl -n ch044 get 'deployment,replicaset,pods' -l app=ch044-rollout
Invoke-Ch044Kubectl -n ch044 describe replicasets -l app=ch044-rollout
Invoke-Ch044Kubectl -n ch044 get events --sort-by=.metadata.creationTimestamp
```

Repeat the read-only checks for up to 90 seconds. Capture a FailedCreate event naming the policy, binding and regular image message. Expect no Pod for this selector. If a candidate Pod appears, stop the experiment, remove the lab Deployment and investigate admission scope. Leave Deny in place throughout recovery. Switching to Warn here could allow the next controller retry to create the rejected workload.

## 9. Lab 6 — Correct the template and verify recovery

Replace the image in the reviewed input, keeping the binding unchanged. Compare the repaired template with the original and verify that the approved digest is the only intended change.

```powershell
$deployment.spec.template.spec.containers[0].image = $approved
$deployment | ConvertTo-Json -Depth 40 | Set-Content .\rollout-fixed.json -Encoding utf8 -ErrorAction Stop
Invoke-Ch044Kubectl apply --dry-run=server --validate=strict -f .\rollout-fixed.json -o yaml
```

```powershell
Invoke-Ch044Kubectl apply -f .\rollout-fixed.json
Invoke-Ch044Kubectl -n ch044 rollout status deployment/ch044-rollout --timeout=180s
$live = Invoke-Ch044Kubectl -n ch044 get deployment ch044-rollout -o json | ConvertFrom-Json
if ($live.metadata.deletionTimestamp -or !$live.metadata.generation -or
    $live.status.observedGeneration -ne $live.metadata.generation -or $live.spec.replicas -ne 1 -or
    $live.status.replicas -ne 1 -or $live.status.updatedReplicas -ne 1 -or
    $live.status.availableReplicas -ne 1 -or $live.status.readyReplicas -ne 1) {
    throw 'Recheck the current rollout before recording recovery'
}
$app = @($live.spec.template.spec.containers | Where-Object name -eq app)
if ($app.Count -ne 1 -or $app[0].image -cne $approved) {
    throw 'Check image and replacement readiness'
}
Invoke-Ch044Kubectl -n ch044 get 'replicasets,pods' -l app=ch044-rollout -o wide
Test-Ch044Denial .\ch044-candidate.yaml 'CH044 regular image'
```

The controller should create a new ReplicaSet and one Ready Pod. The original input should still be denied. During a real recovery, use the approved build of the actual application and validate service transactions. A pause container cannot establish business recovery.

## 10. Lab 7 — Incident acceptance exercise

Prepare a short handover with UTC timestamps, namespace, policy and binding identifiers, before-and-after references, observed impact and decision owner. Use the evidence below to explain why a successful Deployment submission did not initially produce a Pod.

| Check | Required evidence |
|---|---|
| Scope | Same candidate denied in ch044 and accepted by dry run in default |
| Rollout mode | Warning before promotion, then denial from the named binding |
| Positive case | Registry inspection, accepted reference and observed runtime status |
| Negative cases | Tag-only reference, wrong registry and disallowed init image each rejected for the expected reason |
| Controller | Deployment accepted and ReplicaSet FailedCreate recorded |
| Recovery | New Ready Pod and repeat denial of the old candidate |
| Limits | Record untested update routes, audit capture and signature checks separately |
| Cleanup | No retrying controllers left when the binding is removed |

For production, validate templates earlier in CI or through dedicated rules for each resource schema. For example, Deployments and Jobs use spec.template.spec while CronJobs use spec.jobTemplate.spec.template.spec. Keep Pod admission coverage for direct requests and mutations. Test a staged policy change against existing workloads, especially sidecars, debugging tools and replacement Pods.

## 11. Image security and software supply chain

### Immutable images

Use digest-pinned references in production deployments where feasible. Tags can be overwritten. Digests identify specific image content. A digest alone does not establish whether the artifact was built securely.

### Vulnerability scanning

Scan images in CI and registries for known vulnerabilities, apply severity and exploitability policies, and rescan deployed images as new advisories appear. Exceptions need owners, expiry dates and compensating controls.

### Signatures and attestations

Use image-signature verification and provenance attestations where supported. Tools and policy engines may integrate Sigstore/cosign, Notary or cloud-native signing services. Verify the signer identity, trust roots, digest binding and policy behavior. Do not accept any valid signature indiscriminately.

### Admission engines

Native VAP supports CEL validation. Kyverno and OPA Gatekeeper can provide richer policy ecosystems, with additional operational dependencies. Image-signature verification generally requires a dedicated verifier or suitable policy engine. The basic CEL example here only checks an image-reference string.

## 12. Production operational safeguards

- Introduce policies with audit/warn, impact inventory and canary namespaces.
- Use namespace scoping and explicit exclusions for system components.
- Validate direct Pods and workload-controller Pod templates.
- Cover all container categories, including init and ephemeral containers.
- Avoid broad policy exemptions and unrestricted registries.
- Pin approved images to digests and verify signatures/attestations where required.
- For external webhooks, monitor latency and availability and test failurePolicy behavior. Native VAP does not depend on a separate webhook service.
- Monitor API admission errors and controller `FailedCreate` events.
- Document emergency policy rollback with approval and compensating controls.
- Test Kubernetes version upgrades for CEL syntax and admission API compatibility.

## 13. Troubleshooting matrix

| Symptom | Likely cause | Investigation |
|---|---|---|
| Policy not found | API version/plugin unsupported | api-resources, server version |
| Policy exists but no denial | Binding selector mismatch | namespace labels, binding |
| CEL validation fails | Expression/type error | API validation response |
| Deployment accepted but no Pods | Pod CREATE denied | ReplicaSet events |
| ImagePullBackOff | Registry/auth/digest issue after admission | Pod events, registry |
| Webhook timeout | External admission service unavailable | Webhook health, failurePolicy |
| Unexpected exemption | Namespace/object selector or match rules | Policy/binding match |
| Approved image denied | Incorrect image string rule | Rendered manifest, policy expression |

## 14. Production incident runbook

1. Confirm affected cluster, namespace, workload, change window and user impact.
2. Capture API admission error, controller events and relevant policy/binding versions.
3. Determine whether failure is policy evaluation, scheduling, image pull or runtime.
4. Check namespace/object selectors and all applicable admission policies.
5. Compare the proposed image with approved registry, digest, signature and vulnerability policy.
6. Prefer correcting the workload manifest or image reference.
7. If a policy itself is faulty, use approved staged rollback or narrowly scoped exception with expiry and audit trail.
8. Validate Pods created and Ready, application SLIs recovered, and policy enforcement restored.
9. Record incident timeline, blast radius, corrective actions and CI prevention.

## 15. Cleanup

Save sanitized evidence outside the cluster. Retain only object names, review outcomes, versions, timings and redacted events. Deleting this disposable kind cluster removes every workload on it. Verify the local engine, single node and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch044)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 1 -or $nodes[0] -ne $node) {
    throw 'Unexpected cluster membership'
}
Invoke-Ch044Kubectl get nodes
$currentUid = Invoke-Ch044Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
$currentNs = Invoke-Ch044Kubectl get namespace ch044 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentNs -ne $nsUid) { throw 'Namespace identity changed' }
Invoke-Ch044Kubectl get pods -A
Invoke-Ch044Kubectl -n ch044 get 'deployments,replicasets,pods'
$liveBinding = Invoke-Ch044Kubectl get $bindingType $bindingName -o json | ConvertFrom-Json
$livePolicy = Invoke-Ch044Kubectl get $policyType $policyName -o json | ConvertFrom-Json
if (!$bindingUid -or !$policyUid -or $liveBinding.metadata.uid -ne $bindingUid -or
    $livePolicy.metadata.uid -ne $policyUid -or $liveBinding.spec.policyName -ne $policyName) {
    throw 'Review admission object identities'
}
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
Invoke-Ch044Kubectl -n ch044 delete deployment ch044-rollout --cascade=foreground --wait=true --timeout=180s
Invoke-Ch044Kubectl -n ch044 delete pod approved-image --timeout=120s
$remainingWork = @(Invoke-Ch044Kubectl -n ch044 get 'deployments,replicasets,pods' -o name)
if ($remainingWork.Count) { throw 'Check remaining workloads before unbinding' }
Invoke-Ch044Kubectl delete $bindingType $bindingName
Invoke-Ch044Kubectl delete $policyType $policyName
Invoke-Ch044Kubectl get $bindingType $bindingName --ignore-not-found -o name
Invoke-Ch044Kubectl get $policyType $policyName --ignore-not-found -o name
```

Expect no names from the final two queries. If a lab stopped early, reconcile the inventory against the objects actually created. Never delete a same-named policy of uncertain ownership. Delete only the verified disposable cluster.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch044-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch044 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch044') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 16. Acceptance checklist

- [ ] Admission request flow explained.
- [ ] VAP API availability verified.
- [ ] Cluster-scoped binding limited to the named lab namespace.
- [ ] Unapproved image rejected.
- [ ] Real digest obtained and validated without inventing a hash.
- [ ] Controller Pod-creation failure diagnosed.
- [ ] Warn tested before Deny and Deny verified after recovery.
- [ ] Image scanning and signature verification distinguished from string matching.
- [ ] Production incident runbook documented.
- [ ] Cluster-scoped lab policy safely removed.
- [ ] Runtime execution and independent review completed before marking Lab Validated.

**Status:** Draft. Live testing and independent technical review remain pending.

## 17. References

- [ValidatingAdmissionPolicy](https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/)
- [Admission Controllers](https://kubernetes.io/docs/reference/access-authn-authz/admission-controllers/)
- [Pod Security Admission](https://kubernetes.io/docs/concepts/security/pod-security-admission/)
- [Kubernetes Images](https://kubernetes.io/docs/concepts/containers/images/)
- [Namespace name label](https://kubernetes.io/docs/concepts/overview/working-with-objects/namespaces/)
- [Docker Buildx image inspection](https://docs.docker.com/reference/cli/docker/buildx/imagetools/inspect/)
- [Sigstore](https://docs.sigstore.dev/)
- [Kyverno](https://kyverno.io/docs/introduction/)
- [OPA Gatekeeper](https://open-policy-agent.github.io/gatekeeper/website/docs/)

---

[← Previous · 043](043-pod-security-standards-and-security-contexts.md) · [Chapter index](../README.md) · [Next · Chapter 045 — Kubernetes Security Hardening Project →](045-kubernetes-security-hardening-project.md)
