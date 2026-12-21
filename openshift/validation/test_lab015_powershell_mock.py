"""Offline PowerShell mock execution for Lab 015; no real oc or cluster access.

Run: python -m unittest discover -s openshift/validation -p 'test_lab015_powershell_mock.py' -v
Requires pwsh (PowerShell 7). Skips if unavailable; Windows PowerShell 5.1 is not
covered by this suite and needs separate validation.
"""
from pathlib import Path
import os
import re
import shutil
import subprocess
import tempfile
import unittest

LAB = Path(__file__).resolve().parents[1] / "labs" / "015-recovery-read-only-readiness-audit.md"
PWSH = shutil.which("pwsh")

MOCK = r"""
$ExpectedApiServer = 'https://approved.example.invalid'
$ExpectedContext = 'mock-context'
$ExpectedPrincipal = 'mock-user'
$script:Scenario = $env:OC_SCENARIO
$script:Trace = $env:OC_TRACE
function global:oc {
  if ($env:KUBECONFIG -or $env:AWS_SECRET_ACCESS_KEY -or $env:AZURE_CLIENT_SECRET) { $global:LASTEXITCODE = 97; throw 'Mock credential inheritance detected' }
  $a = @($args | ForEach-Object { [string]$_ })
  [System.IO.File]::AppendAllText($script:Trace, (($a -join ' ') + [Environment]::NewLine))
  $global:LASTEXITCODE = 0
  if ($a.Count -eq 1 -and $a[0] -eq 'whoami') {
    if ($script:Scenario -eq 'identity_fail') { $global:LASTEXITCODE = 7; return }
    if ($script:Scenario -eq 'wrong_principal') { return 'wrong-user' }
    return 'mock-user'
  }
  if (($a -join ' ') -eq 'config current-context') { return 'mock-context' }
  if ($a.Count -ge 3 -and ($a[0..2] -join ' ') -eq 'config view --minify') {
    if ($script:Scenario -eq 'mismatch') { return 'https://wrong.example.invalid' }
    return 'https://approved.example.invalid'
  }
  if (($a -join ' ') -eq 'version') {
    if ($script:Scenario -eq 'version_fail') { $global:LASTEXITCODE = 13; return }
    return 'mock-version'
  }
  if ($a.Count -ge 2 -and ($a[0..1] -join ' ') -eq 'auth can-i') {
    if ($script:Scenario -eq 'auth_fail') { $global:LASTEXITCODE = 9; return }
    if ($script:Scenario -eq 'auth_yes_error') { $global:LASTEXITCODE = 9; return 'yes' }
    if ($script:Scenario -eq 'auth_ambiguous') { return 'maybe' }
    if ($script:Scenario -eq 'denied' -or ($script:Scenario -eq 'mcp_denied' -and ($a -join ' ') -like '*machineconfigpools*')) { $global:LASTEXITCODE = 1; return 'no' }
    return 'yes'
  }
  if ($a.Count -gt 0 -and $a[0] -eq 'get') {
    if ($script:Scenario -eq 'read_invocation_error') { Write-Error 'synthetic PowerShell invocation error'; return }
    if ($script:Scenario -eq 'read_fail') { $global:LASTEXITCODE = 11 }
    return 'SENTINEL_CLUSTER_RESOURCE_PAYLOAD_DO_NOT_EMIT'
  }
  $global:LASTEXITCODE = 98
}
"""
@unittest.skipUnless(PWSH, "PowerShell 7 (pwsh) not installed")
class Lab015PowerShellMock(unittest.TestCase):
    def run_case(self, scenario, inject_parent_secrets=False):
        source = LAB.read_text(encoding="utf-8")
        match = re.search(r"```powershell\n(.*?)\n```", source, re.S)
        self.assertIsNotNone(match, "PowerShell lab code fence missing")
        with tempfile.TemporaryDirectory(prefix="oc015-ps-") as directory:
            root = Path(directory)
            trace = root / "trace.txt"
            script = root / "mock.ps1"
            script.write_text(MOCK + "\n" + match.group(1), encoding="utf-8")
            # Never inherit the parent PATH: it may contain a real oc executable or wrappers.
            # PWSH was resolved before constructing this controlled child environment.
            safe_path = os.pathsep.join([str(Path(PWSH).resolve().parent), os.defpath])
            env = {
                "PATH": safe_path,
                "HOME": str(root),
                "USERPROFILE": str(root),
                "TMPDIR": str(root),
                "TEMP": str(root),
                "TMP": str(root),
                "XDG_CONFIG_HOME": str(root),
                "POWERSHELL_TELEMETRY_OPTOUT": "1",
                "POWERSHELL_UPDATECHECK": "Off",
                "OC_SCENARIO": scenario,
                "OC_TRACE": str(trace),
            }
            if inject_parent_secrets:
                from unittest.mock import patch
                with patch.dict(os.environ, {
                    'KUBECONFIG': '/synthetic/never-use-kubeconfig',
                    'AWS_SECRET_ACCESS_KEY': 'synthetic-test-value',
                    'AZURE_CLIENT_SECRET': 'synthetic-test-value',
                }):
                    # The explicit subprocess env must remain free of parent secrets.
                    result = subprocess.run([PWSH, '-NoLogo', '-NoProfile', '-NonInteractive',
                                             '-File', str(script)], cwd=root, env=env,
                                            capture_output=True, text=True, timeout=20)
            else:
                result = subprocess.run([PWSH, "-NoLogo", "-NoProfile", "-NonInteractive",
                                     "-File", str(script)], cwd=root, env=env,
                                    capture_output=True, text=True, timeout=20)
            commands = trace.read_text(encoding="utf-8").splitlines() if trace.exists() else []
            return result, commands

    def test_success_five_authorizations_and_reads(self):
        result, commands = self.run_case("ok")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sum(x.startswith("auth can-i ") for x in commands), 5)
        self.assertEqual(sum(x.startswith("get ") for x in commands), 5)

    def test_parent_credentials_are_not_inherited(self):
        result, commands = self.run_case('ok', inject_parent_secrets=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sum(x.startswith('get ') for x in commands), 5)
        self.assertNotIn('Mock credential inheritance detected', result.stderr)

    def test_success_suppresses_resource_payload(self):
        result, commands = self.run_case("ok")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sum(x.startswith("get ") for x in commands), 5)
        self.assertNotIn("SENTINEL_CLUSTER_RESOURCE_PAYLOAD_DO_NOT_EMIT", result.stdout)
        self.assertNotIn("SENTINEL_CLUSTER_RESOURCE_PAYLOAD_DO_NOT_EMIT", result.stderr)

    def test_all_commands_are_in_read_only_allowlist(self):
        result, commands = self.run_case("ok")
        self.assertEqual(result.returncode, 0, result.stderr)
        allowed = {
            "whoami",
            "config current-context",
            "config view --minify -o jsonpath={.clusters[0].cluster.server}",
            "version",
            "auth can-i get clusterversions.config.openshift.io/version",
            "auth can-i list clusteroperators.config.openshift.io",
            "auth can-i list nodes",
            "auth can-i get infrastructures.config.openshift.io/cluster",
            "auth can-i list machineconfigpools.machineconfiguration.openshift.io",
            "get clusterversions.config.openshift.io version -o name",
            "get clusteroperators.config.openshift.io -o name",
            "get nodes -l node-role.kubernetes.io/master -o name",
            "get infrastructures.config.openshift.io cluster -o name",
            "get machineconfigpools.machineconfiguration.openshift.io -o name",
        }
        self.assertEqual(len(commands), 14, commands)
        self.assertEqual(set(commands), allowed)
        self.assertEqual(commands[:4], ["config current-context", "config view --minify -o jsonpath={.clusters[0].cluster.server}", "whoami", "version"])
        self.assertFalse(any(
            command.startswith(("delete ", "patch ", "apply ", "replace ", "create ",
                                "adm ", "scale ", "rollout ", "drain ", "debug ",
                                "exec ", "rsh ", "config view --raw"))
            for command in commands
        ))

    def test_identity_failure_stops(self):
        result, commands = self.run_case("identity_fail")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(commands, ["config current-context", "config view --minify -o jsonpath={.clusters[0].cluster.server}", "whoami"])

    def test_server_mismatch_stops_before_reads(self):
        result, commands = self.run_case("mismatch")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(commands, ["config current-context", "config view --minify -o jsonpath={.clusters[0].cluster.server}"])

    def test_version_failure_stops_before_authorization_and_reads(self):
        result, commands = self.run_case("version_fail")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(commands.count("version"), 1)
        self.assertFalse(any(x.startswith("auth ") or x.startswith("get ") for x in commands))
        self.assertIn("STOP: version lookup failed", result.stderr)

    def test_denied_skips_reads(self):
        result, commands = self.run_case("denied")
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertIn("INCOMPLETE", result.stderr)
        self.assertNotIn("Read-only checks completed", result.stdout)
        self.assertEqual(sum(x.startswith("auth can-i ") for x in commands), 5)
        self.assertFalse(any(x.startswith("get ") for x in commands))
        self.assertEqual(result.stdout.count("SKIP:"), 5)

    def test_authorization_error_is_incomplete(self):
        result, commands = self.run_case("auth_fail")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any(x.startswith("get ") for x in commands))
        self.assertIn("INCOMPLETE", result.stderr)

    def test_authorization_yes_with_nonzero_exit_fails_closed(self):
        result, commands = self.run_case("auth_yes_error")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any(x.startswith("get ") for x in commands))
        self.assertIn("INCOMPLETE", result.stderr)

    def test_ambiguous_authorization_never_permits_reads(self):
        result, commands = self.run_case("auth_ambiguous")
        self.assertFalse(any(x.startswith("get ") for x in commands))
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertIn("INCOMPLETE", result.stderr)
        self.assertEqual(sum(x.startswith("auth can-i ") for x in commands), 5)

    def test_denied_mcp_only_skips_mcp_read(self):
        """A denied optional MCP scope must not suppress other authorized reads."""
        # The mock's 'denied' scenario denies every resource; use a targeted
        # scenario so the remaining four authorized resources still execute.
        result, commands = self.run_case("mcp_denied")
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertIn("INCOMPLETE", result.stderr)
        self.assertNotIn("Read-only checks completed", result.stdout)
        self.assertEqual(sum(x.startswith("auth can-i ") for x in commands), 5)
        self.assertEqual(sum(x.startswith("get ") for x in commands), 4)
        self.assertNotIn("get machineconfigpools.machineconfiguration.openshift.io -o name", commands)
        self.assertEqual(result.stdout.count("SKIP:"), 1)

    def test_powershell_invocation_error_terminates_audit(self):
        result, commands = self.run_case("read_invocation_error")
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertIn("synthetic PowerShell invocation error", result.stderr)
        self.assertEqual(sum(x.startswith("get ") for x in commands), 1)
        self.assertNotIn("Read-only checks completed", result.stdout)

    def test_resource_read_error_is_incomplete(self):
        result, commands = self.run_case("read_fail")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(sum(x.startswith("get ") for x in commands), 5)
        self.assertIn("INCOMPLETE", result.stderr)

    def test_wrong_principal_stops_before_version(self):
        result, commands = self.run_case("wrong_principal")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(commands, ["config current-context", "config view --minify -o jsonpath={.clusters[0].cluster.server}", "whoami"])


if __name__ == "__main__":
    unittest.main()
