# Run in a separate PowerShell process against a reviewed checkout, without credentials.
$ErrorActionPreference = 'Stop'
$total=0
function Set-Content { param($Path) process { $null = $_ } }
function Start-Sleep { param($Seconds) }
function Get-Date { $script:clock++; [datetime]::UnixEpoch.AddMinutes(5*$script:clock) }
function Load-Helper($name) {
    $text=(Get-Content -LiteralPath (Get-Item "$PSScriptRoot/../chapters/0$n-*.md").FullName -Raw).Replace("`r","")
    $a=$text.IndexOf("function $name {")
    $b=$text.IndexOf("`n}",$a)
    if ($a -lt 0 -or $b -lt 0) { throw "Missing $name" }
    [scriptblock]::Create($text.Substring($a,$b-$a+2))
}
function Check($block,[bool]$wanted) {
    $ok=$true
    try { & $block | Out-Null } catch {
        if ($_.Exception.Message -like 'Unhandled*') { throw }
        $ok=$false
        $why=$_
    }
    if ($ok -ne $wanted) { throw "Unexpected result $n $case $why" }
    $script:total++
}
function Get-Fixture { $pod }
function Read-Fixture {
    $cmd=$args -join ' '
    if ($cmd -like '*get events *') { $data=@{items=@($eventFixture)} }
    elseif ($cmd -like '*get pods *') { $data=@{items=$pods} }
    elseif ($cmd -like '*get endpointslices *') { $data=@{items=@(@{endpoints=$eps;ports=@(@{port=8080})})} }
    elseif ($cmd -like '*get deployment api *') { $data=$deploymentFixture }
    elseif ($cmd -like '*exec client *') { $script:http++; return }
    elseif ($cmd -like '*get gateway *') { $data=$gateway }
    elseif ($cmd -like '*get httproute *') { $data=$route }
    else { throw "Unhandled $cmd" }
    ConvertTo-Json -Depth 20 -InputObject $data
}
foreach ($n in 21..29) { Set-Alias "Invoke-Ch0${n}Kubectl" Read-Fixture }
foreach ($n in 21..25) {
    Set-Alias "Get-Ch0${n}Pod" Get-Fixture
    . (Load-Helper "Wait-Ch0${n}Blocked")
    . (Load-Helper "Assert-Ch0${n}BlockedPod")
    foreach ($case in 'match','old-event','old-message','deleting','bound','wrong-reason','missing') {
        $cond=@{type='PodScheduled';status='False';reason='Unschedulable';message='Insufficient cpu'}
        $pod=@{metadata=@{uid='p'};spec=@{};status=@{phase='Pending';conditions=@($cond)}}
        $eventFixture=@{involvedObject=@{uid='p'};reason='FailedScheduling';message='Insufficient cpu'}
        switch ($case) {
            old-event {$eventFixture.involvedObject.uid='old'}
            old-message {$cond.message='untolerated taint'}
            deleting {$pod.metadata.deletionTimestamp='now'}
            bound {$pod.spec.nodeName='node1'}
            wrong-reason {$eventFixture.reason='Other'}
            missing {$pod.metadata.uid=''}
        }
        Check { & "Wait-Ch0${n}Blocked" demo 'Insufficient cpu' } ($case -eq 'match')
        Check { & "Assert-Ch0${n}BlockedPod" demo 'p' } ($case -notin 'bound','missing','deleting')
        Check { & "Assert-Ch0${n}BlockedPod" demo 'other' } $false
    }
}
$workers=@('node1','node2')
$apiUid='app'
$a=@{metadata=@{uid='p1'}}; $b=@{metadata=@{uid='p2'}}
$ipA='10.1.1.1'; $ipB='10.1.1.2'
foreach ($n in 25..28) {
    $name=@('Test-Ch025Api','Wait-Ch026Targets','Wait-Ch027Slices','Wait-Ch028Web')[$n-25]
    . (Load-Helper $name)
    foreach ($case in 'match','swapped','stale','duplicate','terminating','unready','changed','bad-held') {
        $http=0
        $deploymentFixture=@{metadata=@{uid='app';generation=2};spec=@{replicas=2};status=@{observedGeneration=2;availableReplicas=2;readyReplicas=2;updatedReplicas=2}}
        $ids=if ($n -eq 27) {1..3} else {1..2}
        $pods=@(foreach ($id in $ids) {
            @{metadata=@{uid="p$id"};spec=@{nodeName="node$id"};status=@{podIP="10.1.1.$id";conditions=@(@{type='Ready';status='True'})}}
        })
        $eps=@(foreach ($id in $ids) {
            @{targetRef=@{kind='Pod';uid="p$id"};conditions=@{ready=$true};addresses=@("10.1.1.$id")}
        })
        if ($n -eq 27) { $pods[2].status.conditions[0].status='False'; $eps[2].conditions.ready=$false }
        switch ($case) {
            swapped {$eps[0].targetRef.uid='p2';$eps[1].targetRef.uid='p1'}
            stale {$eps[1].targetRef.uid='old'}
            duplicate {$eps+=$eps[1]}
            terminating {$eps[1].conditions.terminating=$true}
            unready {$eps[0].conditions.ready=$false}
            changed {$deploymentFixture.metadata.uid='other'}
            bad-held {if ($n -eq 27) { $eps[2].addresses=@('10.2.2.2') }}
        }
        if (($case -eq 'changed' -and $n -ne 25) -or ($case -eq 'bad-held' -and $n -ne 27)) {continue}
        $want=$case -in 'match','duplicate'
        Check {
            switch ($n) {
                25 { Test-Ch025Api }
                26 { Wait-Ch026Targets 2 }
                27 { Wait-Ch027Slices echo 2 p3 }
                28 { Wait-Ch028Web web }
            }
        } $want
        if ($n -eq 25 -and $http -ne [int]$want) { throw 'Unexpected HTTP attempt' }
    }
}
$n=29
. (Load-Helper Wait-Ch029Route)
$gatewayUid='gateway'; $routeUid='route'
foreach ($case in 'match','broken','wrong-reason','stale','wrong-parent','wrong-backend','new-route','new-gateway','unattached') {
    $acceptedFixture=@{type='Accepted';status='True';observedGeneration=2}
    $programmed=@{type='Programmed';status='True';observedGeneration=2}
    $listenerFixture=@{name='http';conditions=@($acceptedFixture);attachedRoutes=1}
    $gateway=@{metadata=@{uid='gateway';generation=2};status=@{conditions=@($acceptedFixture,$programmed);listeners=@($listenerFixture)}}
    $resolve=@{type='ResolvedRefs';status='True';observedGeneration=2}
    $parentFixture=@{controllerName='traefik.io/gateway-controller';parentRef=@{name='web-gateway';sectionName='http'};conditions=@($acceptedFixture,$resolve)}
    $backend=@{name='web';port=80}
    $route=@{metadata=@{uid='route';generation=2};spec=@{rules=@(@{backendRefs=@($backend)})};status=@{parents=@($parentFixture)}}
    if ($case -in 'broken','wrong-reason') {
        $backend.name='missing-service';$resolve.status='False';$resolve.reason='BackendNotFound'
    }
    switch ($case) {
        wrong-reason {$resolve.reason='RefNotPermitted'}
        stale {$resolve.observedGeneration=1}
        wrong-parent {$parentFixture.parentRef.name='other'}
        wrong-backend {$backend.name='wrong'}
        new-route {$route.metadata.uid='replacement'}
        new-gateway {$gateway.metadata.uid='replacement'}
        unattached {$listenerFixture.attachedRoutes=0}
    }
    Check { Wait-Ch029Route $resolve.status } ($case -in 'match','broken')
}
"$total simulated cases passed"
