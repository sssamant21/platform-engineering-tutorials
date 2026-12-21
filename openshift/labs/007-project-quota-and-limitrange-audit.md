# Lab 007 — Project Quota, LimitRange and Tenant Governance Audit

**Mode:** Read-only by default · **Target:** Authorized OCP 4.x project · **Runtime status:** Not executed

## Preflight

Before any API-bearing query, complete the [local context, endpoint and identity gate](016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap. Identify an authorized project and record the OCP version. Never store tokens, kubeconfig or Secrets as lab evidence.

Run commands individually after confirming the approved API endpoint, current identity and target against inventory. For each read, require `oc auth can-i` exit 0 and exact `yes`: `list` for collections, `get resource/name` for named objects, and independent checks for extra namespaces or subresources. `describe` may attempt additional related-object/event reads. A denial, missing API or inconclusive check is an evidence gap; skip that operation. See [Chapter 001 authorization pattern](../chapters/001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

## Tasks

1. List accessible projects with `oc get projects`; choose an authorized non-sensitive project.
2. Check `oc auth can-i list resourcequotas -n <project-name>` and `oc auth can-i list limitranges -n <project-name>`. Record permission-denied outcomes.
3. Run `oc get resourcequota -n <project-name>` and `oc describe resourcequota -n <project-name>`. Compare Used/Hard values and identify any near-limit resource.
4. If authorized, run `oc get appliedclusterresourcequotas.quota.openshift.io -n <project-name>` to identify applicable shared quotas; compare aggregate usage with the platform owner without exposing other tenants. Run `oc get limitrange -n <project-name>` and `oc describe limitrange -n <project-name>`. Document defaults, minima and maxima, or absence.
5. Inspect `oc get networkpolicy -n <project-name>` and `oc get namespace <project-name> --show-labels`. **Do not claim tenant isolation** based only on these observations; request separate security review of RBAC, SCC and storage.
6. Use the chapter's illustrative YAML to reason about whether a two-container pod with per-container requests of 1 CPU and 2Gi memory would fit the quota and LimitRange. It exceeds the example LimitRange's 1Gi memory maximum per container, so admission should fail regardless of quota headroom.
7. Explain why a ResourceQuota with no matching LimitRange can lead to admission failures for pods missing resource requests/limits when quota tracks those resources.

## Optional isolated mutation exercise (not required for completion)

Only in an exclusively assigned disposable project with explicit approval and the chapter's matching named-get/create permissions, save the two sample manifests to separate local files. Verify the approved target again. Check each exact name using `oc get resourcequota training-compute-budget -n <training-project> --ignore-not-found -o name` and `oc get limitrange training-container-bounds -n <training-project> --ignore-not-found -o name`: require exit 0 and empty output. Stop if either exists or result is inconclusive. Run `oc create --dry-run=server -n <training-project> -f <manifest-file>` separately for each reviewed file. Expect admission or a specific denial; dry run contacts the server but persists nothing and does not test a subsequent pod against the proposed policies. No actual creation or cleanup is authorized here.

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
