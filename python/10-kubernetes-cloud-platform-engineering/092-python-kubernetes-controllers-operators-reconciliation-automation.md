# Chapter 092 — Python Kubernetes Controllers, Operators and Reconciliation Automation

## Local exercise

Compare requested and current mailing lists. Return additions and removals, then apply the plan in memory and confirm the next plan is empty.

## Reconcile a mailing list

```python
def changes(wanted, current):
    return wanted - current, current - wanted

wanted = {"Ada", "Bo"}
current = {"Ada", "Cam"}
add, remove = changes(wanted, current)
print(sorted(add), sorted(remove))
current = (current | add) - remove
print(changes(wanted, current))
```

Expected output

```text
['Bo'] ['Cam']
(set(), set())
```

The first difference finds missing people. The second finds extra people. Repeating the calculation after updating the set produces no work. Try adding Cam to the requested list.

Set difference keeps elements that occur in the first set but not the second. ([1][doc-1])

[Python reference · stdtypes](https://docs.python.org/3.12/library/stdtypes.html)

[Course directory](../README.md) · [Extended lab](labs/092-kubernetes-controllers-operators-reconciliation-sre-dbre-lab.md) · [Next example](093-python-kubernetes-deployment-gitops-release-automation.md)

## Optional engineering extension

**Part 10 — Kubernetes, AWS, Azure and GCP · Chapter 092/120 · Python 3.11+**

[Executable SRE/DBRE lab](labs/092-kubernetes-controllers-operators-reconciliation-sre-dbre-lab.md) · [Standalone project](labs/092/README.md)

## 1. Objectives

Build a deterministic Python reconciliation engine for a custom resource (CR), with resource validation, desired/observed-state comparison, work queues, watch-to-relist recovery, bounded retries, simulated leader election, finalizer-safe deletion, idempotency, dry-run, audit events, automated tests, and production operational runbooks.

**Safety:** The executable project uses an in-memory fake Kubernetes API only. It never contacts or mutates a real cluster. The example RBAC and CRD are documentation, not automatically applied.

Custom resources extend the Kubernetes API. ([2][doc-2])

## 2. Architecture and reconciliation contract

```text
Kubernetes API / watch / informer cache
          | add/update/delete + resync
          v
  keyed, deduplicating work queue
          | bounded retries, backoff
          v
  leader lease/fencing check
          | fetch current CR (not event payload)
          v
  reconcile(namespace/name)
          | validate generation, finalizers, spec
          | compare desired with observed
          v
  plan only / approved, idempotent writes
          | optimistic concurrency / patch status
          v
  audit, metrics, requeue on drift
```

Reconciliation is **level-based**: converge observed state toward desired state. Watches are hints, not reliable commands. Reconcile may run repeatedly or concurrently; every operation must be idempotent, scoped, and bounded. An operator is a controller that encodes application/domain operational knowledge, such as a database lifecycle, but cannot replace human judgment for destructive DBRE actions.

Kubernetes controllers reconcile observed state with desired state. ([3][doc-3]) A Kubernetes watch can continue from a resource version. ([4][doc-4])

## 3. CRDs and API design

A CustomResourceDefinition registers a new API resource. Choose a versioned group and a structural OpenAPI schema. Specify namespaced versus cluster-scoped explicitly. Prefer validation, defaults, status subresource, printer columns, and conversion strategy when introducing multiple served versions.

Example CRD for a **read-only synthetic** database health assessment:

```yaml
apiVersion: apiextensions.k8s.io/v1
kind: CustomResourceDefinition
metadata:
  name: databasechecks.sre.example.io
spec:
  group: sre.example.io
  scope: Namespaced
  names:
    plural: databasechecks
    singular: databasecheck
    kind: DatabaseCheck
    shortNames: [dbcheck]
  versions:
    - name: v1alpha1
      served: true
      storage: true
      schema:
        openAPIV3Schema:
          type: object
          required: [spec]
          properties:
            spec:
              type: object
              required: [service, desiredHealthy]
              properties:
                service: {type: string, minLength: 1, maxLength: 40}
                desiredHealthy: {type: boolean}
            status:
              type: object
              properties:
                observedGeneration: {type: integer, minimum: 0}
                healthy: {type: boolean}
      subresources:
        status: {}
```

Use an API group owned by your organization in real deployments; the example domain is illustrative. Validate scope and names on both the API server and controller side. Never store passwords in CR specs/status.

A CRD defines an additional resource type. ([5][doc-5])

## 4. Reconcile loop and resource lifecycle

1. Fetch latest object by key; a 404 means it was deleted and cached state can be forgotten.
2. If deletionTimestamp exists, run a **safe cleanup plan**, verify dependent resources, then remove only the controller's own finalizer. The lab intentionally **does not remove finalizers**, because no external cleanup exists.
3. If the finalizer is absent and the CR is active, plan to add it; production writes require approval and resourceVersion preconditions.
4. Compute status from observed evidence; update the status subresource only if changed, with observedGeneration matching the reconciled spec.
5. On transient error, requeue with capped backoff; on invalid spec, record a condition and wait for a spec change rather than hot-loop.
6. Periodically resync to recover missed events and drift.

For stateful workloads, avoid forced finalizer removal, PVC deletion, primary restarts or replica-set reconfiguration without owner-approved runbooks, backups and quorum checks.

Finalizers can delay deletion until cleanup completes. ([6][doc-6])

## 5. Watches, informers and work queues

The Kubernetes Python client exposes `watch.Watch().stream(...)`; a production informer-like design maintains a list/watch cache, resourceVersion, indexers and resync. Handle ADDED, MODIFIED, DELETED and BOOKMARK. On HTTP 410 Gone, **relist and rebuild** rather than replaying stale events. Watch disconnects and duplicate notifications are normal.

A queue should deduplicate by namespace/name, enforce max depth, track retry attempts and implement a dead-letter or operator-escalation path. Rate limits protect the API server. Never rely on the order of events across reconnects; always fetch current state before action.

A client may need to relist after a watch returns HTTP 410. ([4][doc-4])

## 6. Leader election and fencing

Production leader election typically uses `coordination.k8s.io/v1 Lease` with holder identity, lease duration and renew/acquire deadlines. A lease is **not a perfect distributed fence**: an old leader may still have an in-flight request. Use resourceVersion preconditions, a fencing epoch, or transactional downstream guarantees for externally visible writes. The offline lab simulates a lease owner and monotonically increasing epoch but does not provide distributed coordination.

The example uses a numeric version and epoch only inside the simulator. Treat real resource versions as opaque. The election library manages renewal deadlines. A Lease stores fields such as holder identity, renewal time and duration. A stale leader may still write unless the destination rejects stale requests. Status should report measured health even when the desired state differs.

A Lease can record its holder identity. ([7][doc-7])

## 7. Idempotency, dry-run and safe mutation

- Default to `dry-run`; emit deterministic action plans and no mutations.
- Avoid side effects for unchanged desired/observed state.
- Require explicit authorization, scope, approval and ownership for production writes.
- Use server-side apply with a dedicated field manager or optimistic resourceVersion checks.
- Separate spec from status updates; avoid status feedback loops.
- For ambiguous outcomes, reread authoritative state before retry.
- Include audit correlation IDs and metrics without exposing secrets.

Server-side apply tracks which manager owns each field. ([8][doc-8])

## 8. Authentication and RBAC

Run under a dedicated service account with a projected short-lived token and trusted API CA. The controller should have only required verbs on custom resource instances, plus get/list/watch on specifically needed dependencies and get/update on its own Lease. Do **not** grant cluster-admin.

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: databasecheck-controller
  namespace: sre-lab
rules:
  - apiGroups: ["sre.example.io"]
    resources: ["databasechecks"]
    verbs: ["get", "list", "watch"]
  - apiGroups: ["sre.example.io"]
    resources: ["databasechecks/status"]
    verbs: ["get", "patch", "update"]
  - apiGroups: ["coordination.k8s.io"]
    resources: ["leases"]
    resourceNames: ["databasecheck-controller"]
    verbs: ["get", "update"]
```

Pre-create the `databasecheck-controller` Lease in `sre-lab`. This Role cannot create a missing Lease. A create request cannot be restricted to one object using `resourceNames`. Granting status writes requires the status subresource shown above. Production finalizer addition/removal needs `patch` or `update` on the main CR resource; intentionally absent from this read-oriented example. Bind via namespace-scoped RoleBinding after review. CRD installation itself is cluster-scoped and should be a separate administrator-controlled change.

A RoleBinding grants permissions within a namespace. ([9][doc-9]) Kubernetes recommends granting only the RBAC permissions needed. ([10][doc-10])

## 9. SRE/DBRE incident scenarios

| Scenario | Controller behavior |
|---|---|
| PostgreSQL primary unavailable | Record condition; no blind failover |
| MongoDB replica lag / election | Reconcile health; preserve quorum |
| Elasticsearch disk/large shards | Report saturation; no index deletion |
| Kafka consumer lag | Correlate external metrics before changes |
| Kubernetes API 429 / 503 | Bounded backoff and requeue |
| Watch 410 | Relist, reset cache and resume |
| Leader lease expired | Stop applying; reacquire and refetch |
| CR finalizer stuck | Surface condition; manual cleanup verification |
| Duplicate watch events | Deduplicated key and idempotent plan |
| Stale generation | Requeue and update status for current generation |
| Status conflict 409 | Refetch; do not blind overwrite |
| Unauthorized RBAC 403 | Fail closed and escalate |

An incident commander coordinates the response. ([11][doc-11])

## 10. Troubleshooting runbooks

**Controller not reconciling:** check ServiceAccount identity, RoleBinding, leader lease, queue depth, API errors, informer sync, resourceVersion and controller logs.

**Hot-loop / API throttling:** inspect retries and requeue behavior; add capped exponential backoff, jitter, queue limits and invalid-spec terminal conditions.

**Finalizer blocked:** inspect deletionTimestamp, dependent resource ownership and cleanup evidence. Never remove another controller's finalizer.

**Split-brain leaders:** stop external writes, verify Lease ownership, renewal time and external fencing, fence stale workers and reconcile authoritative state.

**DBRE incident:** inspect quorum, replica lag, disk IOPS, PVC health, backups and SLOs before operator-controlled changes.

**Watch gap:** relist and reconstruct cache after HTTP 410, timeout or reconnect; never assume events were complete.

## 11. Hands-on lab and assessment

The [Chapter 092 lab](labs/092-kubernetes-controllers-operators-reconciliation-sre-dbre-lab.md) includes executable Python, deterministic fake API, unit tests, incident simulations, production extension exercises, troubleshooting and a **100-point assessment**.

**Limitations:** Fake leader election, fake resource versions, no live watch, no actual Kubernetes client calls, no authenticated approval and no production writes. Real cluster and CI validation are separate acceptance gates.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Built-in Types][doc-1]
2. Kubernetes — [Custom Resources][doc-2]
3. Kubernetes — [Controllers][doc-3]
4. Kubernetes — [Kubernetes API Concepts][doc-4]
5. Kubernetes — [Extend the Kubernetes API with CustomResourceDefinitions][doc-5]
6. Kubernetes — [Finalizers][doc-6]
7. Kubernetes — [Lease][doc-7]
8. Kubernetes — [Server-Side Apply][doc-8]
9. Kubernetes — [Using RBAC Authorization][doc-9]
10. Kubernetes — [Role Based Access Control Good Practices][doc-10]
11. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-11]

### Additional reading for the chapter and lab

12. kubernetes-client/python — [Project documentation][doc-12]
13. Kubernetes — [Service Accounts][doc-13]
14. Python 3.12 — [unittest — Unit testing framework][doc-14]
15. Python 3.12 — [venv — Creation of virtual environments][doc-15]
16. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-16]
17. GitHub — [Secure use reference - GitHub Docs][doc-17]

[doc-1]: https://docs.python.org/3.12/library/stdtypes.html
[doc-2]: https://kubernetes.io/docs/concepts/extend-kubernetes/api-extension/custom-resources/
[doc-3]: https://kubernetes.io/docs/concepts/architecture/controller/
[doc-4]: https://kubernetes.io/docs/reference/using-api/api-concepts/
[doc-5]: https://kubernetes.io/docs/tasks/extend-kubernetes/custom-resources/custom-resource-definitions/
[doc-6]: https://kubernetes.io/docs/concepts/overview/working-with-objects/finalizers/
[doc-7]: https://kubernetes.io/docs/reference/kubernetes-api/cluster-resources/lease-v1/
[doc-8]: https://kubernetes.io/docs/reference/using-api/server-side-apply/
[doc-9]: https://kubernetes.io/docs/reference/access-authn-authz/rbac/
[doc-10]: https://kubernetes.io/docs/concepts/security/rbac-good-practices/
[doc-11]: https://sre.google/sre-book/managing-incidents/
[doc-12]: https://github.com/kubernetes-client/python
[doc-13]: https://kubernetes.io/docs/concepts/security/service-accounts/
[doc-14]: https://docs.python.org/3.12/library/unittest.html
[doc-15]: https://docs.python.org/3.12/library/venv.html
[doc-16]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-17]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 091](091-python-kubernetes-api-cloud-native-platform-engineering.md) · [Part 10 directory](../README.md#part-10) · [Next · 093](093-python-kubernetes-deployment-gitops-release-automation.md)
