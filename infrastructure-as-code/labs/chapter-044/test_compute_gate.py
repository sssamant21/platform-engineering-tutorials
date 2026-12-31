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
KNOWN = {'terraform_data.aks_contract': {'acr_private': True,
                                 'aks_private_cluster': True,
                                 'oidc_issuer_enabled': True,
                                 'workload_identity_enabled': True},
 'terraform_data.application_contract': {'autoscaling_enabled': True,
                                         'image_digest_pinned': True,
                                         'pdb_enabled': True,
                                         'private_database_access': True},
 'terraform_data.compute_contract': {'availability_zones': ['1', '2'],
                                     'location': 'eastus2',
                                     'node_count': 2,
                                     'node_vm_size': 'Standard_D4s_v5',
                                     'subscription_id': '22222222-2222-4222-8222-222222222222',
                                     'tags': {'Environment': 'dev',
                                              'ManagedBy': 'terraform',
                                              'Owner': 'platform-sre'}},
 'terraform_data.operations_contract': {'change_ticket': 'CHG-AZAKS-DEV',
                                        'diagnostics_enabled': True,
                                        'upgrade_reviewed': True}}
DEFERRED = {'terraform_data.aks_contract': {'compute_id': True},
 'terraform_data.application_contract': {'aks_id': True},
 'terraform_data.compute_contract': {},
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

    def test_mismatched_input(self):
        self.row["change"]["after"]["input"].clear()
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

    def test_sku(self):
        self.bad(lambda m: m["compute"].update(vm_sku="Standard_B1s"))

    def test_node_count(self):
        self.bad(lambda m: m["compute"].update(node_count=1))

    def test_node_count_float(self):
        self.bad(lambda m: m["compute"].update(node_count=3.5))

    def test_zones(self):
        self.bad(lambda m: m["compute"].update(availability_zones=["1"]))

    def test_zones_invalid(self):
        self.bad(lambda m: m["compute"].update(availability_zones=["1", "4"]))

    def test_health_probe(self):
        self.bad(lambda m: m["compute"].update(vmss_health_probes=False))

    def test_upgrade(self):
        self.bad(lambda m: m["compute"].update(upgrade_reviewed=False))

    def test_no_compute(self):
        self.bad(lambda m: m.pop("compute"))

    def test_private_cluster(self):
        self.bad(lambda m: m["aks"].update(private_cluster=False))

    def test_oidc_issuer_enabled(self):
        self.bad(lambda m: m["aks"].update(oidc_issuer_enabled=False))

    def test_workload_identity_enabled(self):
        self.bad(lambda m: m["aks"].update(workload_identity_enabled=False))

    def test_kubernetes_version_reviewed(self):
        self.bad(lambda m: m["aks"].update(kubernetes_version_reviewed=False))

    def test_system_pool_dedicated(self):
        self.bad(lambda m: m["aks"].update(system_pool_dedicated=False))

    def test_autoscaler_enabled(self):
        self.bad(lambda m: m["aks"].update(autoscaler_enabled=False))

    def test_network_model_reviewed(self):
        self.bad(lambda m: m["aks"].update(network_model_reviewed=False))

    def test_no_aks(self):
        self.bad(lambda m: m.pop("aks"))

    def test_image_digest_pinned(self):
        self.bad(lambda m: m["application"].update(image_digest_pinned=False))

    def test_acr_private(self):
        self.bad(lambda m: m["application"].update(acr_private=False))

    def test_acr_identity_reviewed(self):
        self.bad(lambda m: m["application"].update(acr_identity_reviewed=False))

    def test_pdb_enabled(self):
        self.bad(lambda m: m["application"].update(pdb_enabled=False))

    def test_private_database_access(self):
        self.bad(lambda m: m["application"].update(private_database_access=False))

    def test_ingress_tls_enabled(self):
        self.bad(lambda m: m["application"].update(ingress_tls_enabled=False))

    def test_replicas(self):
        self.bad(lambda m: m["application"].update(replicas=1))

    def test_replicas_float(self):
        self.bad(lambda m: m["application"].update(replicas=3.5))

    def test_no_application(self):
        self.bad(lambda m: m.pop("application"))

    def test_diagnostics_enabled(self):
        self.bad(lambda m: m["audit"].update(diagnostics_enabled=False))

    def test_alerting_enabled(self):
        self.bad(lambda m: m["audit"].update(alerting_enabled=False))

    def test_slo_reviewed(self):
        self.bad(lambda m: m["audit"].update(slo_reviewed=False))

    def test_dbre_connection_tested(self):
        self.bad(lambda m: m["audit"].update(dbre_connection_tested=False))

    def test_rollback_drill_passed(self):
        self.bad(lambda m: m["audit"].update(rollback_drill_passed=False))

    def test_no_audit(self):
        self.bad(lambda m: m.pop("audit"))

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
            lambda p: p["resource_changes"][0].update(type="azurerm_kubernetes_cluster")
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
                subscription_id=sub, state_namespace="iac-prod-" + sub + "-compute"
            )
        )

    def test_invalid_environment(self):
        self.bad(lambda m: m.update(environment="["))

    def test_modified_policy(self):
        for k, v in (
            ("require_oidc", 1),
            ("db_budget", 999),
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
        from compute_gate import unique

        with self.assertRaises(ValueError):
            json.loads('{"a":1,"a":2}', object_pairs_hook=unique)

    def test_dev(self):
        from compute_gate import DEV, plan_errors

        p = copy.deepcopy(PLAN)
        p["variables"] = {k: {"value": v} for k, v in DEV.items()}
        for item in p["resource_changes"]:
            item["change"]["actions"] = ["create"]
            set_create_fields(item)
        self.assertEqual(plan_errors(p, True), [])
        for k, v in (
            ("subscription_id", SAFE["subscription_id"]),
            ("pdb_enabled", 1),
            ("aks_private_cluster", False),
        ):
            q = copy.deepcopy(p)
            q["variables"][k]["value"] = v
            self.assertTrue(plan_errors(q, True))
        p["resource_changes"][0]["provider_name"] = "foreign"
        self.assertTrue(plan_errors(p, True))

    def test_duplicate_zones(self):
        for z in (["1", "1", "2"], [1, 2], ["1", {}]):
            self.bad(lambda m: m["compute"].update(availability_zones=z))

    def test_digest(self):
        for v in (
            "demo:latest",
            "example.azurecr.io/orders@sha256:aaa",
            "other.azurecr.io/orders@sha256:" + "b" * 64,
            None,
        ):
            self.bad(lambda m: m["application"].update(image=v))

    def test_version(self):
        for v in ("1.35", "1.35.01", "1.34.1", "latest", True):
            self.bad(lambda m: m["aks"].update(kubernetes_version=v))

    def test_budget(self):
        for k, v in (
            ("pool_per_pod", 21),
            ("terminating_pods", 3),
            ("hpa_max", 11),
            ("rollout_surge", 4),
        ):
            self.bad(lambda m: m["application"].update({k: v}))

    def test_pdb(self):
        for v in (True, 1, 3, 4):
            self.bad(lambda m: m["application"].update(pdb_min_available=v))

    def test_bad_scaling(self):
        for k, v in (
            ("hpa_min", 4),
            ("hpa_max", 2),
            ("terminating_pods", -1),
            ("pool_per_pod", 0),
            ("rollout_surge", False),
        ):
            self.bad(lambda m: m["application"].update({k: v}))

    def test_user_pool(self):
        for k, v in (
            ("user_pool_min", 11),
            ("user_pool_max", 2),
            ("node_surge", 0),
            ("node_surge", True),
        ):
            self.bad(lambda m: m["aks"].update({k: v}))

    def test_dev_minimum(self):
        sub = POLICY["subscriptions"]["dev"]
        m = dict(
            SAFE,
            environment="dev",
            subscription_id=sub,
            state_namespace="iac-dev-" + sub + "-compute",
            tags=dict(SAFE["tags"], Environment="dev"),
            compute=dict(SAFE["compute"], node_count=2, availability_zones=["1", "2"]),
        )
        self.assertFalse(validate(m, PLAN, POLICY))
        m["compute"]["availability_zones"].append("3")
        self.assertTrue(validate(m, PLAN, POLICY))


if __name__ == "__main__":
    unittest.main()
