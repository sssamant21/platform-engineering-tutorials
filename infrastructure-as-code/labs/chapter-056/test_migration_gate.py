import copy
import json
import unittest
from pathlib import Path
from migration_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/migration-safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/migration-unsafe.json").read_text())
PLAN = json.loads((ROOT / "fixtures/plan-safe.json").read_text())
DESTRUCTIVE = json.loads((ROOT / "fixtures/plan-destructive.json").read_text())
POLICY = json.loads((ROOT / "migration-policy.json").read_text())


class MigrationTests(unittest.TestCase):
    def test_safe(self):
        self.assertEqual(validate(SAFE, PLAN, POLICY), [])

    def test_invalid_environment(self):
        m = copy.deepcopy(SAFE)
        m["environment"] = "invalid"
        self.assertTrue(validate(m, PLAN, POLICY))

    def test_missing_sections(self):
        for section in ("compatibility", "state", "delivery", "operations"):
            m = copy.deepcopy(SAFE)
            m.pop(section)
            self.assertTrue(validate(m, PLAN, POLICY))

    def test_destructive(self):
        self.assertTrue(validate(SAFE, DESTRUCTIVE, POLICY))

    def test_unsafe_fixture(self):
        self.assertTrue(validate(UNSAFE, DESTRUCTIVE, POLICY))

    def test_unsafe_manifest_alone(self):
        self.assertTrue(validate(UNSAFE, PLAN, POLICY))

    def test_omitted_inventory(self):
        self.assertTrue(validate(SAFE, {}, POLICY))

    def test_wrong_format(self):
        self.assertTrue(validate(SAFE, dict(PLAN, format_version="2.0"), POLICY))

    def test_duplicate_json(self):
        from migration_gate import parse

        with self.assertRaises(ValueError):
            parse('{"a":false,"a":true}')

    def test_non_json_number(self):
        from migration_gate import parse

        with self.assertRaises(ValueError):
            parse('{"a":NaN}')

    def test_wrong_label(self):
        self.assertTrue(
            validate(
                dict(SAFE, labels=dict(SAFE["labels"], owner="wrong")), PLAN, POLICY
            )
        )

    def test_no_cli_inputs(self):
        from migration_gate import main

        self.assertEqual(main([]), 2)

    def test_malformed_records(self):
        for val in (
            None,
            [],
            True,
            {"address": []},
            {"address": "terraform_data.state_contract", "change": None},
        ):
            p = copy.deepcopy(PLAN)
            p["resource_changes"][0] = val
            self.assertTrue(validate(SAFE, p, POLICY))

    def test_duplicate_address(self):
        p = copy.deepcopy(PLAN)
        p["resource_changes"][0] = p["resource_changes"][1]
        self.assertTrue(validate(SAFE, p, POLICY))

    def test_unexpected_type(self):
        p = copy.deepcopy(PLAN)
        p["resource_changes"][0]["type"] = "external"
        self.assertTrue(validate(SAFE, p, POLICY))

    def test_incomplete_inventory(self):
        for value in ([], None, {}, PLAN["resource_changes"][:-1]):
            self.assertTrue(validate(SAFE, dict(PLAN, resource_changes=value), POLICY))

    def test_unknown_fixture_field(self):
        self.assertTrue(validate(SAFE, dict(PLAN, errored=True), POLICY))


def check_control(section, key):
    def test(self):
        for bad in (None, not SAFE[section][key], int(SAFE[section][key]), "true"):
            m = copy.deepcopy(SAFE)
            m[section][key] = bad
            self.assertTrue(validate(m, PLAN, POLICY))
        del m[section][key]
        self.assertTrue(validate(m, PLAN, POLICY))

    return test


def check_policy(key):
    def test(self):
        policy = copy.deepcopy(POLICY)
        policy[key] = False if policy[key] is True else policy[key] + ["other"]
        self.assertTrue(validate(SAFE, PLAN, policy))
        del policy[key]
        self.assertTrue(validate(SAFE, PLAN, policy))

    return test


def check_actions(actions):
    def test(self):
        p = copy.deepcopy(PLAN)
        p["resource_changes"][1]["change"]["actions"] = actions
        self.assertTrue(validate(SAFE, p, POLICY))

    return test


def check_identity(key):
    def test(self):
        self.assertTrue(validate(dict(SAFE, **{key: "wrong"}), PLAN, POLICY))

    return test


for section in ("compatibility", "state", "delivery", "operations"):
    for key in SAFE[section]:
        setattr(MigrationTests, "test_control_" + key, check_control(section, key))
for key in POLICY:
    setattr(MigrationTests, "test_policy_" + key, check_policy(key))
for key in ("root_name", "backend_key", "owner", "change_ticket", "state_namespace"):
    setattr(MigrationTests, "test_identity_" + key, check_identity(key))
for actions in (
    ["create"],
    ["update"],
    ["delete"],
    ["read"],
    ["forget"],
    ["delete", "create"],
    ["create", "delete"],
    [],
    ["no-op", "no-op"],
):
    setattr(
        MigrationTests,
        "test_deny_" + ("_".join(actions) or "empty"),
        check_actions(actions),
    )

if __name__ == "__main__":
    unittest.main()
