"""Source-contract checks for the manual target gate; no CLI or network calls.

These checks catch regressions in the documented order, not cluster identity,
TLS trust, permissions, or execution correctness.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
GATE = "016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call"
CONTEXT = "oc config current-context"
ENDPOINT = "oc config view --minify"
IDENTITY = re.compile(r"(?m)^ {0,3}oc whoami(?: --show-server)?[ \t]*$")


class ManualTargetPreflightContract(unittest.TestCase):
    def test_canonical_inventory(self):
        for kind in ("chapters", "labs", "runbooks"):
            with self.subTest(kind=kind):
                self.assertEqual(len(list((ROOT / kind).glob("*.md"))), 18)

    def test_plain_identity_examples_have_preceding_target_gate(self):
        # These exact command lines also cover three-space-indented list fences.
        # Guarded shell functions and prose are covered separately by their
        # existing mock/static tests and manual review.
        for kind in ("chapters", "labs", "runbooks"):
            for path in sorted((ROOT / kind).glob("*.md")):
                source = path.read_text(encoding="utf-8")
                for match in IDENTITY.finditer(source):
                    prefix = source[:match.start()]
                    with self.subTest(path=path.name, line=prefix.count("\n") + 1):
                        self.assertTrue(
                            GATE in prefix
                            or (
                                CONTEXT in prefix and ENDPOINT in prefix
                                and prefix.index(CONTEXT) < prefix.index(ENDPOINT)
                            ),
                            "Local target gate must precede an API identity query",
                        )

    def test_canonical_lab_sequence(self):
        path = ROOT / "labs" / "016-incident-read-only-triage.md"
        section = path.read_text(encoding="utf-8").split("## 2. Scoped reads", 1)[0]
        markers = [
            "## 1. Local target gate",
            CONTEXT,
            ENDPOINT,
            "Compare each result privately",
            "oc whoami",
            "oc version",
        ]
        positions = [section.index(marker) for marker in markers]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("principal to the independently approved identity", section)
        self.assertIn("Do not run further commands on failure", section)
        self.assertIn("do not change the kubeconfig during the session", section)


if __name__ == "__main__":
    unittest.main()
