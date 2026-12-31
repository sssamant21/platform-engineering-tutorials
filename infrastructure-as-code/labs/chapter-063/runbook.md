# Chapter 063 — Advanced Ansible SRE/DBRE Runbooks

## R1 Preflight
Pin Ansible, review inventory, list-hosts, --limit, serial, syntax, check mode, backups, SLO and approval.

## R2 Canary failure
Stop later batches. Record changed hosts and root cause. Reconcile partial configuration.

## R3 Delegation
Check actual delegate, variable context, credentials, delegate_facts and authorization.

## R4 Retry/async
Bound retries. Inspect job IDs, timeout and side effects before retry.

## R5 Rescue semantics
Do not mask failures. Assert post-rescue health and fail explicitly when unsafe.

## R6 DBRE rollout
Preserve quorum, replication, PITR, connection budget and SLO. Use canary.

## R7 Secret incident
Revoke and rotate credentials. Restrict logs/artifacts.

## R8 Recovery
Restore last-known-good configuration. Audit changed hosts and recheck health.

## R9 Post-change
Verify idempotence, drift, monitoring, backup and handover.

## Canary incident drill

1. Preserve the job result, selected aliases, inventory revision and redacted event sequence. A failed command by itself is inconclusive.
2. Locate the injected assertion, explicit halt and final attempt message. If any is missing, investigate the actual failure before retrying.
3. Confirm the first alias retained port 18064, the failure marker identifies that alias and the second alias retained port 18063. Check that no second batch started.
4. Keep the marker in place until the incident record and recovery decision are complete. In a disposable copy the verifier archives the marker, reapplies the approved baseline, checks only A changed and requires a zero-change repeat.
5. For a live incident, independently verify which processes loaded the change. Stop on missing health data, quorum risk or an unexplained asynchronous job. Obtain approval for the service-specific recovery plan.
