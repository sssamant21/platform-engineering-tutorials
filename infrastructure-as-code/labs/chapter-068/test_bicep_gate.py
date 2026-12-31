import copy, json, unittest
from pathlib import Path
from bicep_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/unsafe.json").read_text())
POLICY = json.loads((ROOT / "policy.json").read_text())


class BicepGateTests(unittest.TestCase):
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

    def test_tenant(self):
        self.bad(lambda m: m.update(tenant="prod"))

    def test_subscription(self):
        self.bad(lambda m: m.update(subscription="prod"))

    def test_resource_group(self):
        self.bad(lambda m: m.update(resource_group="rg-prod"))

    def test_scope(self):
        self.bad(lambda m: m.update(scope="subscription"))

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

    def test_architecture_arm_scope_reviewed(self):
        self.bad(lambda m: m["architecture"].update(arm_scope_reviewed=False))

    def test_architecture_module_contract_reviewed(self):
        self.bad(lambda m: m["architecture"].update(module_contract_reviewed=False))

    def test_architecture_dependencies_reviewed(self):
        self.bad(lambda m: m["architecture"].update(dependencies_reviewed=False))

    def test_architecture_api_versions_reviewed(self):
        self.bad(lambda m: m["architecture"].update(api_versions_reviewed=False))

    def test_architecture_output_secrets_denied(self):
        self.bad(lambda m: m["architecture"].update(output_secrets_denied=False))

    def test_missing_architecture(self):
        self.bad(lambda m: m.pop("architecture"))

    def test_deployment_what_if_reviewed(self):
        self.bad(lambda m: m["deployment"].update(what_if_reviewed=False))

    def test_deployment_incremental_mode(self):
        self.bad(lambda m: m["deployment"].update(incremental_mode=False))

    def test_deployment_target_subscription_verified(self):
        self.bad(lambda m: m["deployment"].update(target_subscription_verified=False))

    def test_deployment_resource_group_verified(self):
        self.bad(lambda m: m["deployment"].update(resource_group_verified=False))

    def test_deployment_rollback_documented(self):
        self.bad(lambda m: m["deployment"].update(rollback_documented=False))

    def test_missing_deployment(self):
        self.bad(lambda m: m.pop("deployment"))

    def test_security_least_privilege(self):
        self.bad(lambda m: m["security"].update(least_privilege=False))

    def test_security_federated_identity(self):
        self.bad(lambda m: m["security"].update(federated_identity=False))

    def test_security_azure_policy_reviewed(self):
        self.bad(lambda m: m["security"].update(azure_policy_reviewed=False))

    def test_security_tls_enforced(self):
        self.bad(lambda m: m["security"].update(tls_enforced=False))

    def test_security_public_blob_denied(self):
        self.bad(lambda m: m["security"].update(public_blob_denied=False))

    def test_security_secrets_external(self):
        self.bad(lambda m: m["security"].update(secrets_external=False))

    def test_missing_security(self):
        self.bad(lambda m: m.pop("security"))

    def test_dbre_backup_verified(self):
        self.bad(lambda m: m["dbre"].update(backup_verified=False))

    def test_dbre_restore_rehearsed(self):
        self.bad(lambda m: m["dbre"].update(restore_rehearsed=False))

    def test_dbre_dbre_approved(self):
        self.bad(lambda m: m["dbre"].update(dbre_approved=False))

    def test_dbre_slo_reviewed(self):
        self.bad(lambda m: m["dbre"].update(slo_reviewed=False))

    def test_dbre_quorum_reviewed(self):
        self.bad(lambda m: m["dbre"].update(quorum_reviewed=False))

    def test_missing_dbre(self):
        self.bad(lambda m: m.pop("dbre"))

    def test_governance_change_approved(self):
        self.bad(lambda m: m["governance"].update(change_approved=False))

    def test_governance_owner_verified(self):
        self.bad(lambda m: m["governance"].update(owner_verified=False))

    def test_governance_audit_enabled(self):
        self.bad(lambda m: m["governance"].update(audit_enabled=False))

    def test_governance_module_pinned(self):
        self.bad(lambda m: m["governance"].update(module_pinned=False))

    def test_governance_cost_reviewed(self):
        self.bad(lambda m: m["governance"].update(cost_reviewed=False))

    def test_missing_governance(self):
        self.bad(lambda m: m.pop("governance"))

    def test_destructive(self):
        self.bad(lambda m: m["deployment"].update(destructive_change=True))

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
