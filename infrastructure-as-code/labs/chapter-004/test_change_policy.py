import io
import json
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from change_policy import main
import unittest
from change_policy import validate_change

BASE = {
    "ticket": "CHG-004",
    "environment": "staging",
    "commit_sha": "a1b2c3d4",
    "owner": "platform-sre",
    "actions": ["update"],
    "approvals": ["platform-reviewer"],
    "rollback_plan": "Revert desired config, replan, review, apply",
    "verification": "Validate, output and SLO smoke tests"
}

class ChangePolicyTests(unittest.TestCase):
    def test_staging_approved(self):
        self.assertEqual(validate_change(BASE), [])

    def test_production_requires_owner(self):
        request = {**BASE, "environment": "prod"}
        self.assertTrue(validate_change(request))

    def test_prod_destructive_requires_separate_approval(self):
        request = {**BASE, "environment": "prod", "actions": ["replace"], "approvals": ["production-owner"]}
        self.assertTrue(validate_change(request))
        request["approvals"].append("destructive-change")
        self.assertEqual(validate_change(request), [])

    def test_unknown_action_fails_closed(self):
        self.assertTrue(validate_change({**BASE, "actions": ["erase-everything"]}))

    def test_invalid_sha(self):
        self.assertTrue(validate_change({**BASE, "commit_sha": "not-a-sha"}))

    def test_missing_rollback(self):
        self.assertTrue(validate_change({**BASE, "rollback_plan": ""}))

    def test_fixture(self):
        request = json.loads(Path(__file__).with_name("change_request.json").read_text())
        self.assertEqual(validate_change(request), [])

    def test_staging_reviewer(self):
        for value in ([], ["production-owner"], [""], None):
            self.assertTrue(validate_change(dict(BASE, approvals=value)))

    def test_staging_delete_scope(self):
        self.assertEqual(validate_change(dict(BASE, actions=["delete"])), [])

    def test_invalid_types(self):
        for fields in (dict(actions=[{}]), dict(actions=[[]]), dict(environment=[]),
                       dict(environment={}), dict(approvals=[None]), dict(actions=[])):
            with self.subTest(fields=fields):
                self.assertTrue(validate_change(dict(BASE, **fields)))

    def test_matrix(self):
        for env in ("lab", "staging", "prod"):
            for action in ("no-op", "create", "update", "replace", "delete"):
                for mask in range(8):
                    labels = ["platform-reviewer", "production-owner", "destructive-change"]
                    approvals = [label for i, label in enumerate(labels) if mask & (1 << i)]
                    required = {"lab": 0, "staging": 1, "prod": 2}[env]
                    if env == "prod" and action in ("replace", "delete"):
                        required = 6
                    request = dict(BASE, environment=env, actions=[action], approvals=approvals)
                    with self.subTest(env=env, action=action, mask=mask):
                        self.assertEqual(not validate_change(request), mask & required == required)

    def test_mixed_production_actions(self):
        request = dict(BASE, environment="prod", actions=["update", "delete"],
                       approvals=["production-owner"] * 2)
        self.assertTrue(validate_change(request))

    def test_cli_invalid_documents(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "request.json"
            duplicate = b'{"environment":"prod",' + json.dumps(BASE).encode()[1:]
            for data in (duplicate, b"{", bytes([255]), b"null", b"[]"):
                path.write_bytes(data)
                with redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(main(["policy", str(path)]), 1)
                self.assertIn("DENIED", output.getvalue())

if __name__ == "__main__":
    unittest.main()
