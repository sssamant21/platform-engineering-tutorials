import copy
import json
import unittest
from pathlib import Path
from capstone_policy import validate

ROOT = Path(__file__).parent
MANIFEST = json.loads((ROOT / "provider-manifest.json").read_text(encoding="utf-8"))
SAFE = json.loads((ROOT / "sample-safe-plan.json").read_text(encoding="utf-8"))
REPLACE = json.loads((ROOT / "sample-replacement-plan.json").read_text(encoding="utf-8"))
POLICY = json.loads((ROOT / "capstone-policy.json").read_text(encoding="utf-8"))

class CapstoneTests(unittest.TestCase):
    def test_create_with_prior_object(self):
        p = copy.deepcopy(SAFE)
        p["resource_changes"][0]["change"]["before"] = {"id": "unexpected"}
        self.assertTrue(validate(MANIFEST, p, POLICY, initial=True))

    def test_generated_import_configuration(self):
        p = copy.deepcopy(SAFE)
        p["resource_changes"][0]["change"]["generated_config"] = "unexpected"
        self.assertTrue(validate(MANIFEST, p, POLICY))

    def bad_manifest(self, fn):
        m = copy.deepcopy(MANIFEST); fn(m); self.assertTrue(validate(m, SAFE, POLICY))
    def bad_plan(self, fn):
        p = copy.deepcopy(SAFE); fn(p); self.assertTrue(validate(MANIFEST, p, POLICY))
    def test_good(self): self.assertEqual(validate(MANIFEST, SAFE, POLICY), [])
    def test_replace(self): self.assertTrue(validate(MANIFEST, REPLACE, POLICY))
    def test_bad_source(self): self.bad_manifest(lambda m: m["providers"][0].update(source="evil/aws"))
    def test_wrong_region(self): self.bad_manifest(lambda m: m["providers"][0].update(region="unknown"))
    def test_bad_alias(self): self.bad_manifest(lambda m: m["providers"][0].update(alias="Bad Alias"))
    def test_duplicate_alias(self): self.bad_manifest(lambda m: m["providers"][1].update(alias="primary"))
    def test_static_identity(self): self.bad_manifest(lambda m: m["providers"][0].update(identity_ref="AKIAEXAMPLE"))
    def test_inline_key(self): self.bad_manifest(lambda m: m["providers"][0].update(access_key="bad"))
    def test_missing_ticket(self): self.bad_manifest(lambda m: m.update(change_ticket=""))
    def test_missing_owner(self): self.bad_manifest(lambda m: m.update(owner=""))
    def test_bad_environment(self): self.bad_manifest(lambda m: m.update(environment="production"))
    def test_empty_providers(self): self.bad_manifest(lambda m: m.update(providers=[]))
    def test_delete(self): self.bad_plan(lambda p: p["resource_changes"][0]["change"].update(actions=["delete"]))
    def test_reverse_replace(self): self.bad_plan(lambda p: p["resource_changes"][0]["change"].update(actions=["delete","create"]))
    def test_bad_action(self): self.bad_plan(lambda p: p["resource_changes"][0]["change"].update(actions=["destroy"]))
    def test_empty_actions(self): self.bad_plan(lambda p: p["resource_changes"][0]["change"].update(actions=[]))
    def test_bad_resource_type(self): self.bad_plan(lambda p: p["resource_changes"][0].update(type="aws_db_instance"))
    def test_missing_address(self): self.bad_plan(lambda p: p["resource_changes"][0].update(address=""))
    def test_missing_changes(self): self.assertTrue(validate(MANIFEST, {}, POLICY))
    def test_invalid_item(self): self.bad_plan(lambda p: p["resource_changes"].append(None))
    def test_policy_untrusted(self):
        q = copy.deepcopy(POLICY); q["allowed_provider_sources"] = []; self.assertTrue(validate(MANIFEST, SAFE, q))
    def test_policy_destructive(self):
        q = copy.deepcopy(POLICY); q["deny_deletes"] = False; self.assertTrue(validate(MANIFEST, SAFE, q))
    def test_invalid_schema(self): self.assertTrue(validate([], SAFE, POLICY))
    def test_update_allowed(self):
        p = copy.deepcopy(SAFE); p["resource_changes"][0]["change"]["actions"] = ["update"]; self.assertEqual(validate(MANIFEST, p, POLICY), [])
    def test_noop_allowed(self):
        p = copy.deepcopy(SAFE); p["resource_changes"][0]["change"]["actions"] = ["no-op"]; self.assertEqual(validate(MANIFEST, p, POLICY), [])

    def test_provider_matrix(self):
        from itertools import product
        for aliases, regions, refs in product(
                product(("primary", "dr", None), repeat=2),
                product(("us-east-1", "us-west-2", "eastus"), repeat=2),
                product(("oidc://platform/prod", "role://platform/prod/dr", "oidc:// "), repeat=2)):
            m = copy.deepcopy(MANIFEST)
            for i, provider in enumerate(m["providers"]):
                provider.update(alias=aliases[i], region=regions[i], identity_ref=refs[i])
            expected = m["providers"] in (MANIFEST["providers"], MANIFEST["providers"][::-1])
            self.assertEqual(not validate(m, SAFE, POLICY), expected)

    def test_production_matrix(self):
        from itertools import product
        for n, a, b, c in product((None, True, 0, 1, 2, 3, 4, 12, 13, 3.5), *[(True, False, None, 1)] * 3):
            plan = copy.deepcopy(SAFE)
            for k, v in zip(("replicas", "backup_enabled", "encryption_enabled", "deletion_protection"), (n,a,b,c)):
                plan["variables"][k]["value"] = v
            expected = n in (3, 4, 12) and all(x is True for x in (a,b,c))
            self.assertEqual(not validate(MANIFEST, plan, POLICY), expected)

    def test_action_matrix(self):
        for index in range(5):
            for initial in (True, False):
                for action in (["create"], ["no-op"], ["update"], ["delete"], ["read"], ["forget"],
                               ["create","delete"], ["delete","create"], ["update","create"], [], [None], None):
                    p = copy.deepcopy(SAFE)
                    p["resource_changes"][index]["change"]["actions"] = action
                    ok = action == ["create"] or (not initial and action in (["no-op"], ["update"]))
                    self.assertEqual(not validate(MANIFEST, p, POLICY, initial), ok)

    def test_scope(self):
        dev = json.loads((ROOT / "provider-manifest-dev.json").read_text())
        self.assertTrue(validate(dev, SAFE, POLICY))
        for k in ("owner", "environment", "change_ticket"):
            self.bad_plan(lambda p: p["variables"][k].update(value=dev[k]))
        self.bad_plan(lambda p: p["variables"]["subnet_ids"]["value"].update(primary="subnet-lab-dev-a"))

    def test_plan_status(self):
        for fields in (dict(errored=True), dict(applyable=False), dict(complete=False), dict(format_version="2.0"),
                       dict(resource_changes=[]), dict(variables={}), dict(deferred_changes=[{}])):
            self.bad_plan(lambda p: p.update(fields))

    def test_record_binding(self):
        for i in range(5):
            self.bad_plan(lambda p: p["resource_changes"].pop(i))
            for k in ("name","module_address","index","provider_name","mode","previous_address"):
                self.bad_plan(lambda p: p["resource_changes"][i].update({k:"other"}))
        self.bad_plan(lambda p: p["resource_changes"].__setitem__(1, p["resource_changes"][0]))

    def test_manifest_shape(self):
        self.bad_manifest(lambda m: m["providers"].pop())
        self.bad_manifest(lambda m: m.update(schema_version=True))
        self.bad_manifest(lambda m: m.update(token="demo"))
        self.bad_manifest(lambda m: m["providers"][0].update(session_token="demo"))

    def test_duplicate_keys(self):
        from capstone_policy import unique
        with self.assertRaises(ValueError):
            json.loads('{"actions":["delete"],"actions":["create"]}', object_pairs_hook=unique)


if __name__ == "__main__":
    unittest.main()
