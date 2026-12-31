import copy, json, unittest
from pathlib import Path
from enterprise_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/unsafe.json").read_text())
POLICY = json.loads((ROOT / "policy.json").read_text())


class EnterpriseGateTests(unittest.TestCase):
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

    def test_stack(self):
        self.bad(lambda m: m.update(stack="prod"))

    def test_project(self):
        self.bad(lambda m: m.update(project="wrong"))

    def test_backend(self):
        self.bad(lambda m: m.update(backend="s3://prod"))

    def test_aws_account(self):
        self.bad(lambda m: m.update(aws_account="production"))

    def test_azure_subscription(self):
        self.bad(lambda m: m.update(azure_subscription="production"))

    def test_gcp_project(self):
        self.bad(lambda m: m.update(gcp_project="production"))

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

    def test_architecture_component_contract_reviewed(self):
        self.bad(lambda m: m["architecture"].update(component_contract_reviewed=False))

    def test_architecture_provider_isolation_reviewed(self):
        self.bad(lambda m: m["architecture"].update(provider_isolation_reviewed=False))

    def test_architecture_dependency_graph_reviewed(self):
        self.bad(lambda m: m["architecture"].update(dependency_graph_reviewed=False))

    def test_architecture_target_matrix_signed(self):
        self.bad(lambda m: m["architecture"].update(target_matrix_signed=False))

    def test_architecture_artifacts_pinned(self):
        self.bad(lambda m: m["architecture"].update(artifacts_pinned=False))

    def test_missing_architecture(self):
        self.bad(lambda m: m.pop("architecture"))

    def test_targets_aws_account_verified(self):
        self.bad(lambda m: m["targets"].update(aws_account_verified=False))

    def test_targets_aws_region_verified(self):
        self.bad(lambda m: m["targets"].update(aws_region_verified=False))

    def test_targets_azure_tenant_verified(self):
        self.bad(lambda m: m["targets"].update(azure_tenant_verified=False))

    def test_targets_azure_subscription_verified(self):
        self.bad(lambda m: m["targets"].update(azure_subscription_verified=False))

    def test_targets_gcp_project_verified(self):
        self.bad(lambda m: m["targets"].update(gcp_project_verified=False))

    def test_missing_targets(self):
        self.bad(lambda m: m.pop("targets"))

    def test_security_oidc_reviewed(self):
        self.bad(lambda m: m["security"].update(oidc_reviewed=False))

    def test_security_least_privilege(self):
        self.bad(lambda m: m["security"].update(least_privilege=False))

    def test_security_no_plaintext_secrets(self):
        self.bad(lambda m: m["security"].update(no_plaintext_secrets=False))

    def test_security_state_encrypted(self):
        self.bad(lambda m: m["security"].update(state_encrypted=False))

    def test_security_audit_enabled(self):
        self.bad(lambda m: m["security"].update(audit_enabled=False))

    def test_missing_security(self):
        self.bad(lambda m: m.pop("security"))

    def test_delivery_preview_reviewed(self):
        self.bad(lambda m: m["delivery"].update(preview_reviewed=False))

    def test_delivery_approval_signed(self):
        self.bad(lambda m: m["delivery"].update(approval_signed=False))

    def test_delivery_canary_approved(self):
        self.bad(lambda m: m["delivery"].update(canary_approved=False))

    def test_delivery_slo_healthy(self):
        self.bad(lambda m: m["delivery"].update(slo_healthy=False))

    def test_missing_delivery(self):
        self.bad(lambda m: m.pop("delivery"))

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

    def test_recovery_state_backup_verified(self):
        self.bad(lambda m: m["recovery"].update(state_backup_verified=False))

    def test_recovery_lock_owner_reviewed(self):
        self.bad(lambda m: m["recovery"].update(lock_owner_reviewed=False))

    def test_recovery_rollback_documented(self):
        self.bad(lambda m: m["recovery"].update(rollback_documented=False))

    def test_recovery_cross_cloud_consistency_reviewed(self):
        self.bad(lambda m: m["recovery"].update(cross_cloud_consistency_reviewed=False))

    def test_recovery_incident_commander_defined(self):
        self.bad(lambda m: m["recovery"].update(incident_commander_defined=False))

    def test_missing_recovery(self):
        self.bad(lambda m: m.pop("recovery"))

    def test_destructive(self):
        self.bad(lambda m: m["delivery"].update(destructive_action=True))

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

    def test_target_regions(self):
        for key in ("aws_region", "azure_tenant", "azure_region", "gcp_region"):
            self.bad(lambda m: m.pop(key))

    def test_stack_swap(self):
        self.bad(lambda m: m["preview_stacks"].update(gcp="dev-aws"))

    def test_missing_section(self):
        p = copy.deepcopy(POLICY)
        del p["required_controls"]["dbre"]
        self.assertTrue(validate(SAFE, p))

    def test_nonboolean(self):
        self.bad(lambda m: m["delivery"].update(approval_signed=1))

    def test_missing_deny(self):
        self.bad(lambda m: m["delivery"].pop("destructive_action"))

    def test_unknown(self):
        self.bad(lambda m: m.update(override=True))

    def test_duplicate(self):
        from enterprise_gate import parse

        with self.assertRaises(ValueError):
            parse('{"a":true,"a":false}')

    def test_policy_pack_mutation(self):
        import tempfile, shutil
        from enterprise_gate import SOURCES

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "policy").mkdir()
            for name in SOURCES:
                shutil.copyfile(ROOT / name, root / name)
            self.assertEqual(validate(SAFE, POLICY, root), [])
            (root / "policy/__main__.py").write_text("pass")
            self.assertTrue(validate(SAFE, POLICY, root))


if __name__ == "__main__":
    unittest.main()
