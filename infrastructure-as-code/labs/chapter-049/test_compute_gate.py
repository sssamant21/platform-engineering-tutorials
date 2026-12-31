import copy, json, unittest
from pathlib import Path
from compute_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/compute-safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/compute-unsafe.json").read_text())
PLAN = json.loads((ROOT / "fixtures/plan-safe.json").read_text())
DESTRUCTIVE = json.loads((ROOT / "fixtures/plan-destructive.json").read_text())
POLICY = json.loads((ROOT / "compute-policy.json").read_text())



# Independent fixtures for the local first-create path.
KNOWN = {'terraform_data.application_contract': {'app_health_checks': True,
                                         'app_image_digest_pinned': True,
                                         'app_ingress_tls': True,
                                         'app_secret_payload_in_state': False,
                                         'db_connection_pooling_reviewed': True,
                                         'db_private_connectivity_reviewed': True},
 'terraform_data.compute_contract': {'labels': {'environment': 'dev',
                                                'managed-by': 'terraform',
                                                'owner': 'platform-sre'},
                                     'mig_autohealing': True,
                                     'mig_autoscaling': True,
                                     'mig_regional': True,
                                     'project_id': 'sample-iac-dev-049',
                                     'project_number': '111111111111',
                                     'region': 'us-central1',
                                     'vm_os_login': True,
                                     'vm_public_ip': False,
                                     'vm_shielded': True},
 'terraform_data.gke_contract': {'gke_autoscaling_reviewed': True,
                                 'gke_network_policy': True,
                                 'gke_pdb_reviewed': True,
                                 'gke_private_endpoint_reviewed': True,
                                 'gke_private_nodes': True,
                                 'gke_release_channel_reviewed': True,
                                 'gke_workload_identity': True,
                                 'static_service_account_keys': False},
 'terraform_data.operations_contract': {'audit_logs_enabled': True,
                                        'change_ticket': 'CHG-GCP-COMPUTE-DEV',
                                        'dbre_approved': True,
                                        'monitoring_enabled': True,
                                        'rollback_tested': True,
                                        'security_approved': True}}
DEFERRED = {'terraform_data.application_contract': {'gke_id': True},
 'terraform_data.compute_contract': {},
 'terraform_data.gke_contract': {'compute_id': True},
 'terraform_data.operations_contract': {'application_id': True}}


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
        from compute_gate import DEV, plan_errors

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


class ComputeGateTests(unittest.TestCase):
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

    def test_compute_mig_regional(self):
        self.bad(lambda m: m["compute"].update(mig_regional=False))

    def test_compute_mig_autohealing(self):
        self.bad(lambda m: m["compute"].update(mig_autohealing=False))

    def test_compute_mig_autoscaling(self):
        self.bad(lambda m: m["compute"].update(mig_autoscaling=False))

    def test_compute_vm_shielded(self):
        self.bad(lambda m: m["compute"].update(vm_shielded=False))

    def test_compute_vm_os_login(self):
        self.bad(lambda m: m["compute"].update(vm_os_login=False))

    def test_compute_quota_reviewed(self):
        self.bad(lambda m: m["compute"].update(quota_reviewed=False))

    def test_no_compute(self):
        self.bad(lambda m: m.pop("compute"))

    def test_gke_private_nodes(self):
        self.bad(lambda m: m["gke"].update(private_nodes=False))

    def test_gke_private_endpoint_reviewed(self):
        self.bad(lambda m: m["gke"].update(private_endpoint_reviewed=False))

    def test_gke_workload_identity(self):
        self.bad(lambda m: m["gke"].update(workload_identity=False))

    def test_gke_network_policy(self):
        self.bad(lambda m: m["gke"].update(network_policy=False))

    def test_gke_release_channel_reviewed(self):
        self.bad(lambda m: m["gke"].update(release_channel_reviewed=False))

    def test_gke_pdb_reviewed(self):
        self.bad(lambda m: m["gke"].update(pdb_reviewed=False))

    def test_gke_autoscaling_reviewed(self):
        self.bad(lambda m: m["gke"].update(autoscaling_reviewed=False))

    def test_gke_secondary_ranges_reviewed(self):
        self.bad(lambda m: m["gke"].update(secondary_ranges_reviewed=False))

    def test_no_gke(self):
        self.bad(lambda m: m.pop("gke"))

    def test_application_ingress_tls(self):
        self.bad(lambda m: m["application"].update(ingress_tls=False))

    def test_application_health_checks(self):
        self.bad(lambda m: m["application"].update(health_checks=False))

    def test_application_image_digest_pinned(self):
        self.bad(lambda m: m["application"].update(image_digest_pinned=False))

    def test_application_image_provenance_reviewed(self):
        self.bad(lambda m: m["application"].update(image_provenance_reviewed=False))

    def test_application_db_private_connectivity_reviewed(self):
        self.bad(
            lambda m: m["application"].update(db_private_connectivity_reviewed=False)
        )

    def test_application_db_connection_pooling_reviewed(self):
        self.bad(
            lambda m: m["application"].update(db_connection_pooling_reviewed=False)
        )

    def test_no_application(self):
        self.bad(lambda m: m.pop("application"))

    def test_operations_monitoring_enabled(self):
        self.bad(lambda m: m["operations"].update(monitoring_enabled=False))

    def test_operations_audit_logs_enabled(self):
        self.bad(lambda m: m["operations"].update(audit_logs_enabled=False))

    def test_operations_rollback_tested(self):
        self.bad(lambda m: m["operations"].update(rollback_tested=False))

    def test_operations_dbre_approved(self):
        self.bad(lambda m: m["operations"].update(dbre_approved=False))

    def test_operations_security_approved(self):
        self.bad(lambda m: m["operations"].update(security_approved=False))

    def test_operations_change_approved(self):
        self.bad(lambda m: m["operations"].update(change_approved=False))

    def test_no_operations(self):
        self.bad(lambda m: m.pop("operations"))

    def test_public_vm(self):
        self.bad(lambda m: m["compute"].update(vm_public_ip=True))

    def test_static_key(self):
        self.bad(lambda m: m["gke"].update(static_service_account_keys=True))

    def test_secret_in_state(self):
        self.bad(lambda m: m["application"].update(secret_payload_in_state=True))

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
            lambda p: p["resource_changes"][0].update(type="google_container_cluster")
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
                after={"input": {"vm_public_ip": True}}
            )
        )

    def test_cross_project(self):
        self.bad(lambda m: m.update(project_number="111111111111"))

    def test_endpoint(self):
        self.bad(lambda m: m["gke"].update(external_ip_endpoint=True))

    def test_network(self):
        self.bad(lambda m: m["gke"].update(network_rules_tested=False))

    def test_unsafe_only(self):
        self.assertTrue(validate(UNSAFE, PLAN, POLICY))

    def test_capacity_boundary(self):
        m = copy.deepcopy(SAFE)
        m["application"]["db_limit"] = 644
        self.assertEqual(validate(m, PLAN, POLICY), [])

    def test_capacity_over(self):
        self.bad(lambda m: m["application"].update(db_limit=643))

    def test_surge(self):
        self.bad(lambda m: m["application"].update(surge_vms=4))

    def test_boolean(self):
        self.bad(lambda m: m["application"].update(max_pods=True))

    def test_negative(self):
        self.bad(lambda m: m["application"].update(other_sessions=-1))

    def test_duplicated_key(self):
        from compute_gate import unique

        with self.assertRaises(ValueError):
            unique([("a", 1), ("a", 2)])

    def test_initial_plan(self):
        from compute_gate import DEV, FIELDS, plan_errors

        p = copy.deepcopy(PLAN)
        p["variables"] = {k: {"value": v} for k, v in DEV.items()}
        for r in p["resource_changes"]:
            inputs = {k: DEV[k] for k in FIELDS[r["address"]]}
            if "compute" in r["address"]:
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
   if [[ $CASE == project ]]; then echo other; else echo sample-iac-dev-049; fi
 elif [[ $CASE == impersonate ]]; then echo other; else echo "(unset)"; fi ;;
"projects describe")
 [[ $CASE != failed ]] || exit 7
 num=111111111111
 status=ACTIVE
 [[ $CASE != number ]] || num=333333333333
 [[ $CASE != deleted ]] || status=DELETE_REQUESTED
 printf '%s\t%s\n' "$num" "$status" ;;
"compute instances"|"compute instance-groups"|"container clusters") exit 0 ;;
*) exit 9 ;;
esac
""")
            cli.chmod(0o700)
            env = dict(
                PATH=tmp + ":/bin:/usr/bin",
                CASE=case,
                EXPECTED_GCP_ACCOUNT="test@example.invalid",
                EXPECTED_GCP_PROJECT_ID="sample-iac-dev-049",
                EXPECTED_GCP_PROJECT_NUMBER="111111111111",
            )
            r = subprocess.run(
                ["bash", ROOT / "examples/gcp-compute-diagnostics.sh.example"],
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
