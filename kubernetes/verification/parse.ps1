$ErrorActionPreference = 'Stop'
$blocks = [Console]::In.ReadToEnd() | ConvertFrom-Json
$checks = 0
foreach ($block in $blocks) {
    $tokens = $errors = $null
    [void][System.Management.Automation.Language.Parser]::ParseInput($block.code, [ref]$tokens, [ref]$errors)
    if ($errors.Count) { throw "$($block.chapter) at $($block.line) $errors" }
}
# Evaluate only the cleanup guard after matching the entire snippet against a
# fixed template. No tutorial command is executed against a real Docker daemon.
function docker {
    if (($args -join ' ') -cne "inspect --type container --format {{.Id}} k8s-admin-ch$chapter-control-plane") { throw 'Unexpected invocation' }
    $script:LASTEXITCODE = $rc
    return $id
}
$expected = @'
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-chNNN-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
'@
foreach ($block in $blocks) {
    if ($block.code -notmatch '(?m)^kind delete cluster --name ') { continue }
    $chapter = $block.chapter
    $guard = $expected.Replace('NNN', $chapter).Replace("`r", '')
    if (!$block.code.Contains("$guard`nkind delete cluster --name k8s-admin-ch$chapter ")) { throw "Guard mismatch $chapter" }
    foreach ($case in 'same','missing','changed','failed','provider','host','context') {
        $env:DOCKER_CONTEXT = $env:DOCKER_HOST = $null
        $env:KIND_EXPERIMENTAL_PROVIDER = 'docker'
        $originalControlPlane = $id = 'a' * 64
        $rc = 0
        switch ($case) {
            missing { $originalControlPlane = $null }
            changed { $id = 'b' * 64 }
            failed { $rc = 1 }
            provider { $env:KIND_EXPERIMENTAL_PROVIDER = 'podman' }
            host { $env:DOCKER_HOST = 'tcp://example.invalid' }
            context { $env:DOCKER_CONTEXT = 'other' }
        }
        $passed = $true
        try { & ([scriptblock]::Create($guard)) } catch { $passed = $false }
        if ($passed -ne ($case -eq 'same')) { throw "$chapter $case" }
        $checks++
    }
}
if ($checks -ne 294) { throw 'Unexpected guard coverage' }
Write-Output "$($blocks.Count) PowerShell blocks parsed and $checks cleanup cases passed"
