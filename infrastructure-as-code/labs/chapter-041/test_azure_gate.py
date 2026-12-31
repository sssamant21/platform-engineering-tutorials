import copy, json, unittest
from pathlib import Path
from azure_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/azure-safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/azure-unsafe.json").read_text())
PLAN = json.loads((ROOT / "fixtures/plan-safe.json").read_text())
DESTRUCTIVE = json.loads((ROOT / "fixtures/plan-destructive.json").read_text())
POLICY = json.loads((ROOT / "azure-policy.json").read_text())



# Independent fixtures for the local first-create path.
KNOWN = {'terraform_data.audit_contract': {'activity_logs_enabled': True,
                                   'change_ticket': 'CHG-AZURE-DEV'},
 'terraform_data.governance_contract': {'azure_policy_enabled': True,
                                        'oidc_federation_enabled': True,
                                        'rbac_least_privilege_reviewed': True,
                                        'static_client_secret_used': False},
 'terraform_data.state_contract': {'encrypted': True,
                                   'locking_enabled': True,
                                   'private': True},
 'terraform_data.subscription_contract': {'environment': 'dev',
                                          'location': 'eastus2',
                                          'subscription_id': '22222222-2222-4222-8222-222222222222',
                                          'tags': {'Environment': 'dev',
                                                   'ManagedBy': 'terraform',
                                                   'Owner': 'platform-sre'},
                                          'tenant_id': '11111111-1111-4111-8111-111111111111'}}
DEFERRED = {'terraform_data.audit_contract': {'state_contract_id': True},
 'terraform_data.governance_contract': {'subscription_contract_id': True},
 'terraform_data.state_contract': {'governance_id': True},
 'terraform_data.subscription_contract': {}}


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
        from azure_gate import DEV, plan_errors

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


class AzureGateTests(unittest.TestCase):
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
        self.bad(lambda m: m.update(environment="unknown"))

    def test_tenant_id(self):
        self.bad(lambda m: m.update(tenant_id="invalid"))

    def test_subscription_id(self):
        self.bad(lambda m: m.update(subscription_id="invalid"))

    def test_location(self):
        self.bad(lambda m: m.update(location="westeurope"))

    def test_owner(self):
        self.bad(lambda m: m.update(owner=""))

    def test_ticket(self):
        self.bad(lambda m: m.update(change_ticket=""))

    def test_state_namespace(self):
        self.bad(lambda m: m.update(state_namespace="iac-dev"))

    def test_oidc_disabled(self):
        self.bad(lambda m: m["identity"].update(oidc_federation_enabled=False))

    def test_static_secret(self):
        self.bad(lambda m: m["identity"].update(static_client_secret_used=True))

    def test_oidc_issuer(self):
        self.bad(lambda m: m["identity"].update(oidc_issuer="https://evil.example"))

    def test_oidc_audience(self):
        self.bad(lambda m: m["identity"].update(oidc_audience="other"))

    def test_oidc_wildcard(self):
        self.bad(lambda m: m["identity"].update(oidc_subject="repo:*"))

    def test_oidc_wrong_environment(self):
        self.bad(
            lambda m: m["identity"].update(
                oidc_subject="repo:example-org/platform-infra:environment:dev"
            )
        )

    def test_oidc_branch(self):
        self.bad(
            lambda m: m["identity"].update(
                oidc_subject="repo:example-org/platform-infra:ref:refs/heads/main"
            )
        )

    def test_least_privilege(self):
        self.bad(lambda m: m["identity"].update(least_privilege_reviewed=False))

    def test_role_assignment_wildcard(self):
        self.bad(lambda m: m["identity"].update(role_assignment_wildcard=True))

    def test_no_identity(self):
        self.bad(lambda m: m.pop("identity"))

    def test_azure_policy(self):
        self.bad(lambda m: m["governance"].update(azure_policy_enabled=False))

    def test_rbac_scope(self):
        self.bad(lambda m: m["governance"].update(rbac_scoped=False))

    def test_provider_registration(self):
        self.bad(lambda m: m["governance"].update(resource_providers_reviewed=False))

    def test_location_policy(self):
        self.bad(lambda m: m["governance"].update(allowed_locations_enforced=False))

    def test_no_governance(self):
        self.bad(lambda m: m.pop("governance"))

    def test_state_encryption(self):
        self.bad(lambda m: m["state"].update(encrypted=False))

    def test_state_network(self):
        self.bad(
            lambda m: m["state"].update(private_endpoint_or_restricted_network=False)
        )

    def test_state_azuread(self):
        self.bad(lambda m: m["state"].update(azuread_auth=False))

    def test_state_locking(self):
        self.bad(lambda m: m["state"].update(locking_enabled=False))

    def test_state_versioning(self):
        self.bad(lambda m: m["state"].update(versioning_enabled=False))

    def test_state_recovery(self):
        self.bad(lambda m: m["state"].update(backup_recovery_tested=False))

    def test_no_state(self):
        self.bad(lambda m: m.pop("state"))

    def test_key_vault_private(self):
        self.bad(lambda m: m["security"].update(key_vault_private=False))

    def test_managed_identity(self):
        self.bad(lambda m: m["security"].update(managed_identity_enabled=False))

    def test_activity_logs(self):
        self.bad(lambda m: m["security"].update(activity_logs_enabled=False))

    def test_defender_review(self):
        self.bad(lambda m: m["security"].update(defender_reviewed=False))

    def test_no_security(self):
        self.bad(lambda m: m.pop("security"))

    def test_environment_tag(self):
        self.bad(lambda m: m["tags"].update(Environment="dev"))

    def test_owner_tag(self):
        self.bad(lambda m: m["tags"].update(Owner=""))

    def test_managedby_tag(self):
        self.bad(lambda m: m["tags"].update(ManagedBy="manual"))

    def test_no_tags(self):
        self.bad(lambda m: m.pop("tags"))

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
            lambda p: p["resource_changes"][0].update(type="azurerm_resource_group")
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

    def test_other_tenant(self):
        self.bad(lambda m: m.update(tenant_id=SAFE["subscription_id"]))

    def test_wrong_subscription(self):
        sub = POLICY["subscriptions"]["dev"]
        self.bad(
            lambda m: m.update(subscription_id=sub, state_namespace="iac-prod-" + sub)
        )

    def test_invalid_environment(self):
        self.bad(lambda m: m.update(environment="["))

    def test_secret_field(self):
        self.bad(lambda m: m["identity"].update(client_secret="dummy"))

    def test_modified_policy(self):
        for k, v in (
            ("require_oidc", 1),
            ("repository", "other/infra"),
            ("allowed_locations", ["eastus2", "arbitrary"]),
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
        from azure_gate import unique

        with self.assertRaises(ValueError):
            json.loads('{"a":1,"a":2}', object_pairs_hook=unique)

    def test_dev(self):
        from azure_gate import DEV, plan_errors

        p = copy.deepcopy(PLAN)
        p["variables"] = {k: {"value": v} for k, v in DEV.items()}
        for item in p["resource_changes"]:
            item["change"]["actions"] = ["create"]
            set_create_fields(item)
        self.assertEqual(plan_errors(p, True), [])
        for k, v in (
            ("subscription_id", SAFE["subscription_id"]),
            ("state_private", 1),
            ("static_client_secret_used", True),
        ):
            q = copy.deepcopy(p)
            q["variables"][k]["value"] = v
            self.assertTrue(plan_errors(q, True))
        p["resource_changes"][0]["provider_name"] = "foreign"
        self.assertTrue(plan_errors(p, True))


class CliTests(unittest.TestCase):
    def check_context(self, case, expected):
        import subprocess, tempfile

        with tempfile.TemporaryDirectory() as folder:
            az = Path(folder) / "az"
            az.write_text("""#!/bin/bash
if [[ $1 == account && $2 == show ]]; then
  [[ $CASE == error ]] && exit 7
  tenant=$EXPECTED_AZURE_TENANT_ID
  sub=$EXPECTED_AZURE_SUBSCRIPTION_ID
  state=Enabled
  [[ $CASE == tenant ]] && tenant=other
  [[ $CASE == sub ]] && sub=other
  [[ $CASE == disabled ]] && state=Disabled
  printf '%s\\t%s\\t%s\\tAzureCloud\\tuser\\n' "$tenant" "$sub" "$state"
elif [[ $1 == ad && $2 == signed-in-user ]]; then
  if [[ $CASE == wrong ]]; then echo wrong; else echo "$EXPECTED_AZURE_USER_OBJECT_ID"; fi
else exit 9; fi
""")
            az.chmod(0o700)
            env = dict(
                PATH=folder + ":/bin:/usr/bin",
                CASE=case,
                EXPECTED_AZURE_TENANT_ID=SAFE["tenant_id"],
                EXPECTED_AZURE_SUBSCRIPTION_ID=SAFE["subscription_id"],
                EXPECTED_AZURE_USER_OBJECT_ID=POLICY["subscriptions"]["dev"],
            )
            r = subprocess.run(
                ["bash", ROOT / "examples/azure-identity-preflight.sh.example"],
                env=env,
                capture_output=True,
            )
            self.assertEqual(r.returncode, expected, r.stderr)

    def test_ok(self):
        self.check_context("ok", 0)

    def test_wrong_user(self):
        self.check_context("wrong", 1)

    def test_wrong_tenant(self):
        self.check_context("tenant", 1)

    def test_wrong_sub(self):
        self.check_context("sub", 1)

    def test_disabled(self):
        self.check_context("disabled", 1)

    def test_error(self):
        self.check_context("error", 7)


if __name__ == "__main__":
    unittest.main()
