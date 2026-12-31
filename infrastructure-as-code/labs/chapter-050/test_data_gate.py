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
KNOWN = {'terraform_data.database_contract': {'change_ticket': 'CHG-GCP-DATA-DEV',
                                      'db_backup_enabled': True,
                                      'db_connection_pool_reviewed': True,
                                      'db_ha': True,
                                      'db_pitr': True,
                                      'db_private_connectivity': True,
                                      'db_public_ingress': False,
                                      'db_replication_reviewed': True,
                                      'db_restore_tested': True,
                                      'labels': {'environment': 'dev',
                                                 'managed-by': 'terraform',
                                                 'owner': 'platform-dbre'},
                                      'owner': 'platform-dbre',
                                      'project_id': 'sample-iac-dev-050',
                                      'project_number': '111111111111',
                                      'region': 'us-central1'},
 'terraform_data.operations_contract': {'audit_logs_enabled': True,
                                        'change_approved': True,
                                        'change_ticket': 'CHG-GCP-DATA-DEV',
                                        'dbre_approved': True,
                                        'dr_runbook_tested': True,
                                        'labels': {'environment': 'dev',
                                                   'managed-by': 'terraform',
                                                   'owner': 'platform-dbre'},
                                        'loss_seconds': 600,
                                        'monitoring_enabled': True,
                                        'outage_seconds': 2700,
                                        'owner': 'platform-dbre',
                                        'project_id': 'sample-iac-dev-050',
                                        'project_number': '111111111111',
                                        'region': 'us-central1',
                                        'rpo_rto_measured': True,
                                        'security_approved': True},
 'terraform_data.security_contract': {'change_ticket': 'CHG-GCP-DATA-DEV',
                                      'kms_enabled': True,
                                      'kms_recovery_tested': True,
                                      'kms_service_agent_reviewed': True,
                                      'labels': {'environment': 'dev',
                                                 'managed-by': 'terraform',
                                                 'owner': 'platform-dbre'},
                                      'owner': 'platform-dbre',
                                      'private_dns_reviewed': True,
                                      'project_id': 'sample-iac-dev-050',
                                      'project_number': '111111111111',
                                      'region': 'us-central1',
                                      'secret_payload_in_state': False,
                                      'static_keys': False,
                                      'workload_identity': True},
 'terraform_data.storage_contract': {'change_ticket': 'CHG-GCP-DATA-DEV',
                                     'labels': {'environment': 'dev',
                                                'managed-by': 'terraform',
                                                'owner': 'platform-dbre'},
                                     'owner': 'platform-dbre',
                                     'project_id': 'sample-iac-dev-050',
                                     'project_number': '111111111111',
                                     'region': 'us-central1',
                                     'storage_encrypted': True,
                                     'storage_lifecycle_reviewed': True,
                                     'storage_public_access_prevention': True,
                                     'storage_recovery_tested': True,
                                     'storage_retention_reviewed': True,
                                     'storage_uniform_access': True,
                                     'storage_versioning': True}}
DEFERRED = {'terraform_data.database_contract': {},
 'terraform_data.operations_contract': {'dependency': True},
 'terraform_data.security_contract': {'dependency': True},
 'terraform_data.storage_contract': {'dependency': True}}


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

    def test_project_id(self):
        self.bad(lambda m: m.update(project_id="INVALID"))

    def test_region(self):
        self.bad(lambda m: m.update(region="europe-west1"))

    def test_owner(self):
        self.bad(lambda m: m.update(owner=""))

    def test_ticket(self):
        self.bad(lambda m: m.update(change_ticket=""))

    def test_state_namespace(self):
        self.bad(lambda m: m.update(state_namespace="iac-dev"))

    def test_database_db_ha(self):
        self.bad(lambda m: m["database"].update(db_ha=False))

    def test_database_db_pitr(self):
        self.bad(lambda m: m["database"].update(db_pitr=False))

    def test_database_db_backup_enabled(self):
        self.bad(lambda m: m["database"].update(db_backup_enabled=False))

    def test_database_db_restore_tested(self):
        self.bad(lambda m: m["database"].update(db_restore_tested=False))

    def test_database_db_private_connectivity(self):
        self.bad(lambda m: m["database"].update(db_private_connectivity=False))

    def test_database_db_connection_pool_reviewed(self):
        self.bad(lambda m: m["database"].update(db_connection_pool_reviewed=False))

    def test_database_db_replication_reviewed(self):
        self.bad(lambda m: m["database"].update(db_replication_reviewed=False))

    def test_no_database(self):
        self.bad(lambda m: m.pop("database"))

    def test_storage_storage_public_access_prevention(self):
        self.bad(lambda m: m["storage"].update(storage_public_access_prevention=False))

    def test_storage_storage_uniform_access(self):
        self.bad(lambda m: m["storage"].update(storage_uniform_access=False))

    def test_storage_storage_versioning(self):
        self.bad(lambda m: m["storage"].update(storage_versioning=False))

    def test_storage_storage_retention_reviewed(self):
        self.bad(lambda m: m["storage"].update(storage_retention_reviewed=False))

    def test_storage_storage_lifecycle_reviewed(self):
        self.bad(lambda m: m["storage"].update(storage_lifecycle_reviewed=False))

    def test_storage_storage_encrypted(self):
        self.bad(lambda m: m["storage"].update(storage_encrypted=False))

    def test_storage_storage_recovery_tested(self):
        self.bad(lambda m: m["storage"].update(storage_recovery_tested=False))

    def test_no_storage(self):
        self.bad(lambda m: m.pop("storage"))

    def test_security_kms_enabled(self):
        self.bad(lambda m: m["security"].update(kms_enabled=False))

    def test_security_kms_recovery_tested(self):
        self.bad(lambda m: m["security"].update(kms_recovery_tested=False))

    def test_security_kms_service_agent_reviewed(self):
        self.bad(lambda m: m["security"].update(kms_service_agent_reviewed=False))

    def test_security_workload_identity(self):
        self.bad(lambda m: m["security"].update(workload_identity=False))

    def test_security_private_dns_reviewed(self):
        self.bad(lambda m: m["security"].update(private_dns_reviewed=False))

    def test_no_security(self):
        self.bad(lambda m: m.pop("security"))

    def test_operations_monitoring_enabled(self):
        self.bad(lambda m: m["operations"].update(monitoring_enabled=False))

    def test_operations_audit_logs_enabled(self):
        self.bad(lambda m: m["operations"].update(audit_logs_enabled=False))

    def test_operations_dr_runbook_tested(self):
        self.bad(lambda m: m["operations"].update(dr_runbook_tested=False))

    def test_operations_rpo_rto_measured(self):
        self.bad(lambda m: m["operations"].update(rpo_rto_measured=False))

    def test_operations_dbre_approved(self):
        self.bad(lambda m: m["operations"].update(dbre_approved=False))

    def test_operations_security_approved(self):
        self.bad(lambda m: m["operations"].update(security_approved=False))

    def test_operations_change_approved(self):
        self.bad(lambda m: m["operations"].update(change_approved=False))

    def test_no_operations(self):
        self.bad(lambda m: m.pop("operations"))

    def test_public_db(self):
        self.bad(lambda m: m["database"].update(db_public_ingress=True))

    def test_static_key(self):
        self.bad(lambda m: m["security"].update(static_keys=True))

    def test_secret_in_state(self):
        self.bad(lambda m: m["security"].update(secret_payload_in_state=True))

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
            lambda p: p["resource_changes"][0].update(
                type="google_sql_database_instance"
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

    def test_empty(self):
        self.bad_plan(lambda p: p.update(resource_changes=[]))

    def test_errored(self):
        self.bad_plan(lambda p: p.update(errored=True))

    def test_partial(self):
        self.bad_plan(lambda p: p.update(complete=False))

    def test_duplicate(self):
        self.bad_plan(
            lambda p: p["resource_changes"].__setitem__(1, p["resource_changes"][0])
        )

    def test_extra(self):
        self.bad_plan(
            lambda p: p["resource_changes"][0]["change"].update(
                after={"input": {"db_public_ingress": True}}
            )
        )

    def test_cross_project(self):
        self.bad(lambda m: m.update(project_number="111111111111"))

    def test_unsafe_only(self):
        self.assertTrue(validate(UNSAFE, PLAN, POLICY))

    def test_limit(self):
        m = copy.deepcopy(SAFE)
        m["drill"].update(recovered_through=1735724700, service_verified_at=1735729200)
        self.assertEqual(validate(m, PLAN, POLICY), [])

    def test_zero_loss(self):
        m = copy.deepcopy(SAFE)
        m["drill"]["recovered_through"] = 1735725600
        self.assertEqual(validate(m, PLAN, POLICY), [])

    def test_rpo(self):
        self.bad(lambda m: m["drill"].update(recovered_through=1735724699))

    def test_rto(self):
        self.bad(lambda m: m["drill"].update(service_verified_at=1735729201))

    def test_reverse(self):
        self.bad(lambda m: m["drill"].update(service_verified_at=1735725599))

    def test_future_point(self):
        self.bad(lambda m: m["drill"].update(recovered_through=1735725601))

    def test_fenced(self):
        self.bad(lambda m: m["drill"].update(writer_fenced=False))

    def test_integrity(self):
        self.bad(lambda m: m["drill"].update(integrity_passed=False))

    def test_application(self):
        self.bad(lambda m: m["drill"].update(application_passed=False))

    def test_timestamp(self):
        self.bad(lambda m: m["drill"].update(interrupted_at=True))

    def test_missing_time(self):
        self.bad(lambda m: m["drill"].pop("interrupted_at"))

    def test_drill(self):
        self.bad(lambda m: m.pop("drill"))

    def test_relaxed(self):
        self.assertTrue(validate(SAFE, PLAN, dict(POLICY, max_loss_seconds=901)))

    def test_duplicated_key(self):
        from data_gate import unique

        with self.assertRaises(ValueError):
            unique([("a", 1), ("a", 2)])

    def test_initial_plan(self):
        from data_gate import DEV, FIELDS, plan_errors

        p = copy.deepcopy(PLAN)
        p["variables"] = {k: {"value": v} for k, v in DEV.items()}
        for r in p["resource_changes"]:
            inputs = {k: DEV[k] for k in FIELDS[r["address"]]}
            inputs["labels"] = SAFE["labels"] | {
                "environment": "dev",
                "owner": DEV["owner"],
            }
            r.update(
                name=r["address"].split(".")[1],
                provider_name="terraform.io/builtin/terraform",
                change={"actions": ["create"], "after": {"input": inputs},
                        "after_unknown": {"input": DEFERRED[r["address"]]}},
            )
        self.assertEqual(plan_errors(p, True), [])
        for r in p["resource_changes"]:
            inputs = r["change"]["after"]["input"]
            for key, value in list(inputs.items()):
                inputs[key] = None
                self.assertTrue(plan_errors(p, True), key)
                inputs[key] = value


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
   if [[ $CASE == project ]]; then echo other; else echo sample-iac-dev-050; fi
 elif [[ $CASE == impersonate ]]; then echo other; else echo "(unset)"; fi ;;
"projects describe")
 [[ $CASE != failed ]] || exit 7
 num=111111111111
 status=ACTIVE
 [[ $CASE != number ]] || num=333333333333
 [[ $CASE != deleted ]] || status=DELETE_REQUESTED
 printf '%s\t%s\n' "$num" "$status" ;;
"sql instances"|"storage buckets"|"compute disks") exit 0 ;;
*) exit 9 ;;
esac
""")
            cli.chmod(0o700)
            env = dict(
                PATH=tmp + ":/bin:/usr/bin",
                CASE=case,
                EXPECTED_GCP_ACCOUNT="test@example.invalid",
                EXPECTED_GCP_PROJECT_ID="sample-iac-dev-050",
                EXPECTED_GCP_PROJECT_NUMBER="111111111111",
            )
            r = subprocess.run(
                ["bash", ROOT / "examples/gcp-data-diagnostics.sh.example"],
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
