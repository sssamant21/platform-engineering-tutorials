import copy
import json
import unittest
from pathlib import Path
from validate_transformations import validate, expected, check_plan, unique

ROOT = Path(__file__).parent
POLICY = json.loads((ROOT / "transformation-policy.json").read_text(encoding="utf-8"))
DEV = json.loads((ROOT / "environments/dev.tfvars.json").read_text(encoding="utf-8"))
PROD = json.loads((ROOT / "environments/prod.tfvars.json").read_text(encoding="utf-8"))

class TransformationTests(unittest.TestCase):

    def test_known_inputs_with_computed_outputs(self):
        plan = fixture(DEV)
        plan["resource_changes"][0]["change"]["after_unknown"] = {
            "id": True, "output": True, "input": {"tags": {}, "addresses": [False]}}
        self.assertEqual(check_plan(DEV, plan), [])

    def test_reject_inconsistent_plan_metadata(self):
        for patch in ({"previous_address": ""}, {"deposed": ""}, {"module_address": ""},
                      {"provider_name": "other"}):
            with self.subTest(patch=patch):
                plan = fixture(DEV)
                plan["resource_changes"][0].update(patch)
                self.assertTrue(check_plan(DEV, plan))

    def test_reject_unknown_inputs_and_triggers(self):
        for mask in ("false", None, True, {"input": True}, {"input": {"owner": True}},
                     {"input": {"addresses": [False, True]}}, {"triggers_replace": True}):
            with self.subTest(mask=mask):
                plan = fixture(DEV)
                plan["resource_changes"][0]["change"]["after_unknown"] = mask
                self.assertTrue(check_plan(DEV, plan))

    def test_reject_undeclared_trigger_or_import(self):
        for name in ("triggers_replace", "importing", "generated_config"):
            with self.subTest(name=name):
                plan = fixture(DEV)
                change = plan["resource_changes"][0]["change"]
                if name == "triggers_replace":
                    change["after"][name] = ["new"]
                else:
                    change[name] = {}
                self.assertTrue(check_plan(DEV, plan))

    def test_dev(self): self.assertEqual(validate(DEV, POLICY), [])
    def test_prod(self): self.assertEqual(validate(PROD, POLICY), [])
    def test_invalid_environment(self):
        d=copy.deepcopy(DEV); d["environment"]="production"; self.assertTrue(validate(d,POLICY))
    def test_missing_owner(self):
        d=copy.deepcopy(DEV); d["owner"]=""; self.assertTrue(validate(d,POLICY))
    def test_duplicate_zone(self):
        d=copy.deepcopy(DEV); d["zones"]=["a","a"]; self.assertTrue(any("duplicate" in e for e in validate(d,POLICY)))
    def test_invalid_zone(self):
        d=copy.deepcopy(DEV); d["zones"]=["invalid"]; self.assertTrue(validate(d,POLICY))
    def test_empty_zones(self):
        d=copy.deepcopy(DEV); d["zones"]=[]; self.assertTrue(validate(d,POLICY))
    def test_empty_services(self):
        d=copy.deepcopy(DEV); d["services"]={}; self.assertTrue(validate(d,POLICY))
    def test_duplicate_canonical_key(self):
        d=copy.deepcopy(DEV); d["services"]["API"]=copy.deepcopy(d["services"]["api"]); self.assertTrue(any("duplicate canonical" in e for e in validate(d,POLICY)))
    def test_bad_replica_count(self):
        d=copy.deepcopy(DEV); d["services"]["api"]["replicas"]=0; self.assertTrue(validate(d,POLICY))
    def test_prod_minimum(self):
        d=copy.deepcopy(PROD); d["services"]["api"]["replicas"]=2; self.assertTrue(any("production replica" in e for e in validate(d,POLICY)))
    def test_missing_tier(self):
        d=copy.deepcopy(DEV); d["services"]["api"]["tier"]=""; self.assertTrue(validate(d,POLICY))
    def test_all_disabled(self):
        d=copy.deepcopy(DEV); d["services"]["api"]["enabled"]=False; d["services"]["worker"]["enabled"]=False; self.assertTrue(validate(d,POLICY))
    def test_matrix_cap(self):
        d=copy.deepcopy(PROD); p=copy.deepcopy(POLICY); p["max_workloads"]=5; self.assertTrue(any("cap" in e for e in validate(d,p)))
    def test_invalid_schema(self): self.assertTrue(validate([], POLICY))

    def test_order_and_grouping(self):
        from itertools import permutations
        sample = copy.deepcopy(PROD)
        sample["services"]["api"]["tier"] = "backend"
        sample["tags"]["owner"] = "wrong"
        rows, audit = expected(sample)
        self.assertEqual(audit["tiers"], {"backend": ["api", "worker"]})
        self.assertEqual(rows["api@a"]["tags"]["owner"], "dbre-team")
        for zones in permutations(sample["zones"]):
            for items in permutations(sample["services"].items()):
                changed = dict(sample, zones=list(zones), services=dict(items))
                self.assertEqual(expected(changed), (rows, audit))

    def test_matrix(self):
        from itertools import product
        for n, z, env, count, off in product(range(1, 12), range(1, 4),
                                             ("dev", "prod"), (1, 2, 3, 12, 13), (True, False)):
            services = {f"s{i}": dict(enabled=i != 0 or not off, replicas=count, tier="web")
                        for i in range(n)}
            data = dict(DEV, services=services, zones=list("abc"[:z]), environment=env)
            ok = n <= 10 and n > int(off) and (3 if env == "prod" else 1) <= count <= 12
            self.assertEqual(not validate(data, POLICY), ok)
            if ok:
                rows, audit = expected(data)
                self.assertEqual(len(rows), (n - int(off)) * z)
                self.assertEqual(audit["addresses"], sorted(rows))
                self.assertEqual("s0@a" in rows, not off)

    def test_bad_policy(self):
        for p in ({}, dict(POLICY, max_workloads=True), dict(POLICY, max_workloads=31),
                  dict(POLICY, min_production_replicas=0), dict(POLICY, allowed_zones=None)):
            self.assertTrue(validate(PROD, p))

    def test_duplicate_json(self):
        with self.assertRaises(ValueError):
            json.loads('{"services":{"api":{},"api":{}}}', object_pairs_hook=unique)

    def test_schema(self):
        for data in [dict(DEV, tags=None), dict(DEV, tags={"a": 2}), dict(DEV, names=[])]:
            self.assertTrue(validate(data, POLICY))

    def test_initial_plans(self):
        for data in (DEV, PROD):
            self.assertEqual(check_plan(data, fixture(data)), [])

    def test_plan_structure(self):
        plan = fixture(DEV)
        changes = plan["resource_changes"]
        for bad in (None, {}, dict(plan, complete=False), dict(plan, applyable=False),
                    dict(plan, errored=True), dict(plan, format_version="2.0"),
                    dict(plan, resource_changes=changes[:-1]), dict(plan, resource_changes=changes * 2)):
            self.assertTrue(check_plan(DEV, bad))

    def test_plan_identity(self):
        for key, value in (("index", "other"), ("address", "other"), ("name", "audit"),
                           ("mode", "data"), ("type", "other"), ("module_address", "module.x")):
            plan = fixture(DEV)
            plan["resource_changes"][0][key] = value
            self.assertTrue(check_plan(DEV, plan))

    def test_actions(self):
        for i in range(5):
            for actions in (["delete"], ["update"], ["no-op"], ["delete", "create"], ["create", "delete"]):
                plan = fixture(DEV)
                plan["resource_changes"][i]["change"]["actions"] = actions
                self.assertTrue(check_plan(DEV, plan))

    def test_plan_inputs(self):
        for i in range(5):
            plan = fixture(DEV)
            plan["resource_changes"][i]["change"]["after"]["input"]["environment"] = "prod"
            self.assertTrue(check_plan(DEV, plan))


def fixture(data):
    rows, audit = expected(data)
    changes = []
    for key, value in [*rows.items(), (None, audit)]:
        name = "workload" if key else "audit"
        addr = "terraform_data." + name + (f'["{key}"]' if key else "")
        changes.append(dict(address=addr, index=key, provider_name="terraform.io/builtin/terraform", mode="managed", name=name, type="terraform_data",
                            change={"actions": ["create"], "after": {"input": value}}))
    return {"format_version": "1.2", "resource_changes": changes}


if __name__ == "__main__":
    unittest.main()
