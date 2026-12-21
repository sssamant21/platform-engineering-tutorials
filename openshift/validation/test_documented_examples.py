"""Offline syntax and selected manifest-contract checks, never cluster execution.

Bash/sh are invoked only in parse mode with an empty environment and disposable
home. Named placeholder substitution happens in memory, not in the docs. YAML
requires PyYAML; absence is an explicit skip, not an admission result.
"""
import json
import os
import shutil
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None

ROOT = Path(__file__).resolve().parents[1]
PLACEHOLDER = re.compile(r"<([A-Za-z][A-Za-z0-9-]*)>")
OPEN = re.compile(r"^ {0,3}(`{3,}|~{3,})([^\n]*)$")


def examples():
    """Read fenced examples from the canonical sets and validation protocols."""
    for folder in ("chapters", "labs", "runbooks", "validation"):
        for path in sorted((ROOT / folder).glob("*.md")):
            marker = None
            for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if marker is None:
                    match = OPEN.fullmatch(line)
                    if not match:
                        continue
                    marker = match[1]
                    info = match[2].strip().split()
                    language = info[0].lower() if info else ""
                    start = line_no
                    body = []
                elif re.fullmatch(r" {0,3}" + re.escape(marker[0]) + r"{" + str(len(marker)) + r",}[ \t]*", line):
                    yield path, start, language, "\n".join(body) + "\n"
                    marker = None
                else:
                    body.append(line)
            if marker is not None:
                raise AssertionError(f"Unclosed fence: {path}:{start}")


def parse_shell(shell, body, home):
    flags = ["--noprofile", "--norc", "-n"] if shell == "/bin/bash" else ["-n"]
    return subprocess.run(
        [shell, *flags], input=body, text=True, capture_output=True,
        env={"HOME": home, "PATH": "/usr/bin:/bin", "LANG": "C"},
        cwd=home, timeout=10, check=False,
    )


if yaml is not None:
    class UniqueKeyLoader(yaml.SafeLoader):
        """Reject duplicate YAML mapping keys instead of silently overwriting."""

        def construct_mapping(self, node, deep=False):
            self.flatten_mapping(node)
            result = {}
            for key_node, value_node in node.value:
                key = self.construct_object(key_node, deep=deep)
                if key in result:
                    raise ValueError(f"duplicate YAML key: {key!r}")
                result[key] = self.construct_object(value_node, deep=deep)
            return result


def manifests():
    result = {}
    for path, line, language, body in examples():
        if language != "yaml":
            continue
        for obj in yaml.load_all(body, Loader=UniqueKeyLoader):
            if not isinstance(obj, dict):
                raise AssertionError(f"Not a manifest: {path}:{line}")
            key = (obj["kind"], obj["metadata"]["name"])
            if key in result:
                raise AssertionError(f"Duplicate example manifest: {key}")
            result[key] = obj
    return result


class DocumentedExamples(unittest.TestCase):
    @unittest.skipUnless(Path("/bin/bash").is_file() and Path("/bin/sh").is_file(), "POSIX shell parsers unavailable")
    def test_shell_template_syntax(self):
        shells = [(p, n, lang, body) for p, n, lang, body in examples() if lang in ("bash", "sh")]
        self.assertTrue(shells, "No shell examples discovered")
        with tempfile.TemporaryDirectory() as home:
            for path, line, language, body in shells:
                normalized = PLACEHOLDER.sub(lambda m: "example-" + m[1], body)
                for shell in ("/bin/bash", "/bin/sh") if language == "sh" else ("/bin/bash",):
                    with self.subTest(path=path.name, line=line, parser=shell):
                        result = parse_shell(shell, normalized, home)
                        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(Path("/bin/bash").is_file(), "Bash parser unavailable")
    def test_shell_parser_rejects_incomplete_syntax(self):
        with tempfile.TemporaryDirectory() as home:
            self.assertNotEqual(parse_shell("/bin/bash", "if true; then\n", home).returncode, 0)

    def test_rbac_powershell_interpolation_and_scope(self):
        # Targeted source guard, not a substitute for the PowerShell parser.
        source = next(body for path, _, lang, body in examples()
                      if path.name == "rbac-scc-serviceaccount-access-triage.md" and lang == "powershell")
        self.assertNotIn('$Resource:', source)
        self.assertIn('${Resource}:', source)
        self.assertNotIn('oc describe pod', source)
        self.assertIn('oc get pod $Pod', source)

    @unittest.skipUnless(shutil.which("pwsh"), "PowerShell 7 parser unavailable")
    def test_powershell_template_syntax(self):
        # The only executed script is this fixed parser driver. The Markdown
        # examples are read as strings and NEVER invoked.
        pwsh = shutil.which("pwsh")
        driver = (
            "$ErrorActionPreference = 'Stop'; "
            "$source = [IO.File]::ReadAllText($env:EXAMPLE_SOURCE); "
            "$tokens = $null; $errors = $null; "
            "$null = [System.Management.Automation.Language.Parser]::ParseInput("
            "$source,[ref]$tokens,[ref]$errors); "
            "if ($errors.Count -gt 0) { "
            "$errors | ForEach-Object { [Console]::Error.WriteLine($_.ErrorId) }; exit 2 }; exit 0"
        )
        with tempfile.TemporaryDirectory(prefix="ocp-ps-parser-") as home:
            source_path = Path(home) / "parse-only.txt"
            env = {
                "PATH": str(Path(pwsh).resolve().parent) + os.pathsep + os.defpath,
                "HOME": home, "USERPROFILE": home, "TMPDIR": home,
                "TMP": home, "TEMP": home, "XDG_CONFIG_HOME": home,
                "POWERSHELL_TELEMETRY_OPTOUT": "1", "POWERSHELL_UPDATECHECK": "Off",
                "EXAMPLE_SOURCE": str(source_path),
            }
            if os.name == "nt" and os.environ.get("SystemRoot"):
                env["SystemRoot"] = os.environ["SystemRoot"]

            def parse(body):
                source_path.write_text(body, encoding="utf-8")
                return subprocess.run(
                    [pwsh, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", driver],
                    env=env, cwd=home, capture_output=True, text=True, timeout=30,
                    check=False,
                )

            # Both controls must pass before any template is counted as parsed.
            self.assertEqual(parse('Write-Output "example"').returncode, 0)
            self.assertEqual(parse('if (').returncode, 2)
            blocks = [(p, n, body) for p, n, lang, body in examples() if lang == "powershell"]
            self.assertTrue(blocks, "No PowerShell examples discovered")
            for path, line, body in blocks:
                with self.subTest(path=path.name, line=line):
                    normalized = PLACEHOLDER.sub(lambda m: "example-" + m[1], body)
                    result = parse(normalized)
                    self.assertEqual(result.returncode, 0, result.stderr)

    def test_json_examples(self):
        found = [json.loads(body) for _, _, lang, body in examples() if lang == "json"]
        self.assertTrue(found)
        for obj in found:
            self.assertIsInstance(obj, dict)


@unittest.skipIf(yaml is None, "PyYAML unavailable; manifest checks not run")
class ExampleManifestContracts(unittest.TestCase):
    def test_duplicate_key_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate YAML key"):
            yaml.load("spec:\n  x: 1\n  x: 2\n", Loader=UniqueKeyLoader)

    def test_manifest_inventory(self):
        objects = manifests()
        expected = {
            ("Deployment", "ocp-lab-006"): "apps/v1",
            ("Service", "ocp-lab-006"): "v1",
            ("ResourceQuota", "training-compute-budget"): "v1",
            ("LimitRange", "training-container-bounds"): "v1",
            ("Role", "training-deployment-reader"): "rbac.authorization.k8s.io/v1",
            ("RoleBinding", "training-deployment-reader"): "rbac.authorization.k8s.io/v1",
        }
        self.assertEqual(set(objects), set(expected))
        for key, version in expected.items():
            with self.subTest(manifest=key):
                self.assertEqual(objects[key]["apiVersion"], version)
                # Namespace is selected by the separately approved command.
                self.assertNotIn("namespace", objects[key]["metadata"])

    def test_disposable_workload_security_and_routing(self):
        objects = manifests()
        deployment = objects["Deployment", "ocp-lab-006"]["spec"]
        service = objects["Service", "ocp-lab-006"]["spec"]
        pod = deployment["template"]["spec"]
        labels = deployment["template"]["metadata"]["labels"]
        self.assertEqual(deployment["selector"]["matchLabels"], labels)
        self.assertEqual(service["selector"], labels)
        self.assertEqual(service["type"], "ClusterIP")
        self.assertIs(pod["automountServiceAccountToken"], False)
        self.assertIs(pod.get("hostUsers"), False, "restricted-v3 template requires hostUsers: false")
        self.assertIs(pod["securityContext"]["runAsNonRoot"], True)
        self.assertEqual(pod["securityContext"]["seccompProfile"]["type"], "RuntimeDefault")
        for key in ("hostNetwork", "hostPID", "hostIPC"):
            self.assertFalse(pod.get(key, False))
        self.assertFalse(any("hostPath" in volume for volume in pod.get("volumes", [])))
        container, = pod["containers"]
        security = container["securityContext"]
        self.assertIs(security["allowPrivilegeEscalation"], False)
        self.assertFalse(security.get("privileged", False))
        self.assertEqual(security["capabilities"]["drop"], ["ALL"])
        self.assertFalse(security["capabilities"].get("add"))
        # The teaching image is deliberately non-deployable before approval.
        self.assertTrue(container["image"].endswith("@sha256:REPLACE_WITH_APPROVED_DIGEST"))
        port, = container["ports"]
        self.assertEqual(service["ports"][0]["targetPort"], port["containerPort"])
        self.assertEqual(container["readinessProbe"]["httpGet"]["port"], port["containerPort"])

    def test_role_binding_least_privilege(self):
        objects = manifests()
        role = objects["Role", "training-deployment-reader"]
        binding = objects["RoleBinding", "training-deployment-reader"]
        self.assertEqual(role["rules"], [
            {"apiGroups": ["apps"], "resources": ["deployments"], "verbs": ["get", "list"]}
        ])
        self.assertEqual(binding["roleRef"], {
            "apiGroup": "rbac.authorization.k8s.io", "kind": "Role", "name": role["metadata"]["name"]
        })
        self.assertEqual(binding["subjects"], [
            {"kind": "ServiceAccount", "name": "app-reader", "namespace": "training-project"}
        ])

    def test_quota_and_limitrange_teaching_contract(self):
        objects = manifests()
        quota = objects["ResourceQuota", "training-compute-budget"]["spec"]["hard"]
        self.assertEqual(quota, {"requests.cpu": "2", "requests.memory": "4Gi",
                                 "limits.cpu": "4", "limits.memory": "8Gi", "pods": "10"})
        bounds, = objects["LimitRange", "training-container-bounds"]["spec"]["limits"]
        # Literal values underpin the Lab 007 admission reasoning; not a
        # general-purpose Kubernetes resource.Quantity parser.
        self.assertEqual(bounds, {"type": "Container", "min": {"cpu": "50m", "memory": "64Mi"},
                                  "max": {"cpu": "1", "memory": "1Gi"},
                                  "defaultRequest": {"cpu": "100m", "memory": "128Mi"},
                                  "default": {"cpu": "500m", "memory": "512Mi"}})


if __name__ == "__main__":
    unittest.main()
