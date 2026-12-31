import copy, json, unittest
from pathlib import Path
from security_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/security-safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/security-unsafe.json").read_text())
PLAN = json.loads((ROOT / "fixtures/plan-safe.json").read_text())
DESTRUCTIVE = json.loads((ROOT / "fixtures/plan-destructive.json").read_text())
POLICY = json.loads((ROOT / "security-policy.json").read_text())



# Independent fixtures for the local first-create path.
KNOWN = {'terraform_data.iam_contract': {'iam_deny_reviewed': True,
                                 'labels': {'environment': 'dev',
                                            'managed-by': 'terraform',
                                            'owner': 'security-sre'},
                                 'least_privilege': True,
                                 'org_policy_reviewed': True,
                                 'primitive_roles_used': False,
                                 'project_id': 'sample-iac-dev-048',
                                 'project_number': '111111111111',
                                 'region': 'us-central1'},
 'terraform_data.kms_secrets_contract': {'kms_enabled': True,
                                         'kms_recovery_tested': True,
                                         'kms_rotation_reviewed': True,
                                         'secret_metadata_only': True,
                                         'secret_payload_in_state': False},
 'terraform_data.operations_contract': {'audit_logs_enabled': True,
                                        'change_ticket': 'CHG-GCP-SEC-DEV',
                                        'dbre_approved': True,
                                        'gcs_state_private': True,
                                        'gcs_state_versioned': True,
                                        'security_approved': True},
 'terraform_data.wif_contract': {'impersonation_scoped': True,
                                 'oidc_trust_reviewed': True,
                                 'static_service_account_keys': False,
                                 'wif_enabled': True}}
DEFERRED = {'terraform_data.iam_contract': {},
 'terraform_data.kms_secrets_contract': {'wif_id': True},
 'terraform_data.operations_contract': {'security_id': True},
 'terraform_data.wif_contract': {'iam_id': True}}


def set_create_fields(row):
    address = row["address"]
    row["name"] = address.split(".")[1]
    row["provider_name"] = "terraform.io/builtin/terraform"
    row["change"] = {
        "actions": ["create"],
        "after": {"input": copy.deepcopy(KNOWN[address])},
        "after_unknown": {"id": True, "output": True, "input": copy.deepcopy(DEFERRED[address])},
    }


class InitialPlanTests(unittest.TestCase):
    def setUp(self):
        from security_gate import DEV, plan_errors

        self.check = plan_errors
        self.plan = copy.deepcopy(PLAN)
        self.plan["variables"] = {k: {"value": v} for k, v in DEV.items()}
        for row in self.plan["resource_changes"]:
            set_create_fields(row)
        self.row = self.plan["resource_changes"][0]
        self.assertEqual(self.check(self.plan, True), [])

    def test_mismatched_name(self):
        self.row["name"] = "different"
        self.assertTrue(self.check(self.plan, True))

    def test_unexpected_instance_key(self):
        self.row["index"] = 1
        self.assertTrue(self.check(self.plan, True))

    def test_unexpected_module(self):
        self.row["module_address"] = "module.unreviewed"
        self.assertTrue(self.check(self.plan, True))

    def test_hidden_trigger(self):
        self.row["change"]["after"]["triggers_replace"] = ["unexpected"]
        self.assertTrue(self.check(self.plan, True))

    def test_unresolved_control(self):
        field = next(iter(self.row["change"]["after"]["input"]))
        self.row["change"]["after_unknown"]["input"][field] = True
        self.assertTrue(self.check(self.plan, True))

    def test_generated_import(self):
        self.row["change"]["generated_config"] = "unexpected"
        self.assertTrue(self.check(self.plan, True))

    def test_missing_dependency(self):
        row = next(x for x in self.plan["resource_changes"] if DEFERRED[x["address"]])
        row["change"]["after_unknown"]["input"] = {}
        self.assertTrue(self.check(self.plan, True))

    def test_mismatched_input(self):
        self.row["change"]["after"]["input"].clear()
        self.assertTrue(self.check(self.plan, True))


class SecurityGateTests(unittest.TestCase):
    def bad(self, fn):
        m = copy.deepcopy(SAFE)
        fn(m)
        self.assertTrue(validate(m, PLAN, POLICY))

    def bad_plan(self, fn):
        p = copy.deepcopy(PLAN)
        fn(p)
        self.assertTrue(validate(SAFE, p, POLICY))

    def test_safe(self):
        self.assertEqual(validate(SAFE, PLAN, POLICY), [])

    def test_unsafe(self):
        self.assertTrue(validate(UNSAFE, DESTRUCTIVE, POLICY))

    def test_destructive(self):
        self.assertTrue(validate(SAFE, DESTRUCTIVE, POLICY))

    def test_environment(self):
        self.bad(lambda m: m.update(environment="invalid"))

    def test_project_id(self):
        self.bad(lambda m: m.update(project_id="INVALID"))

    def test_project_number(self):
        self.bad(lambda m: m.update(project_number="invalid"))

    def test_region(self):
        self.bad(lambda m: m.update(region="europe-west1"))

    def test_owner(self):
        self.bad(lambda m: m.update(owner=""))

    def test_ticket(self):
        self.bad(lambda m: m.update(change_ticket=""))

    def test_state_namespace(self):
        self.bad(lambda m: m.update(state_namespace="iac-dev"))

    def test_iam_least_privilege(self):
        self.bad(lambda m: m["iam"].update(least_privilege=False))

    def test_iam_iam_deny_reviewed(self):
        self.bad(lambda m: m["iam"].update(iam_deny_reviewed=False))

    def test_iam_org_policy_reviewed(self):
        self.bad(lambda m: m["iam"].update(org_policy_reviewed=False))

    def test_iam_break_glass_tested(self):
        self.bad(lambda m: m["iam"].update(break_glass_tested=False))

    def test_iam_service_agent_access_reviewed(self):
        self.bad(lambda m: m["iam"].update(service_agent_access_reviewed=False))

    def test_no_iam(self):
        self.bad(lambda m: m.pop("iam"))

    def test_identity_wif_enabled(self):
        self.bad(lambda m: m["identity"].update(wif_enabled=False))

    def test_identity_impersonation_scoped(self):
        self.bad(lambda m: m["identity"].update(impersonation_scoped=False))

    def test_identity_gke_workload_identity_reviewed(self):
        self.bad(lambda m: m["identity"].update(gke_workload_identity_reviewed=False))

    def test_no_identity(self):
        self.bad(lambda m: m.pop("identity"))

    def test_kms_enabled(self):
        self.bad(lambda m: m["kms"].update(enabled=False))

    def test_kms_rotation_reviewed(self):
        self.bad(lambda m: m["kms"].update(rotation_reviewed=False))

    def test_kms_recovery_tested(self):
        self.bad(lambda m: m["kms"].update(recovery_tested=False))

    def test_kms_service_agent_grants_reviewed(self):
        self.bad(lambda m: m["kms"].update(service_agent_grants_reviewed=False))

    def test_no_kms(self):
        self.bad(lambda m: m.pop("kms"))

    def test_secrets_metadata_only(self):
        self.bad(lambda m: m["secrets"].update(metadata_only=False))

    def test_secrets_rotation_owner_assigned(self):
        self.bad(lambda m: m["secrets"].update(rotation_owner_assigned=False))

    def test_secrets_secret_accessor_least_privilege(self):
        self.bad(lambda m: m["secrets"].update(secret_accessor_least_privilege=False))

    def test_secrets_version_recovery_tested(self):
        self.bad(lambda m: m["secrets"].update(version_recovery_tested=False))

    def test_no_secrets(self):
        self.bad(lambda m: m.pop("secrets"))

    def test_state_private(self):
        self.bad(lambda m: m["state"].update(private=False))

    def test_state_public_access_prevention(self):
        self.bad(lambda m: m["state"].update(public_access_prevention=False))

    def test_state_versioned(self):
        self.bad(lambda m: m["state"].update(versioned=False))

    def test_state_encrypted(self):
        self.bad(lambda m: m["state"].update(encrypted=False))

    def test_state_locking(self):
        self.bad(lambda m: m["state"].update(locking=False))

    def test_state_environment_isolated(self):
        self.bad(lambda m: m["state"].update(environment_isolated=False))

    def test_no_state(self):
        self.bad(lambda m: m.pop("state"))

    def test_audit_logs_enabled(self):
        self.bad(lambda m: m["audit"].update(logs_enabled=False))

    def test_audit_security_monitoring_enabled(self):
        self.bad(lambda m: m["audit"].update(security_monitoring_enabled=False))

    def test_audit_security_approved(self):
        self.bad(lambda m: m["audit"].update(security_approved=False))

    def test_audit_dbre_approved(self):
        self.bad(lambda m: m["audit"].update(dbre_approved=False))

    def test_audit_change_approved(self):
        self.bad(lambda m: m["audit"].update(change_approved=False))

    def test_no_audit(self):
        self.bad(lambda m: m.pop("audit"))

    def test_primitive_role(self):
        self.bad(lambda m: m["iam"].update(primitive_roles_used=True))

    def test_static_key(self):
        self.bad(lambda m: m["identity"].update(static_service_account_keys=True))

    def test_key_destruction(self):
        self.bad(lambda m: m["kms"].update(key_version_destruction_approved=True))

    def test_secret_in_state(self):
        self.bad(lambda m: m["secrets"].update(payload_in_state=True))

    def test_oidc_issuer(self):
        self.bad(lambda m: m["identity"].update(oidc_issuer="https://evil.example"))

    def test_oidc_audience(self):
        self.bad(lambda m: m["identity"].update(oidc_audience="wrong"))

    def test_oidc_subject(self):
        self.bad(lambda m: m["identity"].update(oidc_subject="repo:*"))

    def test_environment_label(self):
        self.bad(lambda m: m["labels"].update(environment="dev"))

    def test_owner_label(self):
        self.bad(lambda m: m["labels"].update(owner=""))

    def test_managedby_label(self):
        self.bad(lambda m: m["labels"].update(**{"managed-by": "manual"}))

    def test_no_labels(self):
        self.bad(lambda m: m.pop("labels"))

    def test_delete(self):
        self.bad_plan(
            lambda p: p["resource_changes"][0]["change"].update(actions=["delete"])
        )

    def test_replace(self):
        self.bad_plan(
            lambda p: p["resource_changes"][0]["change"].update(
                actions=["create", "delete"]
            )
        )

    def test_invalid_action(self):
        self.bad_plan(
            lambda p: p["resource_changes"][0]["change"].update(actions=["destroy"])
        )

    def test_unapproved_type(self):
        self.bad_plan(
            lambda p: p["resource_changes"][0].update(type="google_kms_crypto_key")
        )

    def test_missing_plan(self):
        self.assertTrue(validate(SAFE, {}, POLICY))

    def test_invalid_manifest(self):
        self.assertTrue(validate([], PLAN, POLICY))

    def test_fail_open_policy(self):
        p = copy.deepcopy(POLICY)
        p["deny_destructive_actions"] = False
        self.assertTrue(validate(SAFE, PLAN, p))

    def test_noop_allowed(self):
        p = copy.deepcopy(PLAN)
        p["resource_changes"][0]["change"]["actions"] = ["no-op"]
        self.assertEqual(validate(SAFE, p, POLICY), [])

    def test_other_repo(self):
        self.bad(
            lambda m: m["identity"].update(
                oidc_subject="repo:other/infra:environment:prod"
            )
        )

    def test_invalid_environment(self):
        self.bad(lambda m: m.update(environment="["))

    def test_secret_field(self):
        self.bad(lambda m: m["identity"].update(client_secret="dummy"))

    def test_modified_policy(self):
        for k, v in (
            ("require_wif", 1),
            ("repository_id", "99"),
            ("allowed_regions", ["eastus2", "arbitrary"]),
        ):
            self.assertTrue(validate(SAFE, PLAN, dict(POLICY, **{k: v})))

    def test_empty(self):
        self.bad_plan(lambda p: p.update(resource_changes=[]))

    def test_duplicate(self):
        self.bad_plan(
            lambda p: p["resource_changes"].__setitem__(1, p["resource_changes"][0])
        )

    def test_actions(self):
        for a in (["delete", "create"], ["read"], ["forget"], ["no-op", "update"]):
            self.bad_plan(
                lambda p: p["resource_changes"][0]["change"].update(actions=a)
            )

    def test_status(self):
        for k, v in (
            ("complete", False),
            ("errored", True),
            ("applyable", False),
            ("deferred_changes", [{}]),
            ("format_version", "2.0"),
        ):
            self.bad_plan(lambda p: p.update({k: v}))

    def test_json(self):
        from security_gate import unique

        with self.assertRaises(ValueError):
            json.loads('{"a":1,"a":2}', object_pairs_hook=unique)

    def test_dev(self):
        from security_gate import DEV, plan_errors

        p = copy.deepcopy(PLAN)
        p["variables"] = {k: {"value": v} for k, v in DEV.items()}
        for item in p["resource_changes"]:
            item["change"]["actions"] = ["create"]
            set_create_fields(item)
        self.assertEqual(plan_errors(p, True), [])
        for k, v in (
            ("project_id", SAFE["project_id"]),
            ("gcs_state_private", 1),
            ("static_service_account_keys", True),
        ):
            q = copy.deepcopy(p)
            q["variables"][k]["value"] = v
            self.assertTrue(plan_errors(q, True))
        p["resource_changes"][0]["provider_name"] = "foreign"
        self.assertTrue(plan_errors(p, True))

    def test_dev_project_in_prod(self):
        self.bad(
            lambda m: m.update(
                project_id="sample-iac-dev-048",
                state_namespace="iac-prod-sample-iac-dev-048-security",
            )
        )

    def test_wrong_number(self):
        self.bad(lambda m: m.update(project_number="111111111111"))

    def test_wrong_pool(self):
        for k in ("pool_project_number", "repository_id", "repository_owner_id"):
            self.bad(lambda m: m["identity"].update({k: "999999999"}))

    def test_workload_audience(self):
        self.bad(
            lambda m: m["identity"].update(
                oidc_audience=m["identity"]["oidc_audience"].replace(
                    "444444444444", m["project_number"]
                )
            )
        )

    def test_private_key(self):
        self.bad(lambda m: m["identity"].update(private_key="dummy"))

    def test_role(self):
        for role in ("roles/owner", "roles/editor", "roles/secretmanager.admin"):
            self.bad(lambda m: m["iam"].update(role=role))

    def test_binding(self):
        self.bad(lambda m: m["iam"].update(member="allUsers"))
        self.bad(lambda m: m["iam"].update(scope="projects/" + m["project_id"]))

    def test_payload(self):
        self.bad(lambda m: m["secrets"].update(payload="dummy"))
        self.bad(lambda m: m.update(access_token="dummy"))

    def test_version_state(self):
        for state in ("DISABLED", "DESTROY_SCHEDULED", "DESTROYED", None):
            self.bad(lambda m: m["kms"].update(version_state=state))

    def test_destruction_requested(self):
        self.bad(lambda m: m["kms"].update(destruction_requested=True))

    def test_key_region(self):
        self.bad(lambda m: m["kms"].update(key_location="us-west1"))

    def test_rotation_window(self):
        for v in (0, 91, True, 3.5):
            self.bad(lambda m: m["kms"].update(rotation_days=v))

    def test_recovery_delay(self):
        for v in (0, 1, True, 30.0):
            self.bad(lambda m: m["secrets"].update(version_destroy_delay_days=v))

    def test_audit_events(self):
        for k in ("secret_data_access_enabled", "kms_data_access_enabled"):
            self.bad(lambda m: m["audit"].update({k: False}))

    def test_state_destination(self):
        for k, v in (
            ("bucket", "sample-iac-dev-048-state"),
            ("prefix", "security/dev"),
            ("restore_tested", False),
        ):
            self.bad(lambda m: m["state"].update({k: v}))

    def test_data_access(self):
        self.bad(lambda m: m["audit"].update(state_data_access_enabled=False))

    def test_label_syntax(self):
        for k, v in (("Upper", "x"), ("team", "a" * 64), ("team", "bad label")):
            self.bad(lambda m: m["labels"].update({k: v}))


class CliChecks(unittest.TestCase):
    def check(self, case, rc):
        import tempfile, subprocess

        with tempfile.TemporaryDirectory() as tmp:
            cli = Path(tmp) / "gcloud"
            cli.write_text(r"""#!/bin/bash
case "$1 $2" in
"auth list") if [[ $CASE == account ]]; then echo other; else echo test@example.invalid; fi ;;
"config get-value")
 if [[ $3 == project ]]; then
   if [[ $CASE == project ]]; then echo other; else echo sample-iac-dev-048; fi
 elif [[ $CASE == impersonate ]]; then echo other; else echo "(unset)"; fi ;;
"projects describe")
 [[ $CASE != failed ]] || exit 7
 num=111111111111
 status=ACTIVE
 [[ $CASE != number ]] || num=333333333333
 [[ $CASE != deleted ]] || status=DELETE_REQUESTED
 printf '%s\t%s\n' "$num" "$status" ;;
*) exit 9 ;;
esac
""")
            cli.chmod(0o700)
            env = dict(
                PATH=tmp + ":/bin:/usr/bin",
                CASE=case,
                EXPECTED_GCP_ACCOUNT="test@example.invalid",
                EXPECTED_GCP_PROJECT_ID="sample-iac-dev-048",
                EXPECTED_GCP_PROJECT_NUMBER="111111111111",
            )
            r = subprocess.run(
                ["bash", ROOT / "examples/gcp-security-preflight.sh.example"],
                env=env,
                capture_output=True,
            )
            self.assertEqual(r.returncode, rc, r.stderr)

    def test_ok(self):
        self.check("ok", 0)

    def test_account(self):
        self.check("account", 1)

    def test_project(self):
        self.check("project", 1)

    def test_number(self):
        self.check("number", 1)

    def test_impersonation(self):
        self.check("impersonate", 1)

    def test_inactive(self):
        self.check("deleted", 1)

    def test_failed(self):
        self.check("failed", 7)


if __name__ == "__main__":
    unittest.main()
