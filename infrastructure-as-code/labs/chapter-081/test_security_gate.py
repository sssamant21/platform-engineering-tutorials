import copy, json, unittest
from pathlib import Path
from security_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/safe.json").read_text())
POLICY = json.loads((ROOT / "policy.json").read_text())


class SecurityGateTests(unittest.TestCase):
    def bad(self, fn):
        e = copy.deepcopy(SAFE)
        fn(e)
        self.assertTrue(validate(e, POLICY))

    def test_safe(self):
        self.assertEqual(validate(SAFE, POLICY), [])

    def test_unsafe(self):
        self.assertTrue(
            validate(json.loads((ROOT / "fixtures/unsafe.json").read_text()), POLICY)
        )

    def test_invalid_evidence(self):
        self.assertTrue(validate([], POLICY))

    def test_invalid_policy(self):
        self.assertTrue(validate(SAFE, []))

    def test_policy_version(self):
        p = copy.deepcopy(POLICY)
        p["schema_version"] = 2
        self.assertTrue(validate(SAFE, p))

    def test_policy_target(self):
        p = copy.deepcopy(POLICY)
        p["target"] = {}
        self.assertTrue(validate(SAFE, p))

    def test_policy_controls(self):
        p = copy.deepcopy(POLICY)
        p["required_controls"] = []
        self.assertTrue(validate(SAFE, p))

    def test_policy_exact(self):
        p = copy.deepcopy(POLICY)
        p["require_exact_controls"] = False
        self.assertTrue(validate(SAFE, p))

    def test_schema(self):
        self.bad(lambda e: e.update(schema_version=2))

    def test_ticket(self):
        self.bad(lambda e: e.update(change_ticket="APPROVED"))

    def test_commit(self):
        self.bad(lambda e: e.update(source_commit="not-a-commit"))

    def test_digest(self):
        self.bad(lambda e: e.update(artifact_digest="latest"))

    def test_missing_controls(self):
        self.bad(lambda e: e.pop("controls"))

    def test_extra_control(self):
        self.bad(lambda e: e["controls"].update(bypass=True))

    def test_target_environment(self):
        self.bad(lambda e: e.update(environment="production"))

    def test_target_cloud_account(self):
        self.bad(lambda e: e.update(cloud_account="production"))

    def test_target_repository(self):
        self.bad(lambda e: e.update(repository="production"))

    def test_target_branch(self):
        self.bad(lambda e: e.update(branch="production"))

    def test_target_oidc_issuer(self):
        self.bad(lambda e: e.update(oidc_issuer="production"))

    def test_target_oidc_audience(self):
        self.bad(lambda e: e.update(oidc_audience="production"))

    def test_target_oidc_subject(self):
        self.bad(lambda e: e.update(oidc_subject="production"))

    def test_target_state_backend(self):
        self.bad(lambda e: e.update(state_backend="production"))

    def test_control_signed_source(self):
        self.bad(lambda e: e["controls"].update(signed_source=False))

    def test_control_protected_branch(self):
        self.bad(lambda e: e["controls"].update(protected_branch=False))

    def test_control_codeowners_reviewed(self):
        self.bad(lambda e: e["controls"].update(codeowners_reviewed=False))

    def test_control_oidc_exact_issuer(self):
        self.bad(lambda e: e["controls"].update(oidc_exact_issuer=False))

    def test_control_oidc_exact_audience(self):
        self.bad(lambda e: e["controls"].update(oidc_exact_audience=False))

    def test_control_oidc_exact_subject(self):
        self.bad(lambda e: e["controls"].update(oidc_exact_subject=False))

    def test_control_short_lived_credentials(self):
        self.bad(lambda e: e["controls"].update(short_lived_credentials=False))

    def test_control_least_privilege(self):
        self.bad(lambda e: e["controls"].update(least_privilege=False))

    def test_control_no_static_cloud_keys(self):
        self.bad(lambda e: e["controls"].update(no_static_cloud_keys=False))

    def test_control_runner_isolated(self):
        self.bad(lambda e: e["controls"].update(runner_isolated=False))

    def test_control_toolchain_pinned(self):
        self.bad(lambda e: e["controls"].update(toolchain_pinned=False))

    def test_control_provider_lockfile(self):
        self.bad(lambda e: e["controls"].update(provider_lockfile=False))

    def test_control_sbom_reviewed(self):
        self.bad(lambda e: e["controls"].update(sbom_reviewed=False))

    def test_control_artifact_provenance(self):
        self.bad(lambda e: e["controls"].update(artifact_provenance=False))

    def test_control_state_encrypted(self):
        self.bad(lambda e: e["controls"].update(state_encrypted=False))

    def test_control_state_versioned(self):
        self.bad(lambda e: e["controls"].update(state_versioned=False))

    def test_control_state_access_scoped(self):
        self.bad(lambda e: e["controls"].update(state_access_scoped=False))

    def test_control_state_audit_enabled(self):
        self.bad(lambda e: e["controls"].update(state_audit_enabled=False))

    def test_control_kms_key_recoverable(self):
        self.bad(lambda e: e["controls"].update(kms_key_recoverable=False))

    def test_control_secrets_manager_used(self):
        self.bad(lambda e: e["controls"].update(secrets_manager_used=False))

    def test_control_no_plaintext_secrets(self):
        self.bad(lambda e: e["controls"].update(no_plaintext_secrets=False))

    def test_control_secret_rotation_tested(self):
        self.bad(lambda e: e["controls"].update(secret_rotation_tested=False))

    def test_control_kubernetes_rbac_scoped(self):
        self.bad(lambda e: e["controls"].update(kubernetes_rbac_scoped=False))

    def test_control_gitops_controller_scoped(self):
        self.bad(lambda e: e["controls"].update(gitops_controller_scoped=False))

    def test_control_policy_enforced(self):
        self.bad(lambda e: e["controls"].update(policy_enforced=False))

    def test_control_security_approved(self):
        self.bad(lambda e: e["controls"].update(security_approved=False))

    def test_control_sre_approved(self):
        self.bad(lambda e: e["controls"].update(sre_approved=False))

    def test_control_dbre_approved(self):
        self.bad(lambda e: e["controls"].update(dbre_approved=False))

    def test_control_backup_isolated(self):
        self.bad(lambda e: e["controls"].update(backup_isolated=False))

    def test_control_restore_rehearsed(self):
        self.bad(lambda e: e["controls"].update(restore_rehearsed=False))

    def test_control_audit_immutable(self):
        self.bad(lambda e: e["controls"].update(audit_immutable=False))


if __name__ == "__main__":
    unittest.main()
