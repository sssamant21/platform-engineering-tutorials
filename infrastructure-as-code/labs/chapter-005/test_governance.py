import copy
import io
import tempfile
from contextlib import redirect_stdout
from governance import main
import json
import unittest
from pathlib import Path
from governance import validate_inventory

EXAMPLE = json.loads((Path(__file__).parent / "environments.json").read_text(encoding="utf-8"))

class GovernanceTests(unittest.TestCase):
    def test_example_passes(self):
        self.assertEqual(validate_inventory(EXAMPLE), [])

    def test_duplicate_backend_denied(self):
        doc = copy.deepcopy(EXAMPLE)
        doc["stacks"][1]["backend_key"] = doc["stacks"][0]["backend_key"]
        self.assertTrue(any("duplicate backend" in e for e in validate_inventory(doc)))

    def test_prod_auto_apply_denied(self):
        doc = copy.deepcopy(EXAMPLE)
        doc["stacks"][1]["auto_apply"] = True
        self.assertTrue(any("auto_apply" in e for e in validate_inventory(doc)))

    def test_unencrypted_state_denied(self):
        doc = copy.deepcopy(EXAMPLE)
        doc["stacks"][1]["state"]["encrypted"] = False
        self.assertTrue(any("state must enable" in e for e in validate_inventory(doc)))

    def test_missing_owner_denied(self):
        doc = copy.deepcopy(EXAMPLE)
        doc["stacks"][0]["owner"] = ""
        self.assertTrue(any("invalid owner" in e for e in validate_inventory(doc)))

    def test_missing_dbre_approval_denied(self):
        doc = copy.deepcopy(EXAMPLE)
        doc["stacks"][1]["approvals"] = ["service-owner"]
        self.assertTrue(any("DBRE" in e for e in validate_inventory(doc)))

    def test_unknown_cloud_denied(self):
        doc = copy.deepcopy(EXAMPLE)
        doc["stacks"][0]["cloud"] = "unknown"
        self.assertTrue(any("unsupported cloud" in e for e in validate_inventory(doc)))

    def check_stack(self, **updates):
        return validate_inventory({"stacks": [dict(EXAMPLE["stacks"][1], **updates)]})

    def test_renaming_does_not_change_review(self):
        self.assertTrue(any("DBRE" in e for e in self.check_stack(
            name="orders-primary", approvals=["service-owner"])))
        self.assertEqual(self.check_stack(name="orders-primary"), [])

    def test_wrong_key(self):
        for key in ["iac/azure/prod/database.tfstate", "iac/aws/staging/db.tfstate",
                    "iac/aws/prod/../db.tfstate", "iac/aws/prod/db.tfstate "]:
            with self.subTest(key=key):
                self.assertTrue(self.check_stack(backend_key=key))

    def test_staging_cannot_reuse_prod_key(self):
        self.assertTrue(self.check_stack(environment="staging", approvals=[], auto_apply=True))

    def test_invalid_field_types(self):
        for change in [dict(cloud=[]), dict(environment={}), dict(name=None),
                       dict(data_bearing=1), dict(data_bearing="false"), dict(auto_apply=0),
                       dict(approvals=[{}]), dict(approvals=["service-owner", "dbre", ""])]:
            with self.subTest(change=change):
                self.assertTrue(self.check_stack(**change))

    def test_missing_fields(self):
        for field in EXAMPLE["stacks"][1]:
            stack = dict(EXAMPLE["stacks"][1])
            del stack[field]
            with self.subTest(field=field):
                self.assertTrue(validate_inventory({"stacks": [stack]}))

    def test_control_matrix(self):
        for mask in range(8):
            state = {key: bool(mask & (1 << i)) for i, key in
                     enumerate(("encrypted", "locking", "versioning"))}
            self.assertEqual(not self.check_stack(state=state), mask == 7)

    def test_approval_matrix(self):
        for env in ("lab", "dev", "staging", "prod"):
            for data in (False, True):
                for auto in (False, True):
                    for labels in ([], ["service-owner"], ["dbre"], ["service-owner", "dbre"]):
                        allowed = env != "prod" or (
                            not auto and "service-owner" in labels and
                            (not data or "dbre" in labels))
                        with self.subTest(env=env, data=data, auto=auto, labels=labels):
                            errors = self.check_stack(name="orders", environment=env,
                                backend_key=f"iac/aws/{env}/orders.tfstate",
                                auto_apply=auto, data_bearing=data, approvals=labels)
                            self.assertEqual(not errors, allowed)

    def test_invalid_documents(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "inventory.json"
            duplicate = b'{"stacks":[],' + json.dumps(EXAMPLE).encode()[1:]
            for raw in (duplicate, b"{", bytes([255]), b"null"):
                p.write_bytes(raw)
                with redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(main(["governance", str(p)]), 1)
                self.assertIn("DENY", out.getvalue())

if __name__ == "__main__":
    unittest.main()
