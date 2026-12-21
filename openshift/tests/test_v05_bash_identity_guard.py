#!/usr/bin/env python3
"""Offline V04 Bash identity-guard regression tests. No real oc or kubeconfig."""
import os
import pathlib
import re
import subprocess
import tempfile
import shutil
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCE = ROOT / "validation" / "V04-upgrade-etcd-recovery-evidence-worksheet.md"
MOCK = r'''#!/usr/bin/env python3
import os,sys
from pathlib import Path
args=sys.argv[1:]
if any(os.getenv(name) for name in ("AWS_SECRET_ACCESS_KEY","AZURE_CLIENT_SECRET")):
    sys.exit(97)
with open(os.environ["OC_CALL_LOG"],"a",encoding="utf8") as f:
    f.write(" ".join(args)+"\n")
if args==["whoami"]:
    if os.getenv("FAIL_WHOAMI"): sys.exit(1)
    print(os.getenv("ACTUAL_PRINCIPAL","mock-user"));sys.exit(0)
if args==["config","current-context"]:
    if os.getenv("FAIL_CONTEXT"): sys.exit(1)
    print(os.getenv("ACTUAL_CONTEXT","isolated-test"));sys.exit(0)
if args==["config","view","--minify","-o","jsonpath={.clusters[0].cluster.server}"]:
    if os.getenv("FAIL_SERVER"):sys.exit(1)
    print(os.getenv("ACTUAL_SERVER","https://api.test.invalid:6443"));sys.exit(0)
if args==["version"]:
    if os.getenv("FAIL_VERSION"): sys.exit(1)
    print("Client Version: mock");sys.exit(0)
if args[:2]==["auth","can-i"]:
    if os.getenv("FAIL_AUTH"): sys.exit(1)
    denied=os.getenv("DENY_RESOURCE","")
    answer = "no" if denied and denied in " ".join(args[2:]) else os.getenv("AUTH_RESULT","yes")
    print(answer);sys.exit(int(os.getenv("AUTH_EXIT", "1" if answer == "no" else "0")))
if args and args[0]=="get":
    if os.getenv("FAIL_GET_RESOURCE","") in " ".join(args[1:]) and os.getenv("FAIL_GET_RESOURCE"): sys.exit(1)
    print("SENTINEL_CLUSTER_RESOURCE_PAYLOAD_DO_NOT_EMIT");sys.exit(0)
sys.exit(97)
'''

def bash_snippet():
    source=SOURCE.read_text(encoding="utf8")
    match=re.search(r"```bash\n(.*?)\n```",source,re.S)
    if not match: raise AssertionError("V04 Bash fenced snippet missing")
    return match.group(1)+"\n"

@unittest.skipUnless(shutil.which("bash"), "bash not installed")
class IdentityGuardTests(unittest.TestCase):
    def run_case(self, changes, expected_get, expected_failure=False):
        with tempfile.TemporaryDirectory(prefix="oc-v05-") as d:
            directory=pathlib.Path(d)
            oc=directory/"oc"
            oc.write_text(MOCK,encoding="utf8")
            oc.chmod(0o700)
            script=directory/"preflight.sh"
            script.write_text(bash_snippet(),encoding="utf8")
            log=directory/"calls.log"
            env={"PATH":str(directory)+os.pathsep+os.defpath,
                 "HOME":str(directory),"TMPDIR":str(directory),
                 "PYTHONNOUSERSITE":"1","KUBECONFIG":str(directory/"nonexistent"),
                 "OC_CALL_LOG":str(log),
                 "EXPECTED_CONTEXT":"isolated-test","EXPECTED_PRINCIPAL":"mock-user",
                 "EXPECTED_SERVER":"https://api.test.invalid:6443"}
            env.update(changes)
            result=subprocess.run(["bash",str(script)],env=env,cwd=directory,
                                  text=True,capture_output=True,timeout=15)
            calls=log.read_text(encoding="utf8").splitlines() if log.exists() else []
            self.assertFalse(any(c.startswith(("patch ","delete ","apply ","adm ","debug ","drain ")) for c in calls),calls)
            gets=[c for c in calls if c.startswith("get ")]
            self.assertEqual(bool(gets),expected_get,(result.returncode,calls,result.stderr))
            if expected_failure:
                self.assertNotEqual(result.returncode, 0, "Fail-closed scenario must return nonzero")
            # Exact command allowlist: unexpected reads or broadened RBAC
            # queries fail even if the mock would otherwise return success.
            allowed = {
                "whoami",
                "config current-context",
                "config view --minify -o jsonpath={.clusters[0].cluster.server}",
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
            self.assertTrue(all(c in allowed for c in calls), calls)
            return result,calls

    def test_parent_credentials_are_not_inherited(self):
        from unittest.mock import patch
        with patch.dict(os.environ, {"AWS_SECRET_ACCESS_KEY":"synthetic-sentinel",
                                     "AZURE_CLIENT_SECRET":"synthetic-sentinel"}):
            result,calls=self.run_case({},True)
        self.assertEqual(result.returncode,0)
        self.assertEqual(sum(c.startswith("get ") for c in calls),4)

    def test_missing_context(self):
        self.run_case({"EXPECTED_CONTEXT":""},False,True)
    def test_missing_server(self):
        self.run_case({"EXPECTED_SERVER":""},False,True)
    def test_authentication_failure(self):
        self.run_case({"FAIL_WHOAMI":"1"},False,True)
    def test_context_lookup_failure(self):
        self.run_case({"FAIL_CONTEXT":"1"},False,True)
    def test_wrong_context(self):
        _, calls = self.run_case({"ACTUAL_CONTEXT":"other"},False,True)
        self.assertEqual(calls, ["config current-context"])
    def test_server_lookup_failure(self):
        self.run_case({"FAIL_SERVER":"1"},False,True)
    def test_wrong_server(self):
        _, calls = self.run_case({"ACTUAL_SERVER":"https://wrong.test.invalid:6443"},False,True)
        self.assertEqual(calls, ["config current-context", "config view --minify -o jsonpath={.clusters[0].cluster.server}"])

    def test_non_https_server_stops_before_api(self):
        _, calls = self.run_case({"EXPECTED_SERVER":"http://api.test.invalid:6443", "ACTUAL_SERVER":"http://api.test.invalid:6443"},False,True)
        self.assertEqual(calls, ["config current-context"])

    def test_multiline_endpoint_stops_before_api(self):
        _, calls = self.run_case({"ACTUAL_SERVER":"https://api.test.invalid:6443\nhttps://other.invalid"},False,True)
        self.assertEqual(calls, ["config current-context", "config view --minify -o jsonpath={.clusters[0].cluster.server}"])
    def test_authorized_reads(self):
        result,calls=self.run_case({},True)
        self.assertEqual(sum(c.startswith("get ") for c in calls),4)
        self.assertEqual(calls[:4], ["config current-context", "config view --minify -o jsonpath={.clusters[0].cluster.server}", "whoami", "version"])
        self.assertEqual(result.returncode,0)
        self.assertNotIn("SENTINEL_CLUSTER_RESOURCE_PAYLOAD_DO_NOT_EMIT",result.stdout+result.stderr)
    def test_failed_authorization_check(self):
        result,calls=self.run_case({"FAIL_AUTH":"1"},False,True)
        self.assertEqual(sum(c.startswith("auth can-i ") for c in calls),1)
        self.assertIn("STOP:",result.stderr)

    def test_ambiguous_authorization(self):
        result,calls=self.run_case({"AUTH_RESULT":"maybe"},False,True)
        self.assertEqual(sum(c.startswith("auth can-i ") for c in calls),1)
        self.assertIn("STOP:",result.stderr)

    def test_extra_blank_authorization_record_fails_closed(self):
        result,calls=self.run_case({"AUTH_RESULT":"yes\n"},False,True)
        self.assertEqual(sum(c.startswith("auth can-i ") for c in calls),1)
        self.assertIn("ambiguous authorization",result.stderr)

    def test_mixed_authorization(self):
        result,calls=self.run_case({"DENY_RESOURCE":"nodes"},True,True)
        self.assertIn("INCOMPLETE",result.stderr)
        gets=[c for c in calls if c.startswith("get ")]
        self.assertEqual(len(gets),3)
        self.assertFalse(any(c=="get nodes -o name" for c in gets))

    def test_failed_read_is_not_success(self):
        result,calls=self.run_case({"FAIL_GET_RESOURCE":"nodes"},True)
        self.assertEqual(sum(c.startswith("get ") for c in calls),3, "Stop at the failing third read")
        self.assertFalse(any(c=="get machineconfigpools.machineconfiguration.openshift.io -o name" for c in calls))
        self.assertNotEqual(result.returncode,0, "A failed read must fail the preflight")

    def test_version_query_failure_stops_before_authorization(self):
        result,calls=self.run_case({"FAIL_VERSION":"1"},False,True)
        self.assertEqual(sum(c=="version" for c in calls),1)
        self.assertFalse(any(c.startswith("auth can-i ") for c in calls))

    def test_denied_reads(self):
        result,calls=self.run_case({"AUTH_RESULT":"no"},False,True)
        self.assertIn("INCOMPLETE",result.stderr)
        self.assertEqual(sum(c.startswith("auth can-i ") for c in calls),4)

    def test_zero_exit_no_is_inconsistent(self):
        result, calls = self.run_case({"AUTH_RESULT":"no", "AUTH_EXIT":"0"}, False, True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(sum(c.startswith("auth can-i ") for c in calls), 1)
        self.assertFalse(any(c.startswith("get ") for c in calls))

    def test_missing_expected_principal_stops_without_invocations(self):
        _, calls = self.run_case({"EXPECTED_PRINCIPAL":""},False,True)
        self.assertEqual(calls, [])

    def test_principal_mismatch_or_multiline_stops_before_version(self):
        for principal in ("other-user", "", "mock-user\nother-user"):
            with self.subTest(principal=principal):
                _, calls = self.run_case({"ACTUAL_PRINCIPAL":principal},False,True)
                self.assertEqual(calls, ["config current-context", "config view --minify -o jsonpath={.clusters[0].cluster.server}", "whoami"])


if __name__=="__main__":
    unittest.main()
