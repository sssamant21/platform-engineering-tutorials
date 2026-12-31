import copy, json, unittest
from pathlib import Path
from capstone_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/unsafe.json").read_text())
POLICY = json.loads((ROOT / "policy.json").read_text())


class CapstoneGateTests(unittest.TestCase):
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
        self.bad(lambda m: m.update(inventory="prod.ini"))

    def test_targets(self):
        self.bad(lambda m: m.update(target_hosts=["db-prod-01"]))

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

    def test_architecture_roles_reusable(self):
        self.bad(lambda m: m["architecture"].update(roles_reusable=False))

    def test_architecture_inventory_isolated(self):
        self.bad(lambda m: m["architecture"].update(inventory_isolated=False))

    def test_architecture_ownership_defined(self):
        self.bad(lambda m: m["architecture"].update(ownership_defined=False))

    def test_architecture_gitops_single_writer(self):
        self.bad(lambda m: m["architecture"].update(gitops_single_writer=False))

    def test_architecture_config_contracts_reviewed(self):
        self.bad(lambda m: m["architecture"].update(config_contracts_reviewed=False))

    def test_missing_architecture(self):
        self.bad(lambda m: m.pop("architecture"))

    def test_security_least_privilege(self):
        self.bad(lambda m: m["security"].update(least_privilege=False))

    def test_security_vault_policy_reviewed(self):
        self.bad(lambda m: m["security"].update(vault_policy_reviewed=False))

    def test_security_secrets_external(self):
        self.bad(lambda m: m["security"].update(secrets_external=False))

    def test_security_no_log_sensitive(self):
        self.bad(lambda m: m["security"].update(no_log_sensitive=False))

    def test_security_supply_chain_pinned(self):
        self.bad(lambda m: m["security"].update(supply_chain_pinned=False))

    def test_security_change_approved(self):
        self.bad(lambda m: m["security"].update(change_approved=False))

    def test_missing_security(self):
        self.bad(lambda m: m.pop("security"))

    def test_execution_serial_one(self):
        self.bad(lambda m: m["execution"].update(serial_one=False))

    def test_execution_canary_first(self):
        self.bad(lambda m: m["execution"].update(canary_first=False))

    def test_execution_bounded_forks(self):
        self.bad(lambda m: m["execution"].update(bounded_forks=False))

    def test_execution_failure_not_masked(self):
        self.bad(lambda m: m["execution"].update(failure_not_masked=False))

    def test_execution_idempotence_verified(self):
        self.bad(lambda m: m["execution"].update(idempotence_verified=False))

    def test_execution_drift_tested(self):
        self.bad(lambda m: m["execution"].update(drift_tested=False))

    def test_missing_execution(self):
        self.bad(lambda m: m.pop("execution"))

    def test_operations_slo_reviewed(self):
        self.bad(lambda m: m["operations"].update(slo_reviewed=False))

    def test_operations_dbre_approved(self):
        self.bad(lambda m: m["operations"].update(dbre_approved=False))

    def test_operations_backup_verified(self):
        self.bad(lambda m: m["operations"].update(backup_verified=False))

    def test_operations_restore_rehearsed(self):
        self.bad(lambda m: m["operations"].update(restore_rehearsed=False))

    def test_operations_rollback_documented(self):
        self.bad(lambda m: m["operations"].update(rollback_documented=False))

    def test_operations_audit_enabled(self):
        self.bad(lambda m: m["operations"].update(audit_enabled=False))

    def test_missing_operations(self):
        self.bad(lambda m: m.pop("operations"))

    def test_recovery_rpo_rto_defined(self):
        self.bad(lambda m: m["recovery"].update(rpo_rto_defined=False))

    def test_recovery_checksum_verified(self):
        self.bad(lambda m: m["recovery"].update(checksum_verified=False))

    def test_recovery_isolation_verified(self):
        self.bad(lambda m: m["recovery"].update(isolation_verified=False))

    def test_recovery_game_day_reviewed(self):
        self.bad(lambda m: m["recovery"].update(game_day_reviewed=False))

    def test_recovery_incident_commander_defined(self):
        self.bad(lambda m: m["recovery"].update(incident_commander_defined=False))

    def test_missing_recovery(self):
        self.bad(lambda m: m.pop("recovery"))

    def test_unapproved_restart(self):
        self.bad(lambda m: m["operations"].update(unapproved_restart=True))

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

    def test_removed_recovery(self):
        p = copy.deepcopy(POLICY)
        p["required_controls"].pop("recovery")
        m = copy.deepcopy(SAFE)
        m.pop("recovery")
        self.assertTrue(validate(m, p))

    def test_weakened_policy(self):
        for section in POLICY["required_controls"]:
            p = copy.deepcopy(POLICY)
            p["required_controls"][section].pop()
            self.assertTrue(validate(SAFE, p))

    def test_integer_flag(self):
        self.bad(lambda m: m["recovery"].update(isolation_verified=1))

    def test_ticket_swap(self):
        self.bad(lambda m: m.update(change_ticket="another"))

    def test_extra(self):
        self.bad(lambda m: m.update(extra=True))

    def test_duplicate(self):
        from capstone_gate import parse

        with self.assertRaises(ValueError):
            parse('{"x":true,"x":false}')


if __name__ == "__main__":
    unittest.main()
