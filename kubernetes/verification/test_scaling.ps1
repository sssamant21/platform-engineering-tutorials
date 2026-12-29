# Run in a fresh process on reviewed chapters. No real kubectl calls or waits.
$ErrorActionPreference='Stop'
function Example($n,$needle) {
    $s=(Get-Content -Raw "$PSScriptRoot/../chapters/0$n-*.md").Replace("`r","")
    $blocks=@([regex]::Matches($s,'(?ms)^```powershell\n(.*?)^```') | ForEach-Object {
        if ($_.Groups[1].Value.Contains($needle)) {$_.Groups[1].Value}
    })
    if ($blocks.Count -ne 1) {throw "Expected one block for $needle"}
    return $blocks[0]
}
function Confirm-Ch066Namespace {}
function Confirm-Ch067Namespace {}
function Confirm-Ch070Namespace {}
function Start-Sleep {
    $script:step++
    if ($step -gt 6) {throw 'Unexpected extra iteration'}
}
function AsJson($item) { $item | ConvertTo-Json -Compress -Depth 20 }
function kubectl {
    $script:LASTEXITCODE=0
    $cmd=$args -join ' '
    if ($n -eq 67) {
        if ($cmd -match 'get deployment') {return AsJson @{metadata=@{uid='target'}}}
        if ($cmd -match 'get vpa') {return AsJson $vpaFixture}
        if ($cmd -match 'describe vpa') {return}
        throw "Unexpected $cmd"
    }
    if ($n -eq 68) {
        if ($cmd -match 'get namespace') {return 'ns'}
        if ($cmd -match 'create -f') {return 'pod'}
        if ($cmd -match 'describe pod|-o yaml') {return}
        if ($cmd -match 'get events') {
            if ($case -eq 'event-error') {$script:LASTEXITCODE=1}
            return
        }
        if ($cmd -match 'get pod') {
            if ($step -eq 0) {return AsJson @{metadata=@{uid='pod'};status=@{phase='Pending'}}}
            return AsJson $podFixture
        }
        throw "Unexpected $cmd"
    }
    $growing=$step -eq 1
    $r=if ($growing -or ($case -eq 'no-recovery' -and $step -gt 1)) {2} else {1}
    $pct=if ($growing -and $case -ne 'no-high') {85} else {15}
    if ($cmd -match 'get hpa') {
        $hpa=@{metadata=@{uid='h';generation=1}
            spec=@{minReplicas=1;maxReplicas=3;scaleTargetRef=@{kind='Deployment';name='demo';apiVersion='apps/v1'}
                metrics=@(@{type='Resource';resource=@{name='cpu';target=@{type='Utilization';averageUtilization=60}}})}
            status=@{observedGeneration=1;desiredReplicas=$r;currentReplicas=$r
                conditions=@(@{type='AbleToScale';status='True'},@{type='ScalingActive';status='True'})
                currentMetrics=@(@{type='Resource';resource=@{name='cpu';current=@{averageUtilization=$pct}}})}}
        if ($case -eq 'optional') {$hpa.status.Remove('observedGeneration')}
        if ($growing) {
            switch ($case) {
                changed {$hpa.metadata.generation=2;$hpa.status.observedGeneration=2}
                stale {$hpa.status.observedGeneration=0}
                inactive {$hpa.status.conditions[1].status='False'}
                missing {$hpa.status.currentMetrics=@()}
                replacement {$hpa.metadata.uid='different'}
                wrong-target {$hpa.spec.scaleTargetRef.name='other'}
            }
        }
        return AsJson $hpa
    }
    if ($cmd -match 'get deployment') {
        $dep=@{metadata=@{uid='dep';name='demo';generation=$step+1}
            spec=@{replicas=$r;template=@{metadata=@{labels=@{app='demo'}}}}
            status=@{observedGeneration=$step+1;replicas=$r;updatedReplicas=$r;availableReplicas=$r;readyReplicas=$r}}
        if ($growing) {
            switch ($case) {
                rollout {$dep.spec.template.metadata.labels.app='other'}
                unavailable {$dep.status.availableReplicas=1}
                stale-deployment {$dep.status.observedGeneration=1}
            }
        }
        return AsJson $dep
    }
    if ($cmd -match 'create -f') {return 'client'}
    if ($cmd -match 'get pod') {
        $phase=if ($step -lt 2) {'Running'} else {'Succeeded'}
        $id=if ($case -eq 'client-replaced') {'other'} else {'client'}
        $code=if ($case -eq 'failed-exit') {1} else {0}
        return AsJson @{metadata=@{uid=$id};status=@{phase=$phase;containerStatuses=@(
            @{name='load';restartCount=0;state=@{terminated=@{exitCode=$code}}})}}
    }
    if ($cmd -match 'logs load-client') {
        $line='success 100 errors 0 seconds 180'
        if ($n -eq 70) {$line+=' success_rps 0.56 success_p95_ms 140.3'}
        if ($case -eq 'duplicate') {$line}
        if ($case -eq 'errors') {return $line.Replace('errors 0','errors 2')}
        return $line
    }
    if ($cmd -match 'describe hpa|get events') {return}
    throw "Unexpected $cmd"
}
function CheckCase($block,$expected) {
    $script:step=0
    $ok=$true
    try { & $block | Out-Null } catch {
        if ($_.Exception.Message -like 'Unexpected *' -and $_.Exception.Message -notmatch 'Unexpected HPA|Unexpected scheduling') {throw}
        $ok=$false
        $err=$_
    }
    if ($ok -ne $expected) {throw "Chapter $n case $case failed: $err"}
    $script:total++
}
$total=0
foreach ($n in 66,70) {
    $src=Example $n "function Get-Ch0${n}Scale"
    $src=$src -replace '\$timer.Elapsed.TotalSeconds -lt (480|600)', '$step -lt 3'
    $block=[scriptblock]::Create($src)
    foreach ($case in 'valid','optional','changed','stale','inactive','missing','replacement','wrong-target',
             'rollout','unavailable','stale-deployment','no-high','no-recovery','duplicate','errors','failed-exit','client-replaced') {
        CheckCase $block ($case -in 'valid','optional')
    }
}
"$total HPA timeline cases passed"
$n=67
$workloadUid='target'
$vpaUid='vpa'
$block=[scriptblock]::Create((Example 67 '$provided ='))
foreach ($case in 'valid','missing','NoPodsMatched','ConfigUnsupported','mode','no-cpu') {
    $vpaFixture=@{metadata=@{uid='vpa'};spec=@{targetRef=@{kind='Deployment';apiVersion='apps/v1';name='vpa-demo'}
        updatePolicy=@{updateMode='Off'}};status=@{conditions=@(@{type='RecommendationProvided';status='True'})
        recommendation=@{containerRecommendations=@(@{containerName='worker';target=@{cpu='50m';memory='128Mi'}})}}}
    if ($case -eq 'missing') {$vpaFixture.status.conditions=@()}
    if ($case -in 'ConfigUnsupported','NoPodsMatched') {$vpaFixture.status.conditions+=@{type=$case;status='True'}}
    if ($case -eq 'mode') {$vpaFixture.spec.updatePolicy.updateMode='Initial'}
    if ($case -eq 'no-cpu') {$vpaFixture.status.recommendation.containerRecommendations[0].target.Remove('cpu')}
    CheckCase $block ($case -eq 'valid')
}
$n=68
$nsUid='ns'
$block=[scriptblock]::Create((Example 68 '$checkPod ='))
foreach ($case in 'valid','replaced','assigned','event-error','failed') {
    $podFixture=@{metadata=@{uid='pod'};spec=@{};status=@{phase='Pending';conditions=@(
        @{type='PodScheduled';status='False';reason='Unschedulable'})}}
    if ($case -eq 'replaced') {$podFixture.metadata.uid='other'}
    if ($case -eq 'assigned') {$podFixture.spec.nodeName='worker'}
    if ($case -eq 'failed') {$podFixture.status.phase='Failed'}
    CheckCase $block ($case -eq 'valid')
}
$fit=& ([scriptblock]::Create((Example 69 '$allocatableMilli =')))
if ($fit.RequestMilli -ne 920 -or $fit.FreeBeforeMilli -ne 800 -or $fit.FitsCPU -or
    $fit.ShortfallMilli -ne 120 -or $fit.AdditionalIdenticalPodsByCPU -ne 0) {throw 'CPU fit'}
"$total cases plus CPU placement passed"

# Check previous and current log selection independently of waiting state.
function Get-Ch061Object { $againFixture }
function Get-Ch062Pod { if ($script:podReads++ -eq 0) {$p} else {$againFixture} }
function Get-Ch063Pod { $againFixture }
function Get-Ch065Object { if ($script:podReads++ -eq 0) {$p} else {$againFixture} }
function kubectl {
    if ($args -notcontains 'logs') {throw "Unexpected command $args"}
    $script:LASTEXITCODE=0
    if ($args -contains '--previous') {$script:reads+='P'} else {$script:reads+='C'}
}
$podUid='original'
$container='demo'
$startTotal=$total
foreach ($n in 61,62,63,65) {
    $text=Example $n 'Previous runtime ID missing'
    $block=[scriptblock]::Create($text.Replace('REPLACE_WITH_CONTAINER','demo').Replace('REPLACE_WITH_WORKER_CONTAINER','demo'))
    foreach ($case in 'both','waiting','no-current','no-previous','replacement','changed-id') {
        $reads=''
        $podReads=0
        $c=@{name='demo';containerID='current';restartCount=1;state=@{running=@{}}
             lastState=@{terminated=@{containerID='previous';exitCode=42}}}
        $expected='PC'
        switch ($case) {
            waiting {$c.state=@{waiting=@{reason='CrashLoopBackOff'}};$expected='P'}
            no-current {$c.Remove('containerID');$expected='P'}
            no-previous {$c.lastState.terminated.Remove('containerID');$expected='C'}
        }
        $p=[pscustomobject]@{metadata=@{uid='original'};status=@{containerStatuses=@($c)}}
        $againFixture=AsJson $p | ConvertFrom-Json
        if ($case -eq 'replacement') {$againFixture.metadata.uid='other'}
        if ($case -eq 'changed-id') {$againFixture.status.containerStatuses[0].containerID='CURRENT'}
        CheckCase $block ($case -notin 'replacement','changed-id') 3>$null
        if ($reads -cne $expected) {throw "Chapter $n $case expected $expected got $reads"}
    }
}
"$($total-$startTotal) log attribution checks passed"
