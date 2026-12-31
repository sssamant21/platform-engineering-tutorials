import copy, json, unittest
from pathlib import Path
from network_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/network-safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/network-unsafe.json").read_text())
PLAN = json.loads((ROOT / "fixtures/plan-safe.json").read_text())
DESTRUCTIVE = json.loads((ROOT / "fixtures/plan-destructive.json").read_text())
POLICY = json.loads((ROOT / "network-policy.json").read_text())



# Independent fixtures for the local first-create path.
KNOWN = {'terraform_data.connectivity_contract': {'cloud_dns_reviewed': True,
                                          'cloud_nat_enabled': True,
                                          'hybrid_routes_reviewed': True,
                                          'private_service_connect_reviewed': True},
 'terraform_data.firewall_contract': {'database_public_ingress': False,
                                      'firewall_logging': True,
                                      'firewall_restricted': True,
                                      'ssh_public_ingress': False},
 'terraform_data.operations_contract': {'change_ticket': 'CHG-GCP-NET-DEV',
                                        'dbre_approved': True,
                                        'monitoring_enabled': True,
                                        'security_approved': True,
                                        'vpc_flow_logs_enabled': True},
 'terraform_data.vpc_contract': {'custom_mode': True,
                                 'labels': {'environment': 'dev',
                                            'managed-by': 'terraform',
                                            'owner': 'network-sre'},
                                 'pod_cidr': '10.68.0.0/16',
                                 'private_google_access': True,
                                 'project_id': 'sample-iac-dev-047',
                                 'region': 'us-central1',
                                 'services_cidr': '10.69.0.0/20',
                                 'subnet_cidr': '10.64.0.0/20'}}
DEFERRED = {'terraform_data.connectivity_contract': {'firewall_id': True},
 'terraform_data.firewall_contract': {'vpc_id': True},
 'terraform_data.operations_contract': {'connectivity_id': True},
 'terraform_data.vpc_contract': {}}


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
        from network_gate import DEV, plan_errors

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


class NetworkGateTests(unittest.TestCase):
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

    def test_vpc_custom_mode(self):
        self.bad(lambda m: m["vpc"].update(custom_mode=False))

    def test_vpc_shared_vpc_reviewed(self):
        self.bad(lambda m: m["vpc"].update(shared_vpc_reviewed=False))

    def test_vpc_private_google_access(self):
        self.bad(lambda m: m["vpc"].update(private_google_access=False))

    def test_vpc_secondary_ranges_reviewed(self):
        self.bad(lambda m: m["vpc"].update(secondary_ranges_reviewed=False))

    def test_no_vpc(self):
        self.bad(lambda m: m.pop("vpc"))

    def test_firewall_restricted(self):
        self.bad(lambda m: m["firewall"].update(restricted=False))

    def test_firewall_logging(self):
        self.bad(lambda m: m["firewall"].update(logging=False))

    def test_firewall_least_privilege_targets(self):
        self.bad(lambda m: m["firewall"].update(least_privilege_targets=False))

    def test_firewall_hierarchical_policy_reviewed(self):
        self.bad(lambda m: m["firewall"].update(hierarchical_policy_reviewed=False))

    def test_no_firewall(self):
        self.bad(lambda m: m.pop("firewall"))

    def test_connectivity_cloud_nat_enabled(self):
        self.bad(lambda m: m["connectivity"].update(cloud_nat_enabled=False))

    def test_connectivity_nat_capacity_reviewed(self):
        self.bad(lambda m: m["connectivity"].update(nat_capacity_reviewed=False))

    def test_connectivity_private_service_connect_reviewed(self):
        self.bad(
            lambda m: m["connectivity"].update(private_service_connect_reviewed=False)
        )

    def test_connectivity_cloud_dns_reviewed(self):
        self.bad(lambda m: m["connectivity"].update(cloud_dns_reviewed=False))

    def test_connectivity_hybrid_routes_reviewed(self):
        self.bad(lambda m: m["connectivity"].update(hybrid_routes_reviewed=False))

    def test_connectivity_peering_nontransitive_reviewed(self):
        self.bad(
            lambda m: m["connectivity"].update(peering_nontransitive_reviewed=False)
        )

    def test_no_connectivity(self):
        self.bad(lambda m: m.pop("connectivity"))

    def test_audit_vpc_flow_logs_enabled(self):
        self.bad(lambda m: m["audit"].update(vpc_flow_logs_enabled=False))

    def test_audit_monitoring_enabled(self):
        self.bad(lambda m: m["audit"].update(monitoring_enabled=False))

    def test_audit_dbre_approved(self):
        self.bad(lambda m: m["audit"].update(dbre_approved=False))

    def test_audit_security_approved(self):
        self.bad(lambda m: m["audit"].update(security_approved=False))

    def test_audit_change_approved(self):
        self.bad(lambda m: m["audit"].update(change_approved=False))

    def test_no_audit(self):
        self.bad(lambda m: m.pop("audit"))

    def test_public_ssh(self):
        self.bad(lambda m: m["firewall"].update(public_ssh_ingress=True))

    def test_public_db(self):
        self.bad(lambda m: m["firewall"].update(public_database_ingress=True))

    def test_subnet_invalid(self):
        self.bad(lambda m: m["vpc"].update(subnet_cidr="not-a-cidr"))

    def test_pod_invalid(self):
        self.bad(lambda m: m["vpc"].update(pod_cidr="0.0.0.0/0"))

    def test_services_invalid(self):
        self.bad(lambda m: m["vpc"].update(services_cidr="not-a-cidr"))

    def test_cidr_overlap(self):
        self.bad(lambda m: m["vpc"].update(pod_cidr="10.84.0.0/16"))

    def test_cidr_overlap_services(self):
        self.bad(lambda m: m["vpc"].update(services_cidr="10.88.0.0/20"))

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
            lambda p: p["resource_changes"][0].update(type="google_compute_network")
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

    def test_invalid_environment(self):
        self.bad(lambda m: m.update(environment="["))

    def test_modified_policy(self):
        for k, v in (
            ("require_nat", 1),
            ("hybrid", "10.0.0.0/8"),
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
        from network_gate import unique

        with self.assertRaises(ValueError):
            json.loads('{"a":1,"a":2}', object_pairs_hook=unique)

    def test_dev(self):
        from network_gate import DEV, plan_errors

        p = copy.deepcopy(PLAN)
        p["variables"] = {k: {"value": v} for k, v in DEV.items()}
        for item in p["resource_changes"]:
            item["change"]["actions"] = ["create"]
            set_create_fields(item)
        self.assertEqual(plan_errors(p, True), [])
        for k, v in (
            ("project_id", SAFE["project_id"]),
            ("firewall_logging", 1),
            ("ssh_public_ingress", True),
        ):
            q = copy.deepcopy(p)
            q["variables"][k]["value"] = v
            self.assertTrue(plan_errors(q, True))
        p["resource_changes"][0]["provider_name"] = "foreign"
        self.assertTrue(plan_errors(p, True))

    def test_dev_project_in_prod(self):
        self.bad(
            lambda m: m.update(
                project_id="sample-iac-dev-047",
                state_namespace="iac-prod-sample-iac-dev-047-network",
            )
        )

    def test_inventory(self):
        from network_gate import check_inventory

        self.assertFalse(
            check_inventory(
                ["10.0.0.0/24", "10.0.1.0/24", "172.16.0.0/16", "192.168.0.0/16"]
            )
        )
        for value in (
            "127.0.0.0/8",
            "169.254.0.0/16",
            "::1/128",
            "10.0.0.1/24",
            "10.0.0.0/25",
            "10.0.0.0/8",
            True,
            None,
        ):
            self.assertTrue(check_inventory(["10.0.0.0/24", value]))

    def test_hybrid_and_psa(self):
        for v in ("10.200.0.0/16", "10.100.0.0/16", "10.68.0.0/16", "127.0.0.0/16"):
            self.bad(lambda m: m["vpc"].update(pod_cidr=v))

    def test_extra_range(self):
        self.bad(lambda m: m["vpc"].update(extra_cidr="10.84.0.0/20"))

    def test_firewall_source(self):
        for v in (["0.0.0.0/0"], ["::/0"], ["10.200.0.0/16"], []):
            self.bad(lambda m: m["firewall"].update(source_ranges=v))

    def test_ports(self):
        for k, v in (
            ("ports", ["22"]),
            ("ports", ["443", "5432"]),
            ("protocol", "all"),
            ("priority", True),
            ("direction", "EGRESS"),
            ("target_service_accounts", []),
            ("source_tags", ["other"]),
        ):
            self.bad(lambda m: m["firewall"].update({k: v}))

    def test_nat_path(self):
        self.bad(lambda m: m["connectivity"].update(nat_region="us-west1"))
        self.bad(lambda m: m["connectivity"].update(nat_next_hop="appliance"))

    def test_allocation_consistency(self):
        from network_gate import DEV

        self.assertEqual(
            [DEV[k] for k in ("subnet_cidr", "pod_cidr", "services_cidr")],
            POLICY["allocations"]["dev"],
        )


if __name__ == "__main__":
    unittest.main()
