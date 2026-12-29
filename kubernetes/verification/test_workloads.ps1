# Use only in a disposable checkout after reviewing chapters 011-020.
# Extracted helper code runs against test doubles. No cluster is required.
$ErrorActionPreference = 'Stop'
function Read-Example($n,$first,$end) {
    $file = Get-Item "$PSScriptRoot/../chapters/0$n-*.md"
    $text = (Get-Content -Raw -Encoding utf8 -LiteralPath $file.FullName).Replace("`r","")
    $a = $text.IndexOf($first)
    if ($a -lt 0) { throw "Missing $first" }
    $b = $text.IndexOf($end,$a+$first.Length)
    if ($b -lt 0) { throw "Missing $end" }
    $source = $text.Substring($a,$b-$a)
    if ($source -match '(?im)(?:^|\s)(?:docker|kind|kubectl|Remove-Item)\s') { throw 'Unexpected native invocation' }
    if ($end.StartsWith("}")) { $source+="}" }
    if ($end -eq "`n}") { $source+="`n}" }
    [scriptblock]::Create($source)
}
function Start-Sleep { param($Seconds) }
function Invoke-Mock {
    $cmd=$args -join ' '
    if ($cmd -like '*get pods *') {
        $items=@(foreach ($id in 1,2) {
            @{metadata=@{uid="pod$id"};status=@{podIP="10.0.0.$id";conditions=@(@{type='Ready';status='True'})}}
        })
        if ($case -eq 'unready') { $items[0].status.conditions[0].status='False' }
        return (@{items=$items}|ConvertTo-Json -Depth 12)
    }
    if ($cmd -like '*get endpointslices *') {
        $eps=@(foreach ($id in 1,2) {
            @{conditions=@{ready=$true};addresses=@("10.0.0.$id");targetRef=@{kind='Pod';uid="pod$id"}}
        })
        switch ($case) {
            swapped { $eps[0].targetRef.uid='pod2';$eps[1].targetRef.uid='pod1' }
            stale { $eps[1].targetRef.uid='old' }
            terminating { $eps[0].conditions.terminating=$true }
            duplicate { $eps+=$eps[0] }
            empty { $eps=@() }
        }
        return (@{items=@(@{endpoints=$eps})}|ConvertTo-Json -Depth 12)
    }
    if ($cmd -like '*get deployment web *') { return ($deploy|ConvertTo-Json -Depth 12) }
    if ($cmd -like '*rollout undo deployment/web --to-revision=7') { $script:undone=$true;return }
    if ($cmd -like '*get pvc data-*') { return ($claim|ConvertTo-Json -Depth 10) }
    if ($cmd -like 'get pv *') { return ($volumeFixture|ConvertTo-Json -Depth 10) }
    if ($cmd -like '*get job manual-*') { return ($jobFixture|ConvertTo-Json -Depth 10) }
    if ($cmd -like '*get configmap finalizer-demo *') { return ($marker|ConvertTo-Json -Depth 10) }
    throw "Unexpected command $cmd"
}
foreach ($n in 11..20) { Set-Alias -Name "Invoke-Ch0${n}Kubectl" -Value Invoke-Mock }
$total=0
function Test-Outcome($snippet, [bool]$expect) {
    $ok=$true
    try { & $snippet | Out-Null } catch {
        if ($_.Exception.Message -like 'Unexpected command*') { throw }
        $ok=$false; $problem=$_
    }
    if ($ok -ne $expect) { throw "Unexpected outcome $n $case $problem" }
    $script:total++
}
foreach ($n in 12,15) {
    $snippet=Read-Example $n "function Wait-Ch0${n}Endpoints" "`n}"
    . $snippet
    foreach ($case in 'healthy','duplicate','empty','stale','swapped','terminating','unready','changed') {
        $expected=if ($case -eq 'empty') {0} else {2}
        $original=if ($case -eq 'changed') {@('pod1','old')} else {@('pod1','pod2')}
        Test-Outcome { & "Wait-Ch0${n}Endpoints" $expected $original } ($case -in 'healthy','duplicate','empty')
    }
}
foreach ($n in 13,15) {
    $snippet=Read-Example $n '$live = Invoke-' "Invoke-Ch0${n}Kubectl -n ch0$n rollout status"
    $priorUid='d';$priorRevision='7'
    $changed=$updated=@{metadata=@{generation=8}}
    $key=if ($n -eq 13) {'example.com/revision'} else {'training.example.com/revision'}
    foreach ($case in 'healthy','changed','newer','paused','wrong') {
        $undone=$false
        $deploy=@{metadata=@{uid='d';generation=8};spec=@{template=@{metadata=@{annotations=@{$key='2'}}}}}
        switch ($case) {
            changed {$deploy.metadata.uid='other'}
            newer {$deploy.metadata.generation=9}
            paused {$deploy.spec.paused=$true}
            wrong {$deploy.spec.template.metadata.annotations[$key]='3'}
        }
        Test-Outcome $snippet ($case -eq 'healthy')
        if ($undone -ne ($case -eq 'healthy')) { throw 'Unexpected rollback attempt' }
    }
}
foreach ($n in 14,15) {
    $snippet=Read-Example $n ("$"+'demo = Invoke-Ch0'+$n+'Kubectl -n ch0'+$n+' get configmap finalizer-demo -o json | ConvertFrom-Json -ErrorAction Stop'+"`n"+'$m =') 'ConvertTo-Json -InputObject $operations'
    $demoUid='a'
    foreach ($case in 'healthy','uid','extra','active','other') {
        $marker=@{metadata=@{uid='a';name='finalizer-demo';namespace="ch0$n";resourceVersion='91';deletionTimestamp='now';finalizers=@('training.example.com/cleanup')};data=@{purpose='finalizer-lab'}}
        if ($n -eq 15) { $marker.data.purpose="safe deletion exercise" }
        switch ($case) {
            uid {$marker.metadata.uid='b'}
            extra {$marker.metadata.finalizers+='foreign'}
            active {$marker.metadata.deletionTimestamp=$null}
            other {$marker.metadata.namespace='other'}
        }
        Test-Outcome $snippet ($case -eq 'healthy')
    }
}
foreach ($n in 19,20) {
    $snippet=Read-Example $n '$currentClaim = Invoke-' "Invoke-Ch0${n}Kubectl -n ch0$n delete pvc"
    $claimUid='claim';$pvName='pv'
    foreach ($case in 'healthy','pv-rebound','claim-replaced','volume-deleting','claim-deleting','lost') {
        $claim=@{metadata=@{uid='claim'};spec=@{volumeName='pv'};status=@{phase='Bound'}}
        $volumeFixture=@{metadata=@{};spec=@{claimRef=@{uid='claim'}}}
        switch ($case) {
            pv-rebound {$volumeFixture.spec.claimRef.uid='other'}
            claim-replaced {$claim.metadata.uid='other'}
            volume-deleting {$volumeFixture.metadata.deletionTimestamp='now'}
            claim-deleting {$claim.metadata.deletionTimestamp='now'}
            lost {$claim.status.phase='Lost'}
        }
        Test-Outcome $snippet ($case -eq 'healthy')
    }
    $snippet=Read-Example $n '$manual = Invoke-' "}`n`$"
    $stampKey='batch.kubernetes.io/cronjob-scheduled-timestamp'
    $occurrence=@{metadata=@{uid='scheduled'}}
    foreach ($case in 'healthy','same','missing','stamp') {
        $jobFixture=@{metadata=@{uid='manual';annotations=@{'cronjob.kubernetes.io/instantiate'='manual'}}}
        switch ($case) {
            same {$jobFixture.metadata.uid='scheduled'}
            missing {$jobFixture.metadata.annotations=@{}}
            stamp {$jobFixture.metadata.annotations[$stampKey]='2026-12-29T05:00:00Z'}
        }
        Test-Outcome $snippet ($case -eq 'healthy')
    }
}
Write-Output "$total simulated outcomes passed"
