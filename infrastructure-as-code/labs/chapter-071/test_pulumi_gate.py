import copy, json, unittest
from pathlib import Path
from pulumi_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/unsafe.json").read_text())
POLICY = json.loads((ROOT / "policy.json").read_text())


class PulumiGateTests(unittest.TestCase):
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

    def test_backend(self):
        self.bad(lambda m: m.update(backend="s3://production"))

    def test_project(self):
        self.bad(lambda m: m.update(project="wrong"))

    def test_stack(self):
        self.bad(lambda m: m.update(stack="prod"))

    def test_account(self):
        self.bad(lambda m: m.update(account="cloud-prod"))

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

    def test_architecture_backend_reviewed(self):
        self.bad(lambda m: m["architecture"].update(backend_reviewed=False))

    def test_architecture_resource_graph_reviewed(self):
        self.bad(lambda m: m["architecture"].update(resource_graph_reviewed=False))

    def test_architecture_provider_pinned(self):
        self.bad(lambda m: m["architecture"].update(provider_pinned=False))

    def test_missing_architecture(self):
        self.bad(lambda m: m.pop("architecture"))

    def test_state_state_encrypted(self):
        self.bad(lambda m: m["state"].update(state_encrypted=False))

    def test_state_state_backup_verified(self):
        self.bad(lambda m: m["state"].update(state_backup_verified=False))

    def test_state_concurrency_controlled(self):
        self.bad(lambda m: m["state"].update(concurrency_controlled=False))

    def test_state_refresh_reviewed(self):
        self.bad(lambda m: m["state"].update(refresh_reviewed=False))

    def test_missing_state(self):
        self.bad(lambda m: m.pop("state"))

    def test_security_least_privilege(self):
        self.bad(lambda m: m["security"].update(least_privilege=False))

    def test_security_no_plaintext_secrets(self):
        self.bad(lambda m: m["security"].update(no_plaintext_secrets=False))

    def test_security_secret_provider_reviewed(self):
        self.bad(lambda m: m["security"].update(secret_provider_reviewed=False))

    def test_security_supply_chain_verified(self):
        self.bad(lambda m: m["security"].update(supply_chain_verified=False))

    def test_security_audit_enabled(self):
        self.bad(lambda m: m["security"].update(audit_enabled=False))

    def test_missing_security(self):
        self.bad(lambda m: m.pop("security"))

    def test_change_preview_reviewed(self):
        self.bad(lambda m: m["change"].update(preview_reviewed=False))

    def test_change_replacement_reviewed(self):
        self.bad(lambda m: m["change"].update(replacement_reviewed=False))

    def test_change_canary_approved(self):
        self.bad(lambda m: m["change"].update(canary_approved=False))

    def test_change_change_approved(self):
        self.bad(lambda m: m["change"].update(change_approved=False))

    def test_change_rollback_documented(self):
        self.bad(lambda m: m["change"].update(rollback_documented=False))

    def test_missing_change(self):
        self.bad(lambda m: m.pop("change"))

    def test_dbre_backup_verified(self):
        self.bad(lambda m: m["dbre"].update(backup_verified=False))

    def test_dbre_restore_rehearsed(self):
        self.bad(lambda m: m["dbre"].update(restore_rehearsed=False))

    def test_dbre_dbre_approved(self):
        self.bad(lambda m: m["dbre"].update(dbre_approved=False))

    def test_dbre_quorum_reviewed(self):
        self.bad(lambda m: m["dbre"].update(quorum_reviewed=False))

    def test_dbre_slo_reviewed(self):
        self.bad(lambda m: m["dbre"].update(slo_reviewed=False))

    def test_dbre_rpo_rto_reviewed(self):
        self.bad(lambda m: m["dbre"].update(rpo_rto_reviewed=False))

    def test_missing_dbre(self):
        self.bad(lambda m: m.pop("dbre"))

    def test_destructive(self):
        self.bad(lambda m: m["state"].update(destructive_action=True))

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

    def test_dropped_section(self):
        p = copy.deepcopy(POLICY)
        del p["required_controls"]["dbre"]
        self.assertTrue(validate(SAFE, p))

    def test_non_boolean(self):
        self.bad(lambda m: m["dbre"].update(dbre_approved=1))

    def test_extra(self):
        self.bad(lambda m: m.update(extra=True))

    def test_duplicate(self):
        from pulumi_gate import parse

        with self.assertRaises(ValueError):
            parse('{"a":1,"a":2}')

    def test_changed_source(self):
        from pulumi_gate import SOURCES
        from tempfile import TemporaryDirectory
        import shutil

        with TemporaryDirectory() as tmp:
            for name in SOURCES:
                shutil.copy(ROOT / name, tmp)
            root = Path(tmp)
            self.assertEqual(validate(SAFE, POLICY, root), [])
            (root / "__main__.py").write_text("pass")
            self.assertTrue(validate(SAFE, POLICY, root))

    def test_foreign_file(self):
        from marker import operate
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sandbox").mkdir()
            file = root / "sandbox/marker.txt"
            file.write_text("other")
            with self.assertRaises(FileExistsError):
                operate(root, "create")
            with self.assertRaises(ValueError):
                operate(root, "delete")
            self.assertEqual(file.read_text(), "other")

    def test_link(self):
        from marker import operate
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sandbox").symlink_to(root)
            with self.assertRaises(ValueError):
                operate(root, "create")
            self.assertFalse((root / "marker.txt").exists())


if __name__ == "__main__":
    unittest.main()
