# Lab 015 — Read-only Recovery Readiness Audit

**Status:** Documentation-only exercise; no OCP cluster execution recorded. **Time:** 20–25 minutes. **Baseline:** OCP 4.22; confirm exact installed release before applying any recovery procedure.

## Prerequisites and safety
An authorized **isolated non-production** OCP 4.22 cluster only; trusted `oc` CLI, dedicated protected kubeconfig and independently approved expected HTTPS API server URL (no embedded credentials), confirmed target context/principal, normal TLS certificate validation, scoped access to ClusterVersion, ClusterOperators, nodes, MachineConfigPools and Infrastructure where permitted, and sanitized owner-supplied backup inventory. Do not switch or modify the context/kubeconfig during the procedure. The script compares the approved context, endpoint and API-reported principal; it cannot attest CA trust configuration or kubeconfig immutability. Verify TLS trust separately before resource collection. Before using either readiness script against an authorized isolated cluster, complete the [local context, endpoint and identity gate](016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call); the mock-oriented scripts supplement, not replace, that gate. Execute the relevant block as a standalone script, not sourced into an interactive shell. No access to raw snapshot files is needed. Do not run `cluster-backup.sh`, `cluster-restore.sh`, `oc config view --raw`, or read Secret objects. Stop on an unexpected cluster identity. These commands do not mutate cluster resources.

## Procedure — Linux/macOS (Bash)
```bash
# Set EXPECTED_API_SERVER, EXPECTED_CONTEXT and EXPECTED_PRINCIPAL from independently approved inventory; do not guess.
: "${EXPECTED_API_SERVER:?STOP: expected API server URL is required}"
: "${EXPECTED_CONTEXT:?STOP: expected context is required}"
: "${EXPECTED_PRINCIPAL:?STOP: expected principal is required}"
for expected in "$EXPECTED_API_SERVER" "$EXPECTED_CONTEXT" "$EXPECTED_PRINCIPAL"; do
  case "$expected" in *[[:cntrl:]]*) echo 'STOP: expected values must be single-line' >&2; exit 1;; esac
  case "$expected" in *[![:space:]]*) ;; *) echo 'STOP: expected values must not be blank' >&2; exit 1;; esac
done
case "$EXPECTED_API_SERVER" in https://?*) ;; *) echo 'STOP: approved HTTPS endpoint required' >&2; exit 1;; esac
# These local kubeconfig reads must occur before any API/network-bearing oc lookup.
actual_context="$(oc config current-context)" || { echo "STOP: context lookup failed" >&2; exit 1; }
[ "$actual_context" = "$EXPECTED_CONTEXT" ] || { echo "STOP: context mismatch or empty" >&2; exit 1; }
actual_server="$(oc config view --minify -o jsonpath='{.clusters[0].cluster.server}')" || { echo "STOP: API server lookup failed" >&2; exit 1; }
[ -n "$actual_server" ] && [ "$actual_server" = "$EXPECTED_API_SERVER" ] || { echo "STOP: API server mismatch or empty" >&2; exit 1; }
actual_principal="$(oc whoami)" || { echo "STOP: identity lookup failed" >&2; exit 1; }
[ "$actual_principal" = "$EXPECTED_PRINCIPAL" ] || { echo "STOP: principal mismatch or empty" >&2; exit 1; }
oc version >/dev/null || { echo "STOP: version lookup failed" >&2; exit 1; }
# Each authorization/read failure is surfaced; never infer success from a skipped check.
check_read() {
  local description="$1"; shift
  local permission="$1"; shift
  local answer rc
  # Permission is a fixed argument string below; split into an array without eval.
  local -a permission_args
  read -r -a permission_args <<< "$permission"
  # Preserve trailing line boundaries; command substitution alone strips all LFs.
  answer="$(oc auth can-i "${permission_args[@]}"; local_rc=$?; printf '\036'; exit "$local_rc")" && rc=0 || rc=$?
  answer="${answer%$'\036'}"
  answer="${answer%$'\n'}"
  # A normal explicit denial is stdout `no`, exit 1; treat it as a skipped read.
  if [ "$rc" -eq 1 ] && [ "$answer" = "no" ]; then
    echo "SKIP: $description (permission denied)"
    return 2
  fi
  if [ "$rc" -ne 0 ]; then
    echo "UNKNOWN: authorization check failed for $description (exit $rc)" >&2
    return 1
  fi
  if [ "$answer" != "yes" ]; then
    echo "UNKNOWN: ambiguous authorization response for $description" >&2
    return 1
  fi
  if ! oc "$@" >/dev/null; then
    echo "ERROR: resource read failed for $description" >&2
    return 1
  fi
  return 0
}
# Only static, audited arguments are passed; no user-provided command strings.
failures=0
check_read 'ClusterVersion/version' 'get clusterversions.config.openshift.io/version' get clusterversions.config.openshift.io version -o name || failures=1
check_read 'ClusterOperators' 'list clusteroperators.config.openshift.io' get clusteroperators.config.openshift.io -o name || failures=1
check_read 'control-plane nodes' 'list nodes' get nodes -l node-role.kubernetes.io/master -o name || failures=1
check_read 'MachineConfigPools' 'list machineconfigpools.machineconfiguration.openshift.io' get machineconfigpools.machineconfiguration.openshift.io -o name || failures=1
check_read 'Infrastructure/cluster' 'get infrastructures.config.openshift.io/cluster' get infrastructures.config.openshift.io cluster -o name || failures=1
[ "$failures" -eq 0 ] || { echo 'INCOMPLETE: one or more authorization or resource queries were skipped or failed' >&2; exit 1; }
echo 'Read-only checks completed; separate health and backup evidence required.'
```

## Procedure — PowerShell 7 (Windows/Linux/macOS)
```powershell
# Set $ExpectedApiServer, $ExpectedContext and $ExpectedPrincipal from independently approved inventory.
# Run as a standalone PowerShell 7 script; stop on PowerShell errors, classify native exits explicitly.
$ErrorActionPreference = 'Stop'
if (Get-Variable -Name PSNativeCommandUseErrorActionPreference -ErrorAction SilentlyContinue) { $PSNativeCommandUseErrorActionPreference = $false }
if ($ExpectedApiServer -isnot [string] -or [string]::IsNullOrWhiteSpace($ExpectedApiServer) -or $ExpectedApiServer.Length -le 8 -or -not $ExpectedApiServer.StartsWith('https://', [StringComparison]::Ordinal)) { throw 'STOP: approved HTTPS endpoint required' }
foreach ($expected in @($ExpectedApiServer, $ExpectedContext, $ExpectedPrincipal)) {
  if ($expected -isnot [string] -or [string]::IsNullOrWhiteSpace($expected) -or $expected -match '[\x00-\x1F\x7F]') { throw 'STOP: approved single-line context, endpoint and principal required' }
}
# Local kubeconfig inspection comes before any API/network-bearing oc lookup.
$actualContext = oc config current-context
if ($LASTEXITCODE -ne 0 -or $actualContext -isnot [string] -or $actualContext -cne $ExpectedContext) { throw 'STOP: context lookup failed or mismatch' }
$actualServer = oc config view --minify -o 'jsonpath={.clusters[0].cluster.server}'
if ($LASTEXITCODE -ne 0 -or $actualServer -isnot [string] -or [string]::IsNullOrWhiteSpace($actualServer) -or $actualServer -cne $ExpectedApiServer) {
  throw 'STOP: API server lookup failed or server mismatch'
}
$actualPrincipal = oc whoami
if ($LASTEXITCODE -ne 0 -or $actualPrincipal -isnot [string] -or $actualPrincipal -cne $ExpectedPrincipal) { throw 'STOP: principal lookup failed or mismatch' }
$null = oc version
if ($LASTEXITCODE -ne 0) { throw 'STOP: version lookup failed' }
function Invoke-ReadIfAuthorized {
  param([string]$Description, [string[]]$PermissionArgs, [string[]]$ReadArgs)
  $answer = & oc auth can-i @PermissionArgs
  $authExit = $LASTEXITCODE
  if ($authExit -eq 1 -and $answer -is [string] -and $answer -ceq 'no') {
    Write-Host "SKIP: $Description (permission denied)"
    return 'SKIP'
  }
  if ($authExit -ne 0) {
    Write-Error "UNKNOWN: authorization check failed for $Description (exit $authExit)" -ErrorAction Continue
    return 'ERROR'
  }
  if ($answer -isnot [string] -or $answer -cne 'yes') {
    Write-Error "UNKNOWN: ambiguous authorization response for $Description" -ErrorAction Continue
    return 'ERROR'
  }
  $null = & oc @ReadArgs
  $readExit = $LASTEXITCODE
  if ($readExit -ne 0) {
    Write-Error "ERROR: resource read failed for $Description (exit $readExit)" -ErrorAction Continue
    return 'ERROR'
  }
  return 'OK'
}
$results = @(
  (Invoke-ReadIfAuthorized -Description 'ClusterVersion/version' -PermissionArgs @('get','clusterversions.config.openshift.io/version') -ReadArgs @('get','clusterversions.config.openshift.io','version','-o','name'))
  (Invoke-ReadIfAuthorized -Description 'ClusterOperators' -PermissionArgs @('list','clusteroperators.config.openshift.io') -ReadArgs @('get','clusteroperators.config.openshift.io','-o','name'))
  (Invoke-ReadIfAuthorized -Description 'control-plane nodes' -PermissionArgs @('list','nodes') -ReadArgs @('get','nodes','-l','node-role.kubernetes.io/master','-o','name'))
  (Invoke-ReadIfAuthorized -Description 'MachineConfigPools' -PermissionArgs @('list','machineconfigpools.machineconfiguration.openshift.io') -ReadArgs @('get','machineconfigpools.machineconfiguration.openshift.io','-o','name'))
  (Invoke-ReadIfAuthorized -Description 'Infrastructure/cluster' -PermissionArgs @('get','infrastructures.config.openshift.io/cluster') -ReadArgs @('get','infrastructures.config.openshift.io','cluster','-o','name'))
)
if ($results -contains 'ERROR' -or $results -contains 'SKIP') { throw 'INCOMPLETE: one or more authorization or resource queries were skipped or failed' }
Write-Output 'Read-only checks completed; separate health and backup evidence required.'
```

Use PowerShell 7 for the script (Windows PowerShell 5.1 is not runtime-validated). The standalone script stops on PowerShell engine/command-invocation errors and disables native nonzero-exit error promotion where supported so explicit exit-code checks can distinguish denial from other failures. Explicitly reported per-resource errors use `-ErrorAction Continue` and are aggregated into a nonzero final status; an unexpected PowerShell invocation error instead terminates the script immediately. PowerShell emits SKIP diagnostics via the host information stream so they remain visible while `$results` captures only status values. PowerShell uses explicit named array parameters to avoid positional array binding ambiguity. Both Bash and PowerShell specify name-only output and suppress successful resource output in the status helper. This checks query execution, not the returned names, non-empty inventory, conditions or topology. Collect actual health and topology evidence separately using the [selected recovery evidence procedure](../runbooks/etcd-backup-recovery-readiness-triage.md#safe-first-response), only with approved permissions and local sanitization. Name projection does not reduce API permission or prevent the client from receiving object fields. Standard error from `oc` can still contain infrastructure identifiers; do not attach raw terminal transcripts to shared evidence. The Bash helper uses a fixed, audited argument array and never evaluates a shell command string. The offline mock suites test the command sequence and synthetic authorization behavior, not actual API access or identity trust; PowerShell runtime parity and real-cluster tests remain separate. MachineConfigPool reads require collection-level `list` authorization, not merely `get` on a named pool; a denied or unsupported read is an evidence gap, never proof of health.

The expected context, server and principal must be supplied from a trusted change record, not discovered from the same kubeconfig being checked. Local context/endpoint reads intentionally precede `whoami`, `version` and all resource/API requests, so a mismatch stops before those commands. Use only a trusted executable and protected stable kubeconfig with verified TLS settings; concurrent context changes or compromised local configuration are outside this helper's protection. Do not print server URLs, user names or raw kubeconfig in shared evidence. These preflights compare the configured context and endpoint, then verify the API-reported principal and tested authorization; they do not establish backup validity. Both standalone scripts now return nonzero for any SKIP or ERROR, even if every other independent read succeeds. Exit 0 is reserved for all five successful permission/read pairs and never means GO. The Bash authorization capture retains line boundaries with a sentinel before removing at most one terminating LF; extra blank lines are ambiguous, not affirmative authorization. A zero-exit malformed authorization response is an ERROR, not a normal SKIP. The helper does not execute the affected read and returns a nonzero final status; independent checks may still be attempted. A successful `oc version` invocation here only proves that the query returned successfully, not that the installed release matches 4.22. Verify the exact release in the mandatory manual gate and, if available, independently approved ClusterVersion evidence.

Authorization queries can themselves fail (API unavailable or RBAC evaluation error). Only exit 0 with a single exact `yes` authorizes a read. The OCP 4.22 client prints `no` and exits 1 on denial; that exact combination skips the read and makes the final audit nonzero. A denial containing an additional reason or evaluation error, or any other nonzero result, marks the audit incomplete; no resource read is attempted for that check. A zero-exit response other than exact `yes` (including `no` with exit 0, empty or ambiguous output) is also inconsistent with the expected CLI contract and marks the audit incomplete. Never auto-elevate. See the [OCP 4.22 CLI reference](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/cli_tools/openshift-cli-oc) and [release-4.22 authorization command implementation](https://github.com/openshift/oc/blob/release-4.22/vendor/k8s.io/kubectl/pkg/cmd/auth/cani.go). `get` on a named resource is different from `list` on a collection. Cluster-scoped access cannot be inferred from namespace access. The control-plane node selector may return an empty or partial inventory on hosted or managed topologies; even a successful non-empty list cannot establish actual etcd membership or quorum. Record applicability and obtain owner evidence.

## Expected and failure observations
- `yes` only confirms the tested permission for the current identity; it does **not** certify backup rights or recoverability.
- `no` / `Error from server (Forbidden)`: record limited visibility and request approved access through the RBAC owner.
- API timeout / TLS failure: verify connectivity and approved client configuration; escalate before diagnosing backup health.
- Exit 0 from all five name-only reads, including an empty collection, proves only that the authorized queries ran successfully. Missing health/topology evidence remains a HOLD.
- Missing or stale backup inventory: mark readiness **unknown/failed evidence gate**; never fabricate success.
- Do not include tokens, kubeconfig, raw snapshots, Secret values, or unsanitized infrastructure identifiers in evidence.

## Evidence (sanitized)
| Field | Observation |
| --- | --- |
| Timestamp / reviewer | Not tested |
| Cluster alias / exact OCP release | Not tested |
| Platform and control-plane topology | Not tested |
| ClusterOperator health | Not tested |
| MachineConfigPool status and applicability | Not tested |
| Last approved snapshot/release + matching static-resource operation ID, age and independent creation/transfer integrity | Owner attestation pending |
| Encrypted off-cluster retention, key/archive segregation and access review | Pending |
| Recovery branch and applicable topology, approved break-glass/SSH and host eligibility | Pending |
| Independent application/database recoverable point, restore and consistency evidence | Pending |
| RPO/RTO targets and measured rehearsal | Pending |
| Decision | Not certified |

**Pass criteria for documentation exercise:** distinguish etcd from PV/database backup, enumerate missing evidence, explain why surviving-data HA quorum restoration differs from snapshot restoration, and route failures to correct owners. **Runtime pass** requires actual authorized output and independent review. No snapshot or restore operation is permitted in this lab. Any recovery action needs separate incident/change approval, release-specific supported procedure, data-owner sign-off, and explicit recovery/stop plan; an etcd restore is not a reversible rollback.

[Chapter 015](../chapters/015-etcd-backup-platform-and-application-recovery.md) · [Runbook](../runbooks/etcd-backup-recovery-readiness-triage.md)


References: [OCP 4.22 etcd backup and recovery](https://docs.redhat.com/de/documentation/openshift_container_platform/4.22/html/backup_and_restore/control-plane-backup-and-restore) · [OCP 4.22 OADP](https://docs.redhat.com/it/documentation/openshift_container_platform/4.22/html/backup_and_restore/oadp-application-backup-and-restore).
