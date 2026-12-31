import copy, json, unittest
from pathlib import Path
from readiness_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/safe.json").read_text())
POLICY = json.loads((ROOT / "policy.json").read_text())


class ReadinessTests(unittest.TestCase):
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

    def test_schema(self):
        self.bad(lambda e: e.update(schema_version=2))

    def test_ticket(self):
        self.bad(lambda e: e.update(ticket="APPROVED"))

    def test_digest(self):
        self.bad(lambda e: e.update(artifact_digest="latest"))

    def test_missing_controls(self):
        self.bad(lambda e: e.pop("controls"))

    def test_extra_control(self):
        self.bad(lambda e: e["controls"].update(bypass=True))

    def test_target_environment(self):
        self.bad(lambda e: e.update(environment="production"))

    def test_target_aws_account(self):
        self.bad(lambda e: e.update(aws_account="production"))

    def test_target_azure_subscription(self):
        self.bad(lambda e: e.update(azure_subscription="production"))

    def test_target_gcp_project(self):
        self.bad(lambda e: e.update(gcp_project="production"))

    def test_target_kube_context(self):
        self.bad(lambda e: e.update(kube_context="production"))

    def test_target_repository(self):
        self.bad(lambda e: e.update(repository="production"))

    def test_target_source_commit(self):
        self.bad(lambda e: e.update(source_commit="production"))

    def test_target_oidc_subject(self):
        self.bad(lambda e: e.update(oidc_subject="production"))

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

    def test_control_short_lived_identity(self):
        self.bad(lambda e: e["controls"].update(short_lived_identity=False))

    def test_control_no_static_cloud_keys(self):
        self.bad(lambda e: e["controls"].update(no_static_cloud_keys=False))

    def test_control_aws_iam_scoped(self):
        self.bad(lambda e: e["controls"].update(aws_iam_scoped=False))

    def test_control_azure_rbac_scoped(self):
        self.bad(lambda e: e["controls"].update(azure_rbac_scoped=False))

    def test_control_gcp_wif_scoped(self):
        self.bad(lambda e: e["controls"].update(gcp_wif_scoped=False))

    def test_control_cloud_org_guardrails(self):
        self.bad(lambda e: e["controls"].update(cloud_org_guardrails=False))

    def test_control_k8s_namespace_rbac(self):
        self.bad(lambda e: e["controls"].update(k8s_namespace_rbac=False))

    def test_control_k8s_admission_enforced(self):
        self.bad(lambda e: e["controls"].update(k8s_admission_enforced=False))

    def test_control_gitops_controller_scoped(self):
        self.bad(lambda e: e["controls"].update(gitops_controller_scoped=False))

    def test_control_network_policy_enforced(self):
        self.bad(lambda e: e["controls"].update(network_policy_enforced=False))

    def test_control_secrets_manager_used(self):
        self.bad(lambda e: e["controls"].update(secrets_manager_used=False))

    def test_control_no_exposed_secrets(self):
        self.bad(lambda e: e["controls"].update(no_exposed_secrets=False))

    def test_control_scanner_database_fresh(self):
        self.bad(lambda e: e["controls"].update(scanner_database_fresh=False))

    def test_control_iac_scan_passed(self):
        self.bad(lambda e: e["controls"].update(iac_scan_passed=False))

    def test_control_dependency_scan_passed(self):
        self.bad(lambda e: e["controls"].update(dependency_scan_passed=False))

    def test_control_sbom_verified(self):
        self.bad(lambda e: e["controls"].update(sbom_verified=False))

    def test_control_provenance_verified(self):
        self.bad(lambda e: e["controls"].update(provenance_verified=False))

    def test_control_artifact_digest_verified(self):
        self.bad(lambda e: e["controls"].update(artifact_digest_verified=False))

    def test_control_provider_lockfile_verified(self):
        self.bad(lambda e: e["controls"].update(provider_lockfile_verified=False))

    def test_control_opa_policy_enforced(self):
        self.bad(lambda e: e["controls"].update(opa_policy_enforced=False))

    def test_control_sentinel_policy_verified(self):
        self.bad(lambda e: e["controls"].update(sentinel_policy_verified=False))

    def test_control_state_encrypted(self):
        self.bad(lambda e: e["controls"].update(state_encrypted=False))

    def test_control_state_versioned(self):
        self.bad(lambda e: e["controls"].update(state_versioned=False))

    def test_control_state_locked(self):
        self.bad(lambda e: e["controls"].update(state_locked=False))

    def test_control_state_access_scoped(self):
        self.bad(lambda e: e["controls"].update(state_access_scoped=False))

    def test_control_kms_recovery_verified(self):
        self.bad(lambda e: e["controls"].update(kms_recovery_verified=False))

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

    def test_control_slo_healthy(self):
        self.bad(lambda e: e["controls"].update(slo_healthy=False))

    def test_control_audit_immutable(self):
        self.bad(lambda e: e["controls"].update(audit_immutable=False))

    def test_control_exception_expiry_verified(self):
        self.bad(lambda e: e["controls"].update(exception_expiry_verified=False))

    def test_critical_findings(self):
        self.bad(lambda e: e.update(critical_findings=1))

    def test_exposed_secrets(self):
        self.bad(lambda e: e.update(exposed_secrets=1))

    def test_destroy_count(self):
        self.bad(lambda e: e.update(destroy_count=1))

    def test_replace_count(self):
        self.bad(lambda e: e.update(replace_count=1))

    def test_measured_rpo_minutes(self):
        self.bad(lambda e: e.update(measured_rpo_minutes=1000))

    def test_measured_rto_minutes(self):
        self.bad(lambda e: e.update(measured_rto_minutes=1000))

    def test_policy_max_critical_findings(self):
        p = copy.deepcopy(POLICY)
        p["max_critical_findings"] = 999
        self.assertTrue(validate(SAFE, p))

    def test_policy_max_exposed_secrets(self):
        p = copy.deepcopy(POLICY)
        p["max_exposed_secrets"] = 999
        self.assertTrue(validate(SAFE, p))

    def test_policy_max_destroy(self):
        p = copy.deepcopy(POLICY)
        p["max_destroy"] = 999
        self.assertTrue(validate(SAFE, p))

    def test_policy_max_replace(self):
        p = copy.deepcopy(POLICY)
        p["max_replace"] = 999
        self.assertTrue(validate(SAFE, p))

    def test_policy_max_rpo_minutes(self):
        p = copy.deepcopy(POLICY)
        p["max_rpo_minutes"] = 999
        self.assertTrue(validate(SAFE, p))

    def test_policy_max_rto_minutes(self):
        p = copy.deepcopy(POLICY)
        p["max_rto_minutes"] = 999
        self.assertTrue(validate(SAFE, p))


if __name__ == "__main__":
    unittest.main()
