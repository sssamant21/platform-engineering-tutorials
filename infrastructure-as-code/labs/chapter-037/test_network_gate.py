import copy,json,unittest
from pathlib import Path
from network_gate import validate
ROOT=Path(__file__).parent
SAFE=json.loads((ROOT/"fixtures/network-safe.json").read_text())
UNSAFE=json.loads((ROOT/"fixtures/network-unsafe.json").read_text())
PLAN=json.loads((ROOT/"fixtures/plan-safe.json").read_text())
DESTRUCTIVE=json.loads((ROOT/"fixtures/plan-destructive.json").read_text())
POLICY=json.loads((ROOT/"network-policy.json").read_text())
class NetworkGateTests(unittest.TestCase):
    def bad(self,fn):
        m=copy.deepcopy(SAFE);fn(m);self.assertTrue(validate(m,PLAN,POLICY))
    def bad_plan(self,fn):
        p=copy.deepcopy(PLAN);fn(p);self.assertTrue(validate(SAFE,p,POLICY))
    def test_safe(self):self.assertEqual(validate(SAFE,PLAN,POLICY),[])
    def test_unsafe(self):self.assertTrue(validate(UNSAFE,DESTRUCTIVE,POLICY))
    def test_destructive(self):self.assertTrue(validate(SAFE,DESTRUCTIVE,POLICY))
    def test_environment(self):self.bad(lambda m:m.update(environment="invalid"))
    def test_owner(self):self.bad(lambda m:m.update(owner=""))
    def test_ticket(self):self.bad(lambda m:m.update(change_ticket=""))
    def test_state_namespace(self):self.bad(lambda m:m.update(state_namespace="iac-dev-network"))
    def test_vpc_cidr(self):self.bad(lambda m:m.update(vpc_cidr="bad"))
    def test_vpc_noncanonical(self):self.bad(lambda m:m.update(vpc_cidr="10.90.1.0/16"))
    def test_one_az(self):self.bad(lambda m:m.update(availability_zones=["us-east-1a"]))
    def test_duplicate_az(self):self.bad(lambda m:m.update(availability_zones=["us-east-1a","us-east-1a"]))
    def test_missing_subnets(self):self.bad(lambda m:m.update(subnets=[]))
    def test_subnet_overlap(self):self.bad(lambda m:m["subnets"][5].update(cidr="10.90.20.0/24"))
    def test_subnet_outside_vpc(self):self.bad(lambda m:m["subnets"][0].update(cidr="10.100.0.0/24"))
    def test_subnet_bad_cidr(self):self.bad(lambda m:m["subnets"][0].update(cidr="bad"))
    def test_subnet_az(self):self.bad(lambda m:m["subnets"][0].update(az="us-east-1c"))
    def test_subnet_tier(self):self.bad(lambda m:m["subnets"][0].update(tier="untrusted"))
    def test_duplicate_subnet_name(self):self.bad(lambda m:m["subnets"][1].update(name="public_a"))
    def test_missing_db_az(self):self.bad(lambda m:m["subnets"][5].update(az="us-east-1a"))
    def test_missing_public_az(self):self.bad(lambda m:m["subnets"][1].update(az="us-east-1a"))
    def test_public_route(self):self.bad(lambda m:m["routes"].update(public_default="none"))
    def test_app_route(self):self.bad(lambda m:m["routes"].update(application_default="igw"))
    def test_db_route(self):self.bad(lambda m:m["routes"].update(database_default="igw"))
    def test_nat_wrong_az(self):self.bad(lambda m:m["routes"]["nat_by_az"].update({"us-east-1a":"us-east-1b"}))
    def test_nat_missing(self):self.bad(lambda m:m["routes"].update(nat_by_az={}))
    def test_public_db_ingress(self):self.bad(lambda m:m["security"].update(database_public_ingress=True))
    def test_flow_logs(self):self.bad(lambda m:m["security"].update(flow_logs_enabled=False))
    def test_s3_endpoint(self):self.bad(lambda m:m["security"].update(s3_endpoint_enabled=False))
    def test_least_privilege(self):self.bad(lambda m:m["security"].update(least_privilege_reviewed=False))
    def test_no_security(self):self.bad(lambda m:m.pop("security"))
    def test_environment_tag(self):self.bad(lambda m:m["tags"].update(Environment="dev"))
    def test_owner_tag(self):self.bad(lambda m:m["tags"].update(Owner=""))
    def test_managedby_tag(self):self.bad(lambda m:m["tags"].update(ManagedBy="manual"))
    def test_no_tags(self):self.bad(lambda m:m.pop("tags"))
    def test_delete(self):self.bad_plan(lambda p:p["resource_changes"][0]["change"].update(actions=["delete"]))
    def test_replace(self):self.bad_plan(lambda p:p["resource_changes"][0]["change"].update(actions=["create","delete"]))
    def test_invalid_action(self):self.bad_plan(lambda p:p["resource_changes"][0]["change"].update(actions=["destroy"]))
    def test_unapproved_resource(self):self.bad_plan(lambda p:p["resource_changes"][0].update(type="aws_subnet"))
    def test_missing_plan(self):self.assertTrue(validate(SAFE,{},POLICY))
    def test_bad_manifest(self):self.assertTrue(validate([],PLAN,POLICY))
    def test_fail_open_policy(self):
        p=copy.deepcopy(POLICY);p["deny_destructive_actions"]=False;self.assertTrue(validate(SAFE,PLAN,p))
    def test_noop_allowed(self):
        p=copy.deepcopy(PLAN);p["resource_changes"][0]["change"]["actions"]=["no-op"];self.assertEqual(validate(SAFE,p,POLICY),[])
    def test_empty(self):
        self.bad_plan(lambda p: p.update(resource_changes=[]))

    def test_duplicate_address(self):
        self.bad_plan(lambda p: p["resource_changes"].__setitem__(2, p["resource_changes"][0]))

    def test_flags(self):
        for key, value in (("errored", True), ("complete", False), ("applyable", False),
                           ("format_version", "2.0"), ("deferred_changes", [{}])):
            self.bad_plan(lambda p: p.update({key:value}))

    def test_unexpected_actions(self):
        for actions in (["forget"], ["read", "update"], ["create"], ["update"]):
            self.bad_plan(lambda p: p["resource_changes"][0]["change"].update(actions=actions))

    def test_duplicate_key(self):
        from network_gate import unique
        with self.assertRaises(ValueError):
            json.loads('{"a":1,"a":2}', object_pairs_hook=unique)


from network_gate import DEV, EXPECTED_INPUTS, plan_errors


def initial():
    p = copy.deepcopy(PLAN)
    p["variables"] = {k: {"value":v} for k,v in DEV.items()}
    for r in p["resource_changes"]:
        r["change"] = {"actions":["create"], "before":None}
        if r["address"] in EXPECTED_INPUTS:
            r["change"]["after"] = {"input":copy.deepcopy(EXPECTED_INPUTS[r["address"]])}
        r["change"].setdefault("after", {})
        address = r["address"]
        resource = address.split("terraform_data.")[-1]
        r["name"] = resource.split("[")[0]
        if "[" in resource:
            r["index"] = resource.split('"')[1]
        if address.startswith("module."):
            r["module_address"] = address.split(".terraform_data.")[0]
        r["provider_name"] = "terraform.io/builtin/terraform"
    return p


class IntegrationChecks(unittest.TestCase):
    def test_contradictory_instance_metadata(self):
        for key, value in (("name", "other"), ("module_address", "module.other"), ("index", 99)):
            plan = initial()
            plan["resource_changes"][0][key] = value
            self.assertTrue(plan_errors(plan, True), key)

    def test_unreviewed_replacement_trigger(self):
        plan = initial()
        change = plan["resource_changes"][0]["change"]
        change.setdefault("after", {})["triggers_replace"] = ["other"]
        self.assertTrue(plan_errors(plan, True))

    def test_unknown_trigger(self):
        plan = initial()
        plan["resource_changes"][0]["change"]["after_unknown"] = {"triggers_replace": True}
        self.assertTrue(plan_errors(plan, True))

    def test_generated_import(self):
        plan = initial()
        plan["resource_changes"][0]["change"]["generated_config"] = "unexpected"
        self.assertTrue(plan_errors(plan, True))

    def test_unknown_control(self):
        plan = initial()
        row = next(x for x in plan["resource_changes"] if x["address"] == "terraform_data.routing_contract")
        row["change"]["after_unknown"] = {"input": {"database_default_route": True}}
        self.assertTrue(plan_errors(plan, True))

    def test_initial(self):
        self.assertFalse(plan_errors(initial(), True))

    def test_unsafe_planned_values(self):
        for i,key,value in ((1,"database_default_route","igw"), (2,"database_public_ingress",True),
                            (2,"database_ingress",{}), (2,"flow_logs_enabled", False)):
            p = initial()
            p["resource_changes"][i]["change"]["after"]["input"][key] = value
            self.assertTrue(plan_errors(p, True))

    def test_unknown_routing(self):
        p = initial()
        del p["resource_changes"][1]["change"]["after"]
        self.assertTrue(plan_errors(p, True))

    def test_fixture_rejected_for_apply(self):
        self.assertTrue(plan_errors(PLAN, True))

    def test_wrong_inputs(self):
        for k,v in (("environment","prod"), ("flow_logs_enabled",1), ("database_public_ingress",True)):
            p = initial()
            p["variables"][k]["value"] = v
            self.assertTrue(plan_errors(p, True))

    def test_replacement(self):
        p = initial()
        p["resource_changes"][1]["change"]["actions"] = ["delete", "create"]
        self.assertTrue(plan_errors(p, True))

    def test_foreign_provider(self):
        p = initial()
        p["resource_changes"][0]["provider_name"] = "external"
        self.assertTrue(plan_errors(p, True))


    def test_missing_edge(self):
        m = copy.deepcopy(SAFE)
        m["security"]["database_ingress"] = []
        self.assertTrue(validate(m, PLAN, POLICY))

    def test_cidr_sources(self):
        for source in ("0.0.0.0/0", "::/0", "10.90.0.0/16"):
            m = copy.deepcopy(SAFE)
            m["security"]["database_ingress"][0]["source_group"] = source
            self.assertTrue(validate(m, PLAN, POLICY))

    def test_extra_rule(self):
        m = copy.deepcopy(SAFE)
        m["security"]["database_ingress"].append({"source_group":"public"})
        self.assertTrue(validate(m, PLAN, POLICY))

    def test_extra_route(self):
        m = copy.deepcopy(SAFE)
        m["routes"]["database_ipv6_default"] = "igw"
        self.assertTrue(validate(m, PLAN, POLICY))

    def test_endpoints_only(self):
        m = copy.deepcopy(SAFE)
        m["routes"]["application_default"] = "endpoints-only"
        self.assertTrue(validate(m, PLAN, POLICY))
        m["routes"]["nat_by_az"] = {}
        self.assertFalse(validate(m, PLAN, POLICY))

    def test_bad_zone(self):
        for value in ([], {}, " ", "us-west-2a"):
            m = copy.deepcopy(SAFE)
            m["subnets"][0]["az"] = value
            self.assertTrue(validate(m, PLAN, POLICY))

    def test_bad_prefixes(self):
        for cidr in ("10.90.0.0/29", "10.90.0.0/32", "10.90.0.1/24", "::/0", 0):
            m = copy.deepcopy(SAFE)
            m["subnets"][0]["cidr"] = cidr
            self.assertTrue(validate(m, PLAN, POLICY))

    def test_aws_limits(self):
        from network_gate import network
        for prefix in (16, 28):
            self.assertEqual(network(f"10.90.0.0/{prefix}").prefixlen, prefix)
        with self.assertRaises(ValueError):
            network("10.90.0.0/15")

    def test_nested_overlap(self):
        m = copy.deepcopy(SAFE)
        m["subnets"][1]["cidr"] = "10.90.0.128/25"
        self.assertTrue(validate(m, PLAN, POLICY))

    def test_subnet_move(self):
        p = initial()
        p["variables"]["subnets"]["value"] = copy.deepcopy(DEV["subnets"])
        p["variables"]["subnets"]["value"]["db_b"]["az"] = "us-east-1a"
        self.assertTrue(plan_errors(p, True))

    def test_inventory(self):
        import re
        raw = (ROOT/"environments/dev.tfvars").read_text()
        groups = re.findall(r'(\w+) += \{ cidr = "([^"]+)", az = "([^"]+)", tier = "([^"]+)"',raw)
        self.assertEqual({k:dict(cidr=c,az=a,tier=t) for k,c,a,t in groups}, DEV["subnets"])

    def test_policy_mutation(self):
        for key in ("required_tiers","required_tags","allowed_resource_types"):
            self.assertTrue(validate(SAFE, PLAN, dict(POLICY, **{key:[]})))


if __name__ == "__main__":
    unittest.main()
