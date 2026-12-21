"""Offline PowerShell identity-guard regression tests. No real oc executable is used.

Requires Python 3 and PowerShell 7 (pwsh). Extracts the PowerShell snippet
verbatim from the V04 worksheet. Uses a session-local PowerShell function
named oc, so PATH cannot accidentally resolve a real cluster client.
"""
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
WORKSHEET = ROOT / "validation" / "V04-upgrade-etcd-recovery-evidence-worksheet.md"
START = "```powershell"
END = "```"


def extract_script():
    text = WORKSHEET.read_text(encoding="utf-8")
    assert text.count(START) == 1, "Expected exactly one V04 PowerShell block"
    return text.split(START, 1)[1].split(END, 1)[0].strip()


MOCK = r"""
function oc {
  if ($env:AWS_SECRET_ACCESS_KEY -or $env:AZURE_CLIENT_SECRET) { throw 'Mock credential inheritance detected' }
  $argvText = ($args -join ' ')
  Add-Content -LiteralPath $env:MOCK_LOG -Value $argvText
  $global:LASTEXITCODE = 0
  if ($argvText -eq 'whoami') {
    if ($env:MOCK_FAILURE -eq 'whoami') { $global:LASTEXITCODE = 1; return }
    if ($env:MOCK_FAILURE -eq 'wrong-principal') { 'other-user'; return }
    if ($env:MOCK_FAILURE -eq 'multiple-principals') { 'mock-user'; 'other-user'; return }
    if ($env:MOCK_FAILURE -eq 'empty-principal') { return }
    'mock-user'; return
  }
  if ($argvText -eq 'config current-context') {
    if ($env:MOCK_FAILURE -eq 'context') { $global:LASTEXITCODE = 1; return }
    if ($env:MOCK_FAILURE -eq 'wrong-context') { 'unexpected'; return }
    'isolated-test'; return
  }
  if ($argvText -eq 'config view --minify -o jsonpath={.clusters[0].cluster.server}') {
    if ($env:MOCK_FAILURE -eq 'server') { $global:LASTEXITCODE = 1; return }
    if ($env:MOCK_FAILURE -eq 'wrong-server') { 'https://wrong.invalid:6443'; return }
    if ($env:MOCK_FAILURE -eq 'multiple-server') { 'https://api.test.invalid:6443'; 'https://other.invalid'; return }
    if ($env:MOCK_FAILURE -eq 'non-https') { 'http://api.test.invalid:6443'; return }
    'https://api.test.invalid:6443'; return
  }
  if ($argvText -eq 'version') {
    if ($env:MOCK_FAILURE -eq 'version') { $global:LASTEXITCODE = 1; return }
    'mock-version'; return
  }
  if ($argvText -like 'auth can-i *') {
    if ($env:MOCK_FAILURE -eq 'deny') { $global:LASTEXITCODE = 1; 'no'; return }
    if ($env:MOCK_FAILURE -eq 'deny-zero') { 'no'; return }
    if ($env:MOCK_FAILURE -eq 'auth-error') { $global:LASTEXITCODE = 1; return }
    if ($env:MOCK_FAILURE -eq 'ambiguous-auth') { 'maybe'; return }
    if ($env:MOCK_FAILURE -eq 'extra-blank-auth') { 'yes'; ''; return }
    'yes'; return
  }
  if ($argvText -like 'get *') {
    if ($env:MOCK_FAILURE -eq 'read_invocation_error') { Write-Error 'synthetic PowerShell invocation error'; return }
    if ($env:MOCK_FAILURE -eq 'read') { $global:LASTEXITCODE = 1; return }
    'SENTINEL_CLUSTER_RESOURCE_PAYLOAD_DO_NOT_EMIT'; return
  }
  throw "Unexpected mock oc invocation: $argvText"
}
"""


@unittest.skipUnless(shutil.which("pwsh"), "PowerShell 7 not installed")
class PowerShellIdentityGuardTests(unittest.TestCase):
    def run_case(self, failure="", expected_context="isolated-test",
                 expected_server="https://api.test.invalid:6443", expected_principal="mock-user"):
        with tempfile.TemporaryDirectory() as tmp:
            log = pathlib.Path(tmp) / "calls.log"
            script = pathlib.Path(tmp) / "run.ps1"
            script.write_text(
                MOCK +
                "\ntry {\n" + extract_script() +
                "\n} catch { [Console]::Error.WriteLine($_.Exception.Message); exit 1 }\n",
                encoding="utf-8",
            )
            pwsh = shutil.which("pwsh")
            env = {
                "PATH": os.pathsep.join([str(pathlib.Path(pwsh).resolve().parent), os.defpath]),
                "HOME": tmp, "USERPROFILE": tmp, "TMPDIR": tmp, "TMP": tmp, "TEMP": tmp,
                "XDG_CONFIG_HOME": tmp, "POWERSHELL_TELEMETRY_OPTOUT": "1",
                "POWERSHELL_UPDATECHECK": "Off",
                "MOCK_LOG": str(log), "MOCK_FAILURE": failure,
                "EXPECTED_CONTEXT": expected_context, "EXPECTED_SERVER": expected_server,
                "EXPECTED_PRINCIPAL": expected_principal,
                "KUBECONFIG": str(pathlib.Path(tmp) / "nonexistent-kubeconfig"),
            }
            proc = subprocess.run(
                [pwsh, "-NoLogo", "-NoProfile", "-NonInteractive",
                 "-File", str(script)],
                env=env, capture_output=True, text=True, timeout=30,
            )
            calls = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
            # Strict allowlist: unexpected verbs must fail even when not in a
            # short denylist. All calls are intercepted by the session mock.
            allowed = {
                "config current-context",
                "config view --minify -o jsonpath={.clusters[0].cluster.server}",
                "whoami",
                "version",
                "auth can-i get clusterversions.config.openshift.io/version",
                "auth can-i list clusteroperators.config.openshift.io",
                "auth can-i list nodes",
                "auth can-i list machineconfigpools.machineconfiguration.openshift.io",
                "get clusterversions.config.openshift.io version -o name",
                "get clusteroperators.config.openshift.io -o name",
                "get nodes -o name",
                "get machineconfigpools.machineconfiguration.openshift.io -o name",
            }
            self.assertTrue(all(x in allowed for x in calls), calls)
            return proc, calls

    def test_parent_credentials_are_not_inherited(self):
        from unittest.mock import patch
        with patch.dict(os.environ, {"AWS_SECRET_ACCESS_KEY": "synthetic-sentinel",
                                     "AZURE_CLIENT_SECRET": "synthetic-sentinel"}):
            result, calls = self.run_case()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sum(c.startswith("get ") for c in calls), 4)

    def test_authorized_reads(self):
        p, calls = self.run_case()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("SENTINEL_CLUSTER_RESOURCE_PAYLOAD_DO_NOT_EMIT", p.stdout + p.stderr)
        self.assertEqual(
            calls,
            [
                "config current-context",
                "config view --minify -o jsonpath={.clusters[0].cluster.server}",
                "whoami",
                "version",
                "auth can-i get clusterversions.config.openshift.io/version",
                "get clusterversions.config.openshift.io version -o name",
                "auth can-i list clusteroperators.config.openshift.io",
                "get clusteroperators.config.openshift.io -o name",
                "auth can-i list nodes",
                "get nodes -o name",
                "auth can-i list machineconfigpools.machineconfiguration.openshift.io",
                "get machineconfigpools.machineconfiguration.openshift.io -o name",
            ],
            "Successful read-only preflight must issue exactly the expected commands in order",
        )

    def test_extra_blank_authorization_record_fails_closed(self):
        p, calls = self.run_case("extra-blank-auth")
        self.assertNotEqual(p.returncode, 0, p.stderr)
        self.assertEqual(sum(c.startswith("auth can-i ") for c in calls), 1)
        self.assertFalse(any(c.startswith("get ") for c in calls))

    def test_denied_reads(self):
        p, calls = self.run_case("deny")
        self.assertNotEqual(p.returncode, 0, p.stderr)
        self.assertIn("INCOMPLETE", p.stderr)
        self.assertFalse(any(x.startswith("get ") for x in calls))

    def test_zero_exit_no_is_inconsistent(self):
        p, calls = self.run_case("deny-zero")
        self.assertNotEqual(p.returncode, 0, p.stderr)
        self.assertEqual(sum(c.startswith("auth can-i ") for c in calls), 1)
        self.assertFalse(any(c.startswith("get ") for c in calls))

    def test_authorization_api_error_fails_closed(self):
        p, calls = self.run_case("auth-error")
        self.assertNotEqual(p.returncode, 0, p.stderr)
        self.assertEqual(sum(x.startswith("auth can-i ") for x in calls), 1)
        self.assertFalse(any(x.startswith("get ") for x in calls))

    def test_ambiguous_authorization_fails_closed(self):
        p, calls = self.run_case("ambiguous-auth")
        self.assertNotEqual(p.returncode, 0, p.stderr)
        self.assertEqual(sum(x.startswith("auth can-i ") for x in calls), 1)
        self.assertFalse(any(x.startswith("get ") for x in calls))

    def test_missing_context(self):
        p, calls = self.run_case(expected_context="")
        self.assertNotEqual(p.returncode, 0)
        self.assertFalse(any(x.startswith("get ") for x in calls))

    def test_wrong_context(self):
        p, calls = self.run_case("wrong-context")
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(calls, ["config current-context"])

    def test_missing_server_expectation(self):
        p, calls = self.run_case(expected_server="")
        self.assertNotEqual(p.returncode, 0)
        self.assertFalse(any(x.startswith("get ") for x in calls))
        self.assertFalse(any(x.startswith("auth can-i ") for x in calls))

    def test_server_lookup_failure(self):
        p, calls = self.run_case("server")
        self.assertNotEqual(p.returncode, 0)
        self.assertFalse(any(x.startswith("get ") for x in calls))
        self.assertFalse(any(x.startswith("auth can-i ") for x in calls))

    def test_wrong_server(self):
        p, calls = self.run_case("wrong-server")
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(calls, ["config current-context", "config view --minify -o jsonpath={.clusters[0].cluster.server}"])

    def test_multiple_server_outputs_stop_before_api(self):
        p, calls = self.run_case("multiple-server")
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(calls, ["config current-context", "config view --minify -o jsonpath={.clusters[0].cluster.server}"])

    def test_non_https_server_stops_before_api(self):
        p, calls = self.run_case("non-https", expected_server="http://api.test.invalid:6443")
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(calls, ["config current-context"])

    def test_authentication_failure(self):
        p, calls = self.run_case("whoami")
        self.assertNotEqual(p.returncode, 0)
        self.assertFalse(any(x.startswith("get ") for x in calls))

    def test_version_failure(self):
        p, calls = self.run_case("version")
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(sum(x == "version" for x in calls), 1)
        self.assertFalse(any(x.startswith("auth can-i ") for x in calls))
        self.assertFalse(any(x.startswith("get ") for x in calls))

    def test_denied_reads_do_not_query_resources(self):
        p, calls = self.run_case("deny")
        self.assertNotEqual(p.returncode, 0, p.stderr)
        self.assertIn("INCOMPLETE", p.stderr)
        self.assertEqual(
            [x for x in calls if x.startswith("auth can-i ")],
            [
                "auth can-i get clusterversions.config.openshift.io/version",
                "auth can-i list clusteroperators.config.openshift.io",
                "auth can-i list nodes",
                "auth can-i list machineconfigpools.machineconfiguration.openshift.io",
            ],
            "Explicit denial must still evaluate all four permissions in order",
        )
        self.assertFalse(any(x.startswith("get ") for x in calls))

    def test_context_lookup_failure_prevents_server_lookup(self):
        p, calls = self.run_case("context")
        self.assertNotEqual(p.returncode, 0)
        self.assertFalse(any(x.startswith("config view ") for x in calls))
        self.assertFalse(any(x.startswith("auth can-i ") for x in calls))
        self.assertFalse(any(x.startswith("get ") for x in calls))

    def test_powershell_invocation_error_stops_subsequent_reads(self):
        p, calls = self.run_case("read_invocation_error")
        self.assertNotEqual(p.returncode, 0, p.stderr)
        self.assertIn("synthetic PowerShell invocation error", p.stderr)
        self.assertEqual(sum(c.startswith("get ") for c in calls), 1)

    def test_authorized_read_failure(self):
        p, calls = self.run_case("read")
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(sum(x.startswith("get ") for x in calls), 1)


    def test_missing_expected_principal_stops_without_invocations(self):
        p, calls = self.run_case(expected_principal="")
        self.assertNotEqual(p.returncode, 0, p.stderr)
        self.assertEqual(calls, [])

    def test_principal_mismatch_or_multiple_outputs_stop_before_version(self):
        for scenario in ("wrong-principal", "empty-principal", "multiple-principals"):
            with self.subTest(scenario=scenario):
                p, calls = self.run_case(scenario)
                self.assertNotEqual(p.returncode, 0, p.stderr)
                self.assertEqual(calls, ["config current-context", "config view --minify -o jsonpath={.clusters[0].cluster.server}", "whoami"])


if __name__ == "__main__":
    unittest.main()
