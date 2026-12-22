#!/usr/bin/env python3
"""Offline Bash acceptance tests for committed Lab 015.

Run from repository root:
  python -m unittest discover -s openshift/tests -p 'test_ch015_bash_mock.py' -v

No live oc binary, kubeconfig, credentials, or network access is used.
PowerShell parity is NOT established by this suite.
"""
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LAB = ROOT / "openshift/labs/015-recovery-read-only-readiness-audit.md"
BASH = re.compile(r"## Procedure — Linux/macOS \(Bash\)\s*```bash\n(.*?)\n```", re.S)
MOCK = """#!/usr/bin/env python3
import os, sys
from pathlib import Path
args = sys.argv[1:]
# Fail loudly if a parent credential-like variable reaches the mock child.
if any(os.environ.get(name) for name in ("KUBECONFIG", "AWS_SECRET_ACCESS_KEY", "AZURE_CLIENT_SECRET")):
    print("ERROR: inherited credential environment", file=sys.stderr)
    sys.exit(97)
with Path(os.environ["MOCK_LOG"]).open("a", encoding="utf-8") as f:
    f.write(" ".join(args) + "\\n")
if args == ["whoami"]: print(os.environ.get("MOCK_PRINCIPAL", "synthetic-user")); sys.exit(0)
if args == ["config", "current-context"]: print(os.environ.get("MOCK_CONTEXT", "synthetic-context")); sys.exit(0)
if args[:3] == ["config", "view", "--minify"]:
    print(os.environ.get("MOCK_SERVER", "https://approved.invalid:6443")); sys.exit(0)
if args == ["version"]: print("synthetic version"); sys.exit(0)
if args[:2] == ["auth", "can-i"]:
    key = " ".join(args[2:])
    if os.environ.get("MOCK_DENY", "") in key and os.environ.get("MOCK_DENY"):
        print(os.environ.get("MOCK_AUTH_ANSWER", "no"))
        sys.exit(int(os.environ.get("MOCK_AUTH_EXIT", "0")))
    print("yes"); sys.exit(0)
if args and args[0] == "get":
    if os.environ.get("MOCK_FAIL_READ", "") in " ".join(args) and os.environ.get("MOCK_FAIL_READ"):
        print("synthetic Forbidden", file=sys.stderr); sys.exit(1)
    print("synthetic read"); sys.exit(0)
print("unexpected mock invocation", file=sys.stderr); sys.exit(99)
"""

@unittest.skipUnless(shutil.which("bash"), "bash is not installed")
class Lab015BashMock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = LAB.read_text(encoding="utf-8")
        match = BASH.search(text)
        if not match:
            raise AssertionError("Cannot extract committed Bash procedure")
        cls.script = match.group(1)
        forbidden = ("cluster-backup.sh", "cluster-restore.sh", "oc config view --raw")
        for command in forbidden:
            if re.search(r"^\s*" + re.escape(command), cls.script, re.M):
                raise AssertionError("Unsafe command in lab")

    def run_case(self, **settings):
        with tempfile.TemporaryDirectory(prefix="oc-ch015-mock-") as tmp:
            path = Path(tmp)
            oc = path / "oc"
            oc.write_text(MOCK, encoding="utf-8")
            oc.chmod(0o700)
            log = path / "calls.log"
            env = {
                # Allowlisted environment: no inherited kubeconfig, cloud tokens,
                # proxy variables, or parent PATH containing a real oc executable.
                "PATH": str(path) + os.pathsep + os.defpath,
                "HOME": str(path),
                "TMPDIR": str(path),
                "PYTHONNOUSERSITE": "1",
                "EXPECTED_API_SERVER": "https://approved.invalid:6443",
                "EXPECTED_CONTEXT": "synthetic-context",
                "EXPECTED_PRINCIPAL": "synthetic-user",
                "MOCK_LOG": str(log),
                "MOCK_SERVER": "https://approved.invalid:6443",
            }
            env.update(settings)
            # Execute only the Bash fenced block extracted from the committed Markdown.
            result = subprocess.run(
                ["bash", "--noprofile", "--norc", "-c", self.script],
                env=env, text=True, capture_output=True, timeout=15, check=False
            )
            calls = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
            self.assertTrue(all(
                line.startswith(("whoami", "config ", "version", "auth can-i ", "get "))
                for line in calls
            ), calls)
            return result, calls

    def test_parent_credentials_are_not_inherited(self):
        """The mock must not inherit sensitive environment variables."""
        from unittest.mock import patch
        with patch.dict(os.environ, {
            "KUBECONFIG": "/nonexistent/private-config",
            "AWS_SECRET_ACCESS_KEY": "synthetic-sentinel",
            "OC_TRACE": "/nonexistent/parent-trace",
            "AZURE_CLIENT_SECRET": "synthetic-sentinel",
        }):
            result, calls = self.run_case()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sum(x.startswith("get ") for x in calls), 5)

    def test_m01_all_authorized(self):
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

    def test_missing_expected_server_stops_before_reads(self):
        result, calls = self.run_case(EXPECTED_API_SERVER="")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, [])

    def test_non_https_endpoint_stops_without_invocations(self):
        result, calls = self.run_case(EXPECTED_API_SERVER="http://approved.invalid:6443", MOCK_SERVER="http://approved.invalid:6443")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, [])

    def test_empty_context_stops_before_any_api_request(self):
        result, calls = self.run_case(MOCK_CONTEXT="")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, ["config current-context"])

    def test_all_authorizations_denied_never_reads(self):
        result, calls = self.run_case(MOCK_DENY=" ", MOCK_AUTH_ANSWER="no", MOCK_AUTH_EXIT="1")
        # Each authorization request includes a fully qualified API group.
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertIn("INCOMPLETE", result.stderr)
        self.assertNotIn("Read-only checks completed", result.stdout)
        self.assertEqual(sum(x.startswith("auth can-i ") for x in calls), 5)
        self.assertFalse(any(x.startswith("get ") for x in calls))
        self.assertEqual(result.stdout.count("SKIP:"), 5)

    def test_m02_wrong_api_identity_stops_before_reads(self):
        result, calls = self.run_case(MOCK_SERVER="https://other.invalid:6443")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, ["config current-context", "config view --minify -o jsonpath={.clusters[0].cluster.server}"])

    def test_multiline_server_stops_before_any_api_request(self):
        result, calls = self.run_case(MOCK_SERVER="https://approved.invalid:6443\nhttps://other.invalid:6443")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, ["config current-context", "config view --minify -o jsonpath={.clusters[0].cluster.server}"])

    def test_malformed_zero_exit_authorization_is_incomplete(self):
        for answer in ("yes\nno", "yes\n", "maybe", "", "no", "YES", "yes "):
            with self.subTest(answer=answer):
                result, calls = self.run_case(MOCK_DENY="machineconfigpools", MOCK_AUTH_ANSWER=answer, MOCK_AUTH_EXIT="0")
                self.assertNotEqual(result.returncode, 0, result.stderr)
                self.assertIn("UNKNOWN: ambiguous authorization response", result.stderr)
                self.assertIn("INCOMPLETE", result.stderr)
                self.assertFalse(any(x.startswith("get machineconfigpools") for x in calls))
                self.assertEqual(sum(x.startswith("get ") for x in calls), 4)

    def test_m05_denied_mcp_skips_read(self):
        result, calls = self.run_case(MOCK_DENY="machineconfigpools", MOCK_AUTH_EXIT="1")
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertIn("INCOMPLETE", result.stderr)
        self.assertNotIn("Read-only checks completed", result.stdout)
        self.assertIn("SKIP: MachineConfigPools", result.stdout)
        self.assertFalse(any(x.startswith("get machineconfigpools") for x in calls))
        self.assertEqual(sum(x.startswith("auth can-i ") for x in calls), 5)
        self.assertEqual(sum(x.startswith("get ") for x in calls), 4)

    def test_m08_nonzero_yes_fails_closed(self):
        result, calls = self.run_case(
            MOCK_DENY="machineconfigpools", MOCK_AUTH_ANSWER="yes", MOCK_AUTH_EXIT="1"
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any(x.startswith("get machineconfigpools") for x in calls))

    def test_denial_with_evaluation_detail_is_incomplete(self):
        result, calls = self.run_case(
            MOCK_DENY="machineconfigpools", MOCK_AUTH_ANSWER="no - synthetic evaluation detail",
            MOCK_AUTH_EXIT="1"
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any(x.startswith("get machineconfigpools") for x in calls))
        self.assertNotIn("synthetic evaluation detail", result.stdout + result.stderr)

    def test_m10_resource_read_failure(self):
        result, calls = self.run_case(MOCK_FAIL_READ="machineconfigpools")
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(any(x.startswith("get machineconfigpools") for x in calls))

    def test_wrong_context_stops_before_api(self):
        result, calls = self.run_case(MOCK_CONTEXT="other-context")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, ["config current-context"])

    def test_missing_expected_principal_stops_without_invocations(self):
        result, calls = self.run_case(EXPECTED_PRINCIPAL="")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, [])

    def test_principal_mismatch_or_multiline_stops_before_version(self):
        for principal in ("other-user", "", "synthetic-user\nother-user"):
            with self.subTest(principal=principal):
                result, calls = self.run_case(MOCK_PRINCIPAL=principal)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(calls, ["config current-context", "config view --minify -o jsonpath={.clusters[0].cluster.server}", "whoami"])


if __name__ == "__main__":
    unittest.main()
