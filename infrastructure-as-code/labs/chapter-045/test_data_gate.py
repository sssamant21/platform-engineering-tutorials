import copy, json, unittest
from pathlib import Path
from data_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/data-safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/data-unsafe.json").read_text())
PLAN = json.loads((ROOT / "fixtures/plan-safe.json").read_text())
DESTRUCTIVE = json.loads((ROOT / "fixtures/plan-destructive.json").read_text())
POLICY = json.loads((ROOT / "data-policy.json").read_text())



# Independent fixtures for the local first-create path.
KNOWN = {'terraform_data.data_contract': {'location': 'eastus2',
                                  'postgresql_ha': True,
                                  'postgresql_private': True,
                                  'postgresql_retention_days': 14,
                                  'postgresql_tls': True,
                                  'sql_private': True,
                                  'sql_tls': True,
                                  'subscription_id': '22222222-2222-4222-8222-222222222222',
                                  'tags': {'Environment': 'dev',
                                           'ManagedBy': 'terraform',
                                           'Owner': 'data-platform-sre'}},
 'terraform_data.operations_contract': {'change_ticket': 'CHG-AZDATA-DEV',
                                        'dbre_approved': True,
                                        'diagnostics_enabled': True,
                                        'security_approved': True},
 'terraform_data.recovery_contract': {'backup_enabled': True,
                                      'pitr_enabled': True,
                                      'restore_drill_tested': True,
                                      'rpo_minutes': 60,
                                      'rto_minutes': 240},
 'terraform_data.storage_contract': {'encryption_enabled': True,
                                     'key_vault_purge_protection': True,
                                     'storage_private': True,
                                     'storage_versioning': True}}
DEFERRED = {'terraform_data.data_contract': {},
 'terraform_data.operations_contract': {'recovery_id': True},
 'terraform_data.recovery_contract': {'storage_id': True},
 'terraform_data.storage_contract': {'data_id': True}}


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
        from data_gate import DEV, plan_errors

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


class DataGateTests(unittest.TestCase):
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

    def test_subscription(self):
        self.bad(lambda m: m.update(subscription_id="invalid"))

    def test_location(self):
        self.bad(lambda m: m.update(location="westeurope"))

    def test_owner(self):
        self.bad(lambda m: m.update(owner=""))

    def test_ticket(self):
        self.bad(lambda m: m.update(change_ticket=""))

    def test_state_namespace(self):
        self.bad(lambda m: m.update(state_namespace="iac-dev"))

    def test_database_postgresql_private(self):
        self.bad(lambda m: m["database"].update(postgresql_private=False))

    def test_database_postgresql_tls(self):
        self.bad(lambda m: m["database"].update(postgresql_tls=False))

    def test_database_postgresql_ha(self):
        self.bad(lambda m: m["database"].update(postgresql_ha=False))

    def test_database_postgresql_pitr(self):
        self.bad(lambda m: m["database"].update(postgresql_pitr=False))

    def test_database_postgresql_backup_retention_reviewed(self):
        self.bad(
            lambda m: m["database"].update(postgresql_backup_retention_reviewed=False)
        )

    def test_database_sql_private(self):
        self.bad(lambda m: m["database"].update(sql_private=False))

    def test_database_sql_backup_enabled(self):
        self.bad(lambda m: m["database"].update(sql_backup_enabled=False))

    def test_database_sql_restore_tested(self):
        self.bad(lambda m: m["database"].update(sql_restore_tested=False))

    def test_database_connection_pool_reviewed(self):
        self.bad(lambda m: m["database"].update(connection_pool_reviewed=False))

    def test_no_database(self):
        self.bad(lambda m: m.pop("database"))

    def test_storage_private(self):
        self.bad(lambda m: m["storage"].update(private=False))

    def test_storage_versioning(self):
        self.bad(lambda m: m["storage"].update(versioning=False))

    def test_storage_soft_delete(self):
        self.bad(lambda m: m["storage"].update(soft_delete=False))

    def test_storage_encrypted(self):
        self.bad(lambda m: m["storage"].update(encrypted=False))

    def test_storage_shared_keys_disabled(self):
        self.bad(lambda m: m["storage"].update(shared_keys_disabled=False))

    def test_storage_replication_reviewed(self):
        self.bad(lambda m: m["storage"].update(replication_reviewed=False))

    def test_storage_restore_tested(self):
        self.bad(lambda m: m["storage"].update(restore_tested=False))

    def test_no_storage(self):
        self.bad(lambda m: m.pop("storage"))

    def test_security_key_vault_private(self):
        self.bad(lambda m: m["security"].update(key_vault_private=False))

    def test_security_purge_protection(self):
        self.bad(lambda m: m["security"].update(purge_protection=False))

    def test_security_cmk_access_reviewed(self):
        self.bad(lambda m: m["security"].update(cmk_access_reviewed=False))

    def test_security_cmk_recovery_tested(self):
        self.bad(lambda m: m["security"].update(cmk_recovery_tested=False))

    def test_security_managed_identity_enabled(self):
        self.bad(lambda m: m["security"].update(managed_identity_enabled=False))

    def test_no_security(self):
        self.bad(lambda m: m.pop("security"))

    def test_recovery_backup_enabled(self):
        self.bad(lambda m: m["recovery"].update(backup_enabled=False))

    def test_recovery_restore_drill_tested(self):
        self.bad(lambda m: m["recovery"].update(restore_drill_tested=False))

    def test_recovery_geo_recovery_reviewed(self):
        self.bad(lambda m: m["recovery"].update(geo_recovery_reviewed=False))

    def test_recovery_integrity_verified(self):
        self.bad(lambda m: m["recovery"].update(integrity_verified=False))

    def test_no_recovery(self):
        self.bad(lambda m: m.pop("recovery"))

    def test_audit_diagnostics_enabled(self):
        self.bad(lambda m: m["audit"].update(diagnostics_enabled=False))

    def test_audit_alerts_enabled(self):
        self.bad(lambda m: m["audit"].update(alerts_enabled=False))

    def test_audit_dbre_approved(self):
        self.bad(lambda m: m["audit"].update(dbre_approved=False))

    def test_audit_security_approved(self):
        self.bad(lambda m: m["audit"].update(security_approved=False))

    def test_audit_change_approved(self):
        self.bad(lambda m: m["audit"].update(change_approved=False))

    def test_no_audit(self):
        self.bad(lambda m: m.pop("audit"))

    def test_plaintext_secret(self):
        self.bad(lambda m: m["security"].update(plaintext_secret_in_state=True))

    def test_rpo(self):
        self.bad(lambda m: m["recovery"].update(rpo_minutes=999))

    def test_rto(self):
        self.bad(lambda m: m["recovery"].update(rto_minutes=999))

    def test_rto_zero(self):
        self.bad(lambda m: m["recovery"].update(rto_minutes=0))

    def test_rpo_string(self):
        self.bad(lambda m: m["recovery"].update(rpo_minutes="60"))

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
            lambda p: p["resource_changes"][0].update(
                type="azurerm_postgresql_flexible_server"
            )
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

    def test_wrong_subscription(self):
        sub = POLICY["subscriptions"]["dev"]
        self.bad(
            lambda m: m.update(
                subscription_id=sub, state_namespace="iac-prod-" + sub + "-data"
            )
        )

    def test_invalid_environment(self):
        self.bad(lambda m: m.update(environment="["))

    def test_modified_policy(self):
        for k, v in (
            ("require_pitr", 1),
            ("max_rpo_minutes", 100),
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
        from data_gate import unique

        with self.assertRaises(ValueError):
            json.loads('{"a":1,"a":2}', object_pairs_hook=unique)

    def test_dev(self):
        from data_gate import DEV, plan_errors

        p = copy.deepcopy(PLAN)
        p["variables"] = {k: {"value": v} for k, v in DEV.items()}
        for item in p["resource_changes"]:
            item["change"]["actions"] = ["create"]
            set_create_fields(item)
        self.assertEqual(plan_errors(p, True), [])
        for k, v in (
            ("subscription_id", SAFE["subscription_id"]),
            ("storage_private", 1),
            ("backup_enabled", False),
        ):
            q = copy.deepcopy(p)
            q["variables"][k]["value"] = v
            self.assertTrue(plan_errors(q, True))
        p["resource_changes"][0]["provider_name"] = "foreign"
        self.assertTrue(plan_errors(p, True))

    def test_invalid_numbers(self):
        for k in (
            "rpo_minutes",
            "rto_minutes",
            "observed_rto_minutes",
            "observed_rpo_minutes",
        ):
            for v in (float("nan"), float("inf"), True, None, 0.5):
                self.bad(lambda m: m["recovery"].update({k: v}))

    def test_unreported(self):
        for k in (
            "last_commit_utc",
            "interruption_utc",
            "service_restored_utc",
            "observed_rpo_minutes",
            "observed_rto_minutes",
        ):
            self.bad(lambda m: m["recovery"].pop(k))

    def test_time_order(self):
        for v in (
            "2026-12-01T13:59:59Z",
            "2026-02-30T16:00:00Z",
            "2026-12-01T15:12:00",
        ):
            self.bad(lambda m: m["recovery"].update(service_restored_utc=v))

    def test_elapsed(self):
        self.bad(lambda m: m["recovery"].update(observed_rto_minutes=500))
        self.bad(lambda m: m["recovery"].update(observed_rpo_minutes=17))

    def test_missed_objectives(self):
        self.bad(
            lambda m: m["recovery"].update(
                service_restored_utc="2026-12-01T18:00:01Z", observed_rto_minutes=241
            )
        )
        self.bad(
            lambda m: m["recovery"].update(
                last_commit_utc="2026-12-01T12:59:59Z", observed_rpo_minutes=61
            )
        )
        self.bad(lambda m: m["recovery"].update(rpo_minutes=17))

    def test_equal_limits(self):
        r = dict(
            SAFE["recovery"],
            last_commit_utc="2026-12-01T13:00:00Z",
            service_restored_utc="2026-12-01T18:00:00Z",
            observed_rto_minutes=240,
            observed_rpo_minutes=60,
        )
        self.assertFalse(validate(dict(SAFE, recovery=r), PLAN, POLICY))

    def test_zero_gap(self):
        r = dict(
            SAFE["recovery"],
            last_commit_utc="2026-12-01T14:00:00Z",
            observed_rpo_minutes=0,
            rpo_minutes=0,
        )
        self.assertFalse(validate(dict(SAFE, recovery=r), PLAN, POLICY))

    def test_retention_limits(self):
        for n in (7, 35):
            self.assertFalse(
                validate(
                    dict(
                        SAFE,
                        database=dict(SAFE["database"], postgresql_retention_days=n),
                    ),
                    PLAN,
                    POLICY,
                )
            )
        for n in (6, 36, True, 7.5):
            self.bad(lambda m: m["database"].update(postgresql_retention_days=n))

    def test_manifest_tenant(self):
        self.bad(lambda m: m.update(tenant_id=SAFE["subscription_id"]))

    def test_fencing(self):
        self.bad(lambda m: m["recovery"].update(writer_fenced=False))

    def test_sql_tls(self):
        self.bad(lambda m: m["database"].update(sql_tls=False))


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
                ["bash", ROOT / "examples/azure-data-preflight.sh.example"],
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
