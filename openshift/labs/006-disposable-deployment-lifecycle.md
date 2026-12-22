# Lab 006 — Disposable Deployment Lifecycle

**Safety:** Non-production only. Use a preapproved, exclusively assigned disposable project and approved image. No cluster-wide writes. Estimated 25–30 minutes. This lab is a template, **not an executed test**.

## Prerequisites

- Version-compatible `oc`, an approved login, and exact API endpoint, identity, context and project supplied independently by the platform owner.
- The project must be dedicated to this run, with no shared workloads and no concurrent writers using these names. Never use production, a platform namespace, or a privileged service account.
- The image owner supplies an approved immutable digest, arbitrary-UID/non-root compatibility, container port and readiness path. The platform owner authorizes creation and deletion of the two named resources.
- Shell: Bash (Linux or an approved Windows WSL/Git Bash environment). Execute each command individually, stop on errors and replace placeholders before running. Do not paste the whole lab as an unattended script.

## Preflight (read-only)

Set the approved namespace locally (`export LAB_NS=my-disposable-project` is an example, not a real target).

Before any API-bearing query, complete the [local context, endpoint and identity gate](016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

```bash
oc project -q
```

After the target gate, compare the current project and the nonempty `LAB_NS` variable with the same independently approved disposable project; check the command exit status. Stop on mismatch, empty namespace or uncertainty. Run these checks only after that confirmation:

```bash
oc auth can-i create deployments.apps -n "$LAB_NS"
oc auth can-i create services -n "$LAB_NS"
oc auth can-i get deployments.apps/ocp-lab-006 -n "$LAB_NS"
oc auth can-i get services/ocp-lab-006 -n "$LAB_NS"
oc auth can-i delete deployments.apps/ocp-lab-006 -n "$LAB_NS"
oc auth can-i delete services/ocp-lab-006 -n "$LAB_NS"
oc auth can-i list replicasets.apps -n "$LAB_NS"
oc auth can-i list pods -n "$LAB_NS"
oc auth can-i list events.events.k8s.io -n "$LAB_NS"
```

Require `yes` and exit 0 for each; stop on denial or error. Next verify both names are absent. The following commands must each exit 0 with empty stdout. Any existing object, other error or ambiguous result means stop; never adopt or overwrite a resource from a previous run.

```bash
oc -n "$LAB_NS" get deployment ocp-lab-006 --ignore-not-found -o name
oc -n "$LAB_NS" get service ocp-lab-006 --ignore-not-found -o name
```

## Manifest preparation (offline)

Save the following as **two separate** local files. Replace the image digest, port and readiness path with approved values. The digest placeholder is intentionally non-deployable.

`ocp-lab-006-deployment.yaml`:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: ocp-lab-006
  labels:
    app.kubernetes.io/name: ocp-lab-006
    training.example.com/scope: disposable
spec:
  replicas: 1
  selector:
    matchLabels:
      app.kubernetes.io/name: ocp-lab-006
  template:
    metadata:
      labels:
        app.kubernetes.io/name: ocp-lab-006
    spec:
      automountServiceAccountToken: false
      hostUsers: false
      securityContext:
        runAsNonRoot: true
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: web
          securityContext:
            allowPrivilegeEscalation: false
            capabilities:
              drop: [ALL]
          image: REGISTRY/APP@sha256:REPLACE_WITH_APPROVED_DIGEST
          ports:
            - containerPort: 8080
          resources:
            requests:
              cpu: 50m
              memory: 64Mi
            limits:
              cpu: 250m
              memory: 256Mi
          readinessProbe:
            httpGet:
              path: /healthz
              port: 8080
            initialDelaySeconds: 5
            periodSeconds: 10
```

`ocp-lab-006-service.yaml`:

```yaml
apiVersion: v1
kind: Service
metadata:
  name: ocp-lab-006
  labels:
    app.kubernetes.io/name: ocp-lab-006
spec:
  type: ClusterIP
  selector:
    app.kubernetes.io/name: ocp-lab-006
  ports:
    - port: 8080
      targetPort: 8080
```

The sample explicitly requests a pod-level Linux user namespace (`spec.template.spec.hostUsers: false`), as required by restricted-v3. Before dry-run, the platform/security owner must confirm actual SCC eligibility, runtime and namespace UID/GID compatibility; the image owner must verify application compatibility. Installation and upgrade history can affect available SCCs. Stop if the reviewed cluster cannot support this template; do not remove the user-namespace requirement or request a less restrictive SCC to work around denial. See [Chapter 010 — SCC and ServiceAccounts](../chapters/010-authentication-rbac-scc-and-serviceaccounts.md). The image must support OpenShift's assigned UID and restricted SCC; the template drops capabilities, prevents privilege escalation, uses RuntimeDefault seccomp and disables automatic API token mounting. The Service is internal only. Resource sizes and readiness settings are teaching examples, not production defaults. The app label is not an ownership or security boundary.

## Execute (approved disposable project only)

Repeat the local target gate and approved project comparison before requests in this section; stop if any value changes. Repeat the exact create and named-get permission checks from preflight immediately before dry runs and again before actual creates; require exit 0 and `yes` for each. Recheck that both names remain absent immediately before the create phase. Ensure no unexpected labels or namespace fields were added to the manifests. Verify the two dry runs succeed before proceeding. Server dry-run sends requests to the API and runs admission; Deployment dry-run alone does not prove that its future pods will be admitted or become Ready.

```bash
oc -n "$LAB_NS" create --dry-run=server -f ocp-lab-006-deployment.yaml
oc -n "$LAB_NS" create --dry-run=server -f ocp-lab-006-service.yaml
```

Create each separately using **create**, not apply. After each successful creation, before rollout or inventory queries, recheck each exact named get/list permission used by the selected observations below. Record the UID shown after each successful request in your own evidence record. If a create returns AlreadyExists, Forbidden or an ambiguous result, stop; do not retry as apply or assume ownership. If only the Deployment was successfully created, only its recorded UID is eligible for approved cleanup.

```bash
oc -n "$LAB_NS" create -f ocp-lab-006-deployment.yaml -o jsonpath='{.metadata.uid}{"\n"}'
oc -n "$LAB_NS" create -f ocp-lab-006-service.yaml -o jsonpath='{.metadata.uid}{"\n"}'
```

After both creates return nonempty recorded UIDs, run the following permission/read pairs separately only on exact `yes` and exit 0. A denied or failed read is an evidence gap. The dedicated lab project and label filter reduce the output scope, not list authorization.

```bash
oc auth can-i get deployments.apps/ocp-lab-006 -n "$LAB_NS"
oc get deployments.apps ocp-lab-006 -n "$LAB_NS" -o 'custom-columns=UID:.metadata.uid,GEN:.metadata.generation,OBSERVED:.status.observedGeneration,DESIRED:.spec.replicas,UPDATED:.status.updatedReplicas,READY:.status.readyReplicas,AVAILABLE:.status.availableReplicas'

oc auth can-i list replicasets.apps -n "$LAB_NS"
oc get replicasets.apps -n "$LAB_NS" -l app.kubernetes.io/name=ocp-lab-006 -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,OWNERS:.metadata.ownerReferences[*].uid,READY:.status.readyReplicas'

oc auth can-i list pods -n "$LAB_NS"
oc get pods -n "$LAB_NS" -l app.kubernetes.io/name=ocp-lab-006 -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,OWNERS:.metadata.ownerReferences[*].uid,PHASE:.status.phase,READY:.status.containerStatuses[*].ready,APP:.metadata.labels.app\.kubernetes\.io/name'

oc auth can-i get services/ocp-lab-006 -n "$LAB_NS"
oc get services ocp-lab-006 -n "$LAB_NS" -o 'custom-columns=UID:.metadata.uid,TYPE:.spec.type,PORT:.spec.ports[*].port,TARGET:.spec.ports[*].targetPort,SELECTOR:.spec.selector'

oc auth can-i list events.events.k8s.io -n "$LAB_NS"
oc get events.events.k8s.io -n "$LAB_NS" -o 'custom-columns=UID:.regarding.uid,REASON:.reason,TYPE:.type,EVENT:.eventTime,LAST:.series.lastObservedTime,LEGACY_LAST:.deprecatedLastTimestamp'
```

Compare Deployment/Service UIDs with recorded creates, generation with observedGeneration, and expected controller ownership. Repeat permitted named/selected reads during the approved 120-second observation window; if it expires without matching generation and available replica count, record incomplete rollout rather than proceeding as a success. Check the Service selector with the actual approved pod label and the named Pod Ready condition using Lab 016, not just container readiness. Correlate events by UID. Never broaden evidence to raw workload or event output.

**Expected, not observed:** non-empty UIDs, Deployment available replicas = 1, Pod Ready and Service selector matches the pod labels. To validate actual Service reachability requires a separately authorized connectivity test; selectors alone do not prove it.

## Failure investigation (no induced outage)

If the observation window expires or admission fails, correlate selected events with Deployment/ReplicaSet UIDs and use the [named pod/selected event pairs in Lab 016](016-incident-read-only-triage.md#project-workload-and-event-follow-up) for an existing approved lab pod. If admission rejected creation, request sanitized controller evidence; the Pod may not exist. SCC denial calls for compatible configuration/image, not privileged access. Verify the actual readiness path/port. A timeout is not a pass.

## Cleanup (state-changing; only after owner approval)

Repeat the local target gate and approved project comparison; keep the exclusive namespace reserved until cleanup completes. Repeat the named get and delete authorization checks for each owned resource immediately before its UID check and deletion; require exit 0 and `yes`. Recheck the named get and ReplicaSet/Pod list permissions before final verification. For each resource successfully created by this run, retrieve its current UID and compare it with the recorded UID. If the object is absent, record this; if UID differs, ownership is unknown, or there may be concurrent changes, **stop** and hand off to the platform owner. A UID comparison followed by deletion is not atomic; without exclusive namespace ownership this procedure is unsafe.

```bash
oc -n "$LAB_NS" get service ocp-lab-006 -o jsonpath='{.metadata.uid}{"\n"}'
oc -n "$LAB_NS" get deployment ocp-lab-006 -o jsonpath='{.metadata.uid}{"\n"}'
```

Only for resources that passed that individual ownership check and were authorized for deletion:

```bash
oc -n "$LAB_NS" delete service ocp-lab-006 --timeout=120s
oc -n "$LAB_NS" delete deployment ocp-lab-006 --cascade=foreground --timeout=120s
```

Skip either delete if that resource was not created by this run. Do not delete the project, delete by label, or remove finalizers to force completion. Verify both exact names are absent using the earlier `--ignore-not-found` checks and repeat the selected lab-labeled ReplicaSet and Pod pairs above for remaining dependents. Record any unexpected residual objects and escalate; do not delete them indiscriminately.

## Evidence record

| Field | Result |
| --- | --- |
| UTC timestamp | Not executed |
| Sanitized cluster / OCP version | Not executed |
| Namespace and permissions | Not executed |
| Approved image digest / probe verified | Not executed |
| Server-side admission | Not executed |
| Replica and readiness state | Not executed |
| Failure observations | Not executed |
| Created resource UIDs and exact cleanup confirmation | Not executed |
| Independent reviewer | Pending |

**Status:** Drafted; no runtime test or production approval.

