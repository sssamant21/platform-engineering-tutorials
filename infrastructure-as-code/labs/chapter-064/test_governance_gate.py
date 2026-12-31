import copy, json, unittest
from pathlib import Path
from governance_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/unsafe.json").read_text())
POLICY = json.loads((ROOT / "policy.json").read_text())


class GovernanceGateTests(unittest.TestCase):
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
        self.bad(lambda m: m.update(inventory_file="prod.yml"))

    def test_targets(self):
        self.bad(lambda m: m.update(target_hosts=["prod-db-01"]))

    def test_tenant(self):
        self.bad(lambda m: m.update(tenant="production"))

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

    def test_inventory_approved_source(self):
        self.bad(lambda m: m["inventory"].update(approved_source=False))

    def test_inventory_host_count_reviewed(self):
        self.bad(lambda m: m["inventory"].update(host_count_reviewed=False))

    def test_inventory_tenant_isolated(self):
        self.bad(lambda m: m["inventory"].update(tenant_isolated=False))

    def test_inventory_account_region_scoped(self):
        self.bad(lambda m: m["inventory"].update(account_region_scoped=False))

    def test_inventory_owner_verified(self):
        self.bad(lambda m: m["inventory"].update(owner_verified=False))

    def test_inventory_cache_ttl_reviewed(self):
        self.bad(lambda m: m["inventory"].update(cache_ttl_reviewed=False))

    def test_inventory_no_prod_targets(self):
        self.bad(lambda m: m["inventory"].update(no_prod_targets=False))

    def test_missing_inventory(self):
        self.bad(lambda m: m.pop("inventory"))

    def test_secrets_vault_policy_reviewed(self):
        self.bad(lambda m: m["secrets"].update(vault_policy_reviewed=False))

    def test_secrets_vault_keys_external(self):
        self.bad(lambda m: m["secrets"].update(vault_keys_external=False))

    def test_secrets_no_plaintext_secrets(self):
        self.bad(lambda m: m["secrets"].update(no_plaintext_secrets=False))

    def test_secrets_no_log_sensitive(self):
        self.bad(lambda m: m["secrets"].update(no_log_sensitive=False))

    def test_secrets_diff_secrets_disabled(self):
        self.bad(lambda m: m["secrets"].update(diff_secrets_disabled=False))

    def test_secrets_rotation_tested(self):
        self.bad(lambda m: m["secrets"].update(rotation_tested=False))

    def test_missing_secrets(self):
        self.bad(lambda m: m.pop("secrets"))

    def test_identity_least_privilege(self):
        self.bad(lambda m: m["identity"].update(least_privilege=False))

    def test_identity_become_disabled_lab(self):
        self.bad(lambda m: m["identity"].update(become_disabled_lab=False))

    def test_identity_ssh_host_keys_verified(self):
        self.bad(lambda m: m["identity"].update(ssh_host_keys_verified=False))

    def test_identity_runner_oidc_scoped(self):
        self.bad(lambda m: m["identity"].update(runner_oidc_scoped=False))

    def test_identity_untrusted_pr_denied(self):
        self.bad(lambda m: m["identity"].update(untrusted_pr_denied=False))

    def test_missing_identity(self):
        self.bad(lambda m: m.pop("identity"))

    def test_supply_chain_ansible_pinned(self):
        self.bad(lambda m: m["supply_chain"].update(ansible_pinned=False))

    def test_supply_chain_collections_pinned(self):
        self.bad(lambda m: m["supply_chain"].update(collections_pinned=False))

    def test_supply_chain_artifact_provenance_reviewed(self):
        self.bad(lambda m: m["supply_chain"].update(artifact_provenance_reviewed=False))

    def test_supply_chain_callback_plugins_reviewed(self):
        self.bad(lambda m: m["supply_chain"].update(callback_plugins_reviewed=False))

    def test_supply_chain_execution_environment_reviewed(self):
        self.bad(
            lambda m: m["supply_chain"].update(execution_environment_reviewed=False)
        )

    def test_missing_supply_chain(self):
        self.bad(lambda m: m.pop("supply_chain"))

    def test_governance_change_approved(self):
        self.bad(lambda m: m["governance"].update(change_approved=False))

    def test_governance_security_approved(self):
        self.bad(lambda m: m["governance"].update(security_approved=False))

    def test_governance_inventory_snapshot_recorded(self):
        self.bad(lambda m: m["governance"].update(inventory_snapshot_recorded=False))

    def test_governance_audit_enabled(self):
        self.bad(lambda m: m["governance"].update(audit_enabled=False))

    def test_governance_segregation_of_duties(self):
        self.bad(lambda m: m["governance"].update(segregation_of_duties=False))

    def test_missing_governance(self):
        self.bad(lambda m: m.pop("governance"))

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

    def test_ticket_substitution(self):
        self.bad(lambda m: m.update(change_ticket="OTHER"))

    def test_forbidden_number(self):
        self.bad(lambda m: m["dbre"].update(unapproved_restart=0))

    def test_unexpected(self):
        self.bad(lambda m: m.update(extra=True))

    def test_duplicate(self):
        from governance_gate import parse

        with self.assertRaises(ValueError):
            parse('{"x":false,"x":true}')

    def test_weak_policy(self):
        p = copy.deepcopy(POLICY)
        p["required_controls"]["secrets"].clear()
        self.assertTrue(validate(SAFE, p))


if __name__ == "__main__":
    unittest.main()
