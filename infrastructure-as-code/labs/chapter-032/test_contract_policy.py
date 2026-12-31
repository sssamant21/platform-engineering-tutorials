import copy,json,unittest
from pathlib import Path
from contract_policy import validate
ROOT=Path(__file__).parent
SAFE=json.loads((ROOT/"fixtures/contract-safe.json").read_text())
UNSAFE=json.loads((ROOT/"fixtures/contract-unsafe.json").read_text())
PLAN=json.loads((ROOT/"fixtures/plan-safe.json").read_text())
DESTRUCTIVE=json.loads((ROOT/"fixtures/plan-destructive.json").read_text())
POLICY=json.loads((ROOT/"contract-policy.json").read_text())
class ContractPolicyTests(unittest.TestCase):
    def bad(self,fn):
        m=copy.deepcopy(SAFE);fn(m);self.assertTrue(validate(m,PLAN,POLICY))
    def bad_plan(self,fn):
        p=copy.deepcopy(PLAN);fn(p);self.assertTrue(validate(SAFE,p,POLICY))
    def test_safe(self):self.assertEqual(validate(SAFE,PLAN,POLICY),[])
    def test_unsafe(self):self.assertTrue(validate(UNSAFE,DESTRUCTIVE,POLICY))
    def test_destructive(self):self.assertTrue(validate(SAFE,DESTRUCTIVE,POLICY))
    def test_environment(self):self.bad(lambda m:m.update(environment="unknown"))
    def test_ticket(self):self.bad(lambda m:m.update(change_ticket=""))
    def test_empty_modules(self):self.bad(lambda m:m.update(modules=[]))
    def test_missing_module(self):self.bad(lambda m:m["modules"].pop(0))
    def test_duplicate_module(self):self.bad(lambda m:m["modules"][1].update(name="network"))
    def test_missing_owner(self):self.bad(lambda m:m["modules"][0].update(owner=""))
    def test_schema_version(self):self.bad(lambda m:m["modules"][0].update(schema_version=2))
    def test_schema_bool(self):self.bad(lambda m:m["modules"][0].update(schema_version=True))
    def test_missing_input(self):self.bad(lambda m:m["modules"][0].update(inputs=["environment"]))
    def test_missing_output(self):self.bad(lambda m:m["modules"][1].update(outputs=["id"]))
    def test_nullable(self):self.bad(lambda m:m["modules"][0].update(nullable_inputs=["environment"]))
    def test_no_nullable_list(self):self.bad(lambda m:m["modules"][0].pop("nullable_inputs"))
    def test_cycle(self):self.bad(lambda m:m["modules"][0].update(depends_on=["application"]))
    def test_unknown_dependency(self):self.bad(lambda m:m["modules"][0].update(depends_on=["unknown"]))
    def test_database_dependency(self):self.bad(lambda m:m["modules"][1].update(depends_on=[]))
    def test_application_dependency(self):self.bad(lambda m:m["modules"][2].update(depends_on=[]))
    def test_invalid_dependency(self):self.bad(lambda m:m["modules"][0].update(depends_on="network"))
    def test_prod_replicas(self):self.bad(lambda m:m["database"].update(replicas=1))
    def test_prod_backup(self):self.bad(lambda m:m["database"].update(backup_enabled=False))
    def test_prod_encryption(self):self.bad(lambda m:m["database"].update(encryption_enabled=False))
    def test_no_database(self):self.bad(lambda m:m.pop("database"))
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
    def test_malformed_edges(self):
        for value in (None, [{}], ["network", "network"], 1):
            self.bad(lambda m: m["modules"][1].update(depends_on=value))

    def test_missing_policy_contract(self):
        self.assertTrue(validate(SAFE, PLAN, dict(POLICY, required_inputs={})))

    def test_changed_contract(self):
        self.bad(lambda m: m["modules"][1]["inputs"].append("new_required_argument"))

    def test_duplicate_field(self):
        self.bad(lambda m: m["modules"][0]["outputs"].append("owner"))

    def test_dev_replicas(self):
        for value in (True, 0, 1.5):
            m = copy.deepcopy(SAFE)
            m["environment"] = "dev"
            m["database"]["replicas"] = value
            self.assertTrue(validate(m, PLAN, POLICY))

    def test_dev_flags(self):
        m = copy.deepcopy(SAFE)
        m["environment"] = "dev"
        m["database"].update(replicas=1, backup_enabled=False)
        self.assertFalse(validate(m, PLAN, POLICY))
        m["database"]["backup_enabled"] = 1
        self.assertTrue(validate(m, PLAN, POLICY))

    def test_empty(self):
        self.bad_plan(lambda p: p.update(resource_changes=[]))

    def test_incomplete(self):
        self.bad_plan(lambda p: p["resource_changes"].pop())

    def test_duplicate_address(self):
        self.bad_plan(lambda p: p["resource_changes"].__setitem__(2, p["resource_changes"][0]))

    def test_unexpected_action(self):
        for actions in (["forget"], ["read", "update"], ["create"], ["update"]):
            self.bad_plan(lambda p: p["resource_changes"][0]["change"].update(actions=actions))

    def test_flags(self):
        for k,v in (("complete", False), ("errored", True), ("applyable", 1), ("format_version", "2.0")):
            self.bad_plan(lambda p: p.update({k:v}))

    def test_duplicate_keys(self):
        from contract_policy import unique
        with self.assertRaises(ValueError):
            json.loads('{"modules":[],"modules":[]}', object_pairs_hook=unique)

    def test_modules_match_fixtures(self):
        # Source consistency check for the simple blocks in this exercise.
        import re
        for module in SAFE["modules"]:
            folder = ROOT / "modules" / module["name"]
            inputs = re.findall(r'^variable "([^"]+)"', (folder/"variables.tf").read_text(), re.M)
            outputs = re.findall(r"^    (\w+) +=", (folder/"outputs.tf").read_text(), re.M)
            self.assertCountEqual(inputs, module["inputs"])
            self.assertCountEqual(outputs, module["outputs"])

    def test_inventory_matches_sources(self):
        import re
        actual = []
        for name in [""] + POLICY["required_modules"]:
            prefix = f"module.{name}." if name else ""
            path = ROOT/"modules"/name if name else ROOT
            for kind, label in re.findall(r'^resource "(\w+)" "(\w+)"', (path/"main.tf").read_text(), re.M):
                actual.append(prefix + kind + "." + label)
        self.assertCountEqual(actual, [item["address"] for item in PLAN["resource_changes"]])



    def test_dev_missing_controls(self):
        self.assertTrue(validate(dict(SAFE, environment="dev", database={}), PLAN, POLICY))

    def test_optional_interface_removed(self):
        self.bad(lambda m: m["modules"][0]["inputs"].remove("labels"))

    def test_unreviewed_output(self):
        self.bad(lambda m: m["modules"][1]["outputs"].append("password"))

    def test_unknown_module(self):
        self.bad(lambda m: m["modules"][2].update(name="other"))

    def test_invalid_policy(self):
        for k,v in (("required_inputs", {"network": None}), ("required_outputs", {}),
                    ("optional_inputs", []), ("supported_schema_version", True)):
            self.assertTrue(validate(SAFE, PLAN, dict(POLICY, **{k:v})))

    def test_declarations(self):
        import re
        for name in POLICY["required_modules"]:
            child = ROOT/"modules"/name
            raw = (child/"variables.tf").read_text()
            blocks = re.findall(r'^variable "(\w+)" \{(.*?)^\}', raw, re.S | re.M)
            defaults = []
            for field, body in blocks:
                self.assertRegex(body, r"\n  nullable += false")
                if re.search(r"\n  default +=", body):
                    defaults.append(field)
            self.assertCountEqual(defaults, POLICY["optional_inputs"][name])
            self.assertRegex((child/"outputs.tf").read_text(), r"schema_version += 1\n")

    def test_consumer_interface(self):
        import re
        for producer, consumer in (("network", "database"), ("database", "application")):
            raw = (ROOT/"modules"/consumer/"variables.tf").read_text()
            obj = raw.split(f'variable "{producer}"')[1].split("})")[0]
            self.assertCountEqual(re.findall(r"^    (\w+) +=", obj, re.M),
                                  POLICY["required_outputs"][producer])


if __name__ == "__main__":
    unittest.main()
