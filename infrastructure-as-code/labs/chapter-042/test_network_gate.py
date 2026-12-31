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
KNOWN = {'terraform_data.observability_contract': {'change_ticket': 'CHG-AZNET-DEV',
                                           'flow_logs_enabled': True},
 'terraform_data.private_connectivity_contract': {'database_subnet_delegated': True,
                                                  'private_dns_linked': True,
                                                  'private_endpoint_enabled': True,
                                                  'public_database_access_disabled': True},
 'terraform_data.security_contract': {'nsg_reviewed': True, 'udr_reviewed': True},
 'terraform_data.vnet_contract': {'location': 'eastus2',
                                  'subnet_cidrs': ['10.42.0.0/22',
                                                   '10.42.4.0/24',
                                                   '10.42.5.0/24',
                                                   '10.42.6.0/24'],
                                  'subscription_id': '22222222-2222-4222-8222-222222222222',
                                  'tags': {'Environment': 'dev',
                                           'ManagedBy': 'terraform',
                                           'Owner': 'network-sre'},
                                  'vnet_cidr': '10.42.0.0/16'}}
DEFERRED = {'terraform_data.observability_contract': {'connectivity_id': True},
 'terraform_data.private_connectivity_contract': {'security_id': True},
 'terraform_data.security_contract': {'vnet_id': True},
 'terraform_data.vnet_contract': {}}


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
        self.bad(lambda m: m.update(environment="unknown"))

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

    def test_vnet_invalid(self):
        self.bad(lambda m: m.update(vnet_cidr="bad"))

    def test_vnet_public(self):
        self.bad(lambda m: m.update(vnet_cidr="8.8.0.0/16"))

    def test_vnet_noncanonical(self):
        self.bad(lambda m: m.update(vnet_cidr="10.52.1.0/16"))

    def test_subnet_overlap(self):
        self.bad(lambda m: m["subnets"].update(app="10.52.0.0/24"))

    def test_subnet_outside(self):
        self.bad(lambda m: m["subnets"].update(app="10.53.0.0/24"))

    def test_subnet_invalid(self):
        self.bad(lambda m: m["subnets"].update(app="invalid"))

    def test_subnet_small(self):
        self.bad(lambda m: m["subnets"].update(app="10.52.7.0/29"))

    def test_subnet_public(self):
        self.bad(lambda m: m["subnets"].update(app="8.8.8.0/24"))

    def test_subnet_missing(self):
        self.bad(lambda m: m["subnets"].pop("app"))

    def test_no_subnets(self):
        self.bad(lambda m: m.pop("subnets"))

    def test_nsg_review(self):
        self.bad(lambda m: m["security"].update(nsg_reviewed=False))

    def test_management_public(self):
        self.bad(lambda m: m["security"].update(management_ports_public=True))

    def test_any_any(self):
        self.bad(lambda m: m["security"].update(allow_any_any_inbound=True))

    def test_udr_review(self):
        self.bad(lambda m: m["security"].update(udr_reviewed=False))

    def test_next_hop(self):
        self.bad(lambda m: m["security"].update(forced_tunnel_next_hop_reviewed=False))

    def test_nat_review(self):
        self.bad(lambda m: m["security"].update(nat_reviewed=False))

    def test_no_security(self):
        self.bad(lambda m: m.pop("security"))

    def test_private_endpoint(self):
        self.bad(
            lambda m: m["private_connectivity"].update(private_endpoint_enabled=False)
        )

    def test_dns_link(self):
        self.bad(
            lambda m: m["private_connectivity"].update(private_dns_zone_linked=False)
        )

    def test_dns_resolution(self):
        self.bad(
            lambda m: m["private_connectivity"].update(
                private_dns_resolution_tested=False
            )
        )

    def test_database_delegation(self):
        self.bad(
            lambda m: m["private_connectivity"].update(database_subnet_delegated=False)
        )

    def test_public_database(self):
        self.bad(
            lambda m: m["private_connectivity"].update(
                public_database_access_disabled=False
            )
        )

    def test_endpoint_approval(self):
        self.bad(
            lambda m: m["private_connectivity"].update(private_endpoint_approved=False)
        )

    def test_no_connectivity(self):
        self.bad(lambda m: m.pop("private_connectivity"))

    def test_flow_logs(self):
        self.bad(lambda m: m["audit"].update(flow_logs_enabled=False))

    def test_network_watcher(self):
        self.bad(lambda m: m["audit"].update(network_watcher_enabled=False))

    def test_security_review(self):
        self.bad(lambda m: m["audit"].update(security_reviewed=False))

    def test_dbre_probe(self):
        self.bad(lambda m: m["audit"].update(dbre_connectivity_tested=False))

    def test_no_audit(self):
        self.bad(lambda m: m.pop("audit"))

    def test_tag_environment(self):
        self.bad(lambda m: m["tags"].update(Environment="dev"))

    def test_tag_owner(self):
        self.bad(lambda m: m["tags"].update(Owner=""))

    def test_tag_managedby(self):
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

    def test_bad_action(self):
        self.bad_plan(
            lambda p: p["resource_changes"][0]["change"].update(actions=["destroy"])
        )

    def test_resource_type(self):
        self.bad_plan(
            lambda p: p["resource_changes"][0].update(type="azurerm_virtual_network")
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
                subscription_id=sub, state_namespace="iac-prod-" + sub + "-network"
            )
        )

    def test_invalid_environment(self):
        self.bad(lambda m: m.update(environment="["))

    def test_modified_policy(self):
        for k, v in (
            ("require_ticket", 1),
            ("firewall", "10.1.1.1"),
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
            ("subscription_id", SAFE["subscription_id"]),
            ("nsg_reviewed", 1),
            ("private_dns_linked", False),
        ):
            q = copy.deepcopy(p)
            q["variables"][k]["value"] = v
            self.assertTrue(plan_errors(q, True))
        p["resource_changes"][0]["provider_name"] = "foreign"
        self.assertTrue(plan_errors(p, True))

    def test_extra(self):
        self.bad(lambda m: m["subnets"].update(extra=m["subnets"]["app"]))

    def test_special_ranges(self):
        for prefix in ("127.52.", "10.10.", "169.254."):
            m = json.loads(json.dumps(SAFE).replace("10.52.", prefix))
            self.assertTrue(validate(m, PLAN, POLICY))

    def test_aks_capacity(self):
        self.bad(lambda m: m["subnets"].update(aks="10.52.0.0/23"))

    def test_ip(self):
        for ip in ("10.52.5.0", "10.52.5.3", "10.52.5.255", "10.52.6.4", None, True):
            self.bad(lambda m: m["private_connectivity"].update(blob_endpoint_ip=ip))

    def test_delegation(self):
        self.bad(lambda m: m["private_connectivity"].update(delegation="other"))

    def test_zone(self):
        self.bad(
            lambda m: m["private_connectivity"].update(
                blob_zone="blob.core.windows.net"
            )
        )

    def test_route_value(self):
        for key, value in (
            ("ip", "10.52.4.4"),
            ("prefix", "10.0.0.0/8"),
            ("type", "Internet"),
        ):
            self.bad(lambda m: m["security"]["app_default_route"].update({key: value}))

    def test_ingress(self):
        for key, value in (
            ("source", "*"),
            ("port", 22),
            ("priority", 4096),
            ("protocol", "*"),
        ):
            self.bad(lambda m: m["security"]["app_inbound"][0].update({key: value}))

    def test_missing_deny(self):
        self.bad(lambda m: m["security"]["app_inbound"].pop())

    def test_subnet_capacity_boundary(self):
        m = copy.deepcopy(SAFE)
        m["subnets"]["database"] = "10.52.6.0/27"
        self.assertFalse(validate(m, PLAN, POLICY))
        m["subnets"]["database"] = "10.52.6.0/28"
        self.assertTrue(validate(m, PLAN, POLICY))


if __name__ == "__main__":
    unittest.main()
