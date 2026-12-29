# Run only after reviewing the referenced chapter snippets, in a disposable
# checkout without credentials. The chapter helper below is an in-memory mock.
$ErrorActionPreference = 'Stop'
function Read-Section($number, $start, $stop) {
    $file = Get-Item "$PSScriptRoot/../chapters/$number-*.md"
    $text = (Get-Content -LiteralPath $file.FullName -Raw -Encoding UTF8).Replace("`r",'')
    $a = $text.IndexOf($start)
    $b = $text.IndexOf($stop, $a)
    if ($a -lt 0 -or $b -le $a) { throw "Section changed $number" }
    [scriptblock]::Create($text.Substring($a,$b-$a))
}
$drill = Read-Section '010' "Assert-Ch010Cluster`nif (`$target" '```'
$endpoints = Read-Section '010' 'function Assert-Ch010Endpoints' 'function Test-Ch010Web'
$recovery = Read-Section '010' "Invoke-Ch010Kubectl get nodes`nInvoke-Ch010Kubectl -n ch010 rollout status" '```'
$rollback = Read-Section '010' '$live = Invoke-Ch010Kubectl' 'Invoke-Ch010Kubectl -n ch010 rollout status'
$replace = Read-Section '001' '$after = (Invoke-Ch001Kubectl' 'Invoke-Ch001Kubectl -n ch001 get pods -l app=web -o ''custom-columns'
function Start-Sleep { param($Seconds) }
function Assert-Ch010Cluster {}
function Test-Ch010Web { $script:web++ }
function Pod($id,$name,$state='True') {
    $waiting = $state -eq 'pending'
    $condition = @{type='Ready';status=$state}
    if ($waiting) { $condition = @{type='PodScheduled';status='False';reason='Unschedulable'} }
    @{metadata=@{uid=$id};spec=@{nodeName=$name};status=@{phase=$(if ($waiting) {'Pending'} else {'Running'});conditions=@($condition)}}
}
$target = 'k8s-admin-ch010-worker'
$second = $target + '2'
function Invoke-Ch010Kubectl {
    $cmd = $args -join ' '
    if ($cmd -like 'get node *') {
        $uid = if ($case -eq 'new-node' -and $script:cordoned) {'other'} else {'node1'}
        return (@{metadata=@{uid=$uid};spec=@{unschedulable=$script:cordoned}} | ConvertTo-Json -Depth 9)
    }
    if ($cmd -like 'drain *') {
        $script:cordoned = $true
        if ($case -eq 'denied') { throw 'eviction denied' }
        return
    }
    if ($cmd -like 'uncordon *') { $script:cordoned=$false; $script:opened++; return }
    if ($cmd -like '*get endpointslices*') {
        $ids = if ($script:cordoned) { @('b','b') } elseif ($phase -eq 'recovery') { @('b','c') } else { @('a','b') }
        if ($case -eq 'extra-endpoint' -and $script:cordoned) { $ids += 'stale' }
        $eps = @(foreach ($id in $ids) { @{conditions=@{ready=$true};targetRef=@{kind='Pod';uid=$id}} })
        return (@{items=@(@{endpoints=$eps})} | ConvertTo-Json -Depth 10)
    }
    if ($cmd -like '*get pods *-o json') {
        $pods = @((Pod a $target),(Pod b $second))
        if ($script:cordoned) {
            $pods = @((Pod c '' pending),(Pod b $second))
            switch ($case) {
                survivor { $pods[1] = Pod d $second }
                identity { $pods[0] = Pod a '' pending }
                assigned { $pods[0] = Pod c $second pending }
                reason { $pods[0].status.conditions[0].reason = 'Unknown' }
                unhealthy { $pods[1] = Pod b $second False }
            }
        } elseif ($phase -eq 'recovery') {
            $pods = @((Pod c $target),(Pod b $second))
            if ($case -eq 'same-host') { $pods[0] = Pod c $second }
            if ($case -eq 'unready') { $pods[0] = Pod c $target False }
            if ($case -eq 'terminating') { $pods[0].metadata.deletionTimestamp = 'now' }
        }
        return (@{items=$pods} | ConvertTo-Json -Depth 10)
    }
    if ($cmd -like '*get deployment web -o json') {
        return (@{metadata=@{uid=$deploy};spec=@{template=@{metadata=@{annotations=@{'training.example.com/revision'=$annotation}}}}} | ConvertTo-Json -Depth 8)
    }
    if ($cmd -like '*rollout undo*') { $script:undo = $cmd; return }
    if ($cmd -match 'get nodes|get pods|describe pods|get events|rollout status|wait --for') { return }
    throw "Unexpected command $cmd"
}
$checks = 0
function Check($block, $pass) {
    $ok=$true
    try { & $block } catch { $ok=$false; $failure=$_ }
    if ($ok -ne $pass) { throw "$phase $case unexpected result $ok $failure" }
    $script:checks++
}
$phase = 'drain'
foreach ($case in 'healthy','survivor','identity','assigned','reason','unhealthy','extra-endpoint','denied','new-node') {
    $cordoned=$false; $opened=$web=0
    . $endpoints
    Check $drill ($case -eq 'healthy')
    if ($opened -ne [int]($case -ne 'new-node')) { throw "Incorrect uncordon $case" }
    if ($web -ne [int]($case -in 'healthy','new-node')) { throw "Incorrect HTTP step $case" }
}
$cordoned=$false
$phase='recovery'
foreach ($case in 'healthy','same-host','unready','terminating') { Check $recovery ($case -eq 'healthy') }
$phase='rollback'
$baseline=@{metadata=@{uid='original'}}
foreach ($case in 'healthy','other','wrong','empty') {
    $undo=''; $deploy='original'; $revision='7'; $annotation='2'
    switch ($case) { other {$deploy='other'} wrong {$annotation='1'} empty {$revision=''} }
    Check $rollback ($case -eq 'healthy')
    if (($undo -like '*--to-revision=7') -ne ($case -eq 'healthy')) { throw 'Rollback target' }
}
function Invoke-Ch001Kubectl { @{items=$result} | ConvertTo-Json -Depth 10 }
$phase='replacement'
$before=@((Pod a n),(Pod b n),(Pod c n))
foreach ($case in 'healthy','wrong','unready','extra') {
    $result=@((Pod b n),(Pod c n),(Pod d n))
    switch ($case) { wrong {$result[0]=Pod a n} unready {$result[1]=Pod c n False} extra {$result += (Pod e n)} }
    Check $replace ($case -eq 'healthy')
}
Write-Output "$checks simulated cases passed"
