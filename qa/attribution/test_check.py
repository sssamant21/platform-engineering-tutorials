import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from check import review


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.cwd = os.getcwd()
        os.chdir(self.temp.name)
        self.addCleanup(os.chdir, self.cwd)
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Test")
        for path in ("COPYRIGHT.md", "README.md"):
            self.write(path, "Existing policy")
        self.write("kubernetes/chapter.md", "Existing chapter\nCopyright 2026 Example\n")
        self.base = self.commit()

    def git(self, *args):
        return subprocess.check_output(["git", *args]).decode().strip()

    def write(self, path, content):
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "test", "--allow-empty")
        return self.git("rev-parse", "HEAD")

    def result(self):
        return review(self.base, self.commit())

    def record(self, file, kind="original", sources=None, **kwargs):
        p = Path(file)
        item = dict(path=file, sha256=hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None,
                    kind=kind, summary="Independently authored teaching example", sources=sources or [])
        item.update(kwargs)
        self.write("qa/attribution/reviews/test.json", json.dumps(dict(schema=1, reviewer="Test reviewer",
                   review_summary="Reviewed provenance declaration", decision="approved", items=[item])))

    def source(self, **kwargs):
        x = dict(url="https://example.invalid/source", revision="release 1.0", material="Example snippet",
                 rights_holder="Example contributor", terms="Apache-2.0", basis="license",
                 evidence="Verified exact source revision license", attribution="Example contributor, sample",
                 modifications="Translated variable names", notice_paths=["kubernetes/NOTICE.txt"])
        x.update(kwargs)
        return x

    def test_baseline(self):
        self.assertEqual(review(self.base, self.base)["status"], "PASS")

    def test_missing_record(self):
        self.write("openshift/new.md", "New")
        self.assertIn("missing new provenance", str(self.result()["errors"]))

    def test_original(self):
        self.write("openshift/new.md", "New")
        self.record("openshift/new.md")
        self.assertEqual(self.result()["status"], "PASS")

    def test_stale_digest(self):
        self.write("gitops/example.yaml", "version: 1")
        self.record("gitops/example.yaml")
        self.write("gitops/example.yaml", "version: 2")
        self.assertIn("digest", str(self.result()["errors"]))

    def test_reference_only(self):
        self.write("python/new.md", "New")
        self.record("python/new.md", "reference-only", [dict(url="https://example.invalid/doc", revision="v1", material="Concept only")])
        self.assertEqual(self.result()["status"], "PASS")

    def test_third_party_missing_terms(self):
        self.write("infrastructure-as-code/example.js", "New")
        self.record("infrastructure-as-code/example.js", "third-party", [self.source(terms="unknown")])
        self.assertIn("meaningful terms", str(self.result()["errors"]))

    def test_third_party_with_notice(self):
        self.write("python/example.txt", "New")
        self.record("python/example.txt", "third-party",
                    [self.source(notice_paths=["kubernetes/chapter.md"])])
        self.assertEqual(self.result()["status"], "PASS")

    def test_missing_notice_path(self):
        self.write("python/example.txt", "New")
        self.record("python/example.txt", "third-party", [self.source()])
        self.assertIn("existing tracked files", str(self.result()["errors"]))

    def test_notice_removal(self):
        self.write("kubernetes/chapter.md", "Edited chapter")
        self.record("kubernetes/chapter.md")
        self.assertIn("notice", str(self.result()["errors"]))

    def test_notice_removal_documented(self):
        self.write("kubernetes/chapter.md", "Edited chapter")
        self.record("kubernetes/chapter.md", notice_change_reason="Rights holder authorized replacement; reviewed evidence")
        self.assertEqual(self.result()["status"], "PASS")

    def test_notice_deletion(self):
        Path("kubernetes/chapter.md").unlink()
        self.assertIn("missing new provenance", str(self.result()["errors"]))

    def test_root_license(self):
        self.write("LICENSE", "New license")
        self.record("LICENSE")
        self.assertIn("owner-approved", str(self.result()["errors"]))

    def test_policy_deletion(self):
        Path("COPYRIGHT.md").unlink()
        self.record("COPYRIGHT.md", "deletion", notice_change_reason="Attempted removal")
        self.assertIn("required policy file missing", str(self.result()["errors"]))

    def test_out_of_scope(self):
        self.write("qa/evidence/test.json", "{}")
        self.assertEqual(self.result()["status"], "PASS")

    def test_record_append_only(self):
        self.write("openshift/new.md", "New")
        self.record("openshift/new.md")
        self.base = self.commit()
        self.write("qa/attribution/reviews/test.json", "{}")
        self.assertIn("append-only", str(self.result()["errors"]))

    def test_shared_script_requires_record(self):
        self.write("scripts/test_fixture.py", "print('fixture')")
        self.assertIn("missing new provenance", str(self.result()["errors"]))

    def test_unpublished_tracks_out_of_scope(self):
        self.write("jenkins/fixture.md", "Unpublished")
        self.write("observability/fixture.md", "Unpublished")
        self.assertEqual(self.result()["status"], "PASS")

    def test_reference_missing_revision(self):
        self.write("openshift/new.md", "New")
        self.record("openshift/new.md", "reference-only", [dict(url="https://example.invalid/doc", material="Concept")])
        self.assertIn("meaningful revision", str(self.result()["errors"]))


if __name__ == "__main__":
    unittest.main()
