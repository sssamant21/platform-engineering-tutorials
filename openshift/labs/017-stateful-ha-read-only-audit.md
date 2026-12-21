# Lab 017 — Read-only Stateful HA and Storage Audit

**Status:** Draft, not run. **Time:** 30–40 minutes. **Target:** explicitly approved isolated non-production project or fictional tabletop (no cluster credentials needed). No state changes.

## 1. Safety and identity gate

Use compatible `oc` and dedicated trusted lab kubeconfig, unchanged during the exercise. Independently obtain the approved HTTPS API endpoint, context, principal and namespace from the lab owner. If unavailable, use the tabletop only. Use [Lab 016](016-incident-read-only-triage.md) for the established manual target/identity procedure. Run local inspection first, each command separately; confirm exit 0 and exactly one nonempty context and endpoint matching the approved values before contacting any API.

```sh
oc config current-context
oc config view --minify -o 'jsonpath={.clusters[0].cluster.server}'
```

Only after verifying the match, confirm principal and server version, one command at a time:

```sh
oc whoami
oc version
```

Check native exit status immediately (`$?` in Bash, `$LASTEXITCODE` in PowerShell); stop on mismatch, ambiguous result, wrong identity, unsupported client/version or failure. This manual check is not an atomic context binding or a TLS/principal validator; use trusted TLS configuration; never bypass it. Do not display tokens, kubeconfig, Secrets or raw connection strings.

## 2. Scope-specific checks

These are individual manual pairs, not a batch script. For every pair, run the permission check first; run the read only if the check returns exactly `yes` **and** exit 0. Stop the individual query on no, ambiguity, failed status, discovery error or denial; obtain a sanitized handoff rather than elevating. A permission precheck does not guarantee the actual read succeeds. The same command syntax is intended for Bash and PowerShell; replace every `example-project` with the independently approved project. Do not run against another namespace.

```sh
oc auth can-i list pods -n example-project
oc get pods -n example-project -o wide

oc auth can-i list statefulsets.apps -n example-project
oc get statefulsets.apps -n example-project

oc auth can-i list persistentvolumeclaims -n example-project
oc get persistentvolumeclaims -n example-project

oc auth can-i list poddisruptionbudgets.policy -n example-project
oc get poddisruptionbudgets.policy -n example-project

oc auth can-i list events -n example-project
oc get events -n example-project --sort-by=.metadata.creationTimestamp
```

Use named objects for deeper inspection. Replace fictional `example-db` with the actual approved StatefulSet/PDB names (they need not match each other). Replace `example-pod` with one approved pod. Select only needed fields; do not dump full manifests that might contain sensitive data. Review selector and retention configuration; missing fields are not proof of default or runtime behavior. For an Operator using a different controller, request the supported owner-specific evidence instead of assuming StatefulSet presence.

```sh
oc auth can-i get statefulsets.apps/example-db -n example-project
oc get statefulsets.apps example-db -n example-project -o 'custom-columns=NAME:.metadata.name,DESIRED:.spec.replicas,READY:.status.readyReplicas,WHEN_DELETED:.spec.persistentVolumeClaimRetentionPolicy.whenDeleted,WHEN_SCALED:.spec.persistentVolumeClaimRetentionPolicy.whenScaled'

oc auth can-i get poddisruptionbudgets.policy/example-db -n example-project
oc get poddisruptionbudgets.policy example-db -n example-project -o 'custom-columns=GEN:.metadata.generation,OBSERVED:.status.observedGeneration,HEALTHY:.status.currentHealthy,REQUIRED:.status.desiredHealthy,EXPECTED:.status.expectedPods,ALLOWED:.status.disruptionsAllowed'

oc auth can-i get poddisruptionbudgets.policy/example-db -n example-project
oc get poddisruptionbudgets.policy example-db -n example-project -o 'jsonpath={.spec}'

oc auth can-i get pods/example-pod -n example-project
oc get pods example-pod -n example-project -o 'custom-columns=NAME:.metadata.name,NODE:.spec.nodeName,SCC:.metadata.annotations.openshift\.io/scc,LABELS:.metadata.labels'
```

PDB generation must correspond to observed generation before using its status. Check selector and actual participating pod labels via separately authorized selected-field reads or owner handoff; a healthy count is readiness-based, not database quorum. The PDB spec above is scoped to disruption settings, not a workload or database manifest.

## 3. Optional topology/storage reads (platform-owner authorized only)

Map the actual node from pod placement, StorageClass and bound PV from claim output to approved names. The following are cluster-scoped named `get` permissions, not project permissions. Substitute approved values individually and repeat the exact exit-0/yes gate for each pair; if not approved, request selected fields from the platform owner.

```sh
oc auth can-i get nodes/example-node
oc get nodes example-node -o 'custom-columns=NAME:.metadata.name,ZONE:.metadata.labels.topology\.kubernetes\.io/zone'

oc auth can-i get storageclasses.storage.k8s.io/example-sc
oc get storageclasses.storage.k8s.io example-sc -o 'custom-columns=PROVISIONER:.provisioner,BINDING:.volumeBindingMode,RECLAIM:.reclaimPolicy,EXPAND:.allowVolumeExpansion'

oc auth can-i get persistentvolumes/example-pv
oc get persistentvolumes example-pv -o 'custom-columns=NAME:.metadata.name,RECLAIM:.spec.persistentVolumeReclaimPolicy,ACCESS:.spec.accessModes,CLASS:.spec.storageClassName'

oc auth can-i get persistentvolumes/example-pv
oc get persistentvolumes example-pv -o 'jsonpath={.spec.nodeAffinity}'
```

Check actual PV affinity vs eligible node zones and backend/CSI capabilities with the storage owner; an absent node affinity field does not prove that the storage can fail over across zones. Avoid raw PV dumps and broad cluster-wide events or automatic `describe` calls.

## 4. Expected and error patterns (illustrative, not observed)

| Finding | Interpretation / safe next step |
| --- | --- |
| PVC Bound and pod Ready | Infrastructure/status indication only. DBRE must independently validate service and durability. |
| PVC Pending, no scheduled consumer, binding mode WaitForFirstConsumer | Can be expected; inspect consumer scheduling and events. Persistent failure requires storage investigation. |
| FailedAttachVolume / Multi-Attach after node loss | Correlate old attachment/writer status and topology; no forced detach or delete. |
| PDB healthy=2, required=2, allowed=0 (generation current) | Illustrative maintenance no-go; verify database topology. |
| Stale generation or missing PDB | Evidence gap; check owner and actual policy, not permission to create/edit or proceed. |
| Forbidden / Unauthorized / nonzero precheck | Permission/session boundary; skip and request scoped handoff. |
| No resources found | Confirm approved project and controller type; absence is not evidence of health. |
| Admission denial or volume permission failure | Distinguish SCC/policy from filesystem/CSI issue; involve Security; no privilege escalation. |

## 5. Tabletop and evidence

Use [Chapter 017](../chapters/017-stateful-services-ha-and-data-safety.md)'s fictional 3-voter/2-required case. Record anticipated zone outage and a second voter maintenance attempt; calculate available votes and disruption budget before/after. If Kafka uses RF=3, min ISR=2 and acks=all, explain why one ISR member is insufficient even if all broker pods are Ready. For PostgreSQL, MongoDB or Redis, request DBRE evidence appropriate to deployed mode rather than reusing Kafka thresholds.

Capture UTC, exact OCP and database/Operator versions (or clearly label fictional values), sanitized cluster/project, approved role, each command/actual exit/observed status, skipped checks, actual pod/volume topology, PDB generation and counts, database-native evidence owner/time, workload-specific thresholds and RPO/RTO. No data writes, database logins, live node disruption, volume modification, backup/restore or failover in this lab. No raw credentials or customer data in tickets/repository.

**Pass criteria:** Reviewer can explain a safe go/no-go based on both platform and DBRE evidence, and identify the responsible owners. Mark actual lab execution separately, never infer it from documentation or synthetic examples. See [stateful HA runbook](../runbooks/stateful-workload-ha-triage.md).

References: [OCP 4.22 persistent storage](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/storage/understanding-persistent-storage), [OCP 4.22 node/disruption guidance](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/nodes/controlling-pod-placement-onto-nodes-scheduling).
