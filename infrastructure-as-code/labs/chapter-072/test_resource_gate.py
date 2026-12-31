import copy, json, unittest
from pathlib import Path
from resource_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/unsafe.json").read_text())
POLICY = json.loads((ROOT / "policy.json").read_text())


class ResourceGateTests(unittest.TestCase):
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

    def test_provider_target(self):
        self.bad(lambda m: m.update(provider_target="production"))

    def test_region(self):
        self.bad(lambda m: m.update(region="us-east-1"))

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

    def test_architecture_custom_resource_reviewed(self):
        self.bad(lambda m: m["architecture"].update(custom_resource_reviewed=False))

    def test_architecture_component_contract_reviewed(self):
        self.bad(lambda m: m["architecture"].update(component_contract_reviewed=False))

    def test_architecture_provider_isolation_reviewed(self):
        self.bad(lambda m: m["architecture"].update(provider_isolation_reviewed=False))

    def test_architecture_dependency_graph_reviewed(self):
        self.bad(lambda m: m["architecture"].update(dependency_graph_reviewed=False))

    def test_architecture_urn_aliases_reviewed(self):
        self.bad(lambda m: m["architecture"].update(urn_aliases_reviewed=False))

    def test_missing_architecture(self):
        self.bad(lambda m: m.pop("architecture"))

    def test_resources_stateful_protected(self):
        self.bad(lambda m: m["resources"].update(stateful_protected=False))

    def test_resources_parents_explicit(self):
        self.bad(lambda m: m["resources"].update(parents_explicit=False))

    def test_resources_providers_pinned(self):
        self.bad(lambda m: m["resources"].update(providers_pinned=False))

    def test_resources_secret_outputs_denied(self):
        self.bad(lambda m: m["resources"].update(secret_outputs_denied=False))

    def test_resources_replacement_approved(self):
        self.bad(lambda m: m["resources"].update(replacement_approved=False))

    def test_missing_resources(self):
        self.bad(lambda m: m.pop("resources"))

    def test_security_least_privilege(self):
        self.bad(lambda m: m["security"].update(least_privilege=False))

    def test_security_no_plaintext_secrets(self):
        self.bad(lambda m: m["security"].update(no_plaintext_secrets=False))

    def test_security_supply_chain_verified(self):
        self.bad(lambda m: m["security"].update(supply_chain_verified=False))

    def test_security_audit_enabled(self):
        self.bad(lambda m: m["security"].update(audit_enabled=False))

    def test_security_workload_identity_reviewed(self):
        self.bad(lambda m: m["security"].update(workload_identity_reviewed=False))

    def test_missing_security(self):
        self.bad(lambda m: m.pop("security"))

    def test_operations_preview_reviewed(self):
        self.bad(lambda m: m["operations"].update(preview_reviewed=False))

    def test_operations_canary_approved(self):
        self.bad(lambda m: m["operations"].update(canary_approved=False))

    def test_operations_rollback_documented(self):
        self.bad(lambda m: m["operations"].update(rollback_documented=False))

    def test_operations_state_backup_verified(self):
        self.bad(lambda m: m["operations"].update(state_backup_verified=False))

    def test_operations_slo_reviewed(self):
        self.bad(lambda m: m["operations"].update(slo_reviewed=False))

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

    def test_destructive(self):
        self.bad(lambda m: m["resources"].update(destructive_action=True))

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
        self.bad(lambda m: m["resources"].update(stateful_protected=1))

    def test_unknown_field(self):
        self.bad(lambda m: m.update(override=True))

    def test_missing_forbidden(self):
        self.bad(lambda m: m["resources"].pop("destructive_action"))

    def test_duplicate(self):
        from resource_gate import parse

        with self.assertRaises(ValueError):
            parse('{"a":true,"a":false}')

    def test_changed_source(self):
        import shutil, tempfile
        from resource_gate import SOURCES

        with tempfile.TemporaryDirectory() as d:
            for name in SOURCES:
                shutil.copy(ROOT / name, d)
            self.assertEqual(validate(SAFE, POLICY, Path(d)), [])
            (Path(d) / "components.py").write_text("# protect=True")
            self.assertTrue(validate(SAFE, POLICY, Path(d)))


if __name__ == "__main__":
    unittest.main()
