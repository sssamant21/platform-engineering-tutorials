# V04 — OCP 4.22 Upgrade and etcd Recovery Evidence Worksheet (Draft)

**Status:** documentation-only template; NOT executed, lab-tested, independently reviewed or production-approved. Use alongside [V03 change review matrix](V03-high-risk-change-review-matrix.md), Chapter 014 (upgrade) and Chapter 015 (etcd backup/recovery). This is an evidence worksheet, not an executable recovery runbook.

## Scope and prerequisite gate

- Record cluster identifier **without** copying kubeconfig, tokens, certificates or credentials; environment (isolated lab/staging/production); OCP version; platform (bare metal/vSphere/cloud); control-plane topology; change ticket; named platform owner, SRE/DBRE reviewer and business owner.
- Confirm the *installed* OCP release and supported upgrade graph with Red Hat's 4.22 documentation and the cluster's available update recommendations. Do not infer an upgrade path from the target version alone.
- Record current cluster health before proposing any change. Collect only metadata approved for the evidence store; redact internal addresses, usernames and sensitive annotations.
- Require an approved maintenance window, verified recent restore-capable backups, storage capacity, incident communications, and a documented stop/escalation decision. A backup file existing is not proof of a successful restore.

## Read-only evidence capture (authorized operator)

Supply single-line, independently approved context, HTTPS endpoint and principal values. Run each command only if its resource permission is granted. These are **examples for an approved diagnostic session**, not claims of execution:

```bash
# Bash (Linux/macOS) — evaluate authorization separately for each read.
# Local target validation must precede any API-bearing command.
# Verify the expected cluster/context against the approved inventory before proceeding.
[ -n "${EXPECTED_CONTEXT:-}" ] || { echo 'STOP: EXPECTED_CONTEXT not supplied from approved inventory' >&2; exit 1; }
[ -n "${EXPECTED_PRINCIPAL:-}" ] || { echo 'STOP: EXPECTED_PRINCIPAL not supplied from approved inventory' >&2; exit 1; }
for expected in "$EXPECTED_CONTEXT" "${EXPECTED_SERVER:-}" "$EXPECTED_PRINCIPAL"; do
  case "$expected" in *[[:cntrl:]]*) echo 'STOP: expected values must be single-line' >&2; exit 1;; esac
done
case "$EXPECTED_CONTEXT" in *[![:space:]]*) ;; *) echo 'STOP: expected context must not be blank' >&2; exit 1;; esac
case "$EXPECTED_PRINCIPAL" in *[![:space:]]*) ;; *) echo 'STOP: expected principal must not be blank' >&2; exit 1;; esac
actual_context=$(oc config current-context) || { echo 'STOP: unable to determine active context' >&2; exit 1; }
[ "$actual_context" = "$EXPECTED_CONTEXT" ] || { echo 'STOP: active context does not match approved inventory' >&2; exit 1; }
# Context names are local labels; also pin the expected API endpoint from inventory.
case "${EXPECTED_SERVER:-}" in https://?*) ;; *) echo 'STOP: approved HTTPS EXPECTED_SERVER required' >&2; exit 1;; esac
actual_server=$(oc config view --minify -o jsonpath='{.clusters[0].cluster.server}') || { echo 'STOP: unable to determine API endpoint' >&2; exit 1; }
[ -n "$actual_server" ] && [ "$actual_server" = "$EXPECTED_SERVER" ] || { echo 'STOP: API endpoint mismatch or empty endpoint' >&2; exit 1; }
# Abort the session if the client cannot establish authenticated identity.
actual_principal=$(oc whoami) || { echo 'STOP: authentication or API connectivity failed' >&2; exit 1; }
[ "$actual_principal" = "$EXPECTED_PRINCIPAL" ] || { echo 'STOP: principal mismatch or empty' >&2; exit 1; }
oc version >/dev/null || { echo "STOP: version query failed" >&2; exit 1; }
incomplete=0
auth_rc=0
authorization="$(oc auth can-i get clusterversions.config.openshift.io/version; rc=$?; printf '\036'; exit "$rc")" || auth_rc=$?
authorization="${authorization%$'\036'}"
authorization="${authorization%$'\n'}"
if [ "$auth_rc" -ne 0 ] && ! { [ "$auth_rc" -eq 1 ] && [ "$authorization" = "no" ]; }; then
  echo 'STOP: authorization API check failed; evidence incomplete' >&2; exit 1
fi
case "$authorization" in
  yes)
  oc get clusterversions.config.openshift.io version -o name >/dev/null || { echo 'STOP: authorized diagnostic read failed' >&2; exit 1; }
  ;;
  no) [ "$auth_rc" -eq 1 ] || { echo 'STOP: inconsistent authorization response' >&2; exit 1; }; echo "SKIP: named ClusterVersion read not authorized"; incomplete=1 ;;
  *) echo 'STOP: ambiguous authorization response' >&2; exit 1 ;;
esac
auth_rc=0
authorization="$(oc auth can-i list clusteroperators.config.openshift.io; rc=$?; printf '\036'; exit "$rc")" || auth_rc=$?
authorization="${authorization%$'\036'}"
authorization="${authorization%$'\n'}"
if [ "$auth_rc" -ne 0 ] && ! { [ "$auth_rc" -eq 1 ] && [ "$authorization" = "no" ]; }; then
  echo 'STOP: authorization API check failed; evidence incomplete' >&2; exit 1
fi
case "$authorization" in
  yes)
  oc get clusteroperators.config.openshift.io -o name >/dev/null || { echo 'STOP: authorized diagnostic read failed' >&2; exit 1; }
  ;;
  no) [ "$auth_rc" -eq 1 ] || { echo 'STOP: inconsistent authorization response' >&2; exit 1; }; echo "SKIP: ClusterOperator inventory not authorized"; incomplete=1 ;;
  *) echo 'STOP: ambiguous authorization response' >&2; exit 1 ;;
esac
auth_rc=0
authorization="$(oc auth can-i list nodes; rc=$?; printf '\036'; exit "$rc")" || auth_rc=$?
authorization="${authorization%$'\036'}"
authorization="${authorization%$'\n'}"
if [ "$auth_rc" -ne 0 ] && ! { [ "$auth_rc" -eq 1 ] && [ "$authorization" = "no" ]; }; then
  echo 'STOP: authorization API check failed; evidence incomplete' >&2; exit 1
fi
case "$authorization" in
  yes)
  oc get nodes -o name >/dev/null || { echo 'STOP: authorized diagnostic read failed' >&2; exit 1; }
  ;;
  no) [ "$auth_rc" -eq 1 ] || { echo 'STOP: inconsistent authorization response' >&2; exit 1; }; echo "SKIP: node inventory not authorized"; incomplete=1 ;;
  *) echo 'STOP: ambiguous authorization response' >&2; exit 1 ;;
esac
auth_rc=0
authorization="$(oc auth can-i list machineconfigpools.machineconfiguration.openshift.io; rc=$?; printf '\036'; exit "$rc")" || auth_rc=$?
authorization="${authorization%$'\036'}"
authorization="${authorization%$'\n'}"
if [ "$auth_rc" -ne 0 ] && ! { [ "$auth_rc" -eq 1 ] && [ "$authorization" = "no" ]; }; then
  echo 'STOP: authorization API check failed; evidence incomplete' >&2; exit 1
fi
case "$authorization" in
  yes)
  oc get machineconfigpools.machineconfiguration.openshift.io -o name >/dev/null || { echo 'STOP: authorized diagnostic read failed' >&2; exit 1; }
  ;;
  no) [ "$auth_rc" -eq 1 ] || { echo 'STOP: inconsistent authorization response' >&2; exit 1; }; echo "SKIP: MachineConfigPool inventory not authorized"; incomplete=1 ;;
  *) echo 'STOP: ambiguous authorization response' >&2; exit 1 ;;
esac
[ "$incomplete" -eq 0 ] || { echo "INCOMPLETE: one or more reads skipped" >&2; exit 1; }
echo "Read-only checks completed; separate health evidence required."
```

```powershell
# PowerShell 7 — separate authorization gates; no privilege escalation.
# Standalone script: stop on PowerShell errors; classify native exits explicitly.
$ErrorActionPreference = 'Stop'
if (Get-Variable -Name PSNativeCommandUseErrorActionPreference -ErrorAction SilentlyContinue) { $PSNativeCommandUseErrorActionPreference = $false }
# Local target validation must precede any API-bearing command.
# Compare the active context to the approved cluster inventory before proceeding.
if ([string]::IsNullOrWhiteSpace($env:EXPECTED_CONTEXT)) { throw 'STOP: EXPECTED_CONTEXT not supplied from approved inventory' }
if ([string]::IsNullOrWhiteSpace($env:EXPECTED_PRINCIPAL)) { throw 'STOP: EXPECTED_PRINCIPAL not supplied from approved inventory' }
foreach ($expected in @($env:EXPECTED_CONTEXT, $env:EXPECTED_SERVER, $env:EXPECTED_PRINCIPAL)) {
  if ($expected -match '[\x00-\x1F\x7F]') { throw 'STOP: expected values must be single-line' }
}
$actualContext = oc config current-context
if ($LASTEXITCODE -ne 0 -or $actualContext -isnot [string] -or [string]::IsNullOrWhiteSpace($actualContext)) { throw 'STOP: unable to determine a single active context' }
if ($actualContext -cne $env:EXPECTED_CONTEXT) { throw 'STOP: active context does not match approved inventory' }
if ([string]::IsNullOrWhiteSpace($env:EXPECTED_SERVER) -or $env:EXPECTED_SERVER.Length -le 8 -or -not $env:EXPECTED_SERVER.StartsWith('https://', [StringComparison]::Ordinal)) { throw 'STOP: approved HTTPS EXPECTED_SERVER required' }
$actualServer = oc config view --minify -o "jsonpath={.clusters[0].cluster.server}"
if ($LASTEXITCODE -ne 0 -or $actualServer -isnot [string] -or [string]::IsNullOrWhiteSpace($actualServer)) { throw 'STOP: unable to determine API endpoint' }
if ($actualServer -cne $env:EXPECTED_SERVER) { throw 'STOP: API endpoint mismatch' }
$actualPrincipal = oc whoami
if ($LASTEXITCODE -ne 0 -or $actualPrincipal -isnot [string] -or $actualPrincipal -cne $env:EXPECTED_PRINCIPAL) { throw 'STOP: principal lookup failed or mismatch' }
oc version | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'STOP: version query failed' }
$incomplete = $false
$authorization = oc auth can-i get clusterversions.config.openshift.io/version
$authExit = $LASTEXITCODE
if ($authExit -ne 0 -and -not ($authExit -eq 1 -and $authorization -is [string] -and $authorization -ceq 'no')) { throw 'STOP: authorization check failed; evidence incomplete' }
if ($authorization -is [string] -and $authorization -ceq 'yes') {
    $null = oc get clusterversions.config.openshift.io version -o name
    if ($LASTEXITCODE -ne 0) { throw 'STOP: authorized diagnostic read failed' }
} elseif ($authExit -eq 1 -and $authorization -is [string] -and $authorization -ceq 'no') { Write-Output 'SKIP: named ClusterVersion read not authorized'; $incomplete = $true } else { throw 'STOP: ambiguous authorization response; evidence incomplete' }
$authorization = oc auth can-i list clusteroperators.config.openshift.io
$authExit = $LASTEXITCODE
if ($authExit -ne 0 -and -not ($authExit -eq 1 -and $authorization -is [string] -and $authorization -ceq 'no')) { throw 'STOP: authorization check failed; evidence incomplete' }
if ($authorization -is [string] -and $authorization -ceq 'yes') {
    $null = oc get clusteroperators.config.openshift.io -o name
    if ($LASTEXITCODE -ne 0) { throw 'STOP: authorized diagnostic read failed' }
} elseif ($authExit -eq 1 -and $authorization -is [string] -and $authorization -ceq 'no') { Write-Output 'SKIP: ClusterOperator inventory not authorized'; $incomplete = $true } else { throw 'STOP: ambiguous authorization response; evidence incomplete' }
$authorization = oc auth can-i list nodes
$authExit = $LASTEXITCODE
if ($authExit -ne 0 -and -not ($authExit -eq 1 -and $authorization -is [string] -and $authorization -ceq 'no')) { throw 'STOP: authorization check failed; evidence incomplete' }
if ($authorization -is [string] -and $authorization -ceq 'yes') {
    $null = oc get nodes -o name
    if ($LASTEXITCODE -ne 0) { throw 'STOP: authorized diagnostic read failed' }
} elseif ($authExit -eq 1 -and $authorization -is [string] -and $authorization -ceq 'no') { Write-Output 'SKIP: node inventory not authorized'; $incomplete = $true } else { throw 'STOP: ambiguous authorization response; evidence incomplete' }
$authorization = oc auth can-i list machineconfigpools.machineconfiguration.openshift.io
$authExit = $LASTEXITCODE
if ($authExit -ne 0 -and -not ($authExit -eq 1 -and $authorization -is [string] -and $authorization -ceq 'no')) { throw 'STOP: authorization check failed; evidence incomplete' }
if ($authorization -is [string] -and $authorization -ceq 'yes') {
    $null = oc get machineconfigpools.machineconfiguration.openshift.io -o name
    if ($LASTEXITCODE -ne 0) { throw 'STOP: authorized diagnostic read failed' }
} elseif ($authExit -eq 1 -and $authorization -is [string] -and $authorization -ceq 'no') { Write-Output 'SKIP: MachineConfigPool inventory not authorized'; $incomplete = $true } else { throw 'STOP: ambiguous authorization response; evidence incomplete' }
if ($incomplete) { throw 'INCOMPLETE: one or more reads skipped' }
Write-Output 'Read-only checks completed; separate health evidence required.'
```

**Prerequisites:** a configured `oc` client and kubeconfig for the intended cluster, permission to perform self-authorization checks, and an approved diagnostic scope. Confirm the active context and cluster identity through an approved inventory before running these commands. Do not publish raw `oc whoami`, server addresses, or unredacted JSON. The snippets are status-only access probes with `-o name` and suppressed resource stdout; they are not the evidence collector. Use the [Lab 014 selected evidence](../labs/014-upgrade-read-only-preflight.md#procedure) for upgrade health and [Chapter 015 recovery runbook](../runbooks/etcd-backup-recovery-readiness-triage.md#safe-first-response) for recovery and topology, under separately approved scope. Field projection does not reduce API permissions; do not retain raw errors.

**Context and endpoint gate:** The commands compare local context and exact independently approved HTTPS endpoint before the first API-bearing request, then stop for failed authentication and require `EXPECTED_CONTEXT`, `EXPECTED_SERVER` (exact API server URL including scheme and port, if any) and `EXPECTED_PRINCIPAL` from independently approved inventory. The API-reported principal must exactly match before version or authorization queries. A matching local context name alone does not establish cluster identity. The examples compare the kubeconfig API endpoint without printing it; this does not cryptographically attest cluster identity and depends on a trusted, stable kubeconfig and TLS verification. Verify the installed OCP version separately before operational use; these mock-oriented helpers check the API-reported identity but cannot establish trust in the endpoint or prevent concurrent kubeconfig changes. Run PowerShell 7 as a standalone script; PowerShell invocation errors terminate the script; native nonzero-exit error promotion is disabled where supported so explicit exit-code handling can distinguish denial from other failures. Use isolated non-production for hands-on learning. Never use `--insecure-skip-tls-verify` to bypass a mismatch. Do **not** continue if the context is unknown, unexpected, or cannot be independently confirmed. `oc version` and subsequent reads also require exit-code review; a successful authorization check does not guarantee the following read succeeds. The Bash example uses `exit 1` and is intended to run as a standalone script, not pasted into a shared interactive shell without adapting that behavior.

**Failure handling:** `no`, `Forbidden`, an empty/failed authorization response, or an API/network error means **do not treat the read as authorized**. A failed `oc get` must also be recorded and escalated, not interpreted as an empty healthy inventory. Both Bash and PowerShell now stop on authorization API errors and ambiguous responses; only an explicit `no` skips a resource read. Do not treat a failed authorization query as a denial or as healthy evidence. Only exact `no` with exit 1 (normal OCP CLI denial) is a skip; a zero-exit `no`, any other nonzero exit or ambiguous response stops the preflight. Only exit 0 with exact `yes` can authorize a read. An explicit denial skips the affected query, permits independent checks to finish, and forces final nonzero status. Bash retains line boundaries before removing at most one terminating newline; extra blank lines are ambiguous. An authorized read or version query that fails terminates the standalone preflight with nonzero status; do not continue to subsequent reads or mark the evidence healthy. These examples have **not been executed against an OCP cluster**.

Record timestamp (UTC), sanitized evidence reference, command exit code, and reviewer for each observation. Exit 0 confirms successful permission/read probes only, even for an empty inventory; actual health evidence must be collected separately. Expected healthy signals include stable cluster version conditions, available/non-degraded Operators and ready nodes; do not equate these broad signals with full application health. Document every anomalous condition rather than silently accepting it.

## Upgrade review gates (Chapter 014)

| Gate | Evidence required | Decision |
| --- | --- | --- |
| Version and path | Installed version, target, supported graph, release notes and known issues | PASS / HOLD |
| Platform readiness | Operator conditions, node/MCP health, capacity, critical workloads and disruption budgets | PASS / HOLD |
| Recovery readiness | Supported backups, restore rehearsal evidence, owner and RPO/RTO | PASS / HOLD |
| Change approval | Named change authority, maintenance window, rollback/contingency plan and communications | PASS / HOLD |
| Post-change | Cluster version, Operators, nodes, routes, storage and application SLO checks | PASS / HOLD |

**Stop conditions:** degraded critical Operators, unready control-plane nodes, unresolved MCP rollout, missing restore evidence, unsupported upgrade path or absent approval. In-place OpenShift version downgrade is unsupported; work through update blockers and supported recovery with Red Hat Support. Exceptional etcd disaster recovery is not routine update rollback and requires the matching z-stream backup pair and topology-specific procedure. Etcd protects cluster state, not application or database/PV data; require separate workload-native recovery evidence.

## etcd backup and recovery gates (Chapter 015)

- Confirm the official OCP 4.22 procedure appropriate to the platform/topology and the exact release. Capture the official documentation URL and access date in the change ticket.
- Record backup timestamp, storage location (reference only), encryption/access controls, retention, restore test date, and measured RPO/RTO. Never commit snapshot archives, keys, kubeconfigs or credential-bearing output.
- Identify control-plane quorum, failure domain, static-pod/revision implications, and dependency impact. **Do not run backup/restore, node replacement, force quorum, or control-plane changes from this worksheet.**
- Require explicit incident commander and platform owner authorization plus an independent reviewer before any recovery operation. Confirm fencing/single-writer requirements where applicable.
- Restore execution must use an approved, version-matched Red Hat runbook in an isolated rehearsal first. Record failure cases and independent acceptance of post-restore cluster and application consistency.

## Evidence record

| Field | Value |
| --- | --- |
| UTC timestamp / change ID | PENDING |
| Cluster/version/topology (sanitized) | PENDING |
| Read-only authorization and output checks | NOT RUN |
| Upgrade support/path verification | NOT REVIEWED |
| Backup/restore rehearsal reference | NOT PROVIDED |
| Independent technical reviewer | PENDING |
| Platform/change approval | PENDING |
| Runtime/lab status | NOT TESTED |
| Production acceptance | NOT APPROVED |

## Authoritative references

- [Red Hat OpenShift Container Platform 4.22 documentation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22)
- [OCP 4.22 Updating clusters](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/updating_clusters/index)
- [OCP 4.22 Backup and restore](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/backup_and_restore/index)

**Validation boundary:** Links and exact version-specific commands must be checked against live official documentation before operational use; no cluster access or official release-specific command certification is claimed here.
