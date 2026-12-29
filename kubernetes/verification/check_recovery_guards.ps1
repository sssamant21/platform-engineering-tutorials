# Run only against a trusted checkout. All cluster and AWS calls below are local doubles.
$ErrorActionPreference = 'Stop'
$cases = 0
function Check($label, $action, $failure = '') {
    $reason = ''
    try { $null = & $action } catch { $reason = $_.Exception.Message }
    if ($reason -cne $failure) { throw "$label expected [$failure], got [$reason]" }
    $script:cases++
}
function kubectl { $script:LASTEXITCODE = 0; $reply | ConvertTo-Json -Depth 10 }
function Invoke-Ch079Aws {
    if ($args[0] -eq 'sts') { return '{"Account":"123","Arn":"user"}' }
    return (@{cluster=$active} | ConvertTo-Json)
}
function Invoke-Ch079Kube { 'https://lab' }
function Get-Ch074Object($ns,$resource,$name) {
    if ($resource -eq 'backups.velero.io') { return $liveBackup }
    return $reply
}
foreach ($n in 73,74,77,78,79,80) {
    $markdown = Get-Content "$PSScriptRoot/../chapters/0$n-*.md" -Raw
    $blocks = [regex]::Matches($markdown,'(?ms)^function (Confirm-Ch073Store|Wait-Ch073Job|Confirm-Ch074Backup|Confirm-Ch077Capacity|Confirm-Ch079Target|New-Ch078Resources|New-Ch080Resources)\b.*?^}')
    foreach ($block in $blocks) { . ([scriptblock]::Create($block.Value)) }
}
$location = @{metadata=@{uid='loc'; generation=2}}
$reply = @{metadata=$location.metadata.Clone(); status=@{phase='Available'}; spec=@{accessMode='ReadWrite'}}
Check 'source' { Confirm-Ch073Store }
$reject = 'Backup storage changed or unavailable'
$reply.metadata.generation = 3
Check 'changed prefix' { Confirm-Ch073Store } $reject
$reply.metadata.generation = 2
$reply.spec.accessMode = 'ReadOnly'
Check 'read only source' { Confirm-Ch073Store } $reject
$bsl='lab'
$copyUid='copy'
$liveBackup = @{metadata=@{uid=$copyUid}; spec=@{storageLocation=$bsl;includedNamespaces=@('ch073-source')}
    status=@{phase='Completed'; completionTimestamp='2026-01-01T10:00:00Z';expiration=[DateTimeOffset]::UtcNow.AddDays(1)}}
Check 'target' { Confirm-Ch074Backup }
$reject = 'Backup or recovery location changed or expired'
$reply.metadata.generation = 3
Check 'target prefix' { Confirm-Ch074Backup } $reject
$reply.metadata.generation = 2
$liveBackup.status.expiration = [DateTimeOffset]::UtcNow.AddMinutes(-1)
Check 'expired' { Confirm-Ch074Backup } $reject
$reply=$liveBackup
Check 'completed phase only' { Wait-Ch073Job backups lab copy }
$reply.status.completionTimestamp=$null
Check 'missing completion' { Wait-Ch073Job backups lab copy } 'Review completion time, warnings and errors before proceeding'
Check 'wrong UID' { Wait-Ch073Job backups lab wrong } 'Velero job replaced or deleting'
$condition=@{type='Ready';status='True';observedGeneration=4}
$reply=@{metadata=@{generation=4};status=@{conditions=@($condition)}}
Check 'ready' { Confirm-Ch077Capacity }
$reject='Check current Ready condition for ec2nodeclasses.karpenter.k8s.aws'
$condition.observedGeneration=3
Check 'stale' { Confirm-Ch077Capacity } $reject
$condition.observedGeneration=4
$reply.metadata.deletionTimestamp='2026-01-01T10:00:00Z'
Check 'terminating' { Confirm-Ch077Capacity } $reject
$expectedAccount='123'; $approvedCaller='user'; $expectedArn='lab'; $created079=100
$active=@{arn='lab'; status='ACTIVE'; createdAt=100; endpoint='https://lab'}
$kube = (New-TemporaryFile).FullName
try {
    $kubeHash079=(Get-FileHash -LiteralPath $kube).Hash
    Check 'target' { Confirm-Ch079Target }
    $active.createdAt=200
    Check 'recreation' { Confirm-Ch079Target } 'Cluster or kubeconfig changed'
    $active.createdAt=100
    Set-Content -LiteralPath $kube 'changed'
    Check 'file changed' { Confirm-Ch079Target } 'Cluster or kubeconfig changed'
} finally { Remove-Item -LiteralPath $kube }
function Confirm-Ch078Lab {}
function Confirm-Ch080Lab {}
function Preview {
    if ($args -contains '--dry-run=server') {
        if ($change) { Add-Content -LiteralPath $file 'changed' }
        return
    }
    $script:writes++
    return 'Service/web=abc;'
}
function Invoke-Ch078 { Preview @args }
function Invoke-Ch079Kube { Preview @args }
foreach ($helper in 'New-Ch078Resources','New-Ch080Resources') {
    $file = (New-TemporaryFile).FullName
    try {
        $ids=@{}
        $writes=0
        $change=$false
        Check 'unchanged manifest' { & $helper $file @('service/web') }
        if ($ids['service/web'] -cne 'abc' -or $writes -ne 1) { throw 'Creation evidence missing' }
        $change=$true
        Check 'changed manifest' { & $helper $file @('service/web') } 'Manifest changed during admission preview'
        if ($writes -ne 1) { throw 'Unexpected write after change' }
    } finally { Remove-Item -LiteralPath $file }
}
"$cases simulated guard cases passed"
