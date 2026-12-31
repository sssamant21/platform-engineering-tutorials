import copy
import json
import unittest
from pathlib import Path
from capstone_policy import validate

ROOT = Path(__file__).parent
PLAN = json.loads((ROOT / "sample-plan.json").read_text(encoding="utf-8"))
POLICY = json.loads((ROOT / "change-policy.json").read_text(encoding="utf-8"))

def target(env):
    plan = copy.deepcopy(PLAN)
    plan["variables"]["environment"]["value"] = env
    return plan


class CapstoneTests(unittest.TestCase):
    def test_fixture_passes(self):
        self.assertEqual(validate(PLAN, POLICY), [])
    def test_missing_ticket(self):
        p = copy.deepcopy(POLICY); p["change_ticket"] = ""
        self.assertTrue(any("change_ticket" in e for e in validate(target(p["environment"]), p)))
    def test_missing_owner(self):
        p = copy.deepcopy(POLICY); p["owner"] = ""
        self.assertTrue(any("owner" in e for e in validate(target(p["environment"]), p)))
    def test_delete(self):
        d = copy.deepcopy(PLAN); d["resource_changes"][0]["change"]["actions"] = ["delete"]
        self.assertTrue(any("destructive" in e for e in validate(d, POLICY)))
    def test_replace(self):
        d = copy.deepcopy(PLAN); d["resource_changes"][0]["change"]["actions"] = ["delete", "create"]
        self.assertTrue(validate(d, POLICY))
    def test_prod_without_approval(self):
        p = copy.deepcopy(POLICY); p["environment"] = "prod"
        self.assertTrue(any("production approval" in e for e in validate(target(p["environment"]), p)))
    def test_prod_database_without_dbre(self):
        p = copy.deepcopy(POLICY); p.update(environment="prod", service_kind="database", production_approved=True)
        self.assertTrue(any("DBRE" in e for e in validate(target(p["environment"]), p)))
    def test_prod_database_approved(self):
        p = copy.deepcopy(POLICY); p.update(environment="prod", service_kind="database", production_approved=True, dbre_approved=True)
        self.assertEqual(validate(target(p["environment"]), p), [])
    def test_invalid_actions(self):
        d = copy.deepcopy(PLAN); d["resource_changes"][0]["change"]["actions"] = []
        self.assertTrue(validate(d, POLICY))
    def test_invalid_environment(self):
        p = copy.deepcopy(POLICY); p["environment"] = "unknown"
        self.assertTrue(validate(target(p["environment"]), p))
    def test_invalid_schema(self):
        self.assertTrue(validate({"resource_changes": "invalid"}, POLICY))

    def test_approval_matrix(self):
        from itertools import product
        envs = ("dev", "staging", "prod")
        kinds = ("database", "rds", "platform")
        flags = (False, True)
        for env, actual, kind, prod, dbre in product(envs, envs, kinds, flags, flags):
            p = dict(POLICY, environment=env, service_kind=kind,
                     production_approved=prod, dbre_approved=dbre)
            allowed = env == actual and (env != "prod" or (prod and (kind == "platform" or dbre)))
            with self.subTest(policy=p, actual=actual):
                self.assertEqual(not validate(target(actual), p), allowed)

    def test_action_matrix(self):
        for actions in (["no-op"], ["create"], ["update"], ["read"], ["delete"],
                        ["delete", "create"], ["create", "delete"], ["forget"],
                        ["no-op", "create"], [], None, [{}]):
            for index in range(6):
                plan = copy.deepcopy(PLAN)
                entries = [r["change"] for r in plan["resource_changes"]]
                entries.extend(plan["output_changes"].values())
                entries[index]["actions"] = actions
                with self.subTest(actions=actions, index=index):
                    self.assertEqual(not validate(plan, POLICY),
                                     actions in (["no-op"], ["create"], ["update"]))

    def test_status_flags(self):
        for fields in (dict(errored=True), dict(complete=False), dict(applyable=False),
                       dict(resource_drift=[{}]), dict(deferred_changes=[{}]),
                       dict(action_invocations=[{}]), dict(format_version="2.0")):
            self.assertTrue(validate(dict(PLAN, **fields), POLICY))

    def test_incomplete_inventory(self):
        for fields in (dict(variables={}), dict(output_changes={}), dict(resource_changes=[]),
                       dict(resource_changes=PLAN["resource_changes"] * 2)):
            self.assertTrue(validate(dict(PLAN, **fields), POLICY))

    def test_wrong_resource(self):
        for fields in (dict(mode="data"), dict(type="other"), dict(index="worker"),
                       dict(address=[]), dict(previous_address="old"), dict(name="other")):
            plan = copy.deepcopy(PLAN)
            plan["resource_changes"][1].update(fields)
            self.assertTrue(validate(plan, POLICY))

    def test_invalid_policy(self):
        for fields in (dict(environment=[]), dict(service_kind=None), dict(service_kind="other"),
                       dict(allow_deletes=True), dict(production_approved=1), dict(dbre_approved="yes")):
            self.assertTrue(validate(PLAN, dict(POLICY, **fields)))

    def test_output_only_approval(self):
        plan = target("prod")
        for item in plan["resource_changes"]:
            item["change"]["actions"] = ["no-op"]
        p = dict(POLICY, environment="prod")
        self.assertTrue(validate(plan, p))
        for item in plan["output_changes"].values():
            item["actions"] = ["no-op"]
        plan["applyable"] = False
        self.assertEqual(validate(plan, p), [])


if __name__ == "__main__":
    unittest.main()
