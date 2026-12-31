import copy, json, unittest
from pathlib import Path
from multicloud_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/unsafe.json").read_text())
POLICY = json.loads((ROOT / "policy.json").read_text())


class MultiCloudGateTests(unittest.TestCase):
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

    def test_aws_account(self):
        self.bad(lambda m: m.update(aws_account="prod"))

    def test_aws_region(self):
        self.bad(lambda m: m.update(aws_region="eu-west-1"))

    def test_azure_tenant(self):
        self.bad(lambda m: m.update(azure_tenant="prod"))

    def test_azure_subscription(self):
        self.bad(lambda m: m.update(azure_subscription="prod"))

    def test_azure_resource_group(self):
        self.bad(lambda m: m.update(azure_resource_group="rg-prod"))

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

    def test_architecture_ownership_defined(self):
        self.bad(lambda m: m["architecture"].update(ownership_defined=False))

    def test_architecture_aws_nested_contract_reviewed(self):
        self.bad(lambda m: m["architecture"].update(aws_nested_contract_reviewed=False))

    def test_architecture_azure_module_contract_reviewed(self):
        self.bad(
            lambda m: m["architecture"].update(azure_module_contract_reviewed=False)
        )

    def test_architecture_artifact_pinned(self):
        self.bad(lambda m: m["architecture"].update(artifact_pinned=False))

    def test_architecture_target_matrix_signed(self):
        self.bad(lambda m: m["architecture"].update(target_matrix_signed=False))

    def test_missing_architecture(self):
        self.bad(lambda m: m.pop("architecture"))

    def test_aws_account_verified(self):
        self.bad(lambda m: m["aws"].update(account_verified=False))

    def test_aws_region_verified(self):
        self.bad(lambda m: m["aws"].update(region_verified=False))

    def test_aws_stackset_scope_reviewed(self):
        self.bad(lambda m: m["aws"].update(stackset_scope_reviewed=False))

    def test_aws_change_set_reviewed(self):
        self.bad(lambda m: m["aws"].update(change_set_reviewed=False))

    def test_aws_execution_role_scoped(self):
        self.bad(lambda m: m["aws"].update(execution_role_scoped=False))

    def test_missing_aws(self):
        self.bad(lambda m: m.pop("aws"))

    def test_azure_tenant_verified(self):
        self.bad(lambda m: m["azure"].update(tenant_verified=False))

    def test_azure_subscription_verified(self):
        self.bad(lambda m: m["azure"].update(subscription_verified=False))

    def test_azure_what_if_reviewed(self):
        self.bad(lambda m: m["azure"].update(what_if_reviewed=False))

    def test_azure_rbac_scoped(self):
        self.bad(lambda m: m["azure"].update(rbac_scoped=False))

    def test_azure_deployment_stack_policy_reviewed(self):
        self.bad(lambda m: m["azure"].update(deployment_stack_policy_reviewed=False))

    def test_missing_azure(self):
        self.bad(lambda m: m.pop("azure"))

    def test_security_least_privilege(self):
        self.bad(lambda m: m["security"].update(least_privilege=False))

    def test_security_oidc_scoped(self):
        self.bad(lambda m: m["security"].update(oidc_scoped=False))

    def test_security_no_plaintext_secrets(self):
        self.bad(lambda m: m["security"].update(no_plaintext_secrets=False))

    def test_security_audit_enabled(self):
        self.bad(lambda m: m["security"].update(audit_enabled=False))

    def test_security_supply_chain_verified(self):
        self.bad(lambda m: m["security"].update(supply_chain_verified=False))

    def test_security_change_approved(self):
        self.bad(lambda m: m["security"].update(change_approved=False))

    def test_missing_security(self):
        self.bad(lambda m: m.pop("security"))

    def test_operations_canary_approved(self):
        self.bad(lambda m: m["operations"].update(canary_approved=False))

    def test_operations_slo_reviewed(self):
        self.bad(lambda m: m["operations"].update(slo_reviewed=False))

    def test_operations_rollback_documented(self):
        self.bad(lambda m: m["operations"].update(rollback_documented=False))

    def test_operations_drift_reviewed(self):
        self.bad(lambda m: m["operations"].update(drift_reviewed=False))

    def test_operations_incident_commander_defined(self):
        self.bad(lambda m: m["operations"].update(incident_commander_defined=False))

    def test_missing_operations(self):
        self.bad(lambda m: m.pop("operations"))

    def test_dbre_backup_verified(self):
        self.bad(lambda m: m["dbre"].update(backup_verified=False))

    def test_dbre_restore_rehearsed(self):
        self.bad(lambda m: m["dbre"].update(restore_rehearsed=False))

    def test_dbre_dbre_approved(self):
        self.bad(lambda m: m["dbre"].update(dbre_approved=False))

    def test_dbre_quorum_reviewed(self):
        self.bad(lambda m: m["dbre"].update(quorum_reviewed=False))

    def test_dbre_rpo_rto_reviewed(self):
        self.bad(lambda m: m["dbre"].update(rpo_rto_reviewed=False))

    def test_missing_dbre(self):
        self.bad(lambda m: m.pop("dbre"))

    def test_aws_destructive(self):
        self.bad(lambda m: m["aws"].update(destructive_action=True))

    def test_azure_delete_all(self):
        self.bad(lambda m: m["azure"].update(delete_all=True))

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


if __name__ == "__main__":
    unittest.main()
