import copy, json, unittest
from pathlib import Path
from gcp_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/gcp-safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/gcp-unsafe.json").read_text())
PLAN = json.loads((ROOT / "fixtures/plan-safe.json").read_text())
DESTRUCTIVE = json.loads((ROOT / "fixtures/plan-destructive.json").read_text())
POLICY = json.loads((ROOT / "gcp-policy.json").read_text())



# Independent fixtures for the local first-create path.
KNOWN = {'terraform_data.identity_contract': {'least_privilege_reviewed': True,
                                      'static_service_account_key_used': False,
                                      'wif_enabled': True},
 'terraform_data.operations_contract': {'audit_logs_enabled': True,
                                        'budget_alerts_enabled': True,
                                        'change_ticket': 'CHG-GCP-DEV',
                                        'security_approved': True},
 'terraform_data.project_contract': {'billing_reviewed': True,
                                     'labels': {'environment': 'dev',
                                                'managed-by': 'terraform',
                                                'owner': 'platform-sre'},
                                     'org_policy_reviewed': True,
                                     'project_id': 'sample-iac-dev-046',
                                     'project_number': '111111111111',
                                     'quota_reviewed': True,
                                     'region': 'us-central1',
                                     'service_apis_reviewed': True},
 'terraform_data.state_contract': {'gcs_state_encrypted': True,
                                   'gcs_state_locking': True,
                                   'gcs_state_private': True,
                                   'gcs_state_versioning': True}}
DEFERRED = {'terraform_data.identity_contract': {'project_id': True},
 'terraform_data.operations_contract': {'state_id': True},
 'terraform_data.project_contract': {},
 'terraform_data.state_contract': {'identity_id': True}}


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
        from gcp_gate import DEV, plan_errors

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


class GcpGateTests(unittest.TestCase):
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

    def test_project_billing_reviewed(self):
        self.bad(lambda m: m["project"].update(billing_reviewed=False))

    def test_project_org_policy_reviewed(self):
        self.bad(lambda m: m["project"].update(org_policy_reviewed=False))

    def test_project_service_apis_reviewed(self):
        self.bad(lambda m: m["project"].update(service_apis_reviewed=False))

    def test_project_quota_reviewed(self):
        self.bad(lambda m: m["project"].update(quota_reviewed=False))

    def test_project_api_enablement_approved(self):
        self.bad(lambda m: m["project"].update(api_enablement_approved=False))

    def test_project_environment_isolated(self):
        self.bad(lambda m: m["project"].update(environment_isolated=False))

    def test_no_project(self):
        self.bad(lambda m: m.pop("project"))

    def test_identity_wif_enabled(self):
        self.bad(lambda m: m["identity"].update(wif_enabled=False))

    def test_identity_least_privilege_reviewed(self):
        self.bad(lambda m: m["identity"].update(least_privilege_reviewed=False))

    def test_identity_service_account_impersonation_reviewed(self):
        self.bad(
            lambda m: m["identity"].update(service_account_impersonation_reviewed=False)
        )

    def test_no_identity(self):
        self.bad(lambda m: m.pop("identity"))

    def test_state_private(self):
        self.bad(lambda m: m["state"].update(private=False))

    def test_state_uniform_bucket_access(self):
        self.bad(lambda m: m["state"].update(uniform_bucket_access=False))

    def test_state_public_access_prevention(self):
        self.bad(lambda m: m["state"].update(public_access_prevention=False))

    def test_state_versioning(self):
        self.bad(lambda m: m["state"].update(versioning=False))

    def test_state_encrypted(self):
        self.bad(lambda m: m["state"].update(encrypted=False))

    def test_state_locking(self):
        self.bad(lambda m: m["state"].update(locking=False))

    def test_state_environment_isolated(self):
        self.bad(lambda m: m["state"].update(environment_isolated=False))

    def test_no_state(self):
        self.bad(lambda m: m.pop("state"))

    def test_audit_cloud_audit_logs_enabled(self):
        self.bad(lambda m: m["audit"].update(cloud_audit_logs_enabled=False))

    def test_audit_monitoring_enabled(self):
        self.bad(lambda m: m["audit"].update(monitoring_enabled=False))

    def test_audit_budget_alerts_enabled(self):
        self.bad(lambda m: m["audit"].update(budget_alerts_enabled=False))

    def test_audit_security_approved(self):
        self.bad(lambda m: m["audit"].update(security_approved=False))

    def test_audit_dbre_approved(self):
        self.bad(lambda m: m["audit"].update(dbre_approved=False))

    def test_no_audit(self):
        self.bad(lambda m: m.pop("audit"))

    def test_static_key(self):
        self.bad(lambda m: m["identity"].update(static_service_account_key_used=True))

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
        self.bad_plan(lambda p: p["resource_changes"][0].update(type="google_project"))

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
        from gcp_gate import unique

        with self.assertRaises(ValueError):
            json.loads('{"a":1,"a":2}', object_pairs_hook=unique)

    def test_dev(self):
        from gcp_gate import DEV, plan_errors

        p = copy.deepcopy(PLAN)
        p["variables"] = {k: {"value": v} for k, v in DEV.items()}
        for item in p["resource_changes"]:
            item["change"]["actions"] = ["create"]
            set_create_fields(item)
        self.assertEqual(plan_errors(p, True), [])
        for k, v in (
            ("project_id", SAFE["project_id"]),
            ("gcs_state_private", 1),
            ("static_service_account_key_used", True),
        ):
            q = copy.deepcopy(p)
            q["variables"][k]["value"] = v
            self.assertTrue(plan_errors(q, True))
        p["resource_changes"][0]["provider_name"] = "foreign"
        self.assertTrue(plan_errors(p, True))

    def test_dev_project_in_prod(self):
        self.bad(
            lambda m: m.update(
                project_id="sample-iac-dev-046",
                state_namespace="iac-prod-sample-iac-dev-046-foundation",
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

    def test_api_scope(self):
        self.bad(
            lambda m: m["project"]["approved_apis"].append("sqladmin.googleapis.com")
        )

    def test_state_destination(self):
        for k, v in (
            ("bucket", "sample-iac-dev-046-state"),
            ("prefix", "foundation/dev"),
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
   if [[ $CASE == project ]]; then echo other; else echo sample-iac-dev-046; fi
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
                EXPECTED_GCP_PROJECT_ID="sample-iac-dev-046",
                EXPECTED_GCP_PROJECT_NUMBER="111111111111",
            )
            r = subprocess.run(
                ["bash", ROOT / "examples/gcp-identity-preflight.sh.example"],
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
