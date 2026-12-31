import copy
import json
import unittest
from pathlib import Path
from lifecycle_policy import validate

ROOT=Path(__file__).parent
SAFE=json.loads((ROOT/"sample-safe-plan.json").read_text(encoding="utf-8"))
REPLACE=json.loads((ROOT/"sample-replace-plan.json").read_text(encoding="utf-8"))
POLICY=json.loads((ROOT/"lifecycle-policy.json").read_text(encoding="utf-8"))

class LifecyclePolicyTests(unittest.TestCase):
    def test_create_with_prior_object(self):
        p = copy.deepcopy(SAFE)
        p["resource_changes"][0]["change"]["before"] = {"id": "unexpected"}
        self.assertTrue(validate(p, POLICY, initial=True))

    def test_generated_import_configuration(self):
        p = copy.deepcopy(SAFE)
        p["resource_changes"][0]["change"]["generated_config"] = "unexpected"
        self.assertTrue(validate(p, POLICY))

    def test_safe(self):self.assertEqual(validate(SAFE,POLICY),[])
    def test_replace(self):self.assertTrue(validate(REPLACE,POLICY))
    def test_delete(self):
        p=copy.deepcopy(SAFE);p["resource_changes"][0]["change"]["actions"]=["delete"];self.assertTrue(validate(p,POLICY))
    def test_reverse_replace(self):
        p=copy.deepcopy(SAFE);p["resource_changes"][0]["change"]["actions"]=["delete","create"];self.assertTrue(validate(p,POLICY))
    def test_update_allowed(self):
        p=copy.deepcopy(SAFE);p["resource_changes"][0]["change"]["actions"]=["update"];self.assertEqual(validate(p,POLICY),[])
    def test_update_denied(self):
        p=copy.deepcopy(SAFE);p["resource_changes"][0]["change"]["actions"]=["update"];q=copy.deepcopy(POLICY);q["allow_updates"]=False;self.assertTrue(validate(p,q))
    def test_noop(self):
        p=copy.deepcopy(SAFE);p["resource_changes"][0]["change"]["actions"]=["no-op"];self.assertEqual(validate(p,POLICY),[])
    def test_bad_action(self):
        p=copy.deepcopy(SAFE);p["resource_changes"][0]["change"]["actions"]=["destroy"];self.assertTrue(validate(p,POLICY))
    def test_empty_actions(self):
        p=copy.deepcopy(SAFE);p["resource_changes"][0]["change"]["actions"]=[];self.assertTrue(validate(p,POLICY))
    def test_missing_changes(self):self.assertTrue(validate({},POLICY))
    def test_bad_type(self):
        p=copy.deepcopy(SAFE);p["resource_changes"][0]["type"]="aws_db_instance";self.assertTrue(validate(p,POLICY))
    def test_missing_address(self):
        p=copy.deepcopy(SAFE);p["resource_changes"][0]["address"]="";self.assertTrue(validate(p,POLICY))
    def test_invalid_item(self):
        p=copy.deepcopy(SAFE);p["resource_changes"].append(None);self.assertTrue(validate(p,POLICY))
    def test_invalid_schema(self):self.assertTrue(validate([],POLICY))
    def test_policy_delete_disabled(self):
        q=copy.deepcopy(POLICY);q["deny_deletes"]=False;self.assertTrue(validate(SAFE,q))
    def test_policy_replace_disabled(self):
        q=copy.deepcopy(POLICY);q["deny_replacements"]=False;self.assertTrue(validate(SAFE,q))
    def test_policy_types_empty(self):
        q=copy.deepcopy(POLICY);q["allowed_resource_types"]=[];self.assertTrue(validate(SAFE,q))
    def test_invalid_update_policy(self):
        q=copy.deepcopy(POLICY);q["allow_updates"]="true";self.assertTrue(validate(SAFE,q))

    def test_action_matrix(self):
        from itertools import product
        choices = (["create"], ["update"], ["no-op"], ["read"], ["delete"], ["create", "delete"],
                   ["delete", "create"], ["forget"], ["create", "update"], ["create", "create"],
                   [], [None], "create", None)
        for a, b, allow, initial in product(choices, choices, (True, False), (True, False)):
            p = copy.deepcopy(SAFE)
            for row, actions in zip(p["resource_changes"], (a, b)):
                row["change"]["actions"] = actions
            accepted = [["create"]]
            if not initial:
                accepted.append(["no-op"])
                if allow:
                    accepted.append(["update"])
            result = validate(p, dict(POLICY, allow_updates=allow), initial)
            self.assertEqual(not result, a in accepted and b in accepted, (a, b, allow, initial))

    def test_status(self):
        for fields in (dict(errored=True), dict(complete=False), dict(applyable=False),
                       dict(format_version="2.0"), dict(resource_drift=[{}]),
                       dict(deferred_changes=[{}]), dict(action_invocations=[{}])):
            self.assertTrue(validate(dict(SAFE, **fields), POLICY))

    def test_noop_nonapplyable(self):
        p = copy.deepcopy(SAFE)
        p["applyable"] = False
        for row in p["resource_changes"]:
            row["change"]["actions"] = ["no-op"]
        self.assertEqual(validate(p, POLICY), [])
        self.assertTrue(validate(p, POLICY, initial=True))

    def test_manifest(self):
        rows = SAFE["resource_changes"]
        for changed in ([], rows[:1], rows[1:], rows * 2, rows[:1] * 2):
            self.assertTrue(validate(dict(SAFE, resource_changes=changed), POLICY))
        self.assertEqual(validate(dict(SAFE, resource_changes=rows[::-1]), POLICY), [])

    def test_addresses(self):
        for i in (0, 1):
            for field in ("index", "name", "mode", "type", "address", "deposed",
                          "provider_name", "module_address", "previous_address"):
                p = copy.deepcopy(SAFE)
                p["resource_changes"][i][field] = "unexpected"
                self.assertTrue(validate(p, POLICY))

    def test_import(self):
        p = copy.deepcopy(SAFE)
        p["resource_changes"][0]["change"]["importing"] = {"id": "demo"}
        self.assertTrue(validate(p, POLICY))

    def test_duplicate_keys(self):
        from lifecycle_policy import unique
        with self.assertRaises(ValueError):
            json.loads('{"actions":["delete"],"actions":["create"]}', object_pairs_hook=unique)

    def test_unapproved_policy(self):
        for fields in (dict(allowed_resource_types=["terraform_data","aws_db_instance"]),
                       dict(deny_deletes=1), dict(deny_replacements=1), dict(allow_updates=None)):
            self.assertTrue(validate(SAFE, dict(POLICY, **fields)))


if __name__ == "__main__":
    unittest.main()
