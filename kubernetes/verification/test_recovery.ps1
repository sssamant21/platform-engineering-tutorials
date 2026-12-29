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
function Read-Data {
    $cmd=$args -join ' '
    if ($cmd -like "*get secret *") {
        if ($cmd -like "*resourceVersion*") { if ($case -ne "missing-version") { return "15" }; return }
        if ($case -eq "replaced") { return "other" }; return "uid"
    }
    if ($cmd -like "*get deployment *--ignore-not-found*") { return $responseId }
    if ($cmd -like '*get deployment *') { $obj=$deployment }
    elseif ($cmd -like '*get replicasets *') { $obj=@{items=@($rs)} }
    elseif ($cmd -like '*get pods *') { $obj=@{items=@($candidate)} }
    elseif ($cmd -like '*get volumesnapshotcontent *') { $obj=$contentFixture }
    elseif ($cmd -like '*get volumesnapshot *') { $obj=$snapFixture }
    elseif ($cmd -like '*get pvc *') { $obj=$pvc }
    elseif ($cmd -like '*get pv *') { $obj=$pv }
    elseif ($cmd -like '*df -Pk /data') { return $df }
    elseif ($cmd -like '*sha256sum /data/marker.txt') { return $digestLine }
    elseif ($cmd -like '*cat /data/probe.txt') { return $marker }
    elseif ($cmd -like '*cat /data/marker.txt') { return $marker }
    elseif ($cmd -like 'get namespace *') { return $namespaceId }
    else { throw "Unexpected command $cmd" }
    ConvertTo-Json -InputObject $obj -Depth 20
}
foreach ($n in 31..40) { Set-Alias "Invoke-Ch0${n}Kubectl" Read-Data }
function Wait-Ch033Pod { param($Name) }
function Assert-Ch034Volume {}
$n=31
. (Example 31 Assert-Ch031Binding)
$claimUid='claim'; $pvUid='pv'
foreach ($case in 'good','claim','reused','pv','policy','deleting','path','lost') {
    $pvc=@{metadata=@{uid='claim'};status=@{phase='Bound'};spec=@{volumeName='ch031-static-pv'}}
    $pv=@{metadata=@{uid='pv'};status=@{phase='Bound'};spec=@{claimRef=@{uid='claim';namespace='ch031';name='data'};persistentVolumeReclaimPolicy='Retain';hostPath=@{path='/tmp/ch031-pv-data'}}}
    switch ($case) {
        claim {$pvc.metadata.uid='new'}
        reused {$pv.spec.claimRef.uid='new'}
        pv {$pv.metadata.uid='new'}
        policy {$pv.spec.persistentVolumeReclaimPolicy='Delete'}
        deleting {$pv.metadata.deletionTimestamp='now'}
        path {$pv.spec.hostPath.path='/tmp/other'}
        lost {$pvc.status.phase='Lost'}
    }
    Check { Assert-Ch031Binding } ($case -eq 'good')
}
$token='Marker'
foreach ($n in 32,33,34) {
    . (Example $n "Test-Ch0${n}Marker")
    foreach ($case in 'good','other','duplicate','case','absent') {
        $marker=switch ($case) {
            good {'Marker'}
            other {'different'}
            duplicate {'Marker';'Marker'}
            case {'marker'}
            absent {$null}
        }
        Check { & "Test-Ch0${n}Marker" reader marker.txt } ($case -eq 'good')
    }
}
foreach ($n in 32,34,35) {
    . (Example $n "Get-Ch0${n}Blocks")
    foreach ($case in 'good','wrong-mount','invalid','short') {
        $df=switch ($case) {
            good {'disk 2097152 20 2097132 1% /data'}
            wrong-mount {'disk 2097152 20 2097132 1% /'}
            invalid {'disk 2Gi 20 2097132 1% /data'}
            short {'disk 2097152 /data'}
        }
        Check { if ((& "Get-Ch0${n}Blocks") -ne 2097152) {throw 'Bad count'} } ($case -eq 'good')
    }
}
$n=34
. (Example 34 Assert-Ch034Snapshot)
$snapUid='s';$contentUid='c';$contentName='content';$driver='driver';$snapPolicy='Retain'
$vsClass=@{deletionPolicy='Retain'};$snapClass='class';$handle='source';$snapshotHandle='snap'
foreach ($case in 'good','deleting','pending','error','ref','driver','class','policy','source','handle','content','snapshot') {
    $snapFixture=@{metadata=@{uid='s'};status=@{readyToUse=$true;boundVolumeSnapshotContentName='content'};spec=@{source=@{persistentVolumeClaimName='source-data'};volumeSnapshotClassName='class'}}
    $contentFixture=@{metadata=@{uid='c'};status=@{readyToUse=$true;snapshotHandle='snap'};spec=@{volumeSnapshotRef=@{uid='s';name='source-snapshot';namespace='ch034'};driver='driver';source=@{volumeHandle='source'};volumeSnapshotClassName='class';deletionPolicy='Retain'}}
    switch ($case) {
        deleting {$snapFixture.metadata.deletionTimestamp='now'}
        pending {$contentFixture.status.readyToUse=$false}
        error {$snapFixture.status.error=@{message='failure'}}
        ref {$contentFixture.spec.volumeSnapshotRef.uid='other'}
        driver {$contentFixture.spec.driver='other'}
        class {$contentFixture.spec.volumeSnapshotClassName='other'}
        policy {$contentFixture.spec.deletionPolicy='Delete'}
        source {$contentFixture.spec.source.volumeHandle='other'}
        handle {$contentFixture.status.snapshotHandle='other'}
        content {$contentFixture.metadata.uid='other'}
        snapshot {$snapFixture.metadata.uid='other'}
    }
    Check { Assert-Ch034Snapshot } ($case -eq 'good')
}
$n=35
. (Example 35 Get-Ch035Digest)
$hash='a'*64
foreach ($case in 'good','path','duplicate','invalid') {
    $digestLine=switch ($case) {
        good {"$hash  /data/marker.txt"}
        path {"$hash  /other"}
        duplicate {"$hash  /data/marker.txt";"$hash  /data/marker.txt"}
        invalid {"bad /data/marker.txt"}
    }
    Check { if ((Get-Ch035Digest) -cne $hash) { throw 'Bad digest' } } ($case -eq 'good')
}
$n=37
. (Example 37 Assert-Ch037Replaced)
foreach ($case in 'good','restart','stale','duplicate','missing') {
    $now=switch ($case) {
        good {'p3/c,p4/d'}
        restart {'p1/z,p4/d'}
        stale {'p2/b,p3/c'}
        duplicate {'p3/c,p3/c'}
        missing {'p3/c'}
    }
    Check { Assert-Ch037Replaced 'p1/a,p2/b' $now } ($case -eq 'good')
}
foreach ($n in 38,40) {
    . (Example $n "Assert-Ch0${n}ImageFailure")
    $deploymentUid='d'
    foreach ($case in 'good','wrong-deployment','wrong-parent','foreign','pull','tag','unscheduled','unrelated','deleting','wrong-template') {
        $appName=if ($n -eq 38) {'nginx'} else {'app'}
        $repo=if ($n -eq 38) {'nginx'} else {'busybox'}
        $container=@{name=$appName;image="${repo}:ch0$n-absent";imagePullPolicy='Never'}
        $deployment=@{metadata=@{uid='d'};spec=@{template=@{spec=@{containers=@($container.Clone())}}}}
        $rs=@{metadata=@{uid='rs';ownerReferences=@(@{controller=$true;kind='Deployment';uid='d'})}}
        $stateFixture=@{name=$appName;state=@{waiting=@{reason='ErrImageNeverPull'}}}
        $candidate=@{metadata=@{uid='p';ownerReferences=@(@{controller=$true;kind='ReplicaSet';uid='rs'})};spec=@{nodeName='worker';containers=@($container)};status=@{containerStatuses=@($stateFixture)}}
        switch ($case) {
            wrong-deployment {$deployment.metadata.uid='other'}
            wrong-parent {$rs.metadata.ownerReferences[0].uid='other'}
            foreign {$candidate.metadata.ownerReferences[0].uid='other'}
            pull {$container.imagePullPolicy='Always'}
            tag {$container.image='other'}
            unscheduled {$candidate.spec.nodeName=''}
            unrelated {$stateFixture.state.waiting.reason='ImagePullBackOff'}
            deleting {$candidate.metadata.deletionTimestamp='now'}
            wrong-template {$deployment.spec.template.spec.containers[0].image='other'}
        }
        Check { & "Assert-Ch0${n}ImageFailure" } ($case -eq 'good')
    }
}
$n=39
. (Example 39 Assert-Ch039Target)
$uids=@{stage='ns'}
foreach ($case in 'first','same','replaced','namespace','missing','foreign') {
    $deploymentIds=@{stage='d'}
    $namespaceId='ns'
    $responseId='d'
    switch ($case) {
        first {$deploymentIds=@{};$responseId=$null}
        replaced {$responseId='new'}
        namespace {$namespaceId='other'}
        missing {$responseId=$null}
        foreign {$deploymentIds=@{}}
    }
    Check { Assert-Ch039Target stage web } ($case -in 'same','first')
}
function kubectl {
    $script:payload=($input | ConvertFrom-Json)
    $script:LASTEXITCODE=0
}
$labConfig='fixture'
$secretUid='uid'
$tokens=@{A='fixture-a';B='fixture-b'}
foreach ($n in 36,37) {
    $fn=if ($n -eq 36) {'Set-Ch036Dummy'} else {'Set-Ch037Secret'}
    . (Example $n $fn)
    foreach ($case in 'create','replace','replaced','missing-version') {
        $payload=$null
        Check {
            if ($n -eq 36) {
                if ($case -eq 'create') {Set-Ch036Dummy create} else {Set-Ch036Dummy replace}
            } else {
                if ($case -eq 'create') {Set-Ch037Secret A -Initial} else {Set-Ch037Secret B}
            }
        } ($case -in 'create','replace')
        if ($case -eq 'create' -and (!$payload.stringData -or $payload.metadata.uid)) { throw 'Invalid create payload' }
        if ($case -eq 'replace' -and ($payload.metadata.uid -cne 'uid' -or $payload.metadata.resourceVersion -cne '15')) { throw 'Missing update precondition' }
        if ($case -in 'replaced','missing-version' -and $payload) { throw 'Unexpected Secret write' }
    }
}
"$total simulated cases passed"
