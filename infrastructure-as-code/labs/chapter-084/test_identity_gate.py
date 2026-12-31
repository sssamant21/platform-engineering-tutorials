import copy, json, unittest
from pathlib import Path
from identity_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/safe.json").read_text())
POLICY = json.loads((ROOT / "policy.json").read_text())


class IdentityGateTests(unittest.TestCase):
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

    def test_target_oidc_issuer(self):
        self.bad(lambda e: e.update(oidc_issuer="production"))

    def test_target_oidc_audience(self):
        self.bad(lambda e: e.update(oidc_audience="production"))

    def test_target_oidc_subject(self):
        self.bad(lambda e: e.update(oidc_subject="production"))

    def test_control_signed_source(self):
        self.bad(lambda e: e["controls"].update(signed_source=False))

    def test_control_protected_branch(self):
        self.bad(lambda e: e["controls"].update(protected_branch=False))

    def test_control_exact_oidc_issuer(self):
        self.bad(lambda e: e["controls"].update(exact_oidc_issuer=False))

    def test_control_exact_oidc_audience(self):
        self.bad(lambda e: e["controls"].update(exact_oidc_audience=False))

    def test_control_exact_oidc_subject(self):
        self.bad(lambda e: e["controls"].update(exact_oidc_subject=False))

    def test_control_short_lived_identity(self):
        self.bad(lambda e: e["controls"].update(short_lived_identity=False))

    def test_control_no_static_cloud_keys(self):
        self.bad(lambda e: e["controls"].update(no_static_cloud_keys=False))

    def test_control_aws_iam_least_privilege(self):
        self.bad(lambda e: e["controls"].update(aws_iam_least_privilege=False))

    def test_control_aws_passrole_scoped(self):
        self.bad(lambda e: e["controls"].update(aws_passrole_scoped=False))

    def test_control_aws_permission_boundary(self):
        self.bad(lambda e: e["controls"].update(aws_permission_boundary=False))

    def test_control_aws_scp_enforced(self):
        self.bad(lambda e: e["controls"].update(aws_scp_enforced=False))

    def test_control_azure_rbac_scoped(self):
        self.bad(lambda e: e["controls"].update(azure_rbac_scoped=False))

    def test_control_azure_federation_scoped(self):
        self.bad(lambda e: e["controls"].update(azure_federation_scoped=False))

    def test_control_gcp_wif_scoped(self):
        self.bad(lambda e: e["controls"].update(gcp_wif_scoped=False))

    def test_control_gcp_no_service_account_keys(self):
        self.bad(lambda e: e["controls"].update(gcp_no_service_account_keys=False))

    def test_control_state_encrypted(self):
        self.bad(lambda e: e["controls"].update(state_encrypted=False))

    def test_control_state_access_scoped(self):
        self.bad(lambda e: e["controls"].update(state_access_scoped=False))

    def test_control_kms_access_scoped(self):
        self.bad(lambda e: e["controls"].update(kms_access_scoped=False))

    def test_control_secrets_manager_used(self):
        self.bad(lambda e: e["controls"].update(secrets_manager_used=False))

    def test_control_kubernetes_namespace_rbac(self):
        self.bad(lambda e: e["controls"].update(kubernetes_namespace_rbac=False))

    def test_control_kubernetes_no_cluster_admin(self):
        self.bad(lambda e: e["controls"].update(kubernetes_no_cluster_admin=False))

    def test_control_kubernetes_admission_enforced(self):
        self.bad(lambda e: e["controls"].update(kubernetes_admission_enforced=False))

    def test_control_kubernetes_network_policy(self):
        self.bad(lambda e: e["controls"].update(kubernetes_network_policy=False))

    def test_control_kubernetes_no_privileged_pods(self):
        self.bad(lambda e: e["controls"].update(kubernetes_no_privileged_pods=False))

    def test_control_gitops_controller_scoped(self):
        self.bad(lambda e: e["controls"].update(gitops_controller_scoped=False))

    def test_control_ansible_become_scoped(self):
        self.bad(lambda e: e["controls"].update(ansible_become_scoped=False))

    def test_control_dbre_approved(self):
        self.bad(lambda e: e["controls"].update(dbre_approved=False))

    def test_control_backup_verified(self):
        self.bad(lambda e: e["controls"].update(backup_verified=False))

    def test_control_restore_rehearsed(self):
        self.bad(lambda e: e["controls"].update(restore_rehearsed=False))

    def test_control_slo_healthy(self):
        self.bad(lambda e: e["controls"].update(slo_healthy=False))

    def test_control_audit_immutable(self):
        self.bad(lambda e: e["controls"].update(audit_immutable=False))

    def test_control_break_glass_timeboxed(self):
        self.bad(lambda e: e["controls"].update(break_glass_timeboxed=False))


if __name__ == "__main__":
    unittest.main()
