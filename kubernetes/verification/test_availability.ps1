# Only run on reviewed sources, in a fresh process. All API calls are mocked.
$ErrorActionPreference='Stop'
function kubectl {
    $script:LASTEXITCODE = 0
    if ($args -contains 'deployment') {return ($dep | ConvertTo-Json -Depth 8)}
    if ($args -contains 'replicasets') {return (@{items=@($rs)} | ConvertTo-Json -Depth 8)}
    throw "Unexpected command $args"
}
$demoUid='original'
$count=0
foreach ($n in 53,54,55) {
    $src=(Get-Content -Raw "$PSScriptRoot/../chapters/0$n-*.md").Replace("`r","")
    $name="Test-Ch0${n}Owners"
    $start=$src.IndexOf("function $name")
    $end=$src.IndexOf("`n}",$start)
    . ([scriptblock]::Create($src.Substring($start,$end-$start+2)))
    foreach ($case in 'valid','other-ns','scaled','replaced','detached','wrong-rs','foreign','deleting','no-uid') {
        $dep=@{metadata=@{uid=$demoUid};spec=@{replicas=3}}
        $rs=@{metadata=@{uid='rs';ownerReferences=@(@{controller=$true;kind='Deployment';uid=$demoUid})}}
        $pod=@{metadata=@{namespace="ch0$n";uid='pod';ownerReferences=@(@{controller=$true;kind='ReplicaSet';uid='rs'})}}
        switch ($case) {
            other-ns {$pod.metadata.namespace='default'}
            scaled {$dep.spec.replicas=4}
            replaced {$dep.metadata.uid='other'}
            detached {$pod.metadata.ownerReferences[0].controller=$false}
            wrong-rs {$pod.metadata.ownerReferences[0].uid='unrelated'}
            foreign {$rs.metadata.ownerReferences[0].uid='other'}
            deleting {$rs.metadata.deletionTimestamp='2026-12-01T01:01:01Z'}
            no-uid {$pod.metadata.uid=''}
        }
        $ok=$true
        try { & $name @($pod) } catch {
            if ($_.Exception.Message -notmatch 'Unverified Pod owner|Deployment replaced') {throw}
            $ok=$false
        }
        if ($ok -ne ($case -eq 'valid')) {throw "Unexpected $name $case"}
        $count++
    }
}
"$count ownership checks passed"
