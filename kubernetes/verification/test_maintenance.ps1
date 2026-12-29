# Run in a fresh PowerShell process against reviewed files and no live credentials.
$ErrorActionPreference='Stop'
$total=0
function Example($n,$name) {
    $file=Get-Item "$PSScriptRoot/../chapters/0$n-*.md"
    $src=(Get-Content -Raw -LiteralPath $file.FullName).Replace("`r","")
    $a=$src.IndexOf("function $name")
    if ($a -lt 0) { throw "Missing $name" }
    $b=$src.IndexOf("`n}",$a)
    [scriptblock]::Create($src.Substring($a,$b-$a+2))
}
function Check([scriptblock]$block,[bool]$expected) {
    $ok=$true
    try { & $block | Out-Null } catch {
        if ($_.Exception.Message -like 'Unexpected command*') { throw }
        $ok=$false
        $problem=$_
    }
    if ($ok -ne $expected) { throw "Unexpected result $n $case $problem" }
    $script:total++
}
function Start-Sleep { if ($args -contains 3) {throw "No convergence"} }
function Invoke-Mock {
    $cmd = $args -join ' '
    if ($cmd -like '*get pdb *') { return ($pdb | ConvertTo-Json -Depth 10) }
    if ($cmd -like '*get lease *') {
        $script:reads++
        if ($reads -eq 2) {
            if ($case -ne 'stale') {$lease.spec.renewTime = '2026-12-29T01:02:40Z'}
            if ($case -eq 'swapped') {$lease.metadata.uid='other'}
        }
        return ($lease | ConvertTo-Json -Depth 10)
    }
    if ($cmd -eq 'uncordon worker') { $script:opened++; return }
    throw "Unexpected command $cmd"
}
function Invoke-Ch047Kubectl { Invoke-Mock @args }
function Invoke-Ch050Kubectl { Invoke-Mock @args }
function Mock-Worker {
    $spec = @{unschedulable=($opened -eq 0)}
    if ($case -in "expected","effect") {
        $spec.taints=@(@{key="node.kubernetes.io/unschedulable";effect="NoSchedule"})
        if ($case -eq "effect") {$spec.taints[0].effect="NoExecute"}
    }
    if ($case -eq 'taint' -and $reads -eq 2) { $spec.taints=@(@{key='quarantine'}) }
    @{spec=$spec}
}
function Get-Ch047Worker { Mock-Worker }
function Get-Ch050Worker { Mock-Worker }
function Test-Ch047Http { if ($case -eq 'outage') {throw 'HTTP failed'} }
function Test-Ch050Http { Test-Ch047Http }
function Get-Ch047Targets { 'pod1' }
function Get-Ch050Targets { 'pod1' }
function kubectl {
    if ($args -notcontains 'drain') { throw 'Unexpected command kubectl' }
    $script:LASTEXITCODE = [int]($case -ne 'success')
    if ($case -eq 'timeout') { 'timeout' } else { 'Cannot evict pod as it would violate the pod disruption budget.' }
}
$node='worker'
$workerIds=@{worker='worker-id'}
$budgetUid='budget'
$original=@('pod1')
$cordonedHere=$true
foreach ($n in 47,50) {
    $reads=$opened=0
    . (Example $n "Wait-Ch0${n}Budget")
    . (Example $n "Restore-Ch0${n}Worker")
    . (Example $n "Test-Ch0${n}BlockedDrain")
    $app=if ($n -eq 47) {'maintenance-demo'} else {'maintenance-api'}
    foreach ($case in 'healthy','extra','wrong','replaced','terminating','pending','stale','policy','capacity') {
        $pdb=@{
            metadata=@{uid='budget';generation=1}
            spec=@{minAvailable=2;selector=@{matchLabels=@{app=$app}}}
            status=@{observedGeneration=1;currentHealthy=2;desiredHealthy=2;expectedPods=2;disruptionsAllowed=0}
        }
        switch ($case) {
            extra {$pdb.spec.selector.matchLabels.other='unexpected'}
            wrong {$pdb.spec.selector.matchLabels.app='different'}
            replaced {$pdb.metadata.uid='other'}
            terminating {$pdb.metadata.deletionTimestamp='2026-12-29T00:00:00Z'}
            pending {$pdb.status.disruptedPods=@{pod1='2026-12-29T00:00:00Z'}}
            stale {$pdb.status.observedGeneration=0}
            policy {$pdb.spec.unhealthyPodEvictionPolicy='AlwaysAllow'}
            capacity {$pdb.status.currentHealthy=3; $pdb.status.expectedPods=3; $pdb.status.disruptionsAllowed=1}
        }
        if ($case -eq 'capacity') {Check { & "Wait-Ch0${n}Budget" 3 1 } $true}
        else {Check { & "Wait-Ch0${n}Budget" 2 0 } ($case -eq 'healthy')}
        if ($case -eq 'healthy') {
            foreach ($case in 'blocked','timeout','success') {
                Check { & "Test-Ch0${n}BlockedDrain" } ($case -eq 'blocked')
            }
        }
    }
    foreach ($case in 'healthy','expected','effect','stale','swapped','wrong-owner','outage','taint','not-ours') {
        $reads=$opened=0
        $cordonedHere=$case -ne 'not-ours'
        $lease=@{metadata=@{uid='lease';ownerReferences=@(@{kind='Node';name='worker';uid='worker-id'})}
                 spec=@{holderIdentity='worker';renewTime='2026-12-29T01:02:10Z'}}
        if ($case -eq 'wrong-owner') { $lease.metadata.ownerReferences[0].uid='other' }
        Check { & "Restore-Ch0${n}Worker" } ($case -in 'healthy','expected')
        if ($opened -ne [int]($case -in 'healthy','expected')) { throw "Unexpected uncordon $case" }
    }
    $cordonedHere=$true
}
"$total maintenance cases passed"

# Exercise the initial diagnostic without invoking kubectl or creating a grant.
$src=(Get-Content -Raw "$PSScriptRoot/../chapters/041-*.md").Replace("`r","")
$start=$src.IndexOf('$result = & kubectl')
$stop=$src.IndexOf('```',$start)
if ($start -lt 0 -or $stop -le $start) {throw 'Missing log control'}
$control=[scriptblock]::Create($src.Substring($start,$stop-$start))
$sa='system:serviceaccount:ch041:incident-reader'
function kubectl {
    if ($args -notcontains 'logs') {throw 'Unexpected command logs'}
    $script:LASTEXITCODE=[int]($case -ne 'success')
    switch ($case) {
        'expected' {"Forbidden: $sa cannot get resource pods/log"}
        'success' {'ch041-log-ready'}
        'network' {'connection refused'}
        'impersonation' {"Forbidden: operator cannot impersonate $sa"}
        'wrong' {"Forbidden: $sa cannot get resource pods"}
    }
}
foreach ($case in 'expected','success','network','impersonation','wrong') {
    Check $control ($case -eq 'expected')
}
'5 log control cases passed'
