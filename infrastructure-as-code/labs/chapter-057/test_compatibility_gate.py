import copy, json, unittest
from pathlib import Path
from compatibility_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/compatibility-safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/compatibility-unsafe.json").read_text())
PLAN = json.loads((ROOT / "fixtures/plan-safe.json").read_text())
DESTRUCTIVE = json.loads((ROOT / "fixtures/plan-destructive.json").read_text())
POLICY = json.loads((ROOT / "compatibility-policy.json").read_text())


class CompatibilityGateTests(unittest.TestCase):
    def bad(self, fn):
        m = copy.deepcopy(SAFE)
        fn(m)
        self.assertTrue(validate(m, PLAN, POLICY))

    def bad_plan(self, fn):
        p = copy.deepcopy(PLAN)
        fn(p)
        self.assertTrue(validate(SAFE, p, POLICY))

    def test_safe(self):
        self.assertEqual(validate(SAFE, PLAN, POLICY), [])

    def test_unsafe(self):
        self.assertTrue(validate(UNSAFE, DESTRUCTIVE, POLICY))

    def test_destructive(self):
        self.assertTrue(validate(SAFE, DESTRUCTIVE, POLICY))

    def test_environment(self):
        self.bad(lambda m: m.update(environment="invalid"))

    def test_root_name(self):
        self.bad(lambda m: m.update(root_name=""))

    def test_backend_key(self):
        self.bad(lambda m: m.update(backend_key="iac/dev/other"))

    def test_owner(self):
        self.bad(lambda m: m.update(owner=""))

    def test_ticket(self):
        self.bad(lambda m: m.update(change_ticket=""))

    def test_state_namespace(self):
        self.bad(lambda m: m.update(state_namespace="iac-dev"))

    def test_state_backend_isolated(self):
        self.bad(lambda m: m["state"].update(backend_isolated=False))

    def test_state_backend_encrypted(self):
        self.bad(lambda m: m["state"].update(backend_encrypted=False))

    def test_state_locking_verified(self):
        self.bad(lambda m: m["state"].update(locking_verified=False))

    def test_state_lineage_recorded(self):
        self.bad(lambda m: m["state"].update(lineage_recorded=False))

    def test_state_serial_recorded(self):
        self.bad(lambda m: m["state"].update(serial_recorded=False))

    def test_state_state_backup_verified(self):
        self.bad(lambda m: m["state"].update(state_backup_verified=False))

    def test_state_restore_tested(self):
        self.bad(lambda m: m["state"].update(restore_tested=False))

    def test_state_exclusive_writer(self):
        self.bad(lambda m: m["state"].update(exclusive_writer=False))

    def test_no_state(self):
        self.bad(lambda m: m.pop("state"))

    def test_provider_provider_source_pinned(self):
        self.bad(lambda m: m["provider"].update(provider_source_pinned=False))

    def test_provider_provider_version_pinned(self):
        self.bad(lambda m: m["provider"].update(provider_version_pinned=False))

    def test_provider_lockfile_reviewed(self):
        self.bad(lambda m: m["provider"].update(lockfile_reviewed=False))

    def test_provider_schema_compatibility_reviewed(self):
        self.bad(lambda m: m["provider"].update(schema_compatibility_reviewed=False))

    def test_provider_registry_trusted(self):
        self.bad(lambda m: m["provider"].update(registry_trusted=False))

    def test_provider_auth_short_lived(self):
        self.bad(lambda m: m["provider"].update(auth_short_lived=False))

    def test_no_provider(self):
        self.bad(lambda m: m.pop("provider"))

    def test_module_module_sources_pinned(self):
        self.bad(lambda m: m["module"].update(module_sources_pinned=False))

    def test_module_module_contract_tested(self):
        self.bad(lambda m: m["module"].update(module_contract_tested=False))

    def test_module_input_output_reviewed(self):
        self.bad(lambda m: m["module"].update(input_output_reviewed=False))

    def test_module_address_migrations_reviewed(self):
        self.bad(lambda m: m["module"].update(address_migrations_reviewed=False))

    def test_module_transitive_deps_reviewed(self):
        self.bad(lambda m: m["module"].update(transitive_deps_reviewed=False))

    def test_module_module_rollback_tested(self):
        self.bad(lambda m: m["module"].update(module_rollback_tested=False))

    def test_no_module(self):
        self.bad(lambda m: m.pop("module"))

    def test_operations_plan_policy_enabled(self):
        self.bad(lambda m: m["operations"].update(plan_policy_enabled=False))

    def test_operations_native_plan_adapter_reviewed(self):
        self.bad(lambda m: m["operations"].update(native_plan_adapter_reviewed=False))

    def test_operations_drift_reviewed(self):
        self.bad(lambda m: m["operations"].update(drift_reviewed=False))

    def test_operations_slo_monitored(self):
        self.bad(lambda m: m["operations"].update(slo_monitored=False))

    def test_operations_dbre_approved(self):
        self.bad(lambda m: m["operations"].update(dbre_approved=False))

    def test_operations_security_approved(self):
        self.bad(lambda m: m["operations"].update(security_approved=False))

    def test_operations_change_approved(self):
        self.bad(lambda m: m["operations"].update(change_approved=False))

    def test_no_operations(self):
        self.bad(lambda m: m.pop("operations"))

    def test_concurrent_writers(self):
        self.bad(lambda m: m["state"].update(concurrent_writers=True))

    def test_unexpected_replacement(self):
        self.bad(lambda m: m["provider"].update(unexpected_replacement=True))

    def test_unapproved_destroy(self):
        self.bad(lambda m: m["operations"].update(unapproved_destroy=True))

    def test_environment_label(self):
        self.bad(lambda m: m["labels"].update(environment="dev"))

    def test_owner_label(self):
        self.bad(lambda m: m["labels"].update(owner=""))

    def test_managedby_label(self):
        self.bad(lambda m: m["labels"].update(**{"managed-by": "manual"}))

    def test_no_labels(self):
        self.bad(lambda m: m.pop("labels"))

    def test_delete(self):
        self.bad_plan(
            lambda p: p["resource_changes"][0]["change"].update(actions=["delete"])
        )

    def test_replace(self):
        self.bad_plan(
            lambda p: p["resource_changes"][0]["change"].update(
                actions=["create", "delete"]
            )
        )

    def test_invalid_action(self):
        self.bad_plan(
            lambda p: p["resource_changes"][0]["change"].update(actions=["destroy"])
        )

    def test_unapproved_type(self):
        self.bad_plan(lambda p: p["resource_changes"][0].update(type="aws_db_instance"))

    def test_missing_plan(self):
        self.assertTrue(validate(SAFE, {}, POLICY))

    def test_invalid_manifest(self):
        self.assertTrue(validate([], PLAN, POLICY))

    def test_fail_open_policy(self):
        p = copy.deepcopy(POLICY)
        p["deny_destructive_actions"] = False
        self.assertTrue(validate(SAFE, PLAN, p))

    def test_noop_allowed(self):
        p = copy.deepcopy(PLAN)
        p["resource_changes"][0]["change"]["actions"] = ["no-op"]
        self.assertEqual(validate(SAFE, p, POLICY), [])

    def test_unsafe_manifest_alone(self):
        self.assertTrue(validate(UNSAFE, PLAN, POLICY))

    def test_omitted_inventory(self):
        self.assertTrue(validate(SAFE, {}, POLICY))

    def test_wrong_format(self):
        self.assertTrue(validate(SAFE, dict(PLAN, format_version="2.0"), POLICY))

    def test_duplicate_json(self):
        from compatibility_gate import parse

        with self.assertRaises(ValueError):
            parse('{"a":false,"a":true}')

    def test_non_json_number(self):
        from compatibility_gate import parse

        with self.assertRaises(ValueError):
            parse('{"a":NaN}')

    def test_wrong_label(self):
        self.assertTrue(
            validate(
                dict(SAFE, labels=dict(SAFE["labels"], owner="wrong")), PLAN, POLICY
            )
        )

    def test_no_cli_inputs(self):
        from compatibility_gate import main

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


for section in ("state", "provider", "module", "operations"):
    for key in SAFE[section]:
        setattr(
            CompatibilityGateTests, "test_control_" + key, check_control(section, key)
        )
for key in POLICY:
    setattr(CompatibilityGateTests, "test_policy_" + key, check_policy(key))
for key in ("root_name", "backend_key", "owner", "change_ticket", "state_namespace"):
    setattr(CompatibilityGateTests, "test_identity_" + key, check_identity(key))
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
        CompatibilityGateTests,
        "test_deny_" + ("_".join(actions) or "empty"),
        check_actions(actions),
    )

if __name__ == "__main__":
    unittest.main()
