import copy,json,unittest
from pathlib import Path
from quality_gate import validate
ROOT=Path(__file__).parent
SAFE=json.loads((ROOT/"fixtures/architecture-safe.json").read_text())
UNSAFE=json.loads((ROOT/"fixtures/architecture-unsafe.json").read_text())
PLAN=json.loads((ROOT/"fixtures/plan-safe.json").read_text())
DESTRUCTIVE=json.loads((ROOT/"fixtures/plan-destructive.json").read_text())
POLICY=json.loads((ROOT/"quality-policy.json").read_text())
class QualityGateTests(unittest.TestCase):
    def bad(self,fn):
        m=copy.deepcopy(SAFE);fn(m);self.assertTrue(validate(m,PLAN,POLICY))
    def bad_plan(self,fn):
        p=copy.deepcopy(PLAN);fn(p);self.assertTrue(validate(SAFE,p,POLICY))
    def test_safe(self):self.assertEqual(validate(SAFE,PLAN,POLICY),[])
    def test_unsafe(self):self.assertTrue(validate(UNSAFE,DESTRUCTIVE,POLICY))
    def test_destructive(self):self.assertTrue(validate(SAFE,DESTRUCTIVE,POLICY))
    def test_invalid_environment(self):self.bad(lambda m:m.update(environment="invalid"))
    def test_missing_ticket(self):self.bad(lambda m:m.update(change_ticket=""))
    def test_missing_owner(self):self.bad(lambda m:m.update(release_owner=""))
    def test_wrong_state(self):self.bad(lambda m:m.update(state_namespace="iac-dev"))
    def test_missing_review(self):self.bad(lambda m:m["attestations"].update(code_reviewed=False))
    def test_missing_native_tests(self):self.bad(lambda m:m["attestations"].update(terraform_tests_passed=False))
    def test_missing_contract_tests(self):self.bad(lambda m:m["attestations"].update(contract_tests_passed=False))
    def test_missing_security_scan(self):self.bad(lambda m:m["attestations"].update(security_scan_passed=False))
    def test_missing_attestations(self):self.bad(lambda m:m.pop("attestations"))
    def test_missing_modules(self):self.bad(lambda m:m.update(modules=[]))
    def test_missing_network(self):self.bad(lambda m:m["modules"].pop(0))
    def test_duplicate_module(self):self.bad(lambda m:m["modules"][1].update(name="network"))
    def test_module_owner(self):self.bad(lambda m:m["modules"][0].update(owner=""))
    def test_schema_version(self):self.bad(lambda m:m["modules"][0].update(schema_version=2))
    def test_bool_schema(self):self.bad(lambda m:m["modules"][0].update(schema_version=True))
    def test_cycle(self):self.bad(lambda m:m["modules"][0].update(depends_on=["application"]))
    def test_unknown_dependency(self):self.bad(lambda m:m["modules"][0].update(depends_on=["missing"]))
    def test_database_dependency(self):self.bad(lambda m:m["modules"][1].update(depends_on=[]))
    def test_application_dependency(self):self.bad(lambda m:m["modules"][2].update(depends_on=[]))
    def test_invalid_dependency(self):self.bad(lambda m:m["modules"][0].update(depends_on="network"))
    def test_prod_replicas(self):self.bad(lambda m:m["database"].update(replicas=1))
    def test_prod_backup(self):self.bad(lambda m:m["database"].update(backup_enabled=False))
    def test_prod_encryption(self):self.bad(lambda m:m["database"].update(encryption_enabled=False))
    def test_missing_database(self):self.bad(lambda m:m.pop("database"))
    def test_delete(self):self.bad_plan(lambda p:p["resource_changes"][0]["change"].update(actions=["delete"]))
    def test_reverse_replace(self):self.bad_plan(lambda p:p["resource_changes"][0]["change"].update(actions=["create","delete"]))
    def test_bad_action(self):self.bad_plan(lambda p:p["resource_changes"][0]["change"].update(actions=["destroy"]))
    def test_unapproved_type(self):self.bad_plan(lambda p:p["resource_changes"][0].update(type="aws_db_instance"))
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

    def test_weakened_policy(self):
        self.assertTrue(validate(SAFE, PLAN, dict(POLICY, required_attestations=["code_reviewed"])))

    def test_invalid_dev(self):
        self.assertTrue(validate(dict(SAFE, environment="dev", state_namespace="iac-dev", database={}), PLAN, POLICY))

    def test_duplicate_key(self):
        from quality_gate import unique
        with self.assertRaises(ValueError):
            json.loads('{"a":1,"a":2}', object_pairs_hook=unique)


from check_runs import EXPECTED, passed
from quality_gate import DEV, plan_errors


def initial():
    p = copy.deepcopy(PLAN)
    p["variables"] = {k: {"value":v} for k,v in DEV.items()}
    for r in p["resource_changes"]:
        r["change"] = {"actions":["create"], "before":None}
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


def events():
    runs = [{"type":"test_run", "test_run":{"path":"tests/"+f, "run":name, "status":"pass",
                                             "progress":"complete"}} for f,name in sorted(EXPECTED)]
    return runs + [{"type":"test_summary", "test_summary":{"status":"pass", "passed":len(runs),
                                                           "skipped":0, "failed":0, "errored":0}}]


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

    def test_wrong_test_directory(self):
        data = events()
        data[0]["test_run"]["path"] = "unreviewed/" + data[0]["test_run"]["path"].split("/")[-1]
        self.assertFalse(passed(map(json.dumps, data)))

    def test_initial(self):
        self.assertFalse(plan_errors(initial(), True))

    def test_fixture_rejected_for_apply(self):
        self.assertTrue(plan_errors(PLAN, True))

    def test_wrong_inputs(self):
        for k,v in (("environment","prod"), ("backup_enabled",1), ("database_replicas",0)):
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

    def test_inputs_match(self):
        for line in (ROOT/"environments/dev.tfvars").read_text().splitlines():
            key, value = line.split("=", 1)
            self.assertEqual(DEV[key.strip()], json.loads(value))

    def test_run_inventory(self):
        import re
        names = [(p.name, run) for p in (ROOT/"tests").glob("*.tftest.hcl")
                 for run in re.findall(r'^run "([^"]+)"',p.read_text(),re.M)]
        self.assertCountEqual(names, EXPECTED)

    def test_all_pass(self):
        self.assertTrue(passed(map(json.dumps, events())))

    def test_missing(self):
        self.assertFalse(passed(map(json.dumps, events()[1:])))

    def test_duplicate(self):
        self.assertFalse(passed(map(json.dumps, events()[:1]+events())))

    def test_skipped(self):
        data = events()
        data[0]["test_run"]["status"] = "skip"
        self.assertFalse(passed(map(json.dumps, data)))

    def test_no_summary(self):
        self.assertFalse(passed(map(json.dumps, events()[:-1])))

    def test_bad_counts(self):
        for k in ("skipped","failed","errored","passed"):
            data = events()
            data[-1]["test_summary"][k] = 1
            self.assertFalse(passed(map(json.dumps, data)))


if __name__ == "__main__":
    unittest.main()
