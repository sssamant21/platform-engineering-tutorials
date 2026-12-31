import copy, json, unittest
from pathlib import Path
from security_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/safe.json").read_text())
POLICY = json.loads((ROOT / "policy.json").read_text())


class SecurityTests(unittest.TestCase):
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

    def test_policy_schema(self):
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

    def test_policy_critical(self):
        p = copy.deepcopy(POLICY)
        p["max_critical_findings"] = 1
        self.assertTrue(validate(SAFE, p))

    def test_policy_secrets(self):
        p = copy.deepcopy(POLICY)
        p["max_exposed_secrets"] = 1
        self.assertTrue(validate(SAFE, p))

    def test_schema(self):
        self.bad(lambda e: e.update(schema_version=2))

    def test_ticket(self):
        self.bad(lambda e: e.update(ticket="APPROVED"))

    def test_digest(self):
        self.bad(lambda e: e.update(artifact_digest="latest"))

    def test_critical(self):
        self.bad(lambda e: e.update(critical_findings=1))

    def test_exposed(self):
        self.bad(lambda e: e.update(exposed_secrets=1))

    def test_missing_controls(self):
        self.bad(lambda e: e.pop("controls"))

    def test_extra_control(self):
        self.bad(lambda e: e["controls"].update(bypass=True))

    def test_target_environment(self):
        self.bad(lambda e: e.update(environment="production"))

    def test_target_repository(self):
        self.bad(lambda e: e.update(repository="production"))

    def test_target_branch(self):
        self.bad(lambda e: e.update(branch="production"))

    def test_target_cloud_account(self):
        self.bad(lambda e: e.update(cloud_account="production"))

    def test_target_kube_context(self):
        self.bad(lambda e: e.update(kube_context="production"))

    def test_target_scanner_policy_version(self):
        self.bad(lambda e: e.update(scanner_policy_version="production"))

    def test_control_source_signed(self):
        self.bad(lambda e: e["controls"].update(source_signed=False))

    def test_control_protected_branch(self):
        self.bad(lambda e: e["controls"].update(protected_branch=False))

    def test_control_scanner_version_pinned(self):
        self.bad(lambda e: e["controls"].update(scanner_version_pinned=False))

    def test_control_scanner_database_fresh(self):
        self.bad(lambda e: e["controls"].update(scanner_database_fresh=False))

    def test_control_iac_scan_passed(self):
        self.bad(lambda e: e["controls"].update(iac_scan_passed=False))

    def test_control_secrets_scan_passed(self):
        self.bad(lambda e: e["controls"].update(secrets_scan_passed=False))

    def test_control_dependency_scan_passed(self):
        self.bad(lambda e: e["controls"].update(dependency_scan_passed=False))

    def test_control_container_scan_passed(self):
        self.bad(lambda e: e["controls"].update(container_scan_passed=False))

    def test_control_sbom_generated(self):
        self.bad(lambda e: e["controls"].update(sbom_generated=False))

    def test_control_sbom_reviewed(self):
        self.bad(lambda e: e["controls"].update(sbom_reviewed=False))

    def test_control_provenance_verified(self):
        self.bad(lambda e: e["controls"].update(provenance_verified=False))

    def test_control_builder_identity_trusted(self):
        self.bad(lambda e: e["controls"].update(builder_identity_trusted=False))

    def test_control_artifact_digest_verified(self):
        self.bad(lambda e: e["controls"].update(artifact_digest_verified=False))

    def test_control_provider_lockfile_verified(self):
        self.bad(lambda e: e["controls"].update(provider_lockfile_verified=False))

    def test_control_no_critical_vulnerabilities(self):
        self.bad(lambda e: e["controls"].update(no_critical_vulnerabilities=False))

    def test_control_no_exposed_secrets(self):
        self.bad(lambda e: e["controls"].update(no_exposed_secrets=False))

    def test_control_exceptions_reviewed(self):
        self.bad(lambda e: e["controls"].update(exceptions_reviewed=False))

    def test_control_exceptions_not_expired(self):
        self.bad(lambda e: e["controls"].update(exceptions_not_expired=False))

    def test_control_state_encrypted(self):
        self.bad(lambda e: e["controls"].update(state_encrypted=False))

    def test_control_state_access_scoped(self):
        self.bad(lambda e: e["controls"].update(state_access_scoped=False))

    def test_control_cloud_runtime_inventory(self):
        self.bad(lambda e: e["controls"].update(cloud_runtime_inventory=False))

    def test_control_drift_detection_enabled(self):
        self.bad(lambda e: e["controls"].update(drift_detection_enabled=False))

    def test_control_gitops_integrity(self):
        self.bad(lambda e: e["controls"].update(gitops_integrity=False))

    def test_control_oidc_scoped(self):
        self.bad(lambda e: e["controls"].update(oidc_scoped=False))

    def test_control_security_approved(self):
        self.bad(lambda e: e["controls"].update(security_approved=False))

    def test_control_sre_approved(self):
        self.bad(lambda e: e["controls"].update(sre_approved=False))

    def test_control_dbre_approved(self):
        self.bad(lambda e: e["controls"].update(dbre_approved=False))

    def test_control_backup_verified(self):
        self.bad(lambda e: e["controls"].update(backup_verified=False))

    def test_control_restore_rehearsed(self):
        self.bad(lambda e: e["controls"].update(restore_rehearsed=False))

    def test_control_slo_healthy(self):
        self.bad(lambda e: e["controls"].update(slo_healthy=False))

    def test_control_audit_retained(self):
        self.bad(lambda e: e["controls"].update(audit_retained=False))


if __name__ == "__main__":
    unittest.main()
