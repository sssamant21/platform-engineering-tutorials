#!/usr/bin/env python3
"""Offline PowerShell parity checks for the committed Chapter 015 lab.

Run: python -m unittest discover -s openshift/tests -p 'test_ch015_powershell_mock.py' -v
Requires pwsh; tests skip otherwise. No actual oc binary or cluster is used.
"""
import os
import re
import shutil
import subprocess
import tempfile
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "validation"))
from powershell_test_environment import MOCK_COMMAND_GUARD, powershell_test_environment

LAB = Path(__file__).resolve().parents[1] / "labs/015-recovery-read-only-readiness-audit.md"
BLOCK = re.compile(r"## Procedure — PowerShell 7 \(Windows/Linux/macOS\)\s*```powershell\n(.*?)\n```", re.S)
# Function shadows any executable named oc; a controlled PATH and empty HOME
# prevent accidental resolution of a real oc binary.
MOCK = r'''
$script:Calls = [System.Collections.Generic.List[string]]::new()
# Map the synthetic fixture into the same variables an operator must explicitly
# populate from independently approved inventory. No production input is used.
$ExpectedApiServer = $env:EXPECTED_API_SERVER
$ExpectedContext = $env:EXPECTED_CONTEXT
$ExpectedPrincipal = $env:EXPECTED_PRINCIPAL
function oc {
  $argsText = ($args -join ' ')
  $script:Calls.Add($argsText)
  $global:LASTEXITCODE = 0
  if ($argsText -eq 'whoami') { if ($env:MOCK_PRINCIPAL_MULTI -eq '1') { return @('mock-user', 'other-user') }; return $env:MOCK_PRINCIPAL }
  if ($argsText -eq 'config current-context') { return $env:MOCK_CONTEXT }
  if ($argsText -like 'config view --minify*') {
    if ($env:MOCK_SERVER_MULTI -eq '1') { return @('https://approved.invalid:6443', 'https://wrong.invalid:6443') }
    return $env:MOCK_SERVER
  }
  if ($argsText -eq 'version') { return 'mock-version' }
  if ($argsText -like 'auth can-i *') {
    if ($env:MOCK_DENY -eq 'all' -or ($env:MOCK_DENY -and $argsText.Contains($env:MOCK_DENY))) {
      $global:LASTEXITCODE = [int]$env:MOCK_AUTH_EXIT
      if ($env:MOCK_AUTH_MULTI -eq '1') { return @('yes', '') }; return $env:MOCK_AUTH_ANSWER
    }
    return 'yes'
  }
  if ($argsText -like 'get *') {
    if ($env:MOCK_FAIL_READ -and $argsText.Contains($env:MOCK_FAIL_READ)) {
      $global:LASTEXITCODE = 11
      return
    }
    return 'synthetic-resource'
  }
  throw "Unexpected oc invocation: $argsText"
}
'''
@unittest.skipUnless(shutil.which("pwsh"), "PowerShell 7 (pwsh) unavailable")
class Lab015PowerShellMock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        match = BLOCK.search(LAB.read_text(encoding="utf-8"))
        if not match:
            raise AssertionError("Committed PowerShell block not found")
        cls.procedure = match.group(1)

    def run_case(self, **overrides):
        with tempfile.TemporaryDirectory(prefix="ch015-ps-") as tmp:
            directory = Path(tmp)
            trace = directory / "trace.txt"
            script = directory / "test.ps1"
            # finally records calls even when the procedure throws.
            script.write_text(
                MOCK + "\nif ($env:KUBECONFIG -or $env:AWS_SECRET_ACCESS_KEY -or $env:AZURE_CLIENT_SECRET) { throw 'Inherited credential environment' }\n" + MOCK_COMMAND_GUARD + "\ntry {\n" + self.procedure +
                "\n} finally { $script:Calls | Set-Content -Encoding utf8 -LiteralPath '" +
                str(trace).replace("'", "''") + "' }\n",
                encoding="utf-8",
            )
            pwsh = str(Path(shutil.which("pwsh")).resolve())
            env = powershell_test_environment(directory, pwsh)
            env.update({
                "EXPECTED_API_SERVER": "https://approved.invalid:6443",
                "EXPECTED_CONTEXT": "mock-context",
                "EXPECTED_PRINCIPAL": "mock-user",
                "MOCK_PRINCIPAL": "mock-user",
                "MOCK_PRINCIPAL_MULTI": "",
                "MOCK_SERVER": "https://approved.invalid:6443",
                "MOCK_CONTEXT": "mock-context",
                "MOCK_SERVER_MULTI": "",
                "MOCK_AUTH_ANSWER": "no",
                "MOCK_AUTH_MULTI": "",
                "MOCK_AUTH_EXIT": "0",
                "MOCK_DENY": "",
                "MOCK_FAIL_READ": "",
            })
            env.update(overrides)
            # The mock preamble maps synthetic environment values to lab variables.
            result = subprocess.run(
                [pwsh, "-NoLogo", "-NoProfile", "-NonInteractive",
                 "-File", str(script)], cwd=directory, env=env,
                capture_output=True, encoding="utf-8", timeout=20, check=False,
            )
            calls = trace.read_text(encoding="utf-8").splitlines() if trace.exists() else []
            self.assertTrue(all(x.startswith(("whoami", "config ", "version", "auth can-i ", "get ")) for x in calls), calls)
            return result, calls

    def test_parent_credentials_are_not_inherited(self):
        """Synthetic parent credentials must not reach the child pwsh process."""
        from unittest.mock import patch
        with patch.dict(os.environ, {
            "KUBECONFIG": "/nonexistent/private-kubeconfig",
            "AWS_SECRET_ACCESS_KEY": "synthetic-sentinel",
            "AZURE_CLIENT_SECRET": "synthetic-sentinel",
        }):
            result, calls = self.run_case()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sum(x.startswith("get ") for x in calls), 5)

    def test_all_authorized(self):
        result, calls = self.run_case()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sum(x.startswith("auth can-i ") for x in calls), 5)
        self.assertEqual(sum(x.startswith("get ") for x in calls), 5)
        self.assertEqual(calls[:4], ["config current-context", "config view --minify -o jsonpath={.clusters[0].cluster.server}", "whoami", "version"])
        self.assertEqual(calls[4:], [
            "auth can-i get clusterversions.config.openshift.io/version",
            "get clusterversions.config.openshift.io version -o name",
            "auth can-i list clusteroperators.config.openshift.io",
            "get clusteroperators.config.openshift.io -o name",
            "auth can-i list nodes",
            "get nodes -l node-role.kubernetes.io/master -o name",
            "auth can-i list machineconfigpools.machineconfiguration.openshift.io",
            "get machineconfigpools.machineconfiguration.openshift.io -o name",
            "auth can-i get infrastructures.config.openshift.io/cluster",
            "get infrastructures.config.openshift.io cluster -o name",
        ])
        self.assertNotIn("synthetic read", result.stdout + result.stderr)
        self.assertNotIn("synthetic-resource", result.stdout + result.stderr)

    def test_server_mismatch_blocks_reads(self):
        result, calls = self.run_case(MOCK_SERVER="https://wrong.invalid:6443")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, ["config current-context", "config view --minify -o jsonpath={.clusters[0].cluster.server}"])

    def test_multiple_server_outputs_stop_before_api_requests(self):
        result, calls = self.run_case(MOCK_SERVER_MULTI="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, ["config current-context", "config view --minify -o jsonpath={.clusters[0].cluster.server}"])

    def test_empty_context_stops_before_api_requests(self):
        result, calls = self.run_case(MOCK_CONTEXT="")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, ["config current-context"])

    def test_non_https_endpoint_stops_without_invocations(self):
        result, calls = self.run_case(EXPECTED_API_SERVER="http://approved.invalid:6443", MOCK_SERVER="http://approved.invalid:6443")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, [])

    def test_malformed_zero_exit_authorization_is_incomplete(self):
        for answer in ("yes\nno", "maybe", "", "no", "YES", "yes "):
            with self.subTest(answer=answer):
                result, calls = self.run_case(MOCK_DENY="machineconfigpools", MOCK_AUTH_ANSWER=answer, MOCK_AUTH_EXIT="0")
                self.assertNotEqual(result.returncode, 0, result.stderr)
                self.assertIn("UNKNOWN: ambiguous authorization response", result.stderr)
                self.assertIn("INCOMPLETE", result.stderr)
                self.assertFalse(any(x.startswith("get machineconfigpools") for x in calls))
                self.assertEqual(sum(x.startswith("get ") for x in calls), 4)

    def test_multiple_native_output_records_are_incomplete(self):
        result, calls = self.run_case(MOCK_DENY="machineconfigpools", MOCK_AUTH_MULTI="1", MOCK_AUTH_EXIT="0")
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertIn("INCOMPLETE", result.stderr)
        self.assertFalse(any(x.startswith("get machineconfigpools") for x in calls))

    def test_missing_approved_server_blocks_reads(self):
        result, calls = self.run_case(EXPECTED_API_SERVER="")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, [])

    def test_all_denied_skips_reads(self):
        result, calls = self.run_case(MOCK_DENY="all", MOCK_AUTH_EXIT="1")
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertIn("INCOMPLETE", result.stderr)
        self.assertNotIn("Read-only checks completed", result.stdout)
        self.assertEqual(sum(x.startswith("auth can-i ") for x in calls), 5)
        self.assertFalse(any(x.startswith("get ") for x in calls))

    def test_mcp_read_failure_is_incomplete(self):
        result, calls = self.run_case(MOCK_FAIL_READ="machineconfigpools")
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(any(x.startswith("get machineconfigpools") for x in calls))

    def test_nonzero_authorization_with_yes_fails_closed(self):
        result, calls = self.run_case(
            MOCK_DENY="machineconfigpools", MOCK_AUTH_ANSWER="yes", MOCK_AUTH_EXIT="7"
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("UNKNOWN: authorization check failed", result.stderr)
        self.assertIn("INCOMPLETE", result.stderr)
        self.assertEqual(sum(x.startswith("auth can-i ") for x in calls), 5)
        self.assertEqual(sum(x.startswith("get ") for x in calls), 4)
        self.assertFalse(any(x.startswith("get machineconfigpools") for x in calls))

    def test_denial_with_evaluation_detail_is_incomplete(self):
        result, calls = self.run_case(
            MOCK_DENY="machineconfigpools", MOCK_AUTH_ANSWER="no - synthetic evaluation detail",
            MOCK_AUTH_EXIT="1"
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("UNKNOWN: authorization check failed", result.stderr)
        self.assertIn("INCOMPLETE", result.stderr)
        self.assertEqual(sum(x.startswith("auth can-i ") for x in calls), 5)
        self.assertEqual(sum(x.startswith("get ") for x in calls), 4)
        self.assertFalse(any(x.startswith("get machineconfigpools") for x in calls))
        self.assertNotIn("synthetic evaluation detail", result.stdout + result.stderr)

    def test_denied_mcp_skips_only_mcp_read(self):
        result, calls = self.run_case(
            MOCK_DENY="machineconfigpools", MOCK_AUTH_ANSWER="no", MOCK_AUTH_EXIT="1"
        )
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertIn("INCOMPLETE", result.stderr)
        self.assertNotIn("Read-only checks completed", result.stdout)
        self.assertEqual(sum(x.startswith("auth can-i ") for x in calls), 5)
        self.assertEqual(sum(x.startswith("get ") for x in calls), 4)
        self.assertFalse(any(x.startswith("get machineconfigpools") for x in calls))

    def test_wrong_context_stops_before_api(self):
        result, calls = self.run_case(MOCK_CONTEXT="other-context")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, ["config current-context"])

    def test_missing_expected_principal_stops_without_invocations(self):
        result, calls = self.run_case(EXPECTED_PRINCIPAL="")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, [])

    def test_principal_mismatch_or_multiple_outputs_stop_before_version(self):
        for settings in ({"MOCK_PRINCIPAL": "other-user"}, {"MOCK_PRINCIPAL": ""}, {"MOCK_PRINCIPAL_MULTI": "1"}):
            with self.subTest(settings=settings):
                result, calls = self.run_case(**settings)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(calls, ["config current-context", "config view --minify -o jsonpath={.clusters[0].cluster.server}", "whoami"])


if __name__ == "__main__":
    unittest.main()
