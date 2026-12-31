import copy, json, unittest
from pathlib import Path
from capstone_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/safe.json").read_text())
POLICY = json.loads((ROOT / "policy.json").read_text())


class GateTests(unittest.TestCase):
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

    def test_policy_targets(self):
        p = copy.deepcopy(POLICY)
        p["targets"] = {}
        self.assertTrue(validate(SAFE, p))

    def test_policy_controls(self):
        p = copy.deepcopy(POLICY)
        p["required_controls"] = []
        self.assertTrue(validate(SAFE, p))

    def test_policy_exact(self):
        p = copy.deepcopy(POLICY)
        p["require_exact_controls"] = False
        self.assertTrue(validate(SAFE, p))

    def test_policy_tools(self):
        p = copy.deepcopy(POLICY)
        p["allowed_tools"] = []
        self.assertTrue(validate(SAFE, p))

    def test_schema(self):
        self.bad(lambda e: e.update(schema_version=2))

    def test_tools(self):
        self.bad(lambda e: e.update(tools=[]))

    def test_owner(self):
        self.bad(lambda e: e.update(owner=""))

    def test_ticket(self):
        self.bad(lambda e: e.update(ticket="APPROVED"))

    def test_commit(self):
        self.bad(lambda e: e.update(source_commit=""))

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

    def test_target_ansible_inventory(self):
        self.bad(lambda e: e.update(ansible_inventory="production"))

    def test_target_pulumi_stack(self):
        self.bad(lambda e: e.update(pulumi_stack="production"))

    def test_target_terraform_workspace(self):
        self.bad(lambda e: e.update(terraform_workspace="production"))

    def test_target_gitops_branch(self):
        self.bad(lambda e: e.update(gitops_branch="production"))

    def test_control_source_signed(self):
        self.bad(lambda e: e["controls"].update(source_signed=False))

    def test_control_codeowners_reviewed(self):
        self.bad(lambda e: e["controls"].update(codeowners_reviewed=False))

    def test_control_toolchain_pinned(self):
        self.bad(lambda e: e["controls"].update(toolchain_pinned=False))

    def test_control_sbom_reviewed(self):
        self.bad(lambda e: e["controls"].update(sbom_reviewed=False))

    def test_control_oidc_scoped(self):
        self.bad(lambda e: e["controls"].update(oidc_scoped=False))

    def test_control_least_privilege(self):
        self.bad(lambda e: e["controls"].update(least_privilege=False))

    def test_control_targets_verified(self):
        self.bad(lambda e: e["controls"].update(targets_verified=False))

    def test_control_backend_encrypted(self):
        self.bad(lambda e: e["controls"].update(backend_encrypted=False))

    def test_control_backend_versioned(self):
        self.bad(lambda e: e["controls"].update(backend_versioned=False))

    def test_control_state_lock_verified(self):
        self.bad(lambda e: e["controls"].update(state_lock_verified=False))

    def test_control_preview_reviewed(self):
        self.bad(lambda e: e["controls"].update(preview_reviewed=False))

    def test_control_artifact_digest_verified(self):
        self.bad(lambda e: e["controls"].update(artifact_digest_verified=False))

    def test_control_policy_enforced(self):
        self.bad(lambda e: e["controls"].update(policy_enforced=False))

    def test_control_no_destroy(self):
        self.bad(lambda e: e["controls"].update(no_destroy=False))

    def test_control_no_stateful_replacement(self):
        self.bad(lambda e: e["controls"].update(no_stateful_replacement=False))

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

    def test_control_rpo_rto_defined(self):
        self.bad(lambda e: e["controls"].update(rpo_rto_defined=False))

    def test_control_quorum_reviewed(self):
        self.bad(lambda e: e["controls"].update(quorum_reviewed=False))

    def test_control_fencing_reviewed(self):
        self.bad(lambda e: e["controls"].update(fencing_reviewed=False))

    def test_control_gitops_ownership_verified(self):
        self.bad(lambda e: e["controls"].update(gitops_ownership_verified=False))

    def test_control_canary_approved(self):
        self.bad(lambda e: e["controls"].update(canary_approved=False))

    def test_control_slo_healthy(self):
        self.bad(lambda e: e["controls"].update(slo_healthy=False))

    def test_control_audit_immutable(self):
        self.bad(lambda e: e["controls"].update(audit_immutable=False))

    def test_control_finops_reviewed(self):
        self.bad(lambda e: e["controls"].update(finops_reviewed=False))

    def test_non_bool(self):
        self.bad(lambda e: e["controls"].update(sre_approved=1))

    def test_duplicate(self):
        from capstone_gate import read

        with self.assertRaises(ValueError):
            read('{"a":0,"a":1}')

    def test_constant(self):
        from capstone_gate import read

        with self.assertRaises(ValueError):
            read('{"a":NaN}')

    def test_bool_version(self):
        self.bad(lambda e: e.update(schema_version=True))

    def test_unknown(self):
        self.bad(lambda e: e.update(skip=True))

    def test_changed_commit(self):
        self.bad(lambda e: e.update(source_commit="1" * 40))

    def test_wrong_digest(self):
        self.bad(lambda e: e.update(artifact_digest="sha256:" + "f" * 64))

    def test_missing_release(self):
        self.assertTrue(validate(SAFE, POLICY, ROOT / "absent"))

    def test_added_scopes(self):
        for k in (
            "aws_region",
            "azure_tenant",
            "azure_region",
            "gcp_region",
            "namespace",
            "opentofu_workspace",
        ):
            self.bad(lambda e: e.pop(k))

    def test_substitution(self):
        import tempfile, hashlib

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.json"
            for patch in (
                dict(prune=True),
                dict(changes=["delete"]),
                dict(writers={"api-image": ["flux", "argocd"]}),
                dict(tools=[]),
            ):
                data = json.loads((ROOT / "fixtures/release.json").read_bytes())
                path.write_text(json.dumps(dict(data, **patch)))
                forged = dict(
                    SAFE,
                    artifact_digest="sha256:"
                    + hashlib.sha256(path.read_bytes()).hexdigest(),
                )
                self.assertEqual(validate(forged, POLICY, path), ["unreviewed release"])


if __name__ == "__main__":
    unittest.main()
