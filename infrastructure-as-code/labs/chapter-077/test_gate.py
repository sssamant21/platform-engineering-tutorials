import copy, json, unittest
from pathlib import Path
from gate import validate

P = Path(__file__).parent
SAFE = json.loads((P / "fixtures/safe.json").read_text())
POLICY = json.loads((P / "policy.json").read_text())


class GateTests(unittest.TestCase):
    def bad(self, mutator):
        e = copy.deepcopy(SAFE)
        mutator(e)
        self.assertTrue(validate(e, POLICY))

    def test_safe(self):
        self.assertEqual(validate(SAFE, POLICY), [])

    def test_unsafe(self):
        self.assertTrue(
            validate(json.loads((P / "fixtures/unsafe.json").read_text()), POLICY)
        )

    def test_invalid_evidence(self):
        self.assertTrue(validate([], POLICY))

    def test_invalid_policy(self):
        self.assertTrue(validate(SAFE, []))

    def test_bad_policy_schema(self):
        p = copy.deepcopy(POLICY)
        p["schema_version"] = 2
        self.assertTrue(validate(SAFE, p))

    def test_bad_policy_required(self):
        p = copy.deepcopy(POLICY)
        p["required_controls"] = []
        self.assertTrue(validate(SAFE, p))

    def test_bad_policy_duplicate(self):
        p = copy.deepcopy(POLICY)
        p["required_controls"] += p["required_controls"][:1]
        self.assertTrue(validate(SAFE, p))

    def test_bad_policy_flag(self):
        p = copy.deepcopy(POLICY)
        p["require_exact_controls"] = False
        self.assertTrue(validate(SAFE, p))

    def test_missing_ticket(self):
        self.bad(lambda e: e.pop("ticket"))

    def test_bad_ticket(self):
        self.bad(lambda e: e.update(ticket="APPROVED"))

    def test_missing_digest(self):
        self.bad(lambda e: e.pop("plan_sha256"))

    def test_bad_digest(self):
        self.bad(lambda e: e.update(plan_sha256="sha256:abc"))

    def test_extra_control(self):
        self.bad(lambda e: e["controls"].update(bypass=True))

    def test_missing_controls(self):
        self.bad(lambda e: e.pop("controls"))

    def test_schema_mismatch(self):
        self.bad(lambda e: e.update(schema_version=2))

    def test_target_environment(self):
        self.bad(lambda e: e.update(environment="production"))

    def test_target_workspace(self):
        self.bad(lambda e: e.update(workspace="production"))

    def test_target_cloud_account(self):
        self.bad(lambda e: e.update(cloud_account="production"))

    def test_target_backend(self):
        self.bad(lambda e: e.update(backend="production"))

    def test_target_tool(self):
        self.bad(lambda e: e.update(tool="production"))

    def test_target_commit(self):
        self.bad(lambda e: e.update(commit="production"))

    def test_control_signed_source(self):
        self.bad(lambda e: e["controls"].update(signed_source=False))

    def test_control_pinned_toolchain(self):
        self.bad(lambda e: e["controls"].update(pinned_toolchain=False))

    def test_control_oidc_scoped(self):
        self.bad(lambda e: e["controls"].update(oidc_scoped=False))

    def test_control_backend_encrypted(self):
        self.bad(lambda e: e["controls"].update(backend_encrypted=False))

    def test_control_backend_versioned(self):
        self.bad(lambda e: e["controls"].update(backend_versioned=False))

    def test_control_lock_enabled(self):
        self.bad(lambda e: e["controls"].update(lock_enabled=False))

    def test_control_init_readonly(self):
        self.bad(lambda e: e["controls"].update(init_readonly=False))

    def test_control_plan_exitcode_checked(self):
        self.bad(lambda e: e["controls"].update(plan_exitcode_checked=False))

    def test_control_plan_artifact_encrypted(self):
        self.bad(lambda e: e["controls"].update(plan_artifact_encrypted=False))

    def test_control_plan_digest_verified(self):
        self.bad(lambda e: e["controls"].update(plan_digest_verified=False))

    def test_control_commit_binding_verified(self):
        self.bad(lambda e: e["controls"].update(commit_binding_verified=False))

    def test_control_target_binding_verified(self):
        self.bad(lambda e: e["controls"].update(target_binding_verified=False))

    def test_control_policy_approved(self):
        self.bad(lambda e: e["controls"].update(policy_approved=False))

    def test_control_change_approved(self):
        self.bad(lambda e: e["controls"].update(change_approved=False))

    def test_control_separation_of_duties(self):
        self.bad(lambda e: e["controls"].update(separation_of_duties=False))

    def test_control_freshness_verified(self):
        self.bad(lambda e: e["controls"].update(freshness_verified=False))

    def test_control_no_destroy(self):
        self.bad(lambda e: e["controls"].update(no_destroy=False))

    def test_control_no_stateful_replace(self):
        self.bad(lambda e: e["controls"].update(no_stateful_replace=False))

    def test_control_backup_verified(self):
        self.bad(lambda e: e["controls"].update(backup_verified=False))

    def test_control_restore_tested(self):
        self.bad(lambda e: e["controls"].update(restore_tested=False))

    def test_control_dbre_approved(self):
        self.bad(lambda e: e["controls"].update(dbre_approved=False))

    def test_control_canary_healthy(self):
        self.bad(lambda e: e["controls"].update(canary_healthy=False))

    def test_control_slo_healthy(self):
        self.bad(lambda e: e["controls"].update(slo_healthy=False))

    def test_control_audit_recorded(self):
        self.bad(lambda e: e["controls"].update(audit_recorded=False))

    def test_partial_policy(self):
        p = copy.deepcopy(POLICY)
        p["required_controls"].pop()
        e = copy.deepcopy(SAFE)
        del e["controls"]["audit_recorded"]
        self.assertTrue(validate(e, p))

    def test_empty_targets(self):
        self.assertTrue(validate(SAFE, dict(POLICY, expected={})))

    def test_schema_boolean(self):
        self.bad(lambda e: e.update(schema_version=True))

    def test_duplicate(self):
        from gate import parse

        with self.assertRaises(ValueError):
            parse('{"a":1,"a":2}')

    def test_extra_evidence(self):
        self.bad(lambda e: e.update(skip=True))

    def test_valid_shape_wrong_bytes(self):
        self.bad(lambda e: e.update(plan_sha256="sha256:" + "0" * 64))

    def test_substituted_proposal(self):
        import tempfile, hashlib
        from gate import PROPOSAL

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "changed.json"
            doc = json.loads(PROPOSAL.read_bytes())
            doc["actions"] = ["delete"]
            path.write_text(json.dumps(doc))
            forged = dict(
                SAFE,
                plan_sha256="sha256:" + hashlib.sha256(path.read_bytes()).hexdigest(),
            )
            self.assertIn("unexpected proposal", validate(forged, POLICY, path))


if __name__ == "__main__":
    unittest.main()
