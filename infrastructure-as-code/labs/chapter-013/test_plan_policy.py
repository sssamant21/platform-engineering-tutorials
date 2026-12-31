import copy
import json
import unittest
from pathlib import Path
from plan_policy import validate

ROOT = Path(__file__).parent
PLAN = json.loads((ROOT / "sample-plan.json").read_text(encoding="utf-8"))
POLICY = json.loads((ROOT / "plan-policy.json").read_text(encoding="utf-8"))

class PlanPolicyTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(validate(PLAN, POLICY), [])
    def test_delete_denied(self):
        d = copy.deepcopy(PLAN)
        d["resource_changes"][0]["change"]["actions"] = ["delete"]
        self.assertTrue(any("destructive" in e for e in validate(d, POLICY)))
    def test_replace_denied(self):
        d = copy.deepcopy(PLAN)
        d["resource_changes"][0]["change"]["actions"] = ["delete", "create"]
        self.assertTrue(validate(d, POLICY))
    def test_missing_actions_denied(self):
        d = copy.deepcopy(PLAN)
        d["resource_changes"][0]["change"]["actions"] = []
        self.assertTrue(any("actions" in e for e in validate(d, POLICY)))
    def test_prod_approval_required(self):
        p = copy.deepcopy(POLICY)
        p["environment"] = "prod"
        self.assertTrue(any("approval" in e for e in validate(dict(PLAN, variables={"environment": {"value": p["environment"]}}), p)))
    def test_prod_approved(self):
        p = copy.deepcopy(POLICY)
        p.update(environment="prod", production_approved=True)
        self.assertEqual(validate(dict(PLAN, variables={"environment": {"value": p["environment"]}}), p), [])
    def test_no_change_mode(self):
        p = copy.deepcopy(POLICY)
        p["require_no_changes"] = True
        self.assertTrue(any("no-change" in e for e in validate(dict(PLAN, variables={"environment": {"value": p["environment"]}}), p)))
    def test_noop_passes_strict(self):
        d = copy.deepcopy(PLAN)
        for item in d["resource_changes"]:
            item["change"]["actions"] = ["no-op"]
        d["output_changes"] = {k: {"actions": ["no-op"]} for k in d["output_changes"]}
        d["applyable"] = False
        p = copy.deepcopy(POLICY)
        p["require_no_changes"] = True
        self.assertEqual(validate(d, p), [])
    def test_malformed_plan(self):
        self.assertTrue(validate({"resource_changes": "invalid"}, POLICY))
    def test_unknown_action_denied(self):
        d = copy.deepcopy(PLAN)
        d["resource_changes"][0]["change"]["actions"] = ["surprise"]
        self.assertTrue(validate(d, POLICY))

    def test_environment_matrix(self):
        for env in ("lab", "dev", "staging", "prod"):
            for target in ("lab", "dev", "staging", "prod"):
                for approved in (False, True):
                    p = dict(POLICY, environment=env, production_approved=approved)
                    d = dict(PLAN, variables={"environment": {"value": target}})
                    self.assertEqual(not validate(d, p), env == target and (env != "prod" or approved))

    def test_action_matrix(self):
        cases = [["create"], ["update"], ["no-op"], ["delete"], ["create", "delete"],
                 ["delete", "create"], ["read"], ["forget"], ["create", "update"],
                 ["no-op", "create"], [], None, [{}]]
        for strict in (True, False):
            for output in (True, False):
                for actions in cases:
                    d = copy.deepcopy(PLAN)
                    for change in d["resource_changes"]:
                        change["change"]["actions"] = ["no-op"]
                    for change in d["output_changes"].values():
                        change["actions"] = ["no-op"]
                    target = (d["output_changes"]["audit_record"] if output
                              else d["resource_changes"][0]["change"])
                    target["actions"] = actions
                    allowed = actions == ["no-op"] or (not strict and actions in (["create"], ["update"]))
                    self.assertEqual(not validate(d, dict(POLICY, require_no_changes=strict)), allowed)

    def test_invalid_status(self):
        for diff in (dict(errored=True), dict(complete=False), dict(applyable=False),
                     dict(format_version="2.0"), dict(resource_drift=[{}]),
                     dict(deferred_changes=[{}]), dict(action_invocations=[{}])):
            self.assertTrue(validate(dict(PLAN, **diff), POLICY))

    def test_missing_sections(self):
        for key in ("format_version", "resource_changes", "variables", "output_changes"):
            d = copy.deepcopy(PLAN)
            del d[key]
            self.assertTrue(validate(d, POLICY))

    def test_unexpected_resources(self):
        for resources in ([], PLAN["resource_changes"] * 2, [None]):
            self.assertTrue(validate(dict(PLAN, resource_changes=resources), POLICY))

    def test_identity(self):
        for mod in (dict(mode="data"), dict(name="other"), dict(previous_address="old"),
                    dict(address=[]), dict(type="other"), dict(deposed="old")):
            d = copy.deepcopy(PLAN)
            d["resource_changes"][0].update(mod)
            self.assertTrue(validate(d, POLICY))

    def test_malformed_policy(self):
        for diff in (dict(environment=[]), dict(allow_deletes=True),
                     dict(require_no_changes=1), dict(production_approved="yes")):
            self.assertTrue(validate(PLAN, dict(POLICY, **diff)))

    def test_output_only_prod(self):
        d = copy.deepcopy(PLAN)
        d["variables"]["environment"]["value"] = "prod"
        for item in d["resource_changes"]:
            item["change"]["actions"] = ["no-op"]
        self.assertTrue(validate(d, dict(POLICY, environment="prod")))


if __name__ == "__main__":
    unittest.main()
