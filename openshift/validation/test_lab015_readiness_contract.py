"""Offline source-contract checks for Lab 015. No oc, credentials or cluster required.

Run: python -m unittest discover -s openshift/validation -p 'test_lab015_readiness_contract.py' -v
These are static safeguards, NOT mock execution or OCP runtime certification.
"""
from pathlib import Path
import re
import shlex
import unittest

LAB = Path(__file__).resolve().parents[1] / "labs" / "015-recovery-read-only-readiness-audit.md"


def blocks():
    source = LAB.read_text(encoding="utf-8")
    bash = re.search(r"```bash\n(.*?)\n```", source, re.S)
    ps = re.search(r"```powershell\n(.*?)\n```", source, re.S)
    if not bash or not ps:
        raise AssertionError("Both executable examples must exist")
    return bash.group(1), ps.group(1)


class Lab015SourceContract(unittest.TestCase):
    def test_lab_exists(self):
        self.assertTrue(LAB.is_file())

    def test_bash_identity_precedes_resource_queries(self):
        bash, _ = blocks()
        checks = [': "${EXPECTED_API_SERVER:', 'approved HTTPS endpoint required', 'oc config current-context',
                  'oc config view --minify', 'API server mismatch', 'oc whoami', 'principal mismatch', 'oc version', 'check_read()']
        positions = [bash.index(x) for x in checks]
        self.assertEqual(positions, sorted(positions))

    def test_powershell_identity_precedes_reads(self):
        _, ps = blocks()
        checks = ['IsNullOrWhiteSpace($ExpectedApiServer)', 'approved HTTPS endpoint required',
                  'oc config current-context', 'oc config view --minify',
                  'server mismatch', 'oc whoami', 'principal lookup failed or mismatch', 'oc version', 'function Invoke-ReadIfAuthorized']
        positions = [ps.index(x) for x in checks]
        self.assertEqual(positions, sorted(positions))

    def test_compare_approved_context_and_principal(self):
        bash, ps = blocks()
        self.assertIn('[ "$actual_context" = "$EXPECTED_CONTEXT" ]', bash)
        self.assertIn('[ "$actual_principal" = "$EXPECTED_PRINCIPAL" ]', bash)
        self.assertIn('$actualContext -cne $ExpectedContext', ps)
        self.assertIn('$actualPrincipal -cne $ExpectedPrincipal', ps)
        self.assertIn('$PSNativeCommandUseErrorActionPreference = $false', ps)

    def test_powershell_stops_on_engine_errors_in_both_helpers(self):
        _, ps = blocks()
        worksheet = LAB.parents[1] / "validation/V04-upgrade-etcd-recovery-evidence-worksheet.md"
        v04_ps = re.search(r"```powershell\n(.*?)\n```", worksheet.read_text(encoding="utf-8"), re.S).group(1)
        for source in (ps, v04_ps):
            with self.subTest(helper=source[:65]):
                self.assertIn("$ErrorActionPreference = 'Stop'", source)
                self.assertLess(source.index("$ErrorActionPreference = 'Stop'"), source.index("oc config current-context"))
                self.assertIn("$PSNativeCommandUseErrorActionPreference = $false", source)

    def test_bash_authorization_fail_closed(self):
        bash, _ = blocks()
        for required in ['answer="$(oc auth can-i', 'if [ "$rc" -ne 0 ]',
                         'if [ "$answer" != "yes" ]', 'return 2',
                         'if ! oc "$@"', 'failures=1', '[ "$failures" -eq 0 ]']:
            self.assertIn(required, bash)

    def test_powershell_authorization_fail_closed(self):
        _, ps = blocks()
        for required in ['$authExit = $LASTEXITCODE', 'if ($authExit -ne 0)',
                         "-cne 'yes'", "return 'SKIP'", '$readExit = $LASTEXITCODE',
                         "return 'ERROR'", "if ($results -contains 'ERROR' -or $results -contains 'SKIP')"]:
            self.assertIn(required, ps)

    def test_denial_forces_nonzero_overall_audit_and_preserves_authorization_boundaries(self):
        bash, ps = blocks()
        self.assertEqual(bash.count("|| failures=1"), 5)
        self.assertIn('printf \'\\036\'', bash)
        self.assertIn(r"%$'\n'", bash)
        self.assertIn("if ($results -contains 'ERROR' -or $results -contains 'SKIP')", ps)
        self.assertNotIn("SKIP entries still require evidence review", bash + ps)

    def test_five_read_operations_match_permissions(self):
        bash, ps = blocks()
        expected = [
            ('get clusterversions.config.openshift.io/version',
             "'get','clusterversions.config.openshift.io/version'"),
            ('list clusteroperators.config.openshift.io',
             "'list','clusteroperators.config.openshift.io'"),
            ('list nodes', "'list','nodes'"),
            ('list machineconfigpools.machineconfiguration.openshift.io',
             "'list','machineconfigpools.machineconfiguration.openshift.io'"),
            ('get infrastructures.config.openshift.io/cluster',
             "'get','infrastructures.config.openshift.io/cluster'"),
        ]
        self.assertEqual(bash.count("check_read '"), 5)
        self.assertEqual(ps.count("(Invoke-ReadIfAuthorized -Description"), 5)
        for b, p in expected:
            self.assertIn(b, bash)
            self.assertIn(p, ps)

    def test_exact_status_only_read_pairs_both_shells(self):
        bash, ps = blocks()
        expected = [
            ("get clusterversions.config.openshift.io/version",
             "get clusterversions.config.openshift.io version -o name"),
            ("list clusteroperators.config.openshift.io",
             "get clusteroperators.config.openshift.io -o name"),
            ("list nodes", "get nodes -l node-role.kubernetes.io/master -o name"),
            ("list machineconfigpools.machineconfiguration.openshift.io",
             "get machineconfigpools.machineconfiguration.openshift.io -o name"),
            ("get infrastructures.config.openshift.io/cluster",
             "get infrastructures.config.openshift.io cluster -o name"),
        ]
        bash_pairs = [(a[2], " ".join(a[3:-2])) for a in
                      (shlex.split(line) for line in bash.splitlines()
                       if line.startswith("check_read '"))]
        ps_pairs = []
        for line in ps.splitlines():
            if "(Invoke-ReadIfAuthorized -Description" in line:
                match = re.search(r"-PermissionArgs @\((.*?)\) -ReadArgs @\((.*?)\)", line)
                self.assertIsNotNone(match)
                ps_pairs.append(tuple(" ".join(re.findall(r"'([^']*)'", x))
                                      for x in match.groups()))
        self.assertEqual(bash_pairs, expected)
        self.assertEqual(ps_pairs, expected)
        self.assertIn('$null = & oc @ReadArgs', ps)

    def test_named_topology_projection(self):
        runbook = LAB.parents[1] / "runbooks/etcd-backup-recovery-readiness-triage.md"
        block = re.search(r"```sh\n(.*?)\n\s*```", runbook.read_text(encoding="utf-8"), re.S)
        self.assertIsNotNone(block)
        self.assertEqual([shlex.split(x) for x in block.group(1).splitlines() if x.strip()],
                         [["oc", "auth", "can-i", "get", "infrastructures.config.openshift.io/cluster"],
                          ["oc", "get", "infrastructures.config.openshift.io", "cluster", "-o",
                           "custom-columns=PLATFORM:.status.platformStatus.type,CONTROL_PLANE:.status.controlPlaneTopology,INFRASTRUCTURE:.status.infrastructureTopology"]])

    def test_v04_status_only_output_and_incomplete_contract(self):
        worksheet = LAB.parents[1] / "validation/V04-upgrade-etcd-recovery-evidence-worksheet.md"
        source = worksheet.read_text(encoding="utf-8")
        bash = re.search(r"```bash\n(.*?)\n```", source, re.S).group(1)
        ps = re.search(r"```powershell\n(.*?)\n```", source, re.S).group(1)
        reads = [
            "oc get clusterversions.config.openshift.io version -o name",
            "oc get clusteroperators.config.openshift.io -o name",
            "oc get nodes -o name",
            "oc get machineconfigpools.machineconfiguration.openshift.io -o name",
        ]
        self.assertEqual(re.findall(r"(?m)^  (oc get .+?) >/dev/null", bash), reads)
        self.assertEqual(re.findall(r"(?m)^    \$null = (oc get .+)$", ps), reads)
        self.assertEqual(bash.count("incomplete=1 ;;"), 4)
        self.assertEqual(ps.count("$incomplete = $true }"), 4)
        self.assertIn('[ "$incomplete" -eq 0 ]', bash)
        self.assertIn("if ($incomplete) { throw 'INCOMPLETE:", ps)
        self.assertEqual(bash.count(r"printf '\036'"), 4)

    def test_named_resource_syntax_and_denial_exit(self):
        bash, ps = blocks()
        for script in (bash, ps):
            self.assertNotIn("--resource-name", script)
        self.assertIn('[ "$rc" -eq 1 ] && [ "$answer" = "no" ]', bash)
        self.assertIn("$authExit -eq 1 -and $answer -is [string]", ps)

    def test_no_mutating_oc_commands_in_examples(self):
        bash, ps = blocks()
        for script in (bash, ps):
            self.assertNotRegex(script, r"(?m)^\s*(?:\$null\s*=\s*)?(?:&\s*)?oc\s+(?:delete|apply|patch|replace|create|adm\s+(?:drain|upgrade))\b")

    def test_bash_resource_output_suppressed(self):
        bash, _ = blocks()
        self.assertIn('if ! oc "$@" >/dev/null; then', bash)

    def test_no_raw_kubeconfig_or_secret_reads(self):
        bash, ps = blocks()
        for script in (bash, ps):
            self.assertNotIn('oc config view --raw', script)
            self.assertNotRegex(script, r"(?m)^\s*oc\s+get\s+secrets?\b")


if __name__ == "__main__":
    unittest.main()
