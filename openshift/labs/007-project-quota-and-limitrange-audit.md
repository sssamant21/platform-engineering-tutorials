# Lab 007 — Project Quota, LimitRange and Tenant Governance Audit

**Mode:** Read-only by default · **Target:** Authorized OCP 4.x project · **Runtime status:** Not executed

## Preflight

Before any API-bearing query, complete the [local context, endpoint and identity gate](016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap. Identify an authorized project and record the OCP version. Never store tokens, kubeconfig or Secrets as lab evidence.

Run commands individually after confirming the approved API endpoint, current identity and target against inventory. For each read, require `oc auth can-i` exit 0 and exact `yes`: `list` for collections, `get resource/name` for named objects, and independent checks for extra namespaces or subresources. `describe` may attempt additional related-object/event reads. A denial, missing API or inconclusive check is an evidence gap; skip that operation. See [Chapter 001 authorization pattern](../chapters/001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

## Tasks

1. Obtain the authorized isolated project from independent inventory; if no lab is available, complete the admission scenario as tabletop only. Verify the target using preflight above.
2. Run only the project-specific permission/read pairs below. Record optional cluster-scoped namespace read, quota, LimitRange and policy observations.
3. Compare namespace quota enforced Hard/Used with desired limits and approved workload requests. Calculate remaining headroom in like units; record scopes/selector applicability, missing values or stale evidence.
4. Check whether the project has an applicable shared quota. Request authorized aggregate headroom from the platform owner when required; do not collect other projects' usage or selector details.
5. Record policy inventory and applicable owner review; **do not claim tenant isolation** from names/policy types alone.
6. Use the chapter's illustrative YAML to reason about whether a two-container pod with per-container requests of 1 CPU and 2Gi memory would fit the quota and LimitRange. It exceeds the example LimitRange's 1Gi memory maximum per container, so admission should fail regardless of quota headroom.
7. Explain why a ResourceQuota with no matching LimitRange can lead to admission failures for pods missing resource requests/limits when quota tracks those resources.

## Selected-field evidence pairs

Use the same independently approved project in every namespaced pair. Each pair below is manual: execute the permission check first, and run its read only on exact `yes` and process exit 0. Stop on failure or scope mismatch and record any omitted check. Namespace objects are cluster-scoped; project ResourceQuota, LimitRange, NetworkPolicy and the AppliedClusterResourceQuota projection use the approved namespace.

```sh
oc auth can-i get namespaces/example-project
oc get namespaces example-project -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,PHASE:.status.phase'

oc auth can-i list resourcequotas -n example-project
oc get resourcequotas -n example-project -o 'custom-columns=NAME:.metadata.name,DESIRED:.spec.hard,HARD:.status.hard,USED:.status.used,SCOPES:.spec.scopes[*],SCOPE_NAMES:.spec.scopeSelector.matchExpressions[*].scopeName'

oc auth can-i list limitranges -n example-project
oc get limitranges -n example-project -o 'jsonpath={range .items[*]}{.metadata.name}{"\n"}{range .spec.limits[*]}{.type}{" min="}{.min}{" max="}{.max}{" default="}{.default}{" defaultRequest="}{.defaultRequest}{" ratio="}{.maxLimitRequestRatio}{"\n"}{end}{end}'

oc auth can-i list networkpolicies.networking.k8s.io -n example-project
oc get networkpolicies.networking.k8s.io -n example-project -o 'custom-columns=NAME:.metadata.name,TYPES:.spec.policyTypes[*]'

oc auth can-i list appliedclusterresourcequotas.quota.openshift.io -n example-project
oc get appliedclusterresourcequotas.quota.openshift.io -n example-project -o 'custom-columns=NAME:.metadata.name'
```

The quota projection includes quantity maps but not selector values or full metadata. Compare matching keys and scopes; the names of scope selectors alone are insufficient to prove that a workload is counted. Each LimitRange entry is printed with its own type/defaults/bounds/ratio; missing fields may be valid. Confirm selectors, effective limits and actual admission error with authorized owners.

**Optional — shared aggregate only:** With explicit approval to see aggregate cross-project usage for the named applicable quota, the authorized platform/project owner can use this separate named pair. This is an aggregate across selected projects, not the approved project's individual quota. Do not collect per-namespace breakdowns, selectors or raw quota objects.

```sh
oc auth can-i get appliedclusterresourcequotas.quota.openshift.io/example-shared-quota -n example-project
oc get appliedclusterresourcequotas.quota.openshift.io example-shared-quota -n example-project -o 'custom-columns=NAME:.metadata.name,HARD:.status.total.hard,USED:.status.total.used'
```

Never infer tenant usage from aggregate totals alone. Projection is output minimization, not field-level RBAC. Keep even selected names and quantities private; share conclusions only. If native PowerShell JSONPath quoting fails, request scoped owner evidence instead of raw object output. If a controller admission is rejected before a Pod exists, obtain a sanitized rejection from the app/platform/security owner; no Pod object may exist to inspect. For admitted workloads use the [Lab 016 scoped pod/event evidence](016-incident-read-only-triage.md#project-workload-and-event-follow-up) and [Lab 013 resource/rollout evidence](013-capacity-pressure-read-only-audit.md#1-inventory-and-scheduling).

## Optional isolated mutation exercise (not required for completion)

Only in an exclusively assigned disposable project with explicit approval, save the two sample manifests to separate local files. Verify the approved target again. Before each named existence check require the matching named-get authorization from Chapter 007; before each server dry-run require the separately matching create authorization (exit 0 and exact yes). Check each exact name using `oc get resourcequota training-compute-budget -n <training-project> --ignore-not-found -o name` and `oc get limitrange training-container-bounds -n <training-project> --ignore-not-found -o name`: require exit 0 and empty output. Stop if either exists or result is inconclusive. Run `oc create --dry-run=server -n <training-project> -f <manifest-file>` separately for each reviewed file. Expect admission or a specific denial; dry run contacts the server but persists nothing and does not test a subsequent pod against the proposed policies. No actual creation or cleanup is authorized here.

## Evidence worksheet

| Field | Result |
| --- | --- |
| UTC time / sanitized cluster | Not executed |
| Client/server version | Not executed |
| Authorized project / RBAC | Not executed |
| Quota Used/Hard findings | Not executed |
| LimitRange min/max/default findings | Not executed |
| NetworkPolicy inventory | Not executed |
| Admission scenario answer | Not evaluated |
| Identified governance owner | Pending |
| Reviewer | Pending |

**Pass gate:** Recorded actual read-only observations and correct admission interpretation, with no unauthorized mutations. Documentation is not a substitute for execution evidence.
