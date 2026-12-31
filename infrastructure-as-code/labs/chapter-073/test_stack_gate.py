import copy, json, unittest
from pathlib import Path
from stack_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/unsafe.json").read_text())
POLICY = json.loads((ROOT / "policy.json").read_text())


class StackGateTests(unittest.TestCase):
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
        self.bad(lambda m: m.update(backend="s3://production"))

    def test_provider_target(self):
        self.bad(lambda m: m.update(provider_target="production"))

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

    def test_architecture_project_reviewed(self):
        self.bad(lambda m: m["architecture"].update(project_reviewed=False))

    def test_architecture_stack_identity_verified(self):
        self.bad(lambda m: m["architecture"].update(stack_identity_verified=False))

    def test_architecture_backend_identity_verified(self):
        self.bad(lambda m: m["architecture"].update(backend_identity_verified=False))

    def test_architecture_owner_verified(self):
        self.bad(lambda m: m["architecture"].update(owner_verified=False))

    def test_architecture_provider_target_verified(self):
        self.bad(lambda m: m["architecture"].update(provider_target_verified=False))

    def test_missing_architecture(self):
        self.bad(lambda m: m.pop("architecture"))

    def test_secrets_encryption_enabled(self):
        self.bad(lambda m: m["secrets"].update(encryption_enabled=False))

    def test_secrets_secret_provider_reviewed(self):
        self.bad(lambda m: m["secrets"].update(secret_provider_reviewed=False))

    def test_secrets_plaintext_secrets_denied(self):
        self.bad(lambda m: m["secrets"].update(plaintext_secrets_denied=False))

    def test_secrets_key_recovery_reviewed(self):
        self.bad(lambda m: m["secrets"].update(key_recovery_reviewed=False))

    def test_secrets_log_redaction_reviewed(self):
        self.bad(lambda m: m["secrets"].update(log_redaction_reviewed=False))

    def test_missing_secrets(self):
        self.bad(lambda m: m.pop("secrets"))

    def test_state_checkpoint_backup_verified(self):
        self.bad(lambda m: m["state"].update(checkpoint_backup_verified=False))

    def test_state_backend_access_scoped(self):
        self.bad(lambda m: m["state"].update(backend_access_scoped=False))

    def test_state_concurrency_controlled(self):
        self.bad(lambda m: m["state"].update(concurrency_controlled=False))

    def test_state_restore_rehearsed(self):
        self.bad(lambda m: m["state"].update(restore_rehearsed=False))

    def test_state_state_import_approved(self):
        self.bad(lambda m: m["state"].update(state_import_approved=False))

    def test_missing_state(self):
        self.bad(lambda m: m.pop("state"))

    def test_operations_preview_reviewed(self):
        self.bad(lambda m: m["operations"].update(preview_reviewed=False))

    def test_operations_refresh_reviewed(self):
        self.bad(lambda m: m["operations"].update(refresh_reviewed=False))

    def test_operations_drift_reviewed(self):
        self.bad(lambda m: m["operations"].update(drift_reviewed=False))

    def test_operations_canary_approved(self):
        self.bad(lambda m: m["operations"].update(canary_approved=False))

    def test_operations_slo_reviewed(self):
        self.bad(lambda m: m["operations"].update(slo_reviewed=False))

    def test_missing_operations(self):
        self.bad(lambda m: m.pop("operations"))

    def test_dbre_backup_verified(self):
        self.bad(lambda m: m["dbre"].update(backup_verified=False))

    def test_dbre_pitr_verified(self):
        self.bad(lambda m: m["dbre"].update(pitr_verified=False))

    def test_dbre_dbre_approved(self):
        self.bad(lambda m: m["dbre"].update(dbre_approved=False))

    def test_dbre_quorum_reviewed(self):
        self.bad(lambda m: m["dbre"].update(quorum_reviewed=False))

    def test_dbre_rpo_rto_reviewed(self):
        self.bad(lambda m: m["dbre"].update(rpo_rto_reviewed=False))

    def test_missing_dbre(self):
        self.bad(lambda m: m.pop("dbre"))

    def test_destructive_import(self):
        self.bad(lambda m: m["state"].update(destructive_import=True))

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

    def test_missing_section(self):
        p = copy.deepcopy(POLICY)
        del p["required_controls"]["dbre"]
        self.assertTrue(validate(SAFE, p))

    def test_no_numeric_boolean(self):
        self.bad(lambda m: m["state"].update(checkpoint_backup_verified=1))

    def test_unknown_field(self):
        self.bad(lambda m: m.update(override=True))

    def test_missing_forbidden(self):
        self.bad(lambda m: m["state"].pop("destructive_import"))

    def test_duplicate(self):
        from stack_gate import parse

        with self.assertRaises(ValueError):
            parse('{"a":true,"a":false}')

    def test_changed_source(self):
        import shutil, tempfile
        from stack_gate import SOURCES

        with tempfile.TemporaryDirectory() as d:
            for name in SOURCES:
                shutil.copy(ROOT / name, d)
            self.assertEqual(validate(SAFE, POLICY, Path(d)), [])
            (Path(d) / "Pulumi.dev.yaml").write_text("config: {}")
            self.assertTrue(validate(SAFE, POLICY, Path(d)))


if __name__ == "__main__":
    unittest.main()
