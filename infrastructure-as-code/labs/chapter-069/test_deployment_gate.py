import copy, json, unittest
from pathlib import Path
from deployment_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/unsafe.json").read_text())
POLICY = json.loads((ROOT / "policy.json").read_text())


class DeploymentGateTests(unittest.TestCase):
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
        self.bad(lambda m: m.update(scope="managementGroup"))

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

    def test_architecture_subscription_scope_reviewed(self):
        self.bad(lambda m: m["architecture"].update(subscription_scope_reviewed=False))

    def test_architecture_module_contract_reviewed(self):
        self.bad(lambda m: m["architecture"].update(module_contract_reviewed=False))

    def test_architecture_existing_resource_group(self):
        self.bad(lambda m: m["architecture"].update(existing_resource_group=False))

    def test_architecture_dependencies_reviewed(self):
        self.bad(lambda m: m["architecture"].update(dependencies_reviewed=False))

    def test_architecture_module_pinned(self):
        self.bad(lambda m: m["architecture"].update(module_pinned=False))

    def test_architecture_secret_outputs_denied(self):
        self.bad(lambda m: m["architecture"].update(secret_outputs_denied=False))

    def test_missing_architecture(self):
        self.bad(lambda m: m.pop("architecture"))

    def test_deployment_what_if_reviewed(self):
        self.bad(lambda m: m["deployment"].update(what_if_reviewed=False))

    def test_deployment_canary_approved(self):
        self.bad(lambda m: m["deployment"].update(canary_approved=False))

    def test_deployment_target_matrix_signed(self):
        self.bad(lambda m: m["deployment"].update(target_matrix_signed=False))

    def test_deployment_bounded_concurrency(self):
        self.bad(lambda m: m["deployment"].update(bounded_concurrency=False))

    def test_deployment_rollback_documented(self):
        self.bad(lambda m: m["deployment"].update(rollback_documented=False))

    def test_missing_deployment(self):
        self.bad(lambda m: m.pop("deployment"))

    def test_security_least_privilege(self):
        self.bad(lambda m: m["security"].update(least_privilege=False))

    def test_security_federated_identity(self):
        self.bad(lambda m: m["security"].update(federated_identity=False))

    def test_security_policy_reviewed(self):
        self.bad(lambda m: m["security"].update(policy_reviewed=False))

    def test_security_deny_settings_reviewed(self):
        self.bad(lambda m: m["security"].update(deny_settings_reviewed=False))

    def test_security_module_provenance_verified(self):
        self.bad(lambda m: m["security"].update(module_provenance_verified=False))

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

    def test_dbre_rpo_rto_reviewed(self):
        self.bad(lambda m: m["dbre"].update(rpo_rto_reviewed=False))

    def test_missing_dbre(self):
        self.bad(lambda m: m.pop("dbre"))

    def test_governance_change_approved(self):
        self.bad(lambda m: m["governance"].update(change_approved=False))

    def test_governance_owner_verified(self):
        self.bad(lambda m: m["governance"].update(owner_verified=False))

    def test_governance_activity_log_enabled(self):
        self.bad(lambda m: m["governance"].update(activity_log_enabled=False))

    def test_governance_cost_reviewed(self):
        self.bad(lambda m: m["governance"].update(cost_reviewed=False))

    def test_governance_drift_reviewed(self):
        self.bad(lambda m: m["governance"].update(drift_reviewed=False))

    def test_missing_governance(self):
        self.bad(lambda m: m.pop("governance"))

    def test_delete_all(self):
        self.bad(lambda m: m["deployment"].update(delete_all=True))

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
