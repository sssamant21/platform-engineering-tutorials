# Lab 017 — Read-only Stateful HA and Storage Audit

**Status:** Draft, not run. **Time:** 30–40 minutes. **Target:** explicitly approved isolated non-production project or fictional tabletop (no cluster credentials needed). No state changes.

## 1. Safety and identity gate

Use compatible `oc` and dedicated trusted lab kubeconfig, unchanged during the exercise. Independently obtain the approved HTTPS API endpoint, context, principal, exact permitted OCP server release and namespace from the lab owner. If unavailable, use the tabletop only. Use [Lab 016](016-incident-read-only-triage.md) for the established manual target/identity procedure. Run local inspection first, each command separately; confirm exit 0 and exactly one nonempty context and endpoint matching the approved values before contacting any API.

```sh
oc config current-context
oc config view --minify -o 'jsonpath={.clusters[0].cluster.server}'
```

Only after verifying the match, confirm principal and server version, one command at a time:

```sh
oc whoami
oc version
```

Check the reported principal against the independent approved identity before running the server version query. Compare the reported OpenShift server release, not just the client or Kubernetes version; stop if unavailable or ambiguous. Check native exit status immediately (`$?` in Bash, `$LASTEXITCODE` in PowerShell); stop on mismatch, ambiguous result, wrong identity, unsupported client/version or failure. This manual check is not an atomic context binding or a TLS/principal validator; use trusted TLS configuration; never bypass it. Do not display tokens, kubeconfig, Secrets or raw connection strings.

## 2. Scope-specific checks

Run these individually, not as a batch script. For every pair, run the permission check first; run the adjacent read only if it returns exactly `yes` **and** exit 0. Stop that query on no, ambiguity, nonzero exit, discovery error or subsequent denial; obtain a sanitized handoff rather than elevating. A permission precheck does not guarantee the read succeeds. Replace `example-project`, `example-statefulset`, `example-pdb`, `example-pod` and `example-node` with the independently approved names. StatefulSet and PDB names need not match. Start with a verified product/Operator inventory and owner; other controllers need their own scoped evidence. Do not list all resources merely to locate an already named workload.

### Workload rollout, ownership and disruption budget

```sh
oc auth can-i get statefulsets.apps/example-statefulset -n example-project
oc get statefulsets.apps example-statefulset -n example-project -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,GEN:.metadata.generation,OBSERVED:.status.observedGeneration,DESIRED:.spec.replicas,CURRENT:.status.replicas,READY:.status.readyReplicas,AVAILABLE:.status.availableReplicas,UPDATED:.status.updatedReplicas,CURRENT_REV:.status.currentRevision,UPDATE_REV:.status.updateRevision,STRATEGY:.spec.updateStrategy.type,PARTITION:.spec.updateStrategy.rollingUpdate.partition,MAX_UNAVAILABLE:.spec.updateStrategy.rollingUpdate.maxUnavailable,MANAGEMENT:.spec.podManagementPolicy,MIN_READY:.spec.minReadySeconds,ORDINAL_START:.spec.ordinals.start,WHEN_DELETED:.spec.persistentVolumeClaimRetentionPolicy.whenDeleted,WHEN_SCALED:.spec.persistentVolumeClaimRetentionPolicy.whenScaled'

oc auth can-i get poddisruptionbudgets.policy/example-pdb -n example-project
oc get poddisruptionbudgets.policy example-pdb -n example-project -o 'jsonpath={.metadata.name}{" generation="}{.metadata.generation}{" observed="}{.status.observedGeneration}{" healthy="}{.status.currentHealthy}{" required="}{.status.desiredHealthy}{" expected="}{.status.expectedPods}{" allowed="}{.status.disruptionsAllowed}{" min="}{.spec.minAvailable}{" max="}{.spec.maxUnavailable}{" unhealthyPolicy="}{.spec.unhealthyPodEvictionPolicy}{"\nselector="}{.spec.selector}{"\n"}{range .status.conditions[*]}{.type}{" "}{.status}{" "}{.reason}{" "}{.lastTransitionTime}{"\n"}{end}'

oc auth can-i get pods/example-pod -n example-project
oc get pods example-pod -n example-project -o 'jsonpath={.metadata.uid}{" node="}{.spec.nodeName}{" phase="}{.status.phase}{" scc="}{.metadata.annotations.openshift\.io/scc}{"\n"}{range .metadata.ownerReferences[*]}{.apiVersion}{" "}{.kind}{" "}{.name}{" "}{.uid}{" controller="}{.controller}{"\n"}{end}{range .status.conditions[*]}{.type}{" "}{.status}{" "}{.reason}{"\n"}{end}'
```

Interpret the evidence together:

- Match controller kind, name and UID of each relevant pod with the approved workload; a similar name or label does not establish ownership. Compare generation and observed generation before interpreting the counts, then compare actual replica counts, current/update revisions, update strategy and partition. Matching generation does not establish rollout completion. An intentionally partitioned rollout or OnDelete strategy can retain older revisions; neither is proof of an error or a completed update. Confirm the intended member-by-member state with the Operator owner. Verify actual ordinal and per-pod revision mapping via owner evidence rather than guessing leader role from ordinals.
- Compare PDB generation and observed generation; investigate stale, missing or SyncFailed status before maintenance. Check minAvailable or maxUnavailable (integer or percentage), unhealthy-pod policy, and the selected member population. The selected selector object is required to understand scope; keep its label identifiers private, obtain the owner's separately authorized matching-pod/selector evidence, and check overlapping applicable budgets. A null selector selects none; an explicitly empty selector selects all namespace pods in policy/v1. A blank projection does not distinguish missing, null and unavailable evidence. If any selector/membership or policy interpretation remains uncertain, stop the change. The status is readiness-based, may lag actual state, and does not establish database quorum.
- For pod conditions, restart reasons and UID-correlated events, reuse only required pairs from [Lab 016](016-incident-read-only-triage.md#project-workload-and-event-follow-up). The optional list pairs require project-wide list rights; run only if the approved scope permits that collection. Do not output raw event text, full pod labels or manifests. Do not substitute raw output if native PowerShell argument handling or a projection fails.

## 3. Optional topology/storage reads (platform-owner authorized only)

Map actual node from each named pod and compare its topology label with verified infrastructure/CSI topology. This node read is a separate cluster-scoped named permission, not a project privilege. Repeat only for approved member nodes and apply the exact permission gate.

```sh
oc auth can-i get nodes/example-node
oc get nodes example-node -o 'custom-columns=NAME:.metadata.name,ZONE:.metadata.labels.topology\.kubernetes\.io/zone,REGION:.metadata.labels.topology\.kubernetes\.io/region,UNSCHEDULABLE:.spec.unschedulable'
```

For each affected member, reuse the specific named pod-to-claim, claim, PV, StorageClass and (if applicable) VolumeAttachment pairs in [Lab 008](008-persistent-storage-read-only-audit.md#named-selected-field-evidence-optional-by-authorization). Start with the actual pod claim reference and verify the bound PV/claim identity with the storage owner. Use the owner's selected topology evidence for PV affinity terms with their associated keys/operators/values, CSI capabilities and active attachment; a list of zone values, absent affinity or missing VolumeAttachment is not proof of cross-zone reachability or no attachment. A StorageClass reclaim policy at provisioning is not a substitute for the actual PV reclaim policy. Verify retention of template-created claims separately from PV/backend retention and Operator behavior. Reuse [Lab 013](013-capacity-pressure-read-only-audit.md) for approved eligible surviving node/pool headroom if needed; use database-native evidence for actual membership, single-writer fencing and replica health. Never infer old writer termination or safe promotion from node state, RWO/RWOP, or a missing object. A projection minimizes displayed fields, not API privileges; sanitize identifiers, keep raw observations private and request a scoped handoff for denied or ambiguous results.

## 4. Expected and error patterns (illustrative, not observed)

| Finding | Interpretation / safe next step |
| --- | --- |
| PVC Bound and pod Ready | Infrastructure/status indication only. DBRE must independently validate service and durability. |
| PVC Pending, no scheduled consumer, binding mode WaitForFirstConsumer | Can be expected; inspect consumer scheduling and events. Persistent failure requires storage investigation. |
| FailedAttachVolume / Multi-Attach after node loss | Correlate old attachment/writer status and topology; no forced detach or delete. |
| PDB healthy=2, required=2, allowed=0 (generation current) | Illustrative maintenance no-go; verify database topology. |
| StatefulSet generation=12, observed=11 | Rollout status may refer to older desired state; wait for fresh evidence and inspect the intended rollout with the owner. |
| StatefulSet generation current, ready=3, updated=1, partition=2 (default start ordinal) | May be intended partitioned rollout, not proof that every member has updated or that a database is healthy. |
| Stale generation, SyncFailed, missing PDB or ambiguous selector | Evidence gap; check owner and actual policy, not permission to create/edit or proceed. |
| Forbidden / Unauthorized / nonzero precheck | Permission/session boundary; skip and request scoped handoff. |
| No resources found | Confirm approved project and controller type; absence is not evidence of health. |
| Admission denial or volume permission failure | Distinguish SCC/policy from filesystem/CSI issue; involve Security; no privilege escalation. |

## 5. Tabletop and evidence

Use [Chapter 017](../chapters/017-stateful-services-ha-and-data-safety.md)'s fictional 3-voter/2-required case. Record anticipated zone outage and a second voter maintenance attempt; calculate available votes and disruption budget before/after. With a confirmed three-member budget, Ready=3 and minAvailable=2, the initial allowance is one; with Ready=2 it is zero (illustrative, assuming current status and no other in-flight disruptions). An apparently Ready pod without a participating vote may make those counts misleading; an unready pod may be evictable under the configured unhealthy-pod policy even when the allowance is zero. Explain why both cases still need database evidence and change approval. If Kafka uses RF=3, min ISR=2 and acks=all, explain why one ISR member is insufficient even if all broker pods are Ready. For PostgreSQL, MongoDB or Redis, request DBRE evidence appropriate to deployed mode rather than reusing Kafka thresholds.

Capture UTC, exact OCP and database/Operator versions (or clearly label fictional values), sanitized cluster/project, approved role, each command/actual exit/observed status, skipped checks, actual pod/volume topology, controller UID, generation, update strategy, revisions, PDB generation, selector/member match, policy and counts, database-native evidence owner/time, workload-specific thresholds and RPO/RTO. No data writes, database logins, live node disruption, volume modification, backup/restore or failover in this lab. No raw credentials or customer data in tickets/repository.

**Pass criteria:** Reviewer can explain a safe go/no-go based on both platform and DBRE evidence, and identify the responsible owners. Mark actual lab execution separately, never infer it from documentation or synthetic examples. See [stateful HA runbook](../runbooks/stateful-workload-ha-triage.md).

References: [OCP 4.22 persistent storage](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/storage/understanding-persistent-storage), [OCP 4.22 node/disruption guidance](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/nodes/controlling-pod-placement-onto-nodes-scheduling).
