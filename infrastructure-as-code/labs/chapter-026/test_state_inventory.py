import copy
import json
import unittest
from pathlib import Path
from state_inventory import inspect

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "sample-safe-state.json").read_text(encoding="utf-8"))
UNSAFE = json.loads((ROOT / "sample-unsafe-state.json").read_text(encoding="utf-8"))
POLICY = json.loads((ROOT / "state-policy.json").read_text(encoding="utf-8"))

class StateInventoryTests(unittest.TestCase):
    def bad(self, fn):
        s = copy.deepcopy(SAFE); fn(s); self.assertTrue(inspect(s, POLICY)[1])
    def test_safe(self):
        meta, errors = inspect(SAFE, POLICY); self.assertFalse(errors); self.assertEqual(len(meta["resource_addresses"]), 3)
    def test_unsafe(self): self.assertTrue(inspect(UNSAFE, POLICY)[1])
    def test_negative_serial(self): self.bad(lambda s: s.update(serial=-1))
    def test_bool_serial(self): self.bad(lambda s: s.update(serial=True))
    def test_bad_lineage(self): self.bad(lambda s: s.update(lineage="bad"))
    def test_bad_version(self): self.bad(lambda s: s.update(version=5))
    def test_bool_version(self): self.bad(lambda s: s.update(version=True))
    def test_bad_terraform_version(self): self.bad(lambda s: s.update(terraform_version="unknown"))
    def test_secret_output_name(self): self.bad(lambda s: s["outputs"].update(api_token={"value":"unsafe"}))
    def test_password_output_name(self): self.bad(lambda s: s["outputs"].update(database_password={"value":"unsafe"}))
    def test_bad_type(self): self.bad(lambda s: s["resources"][0].update(type="aws_db_instance"))
    def test_bad_mode(self): self.bad(lambda s: s["resources"][0].update(mode="data"))
    def test_duplicate_address(self): self.bad(lambda s: s["resources"].append(copy.deepcopy(s["resources"][0])))
    def test_missing_database(self): self.bad(lambda s: s["resources"].pop(1))
    def test_missing_instances(self): self.bad(lambda s: s["resources"][0].update(instances=[]))
    def test_bad_resource(self): self.bad(lambda s: s["resources"].append(None))
    def test_bad_module_path(self): self.bad(lambda s: s["resources"][0].update(module=123))
    def test_missing_resources(self): self.bad(lambda s: s.pop("resources"))
    def test_missing_outputs(self): self.bad(lambda s: s.pop("outputs"))
    def test_invalid_schema(self): self.assertTrue(inspect([], POLICY)[1])
    def test_invalid_policy(self):
        p = copy.deepcopy(POLICY); p["allowed_resource_types"] = []; self.assertTrue(inspect(SAFE, p)[1])
    def test_metadata_redaction(self):
        s = copy.deepcopy(SAFE); s["resources"][0]["instances"][0]["attributes"]["password"] = "DO_NOT_PRINT"; meta, errors = inspect(s, POLICY); self.assertFalse(errors); self.assertNotIn("DO_NOT_PRINT", json.dumps(meta))

    def test_lineage_bits(self):
        for a in "0123456789abcdef":
            for b in "0123456789abcdef":
                s = dict(SAFE, lineage=f"12345678-abcd-{a}123-{b}567-0123456789ab")
                self.assertFalse(inspect(s, POLICY)[1])

    def test_prior_inventory(self):
        from itertools import product
        for old, current, same in product(range(10), range(10), (False, True)):
            prior = dict(lineage=SAFE["lineage"] if same else "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee", serial=old)
            meta, errors = inspect(dict(SAFE, serial=current), POLICY, previous=prior)
            self.assertEqual(bool(meta), same and current >= old)
            self.assertEqual(bool(errors), not bool(meta))

    def test_wrong_target(self):
        self.assertTrue(inspect(SAFE, POLICY, "prod")[1])

    def test_database_matrix(self):
        from itertools import product
        for tier, flag, n in product(("standard", "premium", None), (True, False, None, 1),
                                     (None, False, 0, 1, 2, 3, 4, 3.5)):
            s = copy.deepcopy(SAFE)
            s["outputs"]["environment"]["value"] = "prod"
            records = s["outputs"]["resource_contract"]["value"]
            for r in records.values():
                r["environment"] = "prod"
                if "owner" in r:
                    r["owner"] = "dbre-team"
                if "subnet" in r:
                    r["subnet"] = "subnet-lab-prod"
            records["database"].update(tier=tier, backup_enabled=flag, replicas=n)
            expected = tier == "premium" and flag is True and n in (3,4)
            self.assertEqual(not inspect(s, POLICY, "prod")[1], expected)

    def test_wrong_binding(self):
        for patch in (dict(module="module.other"), dict(name=[]), dict(provider="other"),
                      dict(instances=[None]), dict(instances=[{}, {}])):
            self.bad(lambda s: s["resources"][0].update(patch))

    def test_instance_metadata(self):
        for patch in (dict(index_key=0), dict(deposed="old"), dict(status="tainted"),
                      dict(attributes={}), dict(schema_version=False), dict(schema_version=1)):
            self.bad(lambda s: s["resources"][0]["instances"][0].update(patch))

    def test_version_boundaries(self):
        for v in ("1.4.9", "1.9.8extra", "2.0.0", "1.8.1-rc1", "1.05.0"):
            self.bad(lambda s: s.update(terraform_version=v))
        for v in ("1.5.0", "1.10.0"):
            self.assertFalse(inspect(dict(SAFE, terraform_version=v), POLICY)[1])

    def test_output_mismatch(self):
        for key, fields in (("application", dict(database_id="other")), ("network", dict(owner="other")),
                            ("database", dict(subnet="wrong")), ("application", dict(environment="prod"))):
            self.bad(lambda s: s["outputs"]["resource_contract"]["value"][key].update(fields))

    def test_denial_redaction(self):
        for key in ("version", "serial", "terraform_version", "lineage"):
            meta, errors = inspect(dict(SAFE, **{key: "DO_NOT_PRINT"}), POLICY)
            self.assertEqual(meta, {})
            self.assertNotIn("DO_NOT_PRINT", str(errors))

    def test_duplicate_json(self):
        from state_inventory import unique
        with self.assertRaises(ValueError):
            json.loads('{"serial":3,"serial":1}', object_pairs_hook=unique)


if __name__ == "__main__":
    unittest.main()
