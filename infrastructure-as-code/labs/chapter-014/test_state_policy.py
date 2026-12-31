import copy
import json
import unittest
from pathlib import Path
from state_policy import validate

ROOT = Path(__file__).parent
STATE = json.loads((ROOT / "sample-state.json").read_text(encoding="utf-8"))
POLICY = json.loads((ROOT / "state-policy.json").read_text(encoding="utf-8"))

def clone():
    return copy.deepcopy(STATE), copy.deepcopy(POLICY)

class StatePolicyTests(unittest.TestCase):
    def test_fixture_passes(self):
        self.assertEqual(validate(STATE, POLICY), [])
    def test_missing_expected(self):
        s, p = clone()
        s["values"]["root_module"]["resources"].pop()
        self.assertTrue(any("missing expected" in e for e in validate(s, p)))
    def test_unexpected_resource(self):
        s, p = clone()
        r = copy.deepcopy(s["values"]["root_module"]["resources"][0])
        r["address"] = "terraform_data.unexpected"
        s["values"]["root_module"]["resources"].append(r)
        self.assertTrue(any("unexpected" in e for e in validate(s, p)))
    def test_duplicate_address(self):
        s, p = clone()
        s["values"]["root_module"]["resources"].append(copy.deepcopy(s["values"]["root_module"]["resources"][0]))
        self.assertTrue(any("duplicate address" in e for e in validate(s, p)))
    def test_missing_owner(self):
        s, p = clone()
        s["values"]["root_module"]["resources"][0]["values"]["input"].pop("owner")
        self.assertTrue(any("missing owner" in e for e in validate(s, p)))
    def test_wrong_environment(self):
        s, p = clone()
        s["values"]["root_module"]["resources"][0]["values"]["input"]["environment"] = "prod"
        self.assertTrue(any("environment mismatch" in e for e in validate(s, p)))
    def test_missing_schema(self):
        self.assertTrue(validate({"serial": 1}, POLICY))
    def test_nested_module(self):
        s, p = clone()
        r = s["values"]["root_module"]["resources"].pop()
        r["address"] = 'module.example.terraform_data.service["worker"]'
        s["values"]["root_module"]["child_modules"] = [{"address": "module.example", "resources": [r]}]
        p["expected_addresses"][-1] = r["address"]
        self.assertEqual(validate(s, p), [])
    def test_bad_expected_addresses(self):
        s, p = clone()
        p["expected_addresses"] = []
        self.assertTrue(validate(s, p))
    def test_invalid_module_resources(self):
        s, p = clone()
        s["values"]["root_module"]["resources"] = "invalid"
        self.assertTrue(validate(s, p))

    def test_resource_identity_matrix(self):
        for pos in range(3):
            for mode in ("managed", "data", None):
                for index in ("original", "bad", None):
                    for name in ("original", "other"):
                        s, p = clone()
                        r = s["values"]["root_module"]["resources"][pos]
                        r["mode"] = mode
                        if index != "original":
                            r["index"] = index
                        if name != "original":
                            r["name"] = name
                        valid = mode == "managed" and name == index == "original"
                        self.assertEqual(not validate(s, p), valid)

    def test_move_requires_updated_policy(self):
        s, p = clone()
        r = s["values"]["root_module"]["resources"][0]
        r.update(address="terraform_data.foundation", name="foundation")
        self.assertTrue(validate(s, p))
        p["expected_addresses"][0] = r["address"]
        self.assertEqual(validate(s, p), [])

    def test_unsupported_version(self):
        for version in ("2.0", None, "1", [], "invalid"):
            self.assertTrue(validate(dict(STATE, format_version=version), POLICY))

    def test_missing_mode(self):
        s, p = clone()
        del s["values"]["root_module"]["resources"][1]["mode"]
        self.assertTrue(validate(s, p))

    def test_service_key_mismatch(self):
        s, p = clone()
        s["values"]["root_module"]["resources"][1]["values"]["input"]["name"] = "worker"
        self.assertTrue(validate(s, p))

    def test_wrong_module(self):
        s, p = clone()
        root = s["values"]["root_module"]
        root["child_modules"] = [{"address": "module.other", "resources": [root["resources"].pop()]}]
        self.assertTrue(validate(s, p))

    def test_duplicate_module(self):
        s, p = clone()
        s["values"]["root_module"]["child_modules"] = [{"address": "module.x"}] * 2
        self.assertTrue(validate(s, p))

    def test_policy_flags(self):
        for diff in (dict(require_owner=False), dict(allow_unexpected=True),
                     dict(require_owner=1), dict(allow_unexpected=0)):
            self.assertTrue(validate(STATE, dict(POLICY, **diff)))

    def test_duplicate_expectation(self):
        self.assertTrue(validate(STATE, dict(POLICY, expected_addresses=POLICY["expected_addresses"] * 2)))

    def test_no_address_in_errors(self):
        s, p = clone()
        s["values"]["root_module"]["resources"][0]["address"] = "private-example"
        errors = validate(s, p)
        self.assertTrue(errors)
        self.assertNotIn("private-example", str(errors))


if __name__ == "__main__":
    unittest.main()
