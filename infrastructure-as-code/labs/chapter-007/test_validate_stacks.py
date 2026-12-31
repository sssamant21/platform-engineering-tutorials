import copy
import tempfile
import io
from contextlib import redirect_stdout
from validate_stacks import main
import json
import unittest
from pathlib import Path
from validate_stacks import validate

EXAMPLE = json.loads((Path(__file__).parent / "stacks.json").read_text(encoding="utf-8"))

class StackPolicyTests(unittest.TestCase):
    def test_example_passes(self):
        self.assertEqual(validate(EXAMPLE), [])

    def test_duplicate_backend_denied(self):
        doc = copy.deepcopy(EXAMPLE)
        doc["stacks"][1]["backend_key"] = doc["stacks"][0]["backend_key"]
        self.assertTrue(any("duplicate backend_key" in e for e in validate(doc)))

    def test_prod_auto_apply_denied(self):
        doc = copy.deepcopy(EXAMPLE)
        doc["stacks"][1]["auto_apply"] = True
        self.assertTrue(any("production auto_apply" in e for e in validate(doc)))

    def test_missing_owner_denied(self):
        doc = copy.deepcopy(EXAMPLE)
        doc["stacks"][0]["owner"] = ""
        self.assertTrue(any("invalid owner" in e for e in validate(doc)))

    def test_missing_dbre_approval_denied(self):
        doc = copy.deepcopy(EXAMPLE)
        doc["stacks"][1]["approvals"] = ["service-owner"]
        self.assertTrue(any("DBRE approval" in e for e in validate(doc)))

    def test_unencrypted_state_denied(self):
        doc = copy.deepcopy(EXAMPLE)
        doc["stacks"][1]["state"]["encrypted"] = False
        self.assertTrue(any("state encryption" in e for e in validate(doc)))

    def test_invalid_cloud_denied(self):
        doc = copy.deepcopy(EXAMPLE)
        doc["stacks"][0]["cloud"] = "invalid"
        self.assertTrue(any("invalid cloud" in e for e in validate(doc)))

    def check(self, **updates):
        return validate({"stacks": [dict(EXAMPLE["stacks"][1], **updates)]})

    def test_false_dev(self):
        self.assertTrue(self.check(environment="dev", auto_apply=True, approvals=[]))

    def test_wrong_backend(self):
        for key in ("iac/azure/prod/rds.tfstate", "iac/aws/dev/rds.tfstate",
                    "iac/aws/prod/other.tfstate", "iac/aws/prod/../rds.tfstate"):
            self.assertTrue(self.check(backend_key=key))

    def test_rds_classification(self):
        self.assertEqual(self.check(service="rds"), [])
        self.assertTrue(self.check(service="rds", approvals=["service-owner"]))
        self.assertTrue(self.check(service="rds", data_bearing=False))
        self.assertTrue(self.check(service="unknown"))

    def test_invalid_types(self):
        for fields in (dict(cloud=[]), dict(environment={}), dict(id=None),
                       dict(data_bearing=1), dict(auto_apply=0), dict(service=[]),
                       dict(approvals=["dbre", "service-owner", " "])):
            self.assertTrue(self.check(**fields))

    def test_missing_fields(self):
        for key in EXAMPLE["stacks"][1]:
            item = dict(EXAMPLE["stacks"][1])
            del item[key]
            self.assertTrue(validate({"stacks": [item]}), key)

    def test_duplicate_id(self):
        item = EXAMPLE["stacks"][0]
        errors = validate({"stacks": [item, item]})
        self.assertTrue(any("duplicate id" in e for e in errors))

    def test_identity_matrix(self):
        for cloud in ("aws", "gcp", "azure"):
            for env in ("dev", "staging", "prod"):
                for c in ("aws", "gcp", "azure"):
                    for e in ("dev", "staging", "prod"):
                        errors = self.check(id=f"{cloud}-{env}-db", cloud=cloud, environment=env,
                                            backend_key=f"iac/{c}/{e}/db.tfstate")
                        self.assertEqual(not errors, (cloud, env) == (c, e))

    def test_approval_matrix(self):
        for env in ("dev", "staging", "prod"):
            for data in (False, True):
                for auto in (False, True):
                    for roles in ([], ["service-owner"], ["dbre"], ["service-owner", "dbre"]):
                        expected = env != "prod" or (not auto and "service-owner" in roles
                                                     and (not data or "dbre" in roles))
                        errors = self.check(id=f"aws-{env}-cluster", environment=env,
                            backend_key=f"iac/aws/{env}/cluster.tfstate", service="kubernetes",
                            data_bearing=data, auto_apply=auto, approvals=roles)
                        self.assertEqual(not errors, expected)

    def test_invalid_json(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            p = Path(tmp) / "inventory.json"
            for raw in (b"{", bytes([255]), b'{"stacks":[],' + json.dumps(EXAMPLE).encode()[1:]):
                p.write_bytes(raw)
                self.assertEqual(main(["validate", str(p)]), 1)

if __name__ == "__main__":
    unittest.main()
