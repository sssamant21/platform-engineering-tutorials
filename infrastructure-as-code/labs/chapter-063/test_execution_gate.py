import copy, json, unittest
from pathlib import Path
from execution_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/unsafe.json").read_text())
POLICY = json.loads((ROOT / "policy.json").read_text())


class ExecutionGateTests(unittest.TestCase):
    def bad(self, fn):
        m = copy.deepcopy(SAFE)
        fn(m)
        self.assertTrue(validate(m, POLICY))

    def test_safe(self):
        self.assertEqual(validate(SAFE, POLICY), [])

    def test_unsafe(self):
        self.assertTrue(validate(UNSAFE, POLICY))

    def test_environment(self):
        self.bad(lambda m: m.update(environment="prod"))

    def test_inventory_name(self):
        self.bad(lambda m: m.update(inventory_file="prod.ini"))

    def test_targets(self):
        self.bad(lambda m: m.update(target_hosts=["db-prod-01"]))

    def test_connection(self):
        self.bad(lambda m: m.update(connection="ssh"))

    def test_owner(self):
        self.bad(lambda m: m.update(owner=""))

    def test_ticket(self):
        self.bad(lambda m: m.update(change_ticket=""))

    def test_labels(self):
        self.bad(lambda m: m.pop("labels"))

    def test_label_environment(self):
        self.bad(lambda m: m["labels"].update(environment="prod"))

    def test_label_owner(self):
        self.bad(lambda m: m["labels"].update(owner="other"))

    def test_label_manager(self):
        self.bad(lambda m: m["labels"].update(**{"managed-by": "manual"}))

    def test_inventory_local_only(self):
        self.bad(lambda m: m["inventory"].update(local_only=False))

    def test_inventory_target_reviewed(self):
        self.bad(lambda m: m["inventory"].update(target_reviewed=False))

    def test_inventory_limit_verified(self):
        self.bad(lambda m: m["inventory"].update(limit_verified=False))

    def test_inventory_ownership_reviewed(self):
        self.bad(lambda m: m["inventory"].update(ownership_reviewed=False))

    def test_inventory_no_prod_hosts(self):
        self.bad(lambda m: m["inventory"].update(no_prod_hosts=False))

    def test_missing_inventory(self):
        self.bad(lambda m: m.pop("inventory"))

    def test_execution_serial_one(self):
        self.bad(lambda m: m["execution"].update(serial_one=False))

    def test_execution_linear_strategy(self):
        self.bad(lambda m: m["execution"].update(linear_strategy=False))

    def test_execution_bounded_forks(self):
        self.bad(lambda m: m["execution"].update(bounded_forks=False))

    def test_execution_canary_first(self):
        self.bad(lambda m: m["execution"].update(canary_first=False))

    def test_execution_handlers_change_only(self):
        self.bad(lambda m: m["execution"].update(handlers_change_only=False))

    def test_execution_run_once_semantics_reviewed(self):
        self.bad(lambda m: m["execution"].update(run_once_semantics_reviewed=False))

    def test_missing_execution(self):
        self.bad(lambda m: m.pop("execution"))

    def test_errors_block_rescue_always(self):
        self.bad(lambda m: m["errors"].update(block_rescue_always=False))

    def test_errors_failure_not_masked(self):
        self.bad(lambda m: m["errors"].update(failure_not_masked=False))

    def test_errors_unreachable_handled(self):
        self.bad(lambda m: m["errors"].update(unreachable_handled=False))

    def test_errors_bounded_retries(self):
        self.bad(lambda m: m["errors"].update(bounded_retries=False))

    def test_errors_async_status_reviewed(self):
        self.bad(lambda m: m["errors"].update(async_status_reviewed=False))

    def test_errors_partial_state_audited(self):
        self.bad(lambda m: m["errors"].update(partial_state_audited=False))

    def test_missing_errors(self):
        self.bad(lambda m: m.pop("errors"))

    def test_delegation_delegate_target_reviewed(self):
        self.bad(lambda m: m["delegation"].update(delegate_target_reviewed=False))

    def test_delegation_delegate_credentials_scoped(self):
        self.bad(lambda m: m["delegation"].update(delegate_credentials_scoped=False))

    def test_delegation_delegate_facts_reviewed(self):
        self.bad(lambda m: m["delegation"].update(delegate_facts_reviewed=False))

    def test_delegation_controller_actions_safe(self):
        self.bad(lambda m: m["delegation"].update(controller_actions_safe=False))

    def test_missing_delegation(self):
        self.bad(lambda m: m.pop("delegation"))

    def test_security_least_privilege(self):
        self.bad(lambda m: m["security"].update(least_privilege=False))

    def test_security_no_plaintext_secrets(self):
        self.bad(lambda m: m["security"].update(no_plaintext_secrets=False))

    def test_security_diff_safe(self):
        self.bad(lambda m: m["security"].update(diff_safe=False))

    def test_security_ansible_pinned(self):
        self.bad(lambda m: m["security"].update(ansible_pinned=False))

    def test_security_change_approved(self):
        self.bad(lambda m: m["security"].update(change_approved=False))

    def test_missing_security(self):
        self.bad(lambda m: m.pop("security"))

    def test_dbre_backup_verified(self):
        self.bad(lambda m: m["dbre"].update(backup_verified=False))

    def test_dbre_dbre_approved(self):
        self.bad(lambda m: m["dbre"].update(dbre_approved=False))

    def test_dbre_quorum_reviewed(self):
        self.bad(lambda m: m["dbre"].update(quorum_reviewed=False))

    def test_dbre_slo_reviewed(self):
        self.bad(lambda m: m["dbre"].update(slo_reviewed=False))

    def test_dbre_rollback_documented(self):
        self.bad(lambda m: m["dbre"].update(rollback_documented=False))

    def test_missing_dbre(self):
        self.bad(lambda m: m.pop("dbre"))

    def test_unapproved_restart(self):
        self.bad(lambda m: m["dbre"].update(unapproved_restart=True))

    def test_invalid_manifest(self):
        self.assertTrue(validate([], POLICY))

    def test_invalid_policy(self):
        self.assertTrue(validate(SAFE, []))

    def test_fail_open_policy(self):
        p = copy.deepcopy(POLICY)
        p["deny_prod_targets"] = False
        self.assertTrue(validate(SAFE, p))

    def test_missing_controls(self):
        p = copy.deepcopy(POLICY)
        p.pop("required_controls")
        self.assertTrue(validate(SAFE, p))

    def test_all_controls_strict(self):
        for section, fields in POLICY["required_controls"].items():
            for field in fields:
                with self.subTest(section=section, field=field):
                    self.bad(lambda m: m[section].update({field: 1}))
                    self.bad(lambda m: m[section].pop(field))

    def test_order(self):
        self.bad(lambda m: m["target_hosts"].reverse())

    def test_forbidden_number(self):
        self.bad(lambda m: m["dbre"].update(unapproved_restart=0))

    def test_unexpected(self):
        self.bad(lambda m: m.update(extra=True))

    def test_duplicate(self):
        from execution_gate import parse

        with self.assertRaises(ValueError):
            parse('{"x":false,"x":true}')

    def test_weak_policy(self):
        p = copy.deepcopy(POLICY)
        p["required_controls"]["errors"].clear()
        self.assertTrue(validate(SAFE, p))

    def test_unsafe_alone(self):
        m = copy.deepcopy(UNSAFE)
        m["target_hosts"] = SAFE["target_hosts"]
        self.assertTrue(validate(m, POLICY))


if __name__ == "__main__":
    unittest.main()
