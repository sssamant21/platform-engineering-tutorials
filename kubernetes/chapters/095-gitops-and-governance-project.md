# Chapter 095 — GitOps and Governance Project

**Track:** Kubernetes Administration · **Part 19 — GitOps and Platform Automation (Final Capstone)**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** Platform engineers, Kubernetes administrators, SREs, security engineers, FinOps practitioners  
**Prerequisites:** Chapters 091–094; kubectl, Helm, Git, PowerShell; disposable staging cluster; Argo CD **or** Flux; Kyverno **or** Gatekeeper; a CNI that enforces NetworkPolicy; Prometheus-compatible monitoring and access to cost reports.

## Project objective

Build a reproducible, policy-governed, multi-tenant Kubernetes platform that reconciles approved Git changes, blocks unauthorized deployments, constrains resource consumption, measures tenant costs and supports a rehearsed incident rollback. This project combines GitOps, admission control, namespace governance and FinOps into a single acceptance exercise.

The acceptance decision requires evidence for both tenants. An approved change must converge, the expected control must block an invalid change, and a client must verify recovery. A successful render or a green controller alone cannot establish service health.

**Working paths.** Build and test files offline in sections 4 and 7–13. For a live run, use the platform team's approved bootstrap process and a separate application reconciliation path. All cluster commands below inspect existing resources or use server dry run. Workload probes execute read-only HTTP requests from a disposable client.

## 1. Architecture and trust boundaries

| Boundary | Platform decision | Evidence |
|---|---|---|
| Git | Separate application review from platform and policy approval | Protected paths, required reviews and immutable revision |
| Delivery | One reconciler owns each object | Destination, effective identity, rendered inventory and applied revision |
| Admission | Enforce tenant identity, workload security and budgets | Rule-specific response or controller event |
| Network | Permit only required traffic in each direction | DNS, ready endpoints, positive probes and blocked cross-tenant requests |
| Operations | Measure service quality and attribute shared spend | Timestamped client checks, SLOs and reconciled ledger |

Namespaces share the control plane, infrastructure and potentially node kernels. Reassess the threat model before placing mutually untrusted tenants in this design. A Deployment writer can choose labels, images, mounted volumes and service accounts. Review those indirect privileges separately from direct API permissions.

## 2. Safety rules and project scope

- Perform destructive or deny-all policy experiments **only in a disposable staging cluster**.
- Verify the endpoint, identity and namespace UIDs before each rollout, rollback and retirement.
- Keep platform controllers, CNI, DNS and admission webhooks outside tenant test namespaces.
- Do not give tenant users cluster-admin or unrestricted cluster-scoped GitOps permissions.
- Do not put cloud credentials, Git tokens, kubeconfigs or secrets in the repository.
- Do not uninstall admission controllers or delete shared namespaces during recovery.
- Use version-pinned, organization-approved controller charts/manifests with tested rollback procedures.
- Maintain an independent emergency access path, reviewed and audited.
- This document defines tests and expected results; it does **not** assert that any test was executed.

## 3. Deliverables and evidence

Keep sanitized evidence under a run ID with UTC timestamps. Record expected and observed results separately. Retain sensitive raw logs in restricted storage.

1. Git repository layout, branch protections and CODEOWNERS.
2. Namespace manifests and tenant ownership metadata.
3. Namespaced RBAC and workload identity mapping.
4. ResourceQuota, LimitRange and Pod Security Admission labels.
5. NetworkPolicy deny-by-default plus narrowly scoped allow rules.
6. Policy-as-code in audit and enforce modes, with negative tests.
7. GitOps reconciliation and drift-detection records.
8. Workload dashboards, alerts, SLO thresholds and billing attribution.
9. Incident simulation timeline, Git rollback and post-recovery validation.
10. Acceptance report with screenshots/log excerpts, reviewer, timestamps and unresolved risks.

## 4. Reference Git repository layout (Lab 01)

Create the following layout in a dedicated configuration repository. Each tenant uses an independent application directory. The example below uses plain YAML for platform-owned bootstrap files and Kustomize for applications.

| Path | Content | Reviewer |
|---|---|---|
| tenants/alpha/ and tenants/beta/ | namespace.yaml, controls.yaml, network.yaml | Platform and security |
| policies/ | ownership.yaml and staged action changes | Security |
| apps/alpha/ and apps/beta/ | workload.yaml and kustomization.yaml | Respective application team |
| clusters/staging/ | Controller configuration and approved source pins | Platform |
| tests/ | Positive and negative fixtures outside reconciled trees | Service and security owners |

Write the alpha files in sections 7, 9 and 11 first. Copy each into its corresponding beta path, replacing every lowercase `alpha` with `beta`, including label values. Keep the names server, client and web identical across namespaces. Use the single policy in section 10 for both. Never point an application controller at the repository root.

Protect CODEOWNERS itself and require reviews through branch rules. Test a proposed cross-team edit before granting access. Use read-only source credentials and keep evidence and negative fixtures out of all watched paths. Record application commit A, then pin it in a separately reviewed configuration change B.

## 5. Establish a safe baseline (Lab 02)

Use a dedicated trusted kubeconfig with TLS verification. Compare the API URL and expected principal with independent staging records. Keep the session fixed. Stop on errors or unexpected ownership. A denied inventory request leaves an evidence gap.

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$kube = Read-Host 'Absolute staging kubeconfig path'
$ctx = Read-Host 'Approved staging context'
$server = Read-Host 'Approved API URL'
$subject = Read-Host 'Approved Kubernetes username'
if (!(Test-Path -LiteralPath $kube -PathType Leaf) -or !$ctx -or !$subject -or $server -notlike 'https://*') { throw 'Check inputs' }
$alpha = 'ch095-alpha'
$beta = 'ch095-beta'
$tenants = @($alpha,$beta)
function Invoke-Ch095Kube {
    kubectl --kubeconfig $kube --context $ctx @args
    if ($LASTEXITCODE -ne 0) { throw 'kubectl failed' }
}
function Confirm-Ch095Target {
    $view = Invoke-Ch095Kube config view --minify -o json | ConvertFrom-Json
    $remote = $view.clusters[0].cluster
    if ($remote.'insecure-skip-tls-verify') { throw 'TLS certificate verification is disabled' }
    $url = $remote.server
    if ($url -cne $server) { throw 'Wrong endpoint' }
    $identity = Invoke-Ch095Kube auth whoami -o 'jsonpath={.status.userInfo.username}'
    if ($identity -cne $subject) { throw 'Wrong subject' }
}
Confirm-Ch095Target
Invoke-Ch095Kube version
Invoke-Ch095Kube get nodes -o wide
Invoke-Ch095Kube get namespaces '--show-labels'
Invoke-Ch095Kube get 'networkpolicies,resourcequotas' -A
Invoke-Ch095Kube get 'validatingwebhookconfigurations,mutatingwebhookconfigurations'
$apis = Invoke-Ch095Kube api-resources -o name
```

Reserve both names only if unused. Verify Linux IPv4 scheduling, CNI enforcement, DNS mode, controller versions, quota headroom, billing scope and emergency access. Agree on section 18 thresholds before introducing workloads. No baseline traffic means no baseline latency measurement.

## 6. Bootstrap GitOps safely (Lab 03)

Choose one existing controller using [Chapter 091](091-gitops-with-argo-cd-and-flux.md). First configure the platform path. Hold application reconciliation until namespaces, identities, quota, network policies and admission checks are ready. Do not reuse ch091 names or its demo path.

| Path | Scope for each tenant | Verification |
|---|---|---|
| Argo CD | Separate restricted AppProject and Application per tenant. Permit the exact repository and destination, namespaced Deployment and Service only, no cluster resources. | Compare the pinned SHA with successful sync history, current comparison revision, health and diff. Manual sync requires explicit approval. |
| Flux | Separate GitRepository and Kustomization per tenant. Set the exact path, target namespace, wait and an impersonated reconciler ServiceAccount with scoped permissions. | Compare source artifact, last applied revision, current observed generation, Ready and suspend state. |

For alpha the path is `apps/alpha` and the destination is `ch095-alpha`. Use the corresponding beta pair. Project restrictions do not constrain arbitrary directories within a trusted repository by themselves. Protect controller definitions and reject rendered objects outside the expected namespace. Keep pruning off until inventory review. Flux can apply changes with pruning disabled.

```powershell
Confirm-Ch095Target
$engine = Read-Host 'Selected owner (argo or flux)'
if ($engine -eq 'argo') {
    Invoke-Ch095Kube get applications.argoproj.io -A
    Invoke-Ch095Kube get appprojects.argoproj.io -A
} elseif ($engine -eq 'flux') {
    Invoke-Ch095Kube get gitrepositories.source.toolkit.fluxcd.io -A
    Invoke-Ch095Kube get kustomizations.kustomize.toolkit.fluxcd.io -A
} else { throw 'Unknown owner' }
```

Confirm the selected APIs and controller health separately. Inventory alone cannot prove reconciliation.

## 7. Create tenant boundaries (Lab 04)

Save `tenants/alpha/namespace.yaml`. Replace the illustrative PSA minor with the reviewed supported version. Use an empty namespace and keep existing stricter protections intact.

```yaml
apiVersion: v1
kind: Namespace
metadata:
  name: ch095-alpha
  labels:
    platform.example.com/team: alpha
    platform.example.com/cost-center: cc-alpha
    platform.example.com/environment: staging
    pod-security.kubernetes.io/warn: restricted
    pod-security.kubernetes.io/warn-version: v1.34
    pod-security.kubernetes.io/audit: restricted
    pod-security.kubernetes.io/audit-version: v1.34
```

Save `tenants/alpha/controls.yaml`. The viewer is an authorization test subject. Bind the actual GitOps writer separately through the platform path. Never share writer credentials with either runtime account.

```yaml
apiVersion: v1
kind: ServiceAccount
metadata: {name: server, namespace: ch095-alpha}
automountServiceAccountToken: false
---
apiVersion: v1
kind: ServiceAccount
metadata: {name: client, namespace: ch095-alpha}
automountServiceAccountToken: false
---
apiVersion: v1
kind: ServiceAccount
metadata: {name: viewer, namespace: ch095-alpha}
automountServiceAccountToken: false
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata: {name: workload-reader, namespace: ch095-alpha}
rules:
  - apiGroups: ["apps"]
    resources: ["deployments"]
    verbs: ["get", "list", "watch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata: {name: viewer, namespace: ch095-alpha}
subjects:
  - {kind: ServiceAccount, name: viewer, namespace: ch095-alpha}
roleRef: {apiGroup: rbac.authorization.k8s.io, kind: Role, name: workload-reader}
---
apiVersion: v1
kind: ResourceQuota
metadata:
  name: alpha-budget
  namespace: ch095-alpha
spec:
  hard:
    requests.cpu: "2"
    requests.memory: 4Gi
    limits.cpu: "4"
    limits.memory: 8Gi
    pods: "10"
    services: "5"
    persistentvolumeclaims: "4"
---
apiVersion: v1
kind: LimitRange
metadata:
  name: alpha-container-limits
  namespace: ch095-alpha
spec:
  limits:
  - type: Container
    defaultRequest:
      cpu: 100m
      memory: 128Mi
    default:
      cpu: 500m
      memory: 512Mi
    min:
      cpu: 25m
      memory: 32Mi
    max:
      cpu: "2"
      memory: 2Gi
```

Reconcile namespaces first, then controls. Match the live objects to the approved bootstrap inventory before recording their UIDs. Use [Chapter 093](093-multi-tenancy-and-namespace-governance.md) for group impersonation requirements. Do not request credentials for the viewer.

```powershell
Confirm-Ch095Target
$nsIds = @{}
foreach ($ns in $tenants) {
    $nsIds[$ns] = Invoke-Ch095Kube get namespace $ns -o 'jsonpath={.metadata.uid}'
    Invoke-Ch095Kube -n $ns get 'roles,rolebindings,serviceaccounts,resourcequotas,limitranges'
}
function Confirm-Ch095Lab {
    Confirm-Ch095Target
    foreach ($tenant in $tenants) {
        $live = Invoke-Ch095Kube get namespace $tenant -o 'jsonpath={.metadata.uid}'
        if (!$live -or $live -cne $nsIds[$tenant]) { throw 'Namespace changed' }
    }
}
function Test-Ch095Access($ns,$verb,$resource,$expected) {
    Confirm-Ch095Lab
    $who = @('--as=system:serviceaccount:ch095-alpha:viewer',
        '--as-group=system:serviceaccounts','--as-group=system:serviceaccounts:ch095-alpha',
        '--as-group=system:authenticated')
    $answer = kubectl --kubeconfig $kube --context $ctx auth can-i $verb $resource -n $ns @who
    $code = $LASTEXITCODE
    if (@($answer).Count -ne 1) { throw 'No authorization decision' }
    if ($code -eq 0 -and $answer -ceq 'yes') { $result = 'yes' }
    elseif ($code -eq 1 -and $answer -cmatch '^no( - .+)?$') { $result = 'no' }
    else { throw 'Check access review and impersonation permissions' }
    if ($result -cne $expected) { throw 'Unexpected permission' }
    "$ns $verb $resource $result"
}
Test-Ch095Access $alpha get deployments.apps yes
Test-Ch095Access $alpha list deployments.apps yes
Test-Ch095Access $alpha watch deployments.apps yes
Test-Ch095Access $beta get deployments.apps no
Test-Ch095Access $alpha create deployments.apps no
Test-Ch095Access $alpha get secrets no
```

Repeat with beta as the subject and the namespaces reversed. Test the real delivery identity separately for permitted writes in its own namespace and denied cross-tenant writes. Record unavailable impersonation as Not run.

## 8. Enforce baseline workload security (Lab 05)

Test the Pod template from section 11 through server dry run before releasing application sync. Extract the rendered server Deployment's spec.template into a v1 Pod with metadata.name set to probe and the correct namespace. Preserve its labels and Pod spec. Store the alpha fixture as `tests/valid.yaml`. Create `tests/psa.yaml` by changing only allowPrivilegeEscalation to true. Never persist the negative fixture.

```powershell
Confirm-Ch095Lab
Invoke-Ch095Kube -n $alpha create '--dry-run=server' -f '.\tests\valid.yaml'
```

Preview the negative copy using the same command. Check warnings and API audit annotations separately. Existing controls can already deny it. After remediation add `pod-security.kubernetes.io/enforce: restricted` and `pod-security.kubernetes.io/enforce-version: v1.34` to both namespace label maps in Git, using the same approved minor as warn and audit. After convergence require the valid Pod to pass and the negative Pod to fail specifically for restricted PSA. Controller admission and child Pod admission are separate decisions.

## 9. Network isolation and allowed dependencies (Lab 06)

Save `tenants/alpha/network.yaml` and prepare its beta counterpart. This example assumes a Pod-backed DNS resolver with the shown labels. Verify actual DNS endpoints, resolver IP and CNI translation. Adapt for NodeLocal DNSCache or managed DNS before rollout. Both tenant namespaces are isolated here.

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: default-deny
  namespace: ch095-alpha
spec:
  podSelector: {}
  policyTypes: ["Ingress", "Egress"]
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: client-egress
  namespace: ch095-alpha
spec:
  podSelector:
    matchLabels: {app: client}
  policyTypes: [Egress]
  egress:
    - to:
        - podSelector:
            matchLabels: {app: server}
      ports:
        - {protocol: TCP, port: 8080}
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: server-ingress
  namespace: ch095-alpha
spec:
  podSelector:
    matchLabels: {app: server}
  policyTypes: [Ingress]
  ingress:
    - from:
        - podSelector:
            matchLabels: {app: client}
      ports:
        - {protocol: TCP, port: 8080}
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-dns
  namespace: ch095-alpha
spec:
  podSelector:
    matchLabels: {app: client}
  policyTypes: ["Egress"]
  egress:
  - to:
    - namespaceSelector:
        matchLabels:
          kubernetes.io/metadata.name: kube-system
      podSelector:
        matchLabels:
          k8s-app: kube-dns
    ports:
    - protocol: UDP
      port: 53
    - protocol: TCP
      port: 53
```

Reconcile policies before deploying either application. Both source egress and destination ingress must permit each new connection. Same-namespace Pod selectors exclude the identically labeled peer in the other tenant. The two selectors within the DNS peer must both match. Standard allows are additive, so inspect other policies and platform exceptions. Use fresh connections after convergence and run the probes in section 11. Protect the app labels from unauthorized impersonation.

## 10. Policy as code: audit then enforce (Lab 07)

Use [Chapter 092](092-policy-as-code-with-kyverno-and-gatekeeper.md) for the staged rollout. Its policy-lab scope does not match these tenants. The worked path uses Kyverno. Save `policies/ownership.yaml` and replace the reserved example repository with the approved mirror in both policy and workload files. Use a tested, nonzero image digest before any live test.

```yaml
apiVersion: policies.kyverno.io/v1
kind: ValidatingPolicy
metadata:
  name: ch095-tenant-contract
spec:
  validationActions: [Audit]
  matchConstraints:
    resourceRules:
      - apiGroups: [""]
        apiVersions: ["v1"]
        operations: ["CREATE", "UPDATE"]
        resources: ["pods"]
  matchConditions:
    - name: tenants
      expression: "object.metadata.namespace in ['ch095-alpha', 'ch095-beta']"
  validations:
    - message: "Team must match tenant"
      expression: >-
        has(object.metadata.labels) && 'platform.example.com/team' in object.metadata.labels &&
        'ch095-' + object.metadata.labels['platform.example.com/team'] == object.metadata.namespace
    - message: "Cost center must match tenant"
      expression: >-
        has(object.metadata.labels) && 'platform.example.com/cost-center' in object.metadata.labels &&
        object.metadata.labels['platform.example.com/cost-center'] == (object.metadata.namespace == 'ch095-alpha' ? 'cc-alpha' : 'cc-beta')
    - message: "Use the approved repository and SHA-256 digest"
      expression: >-
        object.spec.containers.all(c, !c.image.endsWith('@sha256:' + '0000000000000000000000000000000000000000000000000000000000000000') && c.image.matches('^registry[.]example[.]com/lab/busybox@sha256:[0-9a-f]{64}$'))
    - message: "Set CPU and memory requests and limits"
      expression: >-
        object.spec.containers.all(c, has(c.resources) && has(c.resources.requests) &&
        has(c.resources.limits) && 'cpu' in c.resources.requests && 'memory' in c.resources.requests &&
        'cpu' in c.resources.limits && 'memory' in c.resources.limits)
```

This rule covers regular containers on the main Pod endpoint. Extend tests for init containers, ephemeral subresources, authorized service accounts and signature verification before wider use. The all-zero rendering placeholder is rejected. A syntactically valid digest can still be unavailable or untrusted. LimitRange may supply missing values before validation. Check the source in CI if authors must specify them explicitly. Use restricted PSA for the security checks.

Run `kyverno apply policies/ownership.yaml --resource tests/valid.yaml` and each negative variant in section 15. For a Gatekeeper installation instead, adapt the versioned template from Chapter 092 to these same checks and both namespaces. Require matching Gator outcomes before selecting that path. Do not run both against the demo.

Review fresh audit results on a safe, persisted scheduling-gated fixture under the approved Chapter 092 procedure. Capture evidence before removing the fixture. Change only the action to Deny through review and repeat the previews. Confirm controller health, exclusions and failure behavior. Track exceptions by exact identity, owner, expiry and compensating control.

## 11. Deploy tenant workloads (Lab 08)

Save `apps/alpha/workload.yaml`. Use a Linux BusyBox build with httpd, wget, timeout, nslookup, sleep and a writable /tmp. The client is a disposable test workload. The server returns its namespace to reveal routing mistakes.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata: {name: server}
spec:
  replicas: 2
  selector:
    matchLabels: {app: server}
  template:
    metadata:
      labels: {app: server}
    spec:
      serviceAccountName: server
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: check
          image: registry.example.com/lab/busybox:fixture
          command: ["sh", "-ec", "mkdir -p /tmp/site && echo $TENANT > /tmp/site/index.html && exec httpd -f -p 8080 -h /tmp/site"]
          securityContext:
            allowPrivilegeEscalation: false
            capabilities: {drop: ["ALL"]}
          resources:
            requests: {cpu: 100m, memory: 128Mi}
            limits: {cpu: 250m, memory: 256Mi}
          env:
            - name: TENANT
              valueFrom:
                fieldRef: {fieldPath: metadata.namespace}
          ports: [{containerPort: 8080}]
          readinessProbe:
            httpGet: {path: /, port: 8080}
          livenessProbe:
            httpGet: {path: /, port: 8080}
            initialDelaySeconds: 10
---
apiVersion: apps/v1
kind: Deployment
metadata: {name: client}
spec:
  replicas: 1
  selector:
    matchLabels: {app: client}
  template:
    metadata:
      labels: {app: client}
    spec:
      serviceAccountName: client
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: check
          image: registry.example.com/lab/busybox:fixture
          command: ["sleep", "3600"]
          securityContext:
            allowPrivilegeEscalation: false
            capabilities: {drop: ["ALL"]}
          resources:
            requests: {cpu: 100m, memory: 128Mi}
            limits: {cpu: 250m, memory: 256Mi}
---
apiVersion: v1
kind: Service
metadata: {name: web}
spec:
  type: ClusterIP
  selector: {app: server}
  ports: [{port: 80, targetPort: 8080}]
```

Save `apps/alpha/kustomization.yaml`. The zero digest is for offline rendering only. Block promotion if a placeholder remains. The label transformer populates Pod templates without modifying immutable selectors.

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
namespace: ch095-alpha
resources: [workload.yaml]
labels:
  - pairs:
      platform.example.com/team: alpha
      platform.example.com/cost-center: cc-alpha
    includeTemplates: true
    includeSelectors: false
images:
  - name: registry.example.com/lab/busybox
    digest: sha256:0000000000000000000000000000000000000000000000000000000000000000
```

```powershell
foreach ($team in @('alpha','beta')) {
    kubectl kustomize "./apps/$team"
    if ($LASTEXITCODE -ne 0) { throw 'Render failed' }
}
```

Require exactly two Deployments and one ClusterIP Service per application. Check namespace, Pod labels, service accounts, digest and selectors. After the preceding gates pass, release the approved pins through the selected controller. Run the following in the verified session.

```powershell
Confirm-Ch095Lab
function Get-Ch095Servers($ns) {
    Confirm-Ch095Lab
    $pods = Invoke-Ch095Kube -n $ns get pods -l 'app=server' -o json | ConvertFrom-Json
    $found = foreach ($pod in $pods.items) {
        $ready = @($pod.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' })
        if ($pod.metadata.deletionTimestamp -or !$pod.metadata.uid -or $ready.Count -ne 1 -or
            $pod.status.podIP -notmatch '^[0-9.]+$') { throw 'Require stable Ready IPv4 fixtures' }
        "$($pod.metadata.uid)@$($pod.status.podIP)"
    }
    if (@($found).Count -ne 2 -or @($pods.items.status.podIP | Sort-Object -Unique).Count -ne 2) {
        throw 'Expected two distinct ready server IPs'
    }
    $found | Sort-Object
}
function Get-Ch095Client($ns) {
    Confirm-Ch095Lab
    $list = Invoke-Ch095Kube -n $ns get pods -l 'app=client' -o json | ConvertFrom-Json
    if ($list.items.Count -ne 1) { throw 'Require exactly one client' }
    $pod = $list.items[0]
    $check = @($pod.status.containerStatuses | Where-Object name -eq check)
    if (!$pod.metadata.uid -or $pod.metadata.deletionTimestamp -or $pod.spec.serviceAccountName -cne 'client' -or
        $check.Count -ne 1 -or !$check[0].ready -or $check[0].restartCount -ne 0 -or
        @($pod.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' }).Count -ne 1) {
        throw 'Client unavailable or restarted'
    }
    return $pod
}
$clients = @{}
$servers = @{}
foreach ($ns in $tenants) {
    foreach ($app in @('server','client')) {
        Invoke-Ch095Kube -n $ns rollout status "deployment/$app" '--timeout=180s'
    }
    Invoke-Ch095Kube -n $ns get endpointslices -l 'kubernetes.io/service-name=web' -o wide
    $clients[$ns] = Get-Ch095Client $ns
    $servers[$ns] = @(Get-Ch095Servers $ns)
}
foreach ($stage in @('before','cross','after')) {
    foreach ($from in $tenants) {
        $to = $from
        if ($stage -eq 'cross') {
            $to = if ($from -eq $alpha) { $beta } else { $alpha }
        }
        $client = Get-Ch095Client $from
        if ($client.metadata.uid -cne $clients[$from].metadata.uid) { throw 'Client replaced' }
        $clientName = $client.metadata.name
        $current = @(Get-Ch095Servers $to)
        if (Compare-Object $servers[$to] $current) { throw 'Backend changed. Repeat the controls.' }
        $urls = @($current | ForEach-Object { "http://$(($_ -split '@')[1]):8080/" })
        if ($stage -ne 'cross') {
            Invoke-Ch095Kube -n $from exec $clientName -c check '--' timeout 8 nslookup web
            $urls += 'http://web:80/'
        }
        foreach ($url in $urls) {
            $reply = kubectl --kubeconfig $kube --context $ctx -n $from exec $clientName -c check '--' wget -T 4 -qO- $url
            $code = $LASTEXITCODE
            if ((Get-Ch095Client $from).metadata.uid -cne $client.metadata.uid -or
                (Compare-Object $servers[$to] @(Get-Ch095Servers $to))) { throw 'Repeat the controls' }
            if ($stage -eq 'cross') {
                if ($code -eq 0) { throw 'Cross-tenant path open' }
                "$from to $url returned $code. Require independent evidence of policy denial."
            } elseif ($code -ne 0 -or @($reply).Count -ne 1 -or $reply -cne $from) { throw 'Local control failed' }
        }
    }
}
```

Require two distinct ready server addresses per tenant on port 8080. Verify each sampled IP still belongs to a ready server. Repeat both local controls after the cross-tenant tests. A failed exec, stale IP or broken HTTP listener is inconclusive. Require CNI or equivalent path evidence for denials. This IPv4 loop checks both servers. Confirm the client Pod stayed healthy and unchanged throughout the run.

## 12. Resource budgets and scheduling (Lab 09)

Verify the budgets already reconciled in section 7. With no injected containers or overhead, each tenant has two servers and one client. Each Pod requests 100m CPU and 128Mi memory and limits consumption to 250m and 256Mi. Three Pods request 300m and 384Mi in total. A fourth during a rollout brings requests to 400m and 512Mi. Check additional terminating Pods and actual surge settings before budgeting.

```powershell
Confirm-Ch095Lab
foreach ($ns in $tenants) {
    Invoke-Ch095Kube -n $ns describe resourcequota
    Invoke-Ch095Kube -n $ns describe limitrange
    if ($apis -contains 'pods.metrics.k8s.io') {
        Invoke-Ch095Kube -n $ns top pods '--containers'
    }
}
```

After quota usage settles at 300m, copy the compliant alpha Pod fixture. Set CPU request and limit to 1700m for the positive server dry run, then 1800m for the negative one. Both meet the 2-core per-container maximum. Totals are 2000m and 2100m against the 2-core request quota. Expect only the latter to fail for requests.cpu. Recalculate from live usage if it differs. A dry run does not establish scheduling feasibility. Check the actual rollout, node allocatable resources, DaemonSets and placement under node failure.

## 13. Cost allocation and guardrails (Lab 10)

Follow [Chapter 094](094-kubernetes-cost-management-and-finops.md). Use matching UTC windows, currency and export scope. Reconcile billed charges to the invoice, then document the effective cost basis including amortization. Declare how requests, usage, idle capacity, discounts and shared services are handled.

**Synthetic check.** Assume USD 1,000 effective cost, including USD 700 compute. Reserve USD 100 of that compute as idle. If the identical tenant requests persist for equal durations on equivalent capacity, each receives USD 300 of active compute. Direct storage costs are USD 80 for alpha and USD 40 for beta. Keep USD 150 of platform costs and USD 30 of unidentified transfer separate.

```powershell
$compute = 700
$idle = 100
$activeShare = ($compute - $idle) / 2
$alphaCost = $activeShare + 80
$betaCost = $activeShare + 40
$total = $alphaCost + $betaCost + $idle + 150 + 30
if ($total -ne 1000) { throw 'Reconcile the allocation' }
[pscustomobject]@{Alpha=$alphaCost; Beta=$betaCost; Idle=$idle; Shared=150; Unassigned=30; Total=$total}
```

Expect USD 380 for alpha and USD 340 for beta. The storage lines illustrate separate provider charges. The HTTP fixtures create no PVCs. Reconcile actual node-hours, storage, transfer, observability and idle costs from the export. Report unmatched charges and budget variance. Lower requests alone do not demonstrate savings.

## 14. Drift detection and change promotion (Lab 11)

Use a benign field already declared and tracked by the controller, such as the client Deployment replica count. Confirm no HPA owns the field, quota headroom is sufficient and the operator has a rollback path. During an approved staging drill temporarily change one client replica to two through the authorized operator. Otherwise evaluate this as a tabletop.

| Controller state | What to verify |
|---|---|
| Argo CD manual sync | OutOfSync after refresh, followed by a reviewed sync to the approved revision |
| Argo CD with automated self-healing | Drift detected and the managed field restored according to policy |
| Active Flux Kustomization | Correction of managed fields on reconciliation even when pruning is disabled |
| Suspended reconciliation | Last status can be stale. Obtain approval to resume before expecting correction. |

Capture live replica count, detection time, applied SHA and restored count. Separately promote an approved Git change through a new application commit and controller pin. Verify persistence across another interval and return to one client before quota or traffic checks.

## 15. Security incident simulation (Lab 12)

Run each fixture independently. Start from the admitted alpha server Pod preview in section 8. Keep the namespace, all unrelated fields and the assigned service account unchanged.

| Change | Expected evidence |
|---|---|
| Remove platform.example.com/team | Team rule violation |
| Replace cost center with cc-other | Cost center rule violation |
| Append .other to the registry host | Registry rule violation |
| Remove CPU request | Offline resource rule violation. Admission defaulting may fill the field before live validation. |
| Set allowPrivilegeEscalation to true | Restricted PSA denial after enforcement |
| Alpha viewer requests beta Deployment access | Authorization decision of no before any admission evaluation |

```powershell
Confirm-Ch095Lab
foreach ($file in @('team','cost','registry','psa')) {
    kubectl --kubeconfig $kube --context $ctx -n $alpha create '--dry-run=server' -f "./tests/$file.yaml"
    $code = $LASTEXITCODE
    if ($code -eq 0) { throw "Unexpected admission of $file" }
    "$file returned $code. Verify the exact rejection."
}
```

Check the policy name and reason in each response. Invalid YAML, missing permissions, an unavailable webhook or an existing probe name is inconclusive. Repeat the valid control and run the beta equivalents. Keep actual audit identifiers and timestamps with the incident record. Fix the manifest or its owner mapping without relaxing unrelated controls.

## 16. Cost and capacity regression simulation (Lab 13)

Model an accidental change from two server replicas to twenty while one client remains. The desired total is 21 Pods requesting 2100m CPU and 2688Mi memory per affected tenant. This crosses both the 10-Pod quota and the 2-core request quota. During incremental creation the Pod count may bind first. A Deployment may be persisted with fewer replicas running and FailedCreate events on its ReplicaSet.

Reject the change in CI using the rendered replica counts. Do not scale live capacity for this simulation. Use the single-Pod server previews from section 12 to isolate the CPU boundary. Document the rejected revision, which limit binds first, the previous pin and the expected recovery. Record any actual spend impact only after checking billable capacity.

## 17. GitOps failure and recovery drill (Lab 14)

Use an isolated preview of alpha with no customer traffic, a verified recovery owner and an approved test window. If an isolated live path is unavailable, render the fault offline only. Keep beta as the unaffected control. Never weaken the production branch checks.

1. Capture the healthy client response, ready server addresses, Service selector, current application SHA and controller pin.
2. In the test revision change only the alpha Service selector from app=server to app=absent. The Deployment selector and Pod labels must stay unchanged. CI should flag the empty match. For an authorized live exercise use only a separate disposable test path.
3. Record the first failed client request and the alert receipt. A successful sync and Ready Deployment can coexist with zero matching endpoints.
4. Compare the Service selector with Pod labels and all EndpointSlices. Check direct Pod IP access separately. Expect the direct path and beta Service to remain healthy.
5. Restore the previous approved pin through its owning configuration and reconcile. A branch revert cannot change an unchanged pin. Check for partial application and review the reverse diff.
6. Require two ready addresses, the expected alpha body, both beta controls, continued cross-tenant isolation and stable service indicators.

```powershell
Confirm-Ch095Lab
Invoke-Ch095Kube -n $alpha get service/web -o 'jsonpath={.spec.selector}'
Invoke-Ch095Kube -n $alpha get pods -l 'app=server' -o wide
Invoke-Ch095Kube -n $alpha get endpointslices -l 'kubernetes.io/service-name=web' -o yaml
Invoke-Ch095Kube -n $alpha get events '--sort-by=.metadata.creationTimestamp'
Invoke-Ch095Kube -n $alpha rollout status deployment/server '--timeout=180s'
```

If reconciliation is unavailable use the approved emergency path, preserve the decision record and reconcile the source before restoring automation. Measure detection and confirmed recovery from first impact. Do not claim alert delivery from a rendered mismatch.

## 18. Observability and reliability acceptance (Lab 15)

Create a dashboard with GitOps reconciliation failures, admission denials, tenant CPU/memory usage, quota consumption, pending Pods, restarts, network-denied traffic where supported, application availability and cost variance.

**Illustrative drill gates.** Agree on detection within five minutes and verified restoration within fifteen minutes, including a five-minute stable window. Probe both tenants every ten seconds. Require all 30 expected successful probes per tenant during stabilization and no unexpected cross-tenant success. A missing sample counts as an evidence gap. For impact at 10:00 UTC, alert at 10:03 and stable recovery from 10:08 through 10:13, detection takes three minutes and confirmed recovery thirteen. Report the intentional fault interval separately in the timeline and retain it in the overall test results.

Establish numeric SLO thresholds **before** the test. Record baseline and post-change p95 latency, errors, recovery duration and any customer impact. Do not claim that an alert works unless a controlled trigger was observed and the notification path verified.

## 19. Final review and acceptance report (Lab 16)

| Control | Positive test | Negative test | Evidence |
|---|---|---|---|
| GitOps reconciliation | Approved commit deploys | Drift corrected/detected | Revision, sync events |
| RBAC | Alpha viewer reads own Deployment | Alpha viewer denied in beta | `auth can-i`, API response |
| Pod Security | Restricted-compliant Pod admitted | Privilege escalation rejected | Events, policy labels |
| NetworkPolicy | Approved service/DNS reachable | Cross-tenant path blocked | Client probes, CNI evidence |
| Admission policy | Approved manifest admitted | Missing labels/unsafe image denied | Admission error, policy |
| Resource governance | Valid workload schedules | Excess request denied | Quota and events |
| Cost attribution | Tenant allocation reconciles | Idle/shared not double-counted | Billing comparison |
| Reliability | Health and SLO within target | Bad config detected and reverted | Timeline, metrics |

Record Pass, Fail or Not run per lab with the UTC window, approver, revision, expected result, actual result and sanitized evidence. Missing live evidence keeps the project open.

### Exit criteria

- [ ] All 16 labs executed in an authorized disposable staging environment.
- [ ] GitOps scope, permissions and branch protections reviewed.
- [ ] Two tenants created with owner/cost labels and least-privilege access.
- [ ] Both allowed and denied RBAC/network/admission tests passed.
- [ ] Quotas and Pod Security controls verified.
- [ ] Cost allocation reconciled to provider billing within a documented tolerance.
- [ ] Recovery drill completed with measured detection and recovery times.
- [ ] Application SLOs and minimum redundancy preserved.
- [ ] Evidence linked to immutable Git revisions and dated results.
- [ ] Independent reviewer signs off on findings and remaining risks.

A published draft is **not** a completed or lab-validated project. Track content review separately from runtime qualification.

## 20. Cleanup and rollback

Record the controller owner, parent automation, resource UIDs, data dependencies and finalizers. Stop on ownership changes or unexpected objects. Preserve evidence and restore the healthy revision before retirement.

```powershell
Confirm-Ch095Lab
foreach ($ns in $tenants) {
    Invoke-Ch095Kube -n $ns get 'deployments,replicasets,pods,services,pvc,networkpolicies,roles,rolebindings,serviceaccounts'
    Invoke-Ch095Kube -n $ns get 'resourcequotas,limitranges'
}
Invoke-Ch095Kube api-resources '--namespaced=true' '--verbs=list' -o name
```

This inventory is partial. Check applicable custom resources, external dependencies and access gaps. Revoke tenant writes, retire clients and application resources through the approved owner, then release tenant controls only after workloads are absent. Removing files with pruning disabled may leave live objects. Review the Argo CD resources finalizer or Flux deletionPolicy before retiring reconciliation objects. Prevent parent automation from recreating children.

Keep shared admission engines, policies used by other workloads and infrastructure intact. The namespace owner handles final retirement after inventory, UID and retention checks. Recheck residual disks, load balancers, snapshots and billable resources with their owners.

## 21. Capstone reflection and production handoff

Hand over the architecture decision, owners, source pins, tenant contracts, exceptions and expiry dates, SLOs, billing assumptions, last verified rollback and open risks. Assign each gap an owner and review date. Production adoption requires separate capacity, security and recovery approval.

### References

- [Argo CD automated sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Argo CD deletion behavior](https://argo-cd.readthedocs.io/en/stable/user-guide/app_deletion/)
- [Flux Kustomization](https://fluxcd.io/flux/components/kustomize/kustomizations/)
- [Kyverno ValidatingPolicy](https://kyverno.io/docs/policy-types/validating-policy/)
- [Gatekeeper constraints](https://open-policy-agent.github.io/gatekeeper/website/docs/howto/)
- [NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [RBAC good practices](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)
- [ResourceQuota](https://kubernetes.io/docs/concepts/policy/resource-quotas/)
- [Pod Security Admission](https://kubernetes.io/docs/concepts/security/pod-security-admission/)
- [Kustomize](https://kubernetes.io/docs/tasks/manage-kubernetes-objects/kustomization/)
- [OpenCost specification](https://opencost.io/docs/specification/)
- [Kubernetes Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)

**Part 19 milestone.** Chapters 091–095 have received a first content review. Runtime validation and independent technical review remain pending.

---

[← Previous · 094](094-kubernetes-cost-management-and-finops.md) · [Chapter index](../README.md) · [Next · Chapter 096 — CRDs, Operators and Custom Controllers →](096-crds-operators-and-custom-controllers.md)
