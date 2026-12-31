import copy
import json
import unittest
from pathlib import Path
from capstone_policy import validate, check_inputs, unique

ROOT = Path(__file__).parent
POLICY = json.loads((ROOT / "capstone-policy.json").read_text(encoding="utf-8"))
PLAN = json.loads((ROOT / "sample-plan.json").read_text(encoding="utf-8"))
PROD_PLAN = json.loads((ROOT / "sample-prod-plan.json").read_text(encoding="utf-8"))
DEV = json.loads((ROOT / "environments/dev.tfvars.json").read_text(encoding="utf-8"))
PROD = json.loads((ROOT / "environments/prod.tfvars.json").read_text(encoding="utf-8"))

class CapstoneTests(unittest.TestCase):

    def test_known_inputs_with_computed_outputs(self):
        plan = copy.deepcopy(PLAN)
        plan["resource_changes"][0]["change"]["after_unknown"] = {
            "id": True, "output": True, "input": {"tags": {}, "addresses": [False]}}
        self.assertEqual(validate(DEV, plan, POLICY), [])

    def test_reject_inconsistent_plan_metadata(self):
        for patch in ({"previous_address": ""}, {"deposed": ""}, {"module_address": ""},
                      {"provider_name": "other"}):
            with self.subTest(patch=patch):
                plan = copy.deepcopy(PLAN)
                plan["resource_changes"][0].update(patch)
                self.assertTrue(validate(DEV, plan, POLICY))

    def test_reject_unknown_inputs_and_triggers(self):
        for mask in ("false", None, True, {"input": True}, {"input": {"owner": True}},
                     {"input": {"addresses": [False, True]}}, {"triggers_replace": True}):
            with self.subTest(mask=mask):
                plan = copy.deepcopy(PLAN)
                plan["resource_changes"][0]["change"]["after_unknown"] = mask
                self.assertTrue(validate(DEV, plan, POLICY))

    def test_reject_undeclared_trigger_or_import(self):
        for name in ("triggers_replace", "importing", "generated_config"):
            with self.subTest(name=name):
                plan = copy.deepcopy(PLAN)
                change = plan["resource_changes"][0]["change"]
                if name == "triggers_replace":
                    change["after"][name] = ["new"]
                else:
                    change[name] = {}
                self.assertTrue(validate(DEV, plan, POLICY))

    def test_dev(self): self.assertEqual(validate(DEV, PLAN, POLICY), [])
    def test_prod(self): self.assertEqual(validate(PROD, PROD_PLAN, POLICY), [])
    def test_environment(self):
        d=copy.deepcopy(DEV); d["environment"]="production"; self.assertTrue(check_inputs(d,POLICY))
    def test_owner(self):
        d=copy.deepcopy(DEV); d["owner"]=""; self.assertTrue(check_inputs(d,POLICY))
    def test_ticket(self):
        d=copy.deepcopy(DEV); d["change_ticket"]=""; self.assertTrue(check_inputs(d,POLICY))
    def test_duplicate_zones(self):
        d=copy.deepcopy(DEV); d["zones"]=["a","a"]; self.assertTrue(check_inputs(d,POLICY))
    def test_invalid_zone(self):
        d=copy.deepcopy(DEV); d["zones"]=["z"]; self.assertTrue(check_inputs(d,POLICY))
    def test_empty_services(self):
        d=copy.deepcopy(DEV); d["services"]={}; self.assertTrue(check_inputs(d,POLICY))
    def test_bad_service_replicas(self):
        d=copy.deepcopy(DEV); d["services"]["api"]["replicas"]=0; self.assertTrue(check_inputs(d,POLICY))
    def test_prod_service_replicas(self):
        d=copy.deepcopy(PROD); d["services"]["api"]["replicas"]=2; self.assertTrue(check_inputs(d,POLICY))
    def test_prod_db_replicas(self):
        d=copy.deepcopy(PROD); d["database"]["replicas"]=1; self.assertTrue(check_inputs(d,POLICY))
    def test_prod_backup(self):
        d=copy.deepcopy(PROD); d["database"]["backup_enabled"]=False; self.assertTrue(check_inputs(d,POLICY))
    def test_prod_encryption(self):
        d=copy.deepcopy(PROD); d["database"]["encrypted"]=False; self.assertTrue(check_inputs(d,POLICY))
    def test_prod_deletion_protection(self):
        d=copy.deepcopy(PROD); d["database"]["deletion_protection"]=False; self.assertTrue(check_inputs(d,POLICY))
    def test_null_backup(self):
        d=copy.deepcopy(PROD); d["database"]["backup_enabled"]=None; self.assertTrue(check_inputs(d,POLICY))
    def test_matrix_cap(self):
        p=copy.deepcopy(POLICY); p["max_workloads"]=5; self.assertTrue(check_inputs(PROD,p))
    def test_delete(self):
        p=copy.deepcopy(PLAN); p["resource_changes"][0]["change"]["actions"]=["delete"]; self.assertTrue(validate(DEV,p,POLICY))
    def test_replace(self):
        p=copy.deepcopy(PLAN); p["resource_changes"][0]["change"]["actions"]=["delete","create"]; self.assertTrue(validate(DEV,p,POLICY))
    def test_invalid_actions(self):
        p=copy.deepcopy(PLAN); p["resource_changes"][0]["change"]["actions"]=[]; self.assertTrue(validate(DEV,p,POLICY))
    def test_missing_resource_changes(self):
        p={}; self.assertTrue(validate(DEV,p,POLICY))
    def test_unsafe_policy(self):
        p=copy.deepcopy(POLICY); p["deny_deletes"]=False; self.assertTrue(validate(DEV,PLAN,p))
    def test_invalid_schema(self): self.assertTrue(validate([],PLAN,POLICY))

    def test_environment_binding(self):
        self.assertTrue(validate(PROD, PLAN, POLICY))
        self.assertTrue(validate(DEV, PROD_PLAN, POLICY))

    def test_plan_status(self):
        for bad in ({"errored": True}, {"complete": False}, {"applyable": False},
                    {"format_version": "2.0"}, {"resource_changes": []}, {"variables": {}},
                    {"deferred_changes": [{}]}, {"resource_drift": [{}]}):
            self.assertTrue(validate(DEV, dict(PLAN, **bad), POLICY))

    def test_manifest(self):
        for data, plan in ((DEV, PLAN), (PROD, PROD_PLAN)):
            rows = plan["resource_changes"]
            for i, row in enumerate(rows):
                for changed in (rows[:i] + rows[i+1:], rows + [row]):
                    self.assertTrue(validate(data, dict(plan, resource_changes=changed), POLICY))

    def test_plan_actions(self):
        for data, plan in ((DEV, PLAN), (PROD, PROD_PLAN)):
            for i in range(len(plan["resource_changes"])):
                for actions in ([], ["update"], ["no-op"], ["read"], ["delete"], ["delete", "create"],
                                ["create", "delete"], ["forget"], ["create", "create"], [{}]):
                    p = copy.deepcopy(plan)
                    p["resource_changes"][i]["change"]["actions"] = actions
                    self.assertTrue(validate(data, p, POLICY))

    def test_identity(self):
        for key in ("address", "name", "mode", "type", "index", "provider_name", "module_address", "previous_address"):
            p = copy.deepcopy(PLAN)
            p["resource_changes"][0][key] = "unexpected"
            self.assertTrue(validate(DEV, p, POLICY))

    def test_audit(self):
        for key in ("change_ticket", "owner", "workload_keys", "database", "environment"):
            p = copy.deepcopy(PROD_PLAN)
            del p["resource_changes"][-1]["change"]["after"]["input"][key]
            self.assertTrue(validate(PROD, p, POLICY))

    def test_variable_override(self):
        p = copy.deepcopy(PROD_PLAN)
        p["variables"]["database"]["value"]["encrypted"] = False
        self.assertTrue(validate(PROD, p, POLICY))

    def test_record_override(self):
        p = copy.deepcopy(PROD_PLAN)
        p["resource_changes"][0]["change"]["after"]["input"]["replicas"] = 1
        self.assertTrue(validate(PROD, p, POLICY))

    def test_database_matrix(self):
        from itertools import product
        for env, n, a, b, c in product(("dev", "prod"), (None, True, -1, 0, 2, 3, 12, 13, 3.5),
                                       *[(None, False, True, "true")] * 3):
            db = dict(replicas=n, backup_enabled=a, encrypted=b, deletion_protection=c)
            data = dict(PROD, environment=env, database=db)
            ok = type(n) is int and 0 <= n <= 12 and all(type(x) is bool for x in (a, b, c))
            if env == "prod":
                ok = ok and n >= 3 and a and b and c
            self.assertEqual(not check_inputs(data, POLICY), ok, (env, db))

    def test_schema(self):
        for data in (dict(DEV, services={f"x{i}": DEV["services"]["api"] for i in range(11)}),
                     dict(DEV, services={"api": dict(DEV["services"]["api"], enabled=False)}),
                     dict(DEV, tags={"x": None}), dict(DEV, owner=None)):
            self.assertTrue(check_inputs(data, POLICY))

    def test_duplicate_keys(self):
        with self.assertRaises(ValueError):
            json.loads('{"actions":[],"actions":["create"]}', object_pairs_hook=unique)


if __name__ == "__main__":
    unittest.main()
