import copy
import json
import unittest
from pathlib import Path
from state_ops_policy import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "sample-operations-safe.json").read_text(encoding="utf-8"))
UNSAFE = json.loads((ROOT / "sample-operations-unsafe.json").read_text(encoding="utf-8"))
PLAN = json.loads((ROOT / "sample-safe-plan.json").read_text(encoding="utf-8"))
DESTRUCTIVE = json.loads((ROOT / "sample-destructive-plan.json").read_text(encoding="utf-8"))
POLICY = json.loads((ROOT / "state-ops-policy.json").read_text(encoding="utf-8"))

class StateOpsPolicyTests(unittest.TestCase):
    def test_unknown_move_identity(self):
        self.bad_plan(lambda p: p["resource_changes"][1]["change"].update(after_unknown={"id": True}))

    def test_conflicting_noop(self):
        self.bad_plan(lambda p: p["resource_changes"][1]["change"]["after"].update(input="changed"))

    def test_malformed_unknowns(self):
        self.bad_plan(lambda p: p["resource_changes"][1]["change"].update(after_unknown="false"))

    def test_duplicate_import_and_move_id(self):
        m, p = copy.deepcopy(SAFE), copy.deepcopy(PLAN)
        m["operations"][1]["object_id"] = "lab-db"
        p["resource_changes"][2]["change"]["importing"]["id"] = "lab-db"
        self.assertTrue(validate(m, p, POLICY))

    def bad(self, fn):
        m = copy.deepcopy(SAFE); fn(m); self.assertTrue(validate(m, PLAN, POLICY))
    def bad_plan(self, fn):
        p = copy.deepcopy(PLAN); fn(p); self.assertTrue(validate(SAFE, p, POLICY))
    def test_safe(self): self.assertEqual(validate(SAFE, PLAN, POLICY), [])
    def test_unsafe(self): self.assertTrue(validate(UNSAFE, DESTRUCTIVE, POLICY))
    def test_destructive(self): self.assertTrue(validate(SAFE, DESTRUCTIVE, POLICY))
    def test_missing_ticket(self): self.bad(lambda m: m.update(change_ticket=""))
    def test_missing_backup(self): self.bad(lambda m: m.update(state_backup_verified=False))
    def test_missing_lock(self): self.bad(lambda m: m.update(exclusive_lock_verified=False))
    def test_bad_environment(self): self.bad(lambda m: m.update(environment="production"))
    def test_move_self(self): self.bad(lambda m: m["operations"][0].update(to="terraform_data.database"))
    def test_move_missing_source(self): self.bad(lambda m: m["operations"][0].update(**{"from":""}))
    def test_move_missing_owner(self): self.bad(lambda m: m["operations"][0].update(owner=""))
    def test_duplicate_target(self): self.bad(lambda m: m["operations"][1].update(to="terraform_data.primary_database"))
    def test_import_missing_id(self): self.bad(lambda m: m["operations"][1].update(object_id=""))
    def test_import_no_ownership(self): self.bad(lambda m: m["operations"][1].update(ownership_verified=False))
    def test_import_missing_owner(self): self.bad(lambda m: m["operations"][1].update(owner=""))
    def test_forget_destroy(self): self.bad(lambda m: m["operations"][2].update(destroy=True))
    def test_forget_missing_handoff(self): self.bad(lambda m: m["operations"][2].update(handoff_owner=""))
    def test_refresh_missing_address(self): self.bad(lambda m: m["operations"][3].update(address=""))
    def test_unknown_operation(self): self.bad(lambda m: m["operations"][0].update(operation="delete"))
    def test_empty_operations(self): self.bad(lambda m: m.update(operations=[]))
    def test_invalid_operation(self): self.bad(lambda m: m["operations"].append(None))
    def test_delete(self): self.bad_plan(lambda p: p["resource_changes"][0]["change"].update(actions=["delete"]))
    def test_reverse_replace(self): self.bad_plan(lambda p: p["resource_changes"][0]["change"].update(actions=["create","delete"]))
    def test_invalid_action(self): self.bad_plan(lambda p: p["resource_changes"][0]["change"].update(actions=["destroy"]))
    def test_bad_type(self): self.bad_plan(lambda p: p["resource_changes"][0].update(type="aws_db_instance"))
    def test_missing_address(self): self.bad_plan(lambda p: p["resource_changes"][0].update(address=""))
    def test_missing_changes(self): self.assertTrue(validate(SAFE, {}, POLICY))
    def test_bad_schema(self): self.assertTrue(validate([], PLAN, POLICY))
    def test_fail_open_policy(self):
        q = copy.deepcopy(POLICY); q["require_lock"] = False; self.assertTrue(validate(SAFE, PLAN, q))
    def test_noop_allowed(self):
        p = copy.deepcopy(PLAN); p["resource_changes"][0]["change"]["actions"] = ["no-op"]; self.assertEqual(validate(SAFE, p, POLICY), [])
    def test_create_unexpected(self):
        self.bad_plan(lambda p: p["resource_changes"][0]["change"].update(actions=["create"]))

    def test_action_matrix(self):
        from itertools import product
        choices = (["no-op"], ["forget"], ["create"], ["read"], ["delete"], ["update"],
                   ["delete","create"], ["create","delete"], ["create","forget"], [], None, [None])
        for i, action in product(range(4), choices):
            plan = copy.deepcopy(PLAN)
            plan["resource_changes"][i]["change"]["actions"] = action
            ok = action == (["forget"] if i == 3 else ["no-op"])
            self.assertEqual(not validate(SAFE, plan, POLICY), ok, (i, action))

    def test_operation_order(self):
        from itertools import permutations
        for ops in permutations(SAFE["operations"]):
            for rows in permutations(PLAN["resource_changes"]):
                self.assertEqual(validate(dict(SAFE, operations=list(ops)),
                                          dict(PLAN, resource_changes=list(rows)), POLICY), [])

    def test_status(self):
        for patch in (dict(errored=True), dict(complete=False), dict(applyable=False), dict(resource_changes=[]),
                      dict(variables={}), dict(format_version="2.0"), dict(resource_drift=[{}])):
            self.assertTrue(validate(SAFE, dict(PLAN, **patch), POLICY))

    def test_duplicate_object(self):
        m = copy.deepcopy(SAFE)
        p = copy.deepcopy(PLAN)
        m["operations"].append(dict(m["operations"][1], to="terraform_data.other"))
        p["resource_changes"].append(dict(p["resource_changes"][2], address="terraform_data.other", name="other"))
        self.assertIn("unverified or duplicate import", validate(m, p, POLICY))

    def test_overlap(self):
        for k in ("database","primary_database","existing_cache","application"):
            m = copy.deepcopy(SAFE)
            m["operations"][2]["from"] = "terraform_data." + k
            self.assertIn("invalid or overlapping address", validate(m, PLAN, POLICY))

    def test_import_binding(self):
        self.bad_plan(lambda p: p["resource_changes"][2]["change"].pop("importing"))
        self.bad_plan(lambda p: p["resource_changes"][2]["change"]["importing"].update(id="other"))
        self.bad_plan(lambda p: p["resource_changes"][0]["change"].update(importing={"id":"extra"}))

    def test_move_binding(self):
        self.bad_plan(lambda p: p["resource_changes"][1].update(previous_address="terraform_data.other"))
        self.bad_plan(lambda p: p["resource_changes"][1]["change"]["after"].update(id="other"))

    def test_missing_refresh_owner(self):
        self.bad(lambda m: m["operations"][3].update(owner=" "))

    def test_duplicate_json(self):
        from state_ops_policy import unique
        with self.assertRaises(ValueError):
            json.loads('{"destroy":true,"destroy":false}', object_pairs_hook=unique)

    def test_dev_move(self):
        manifest = json.loads((ROOT/"dev-move.json").read_text())
        rows = copy.deepcopy(PLAN["resource_changes"][:2])
        rows.append(dict(rows[0], name="network", address="terraform_data.network"))
        plan = dict(PLAN, resource_changes=rows,
                    variables={"environment":{"value":"dev"}, "owner":{"value":"platform-sre"}})
        self.assertTrue(validate(manifest, plan, POLICY))
        manifest.update(state_backup_verified=True, exclusive_lock_verified=True)
        self.assertEqual(validate(manifest, plan, POLICY), [])
        plan["variables"]["environment"]["value"] = "prod"
        self.assertTrue(validate(manifest, plan, POLICY))


if __name__ == "__main__":
    unittest.main()
