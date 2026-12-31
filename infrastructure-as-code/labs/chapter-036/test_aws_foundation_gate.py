import copy,json,unittest
from pathlib import Path
from aws_foundation_gate import validate
ROOT=Path(__file__).parent
SAFE=json.loads((ROOT/"fixtures/foundation-safe.json").read_text())
UNSAFE=json.loads((ROOT/"fixtures/foundation-unsafe.json").read_text())
PLAN=json.loads((ROOT/"fixtures/plan-safe.json").read_text())
DESTRUCTIVE=json.loads((ROOT/"fixtures/plan-destructive.json").read_text())
POLICY=json.loads((ROOT/"aws-foundation-policy.json").read_text())
class AwsFoundationTests(unittest.TestCase):
    def bad(self,fn):
        m=copy.deepcopy(SAFE);fn(m);self.assertTrue(validate(m,PLAN,POLICY))
    def bad_plan(self,fn):
        p=copy.deepcopy(PLAN);fn(p);self.assertTrue(validate(SAFE,p,POLICY))
    def test_safe(self):self.assertEqual(validate(SAFE,PLAN,POLICY),[])
    def test_unsafe(self):self.assertTrue(validate(UNSAFE,DESTRUCTIVE,POLICY))
    def test_destructive(self):self.assertTrue(validate(SAFE,DESTRUCTIVE,POLICY))
    def test_environment(self):self.bad(lambda m:m.update(environment="invalid"))
    def test_account_short(self):self.bad(lambda m:m.update(aws_account_id="123"))
    def test_account_non_numeric(self):self.bad(lambda m:m.update(aws_account_id="a"*12))
    def test_primary_region(self):self.bad(lambda m:m.update(primary_region="eu-central-1"))
    def test_dr_region(self):self.bad(lambda m:m.update(dr_region="eu-central-1"))
    def test_same_region(self):self.bad(lambda m:m.update(dr_region="us-east-1"))
    def test_owner(self):self.bad(lambda m:m.update(owner=""))
    def test_cost_center(self):self.bad(lambda m:m.update(cost_center=""))
    def test_ticket(self):self.bad(lambda m:m.update(change_ticket=""))
    def test_state_namespace(self):self.bad(lambda m:m.update(state_namespace="iac-dev"))
    def test_environment_tag(self):self.bad(lambda m:m["tags"].update(Environment="dev"))
    def test_owner_tag(self):self.bad(lambda m:m["tags"].update(Owner=""))
    def test_cost_tag(self):self.bad(lambda m:m["tags"].update(CostCenter=""))
    def test_managedby_tag(self):self.bad(lambda m:m["tags"].update(ManagedBy="manual"))
    def test_no_tags(self):self.bad(lambda m:m.pop("tags"))
    def test_short_lived(self):self.bad(lambda m:m["identity"].update(short_lived_credentials=False))
    def test_oidc(self):self.bad(lambda m:m["identity"].update(oidc_federation=False))
    def test_least_privilege(self):self.bad(lambda m:m["identity"].update(least_privilege_reviewed=False))
    def test_no_identity(self):self.bad(lambda m:m.pop("identity"))
    def test_backend_type(self):self.bad(lambda m:m["backend"].update(type="local"))
    def test_backend_encryption(self):self.bad(lambda m:m["backend"].update(encrypted=False))
    def test_backend_versioning(self):self.bad(lambda m:m["backend"].update(versioning=False))
    def test_backend_lockfile(self):self.bad(lambda m:m["backend"].update(lockfile=False))
    def test_backend_public_access(self):self.bad(lambda m:m["backend"].update(public_access_blocked=False))
    def test_no_backend(self):self.bad(lambda m:m.pop("backend"))
    def test_prod_replicas(self):self.bad(lambda m:m["database"].update(replicas=1))
    def test_prod_bool_replicas(self):self.bad(lambda m:m["database"].update(replicas=True))
    def test_prod_backup(self):self.bad(lambda m:m["database"].update(backup_enabled=False))
    def test_prod_encryption(self):self.bad(lambda m:m["database"].update(encryption_enabled=False))
    def test_prod_multi_az(self):self.bad(lambda m:m["database"].update(multi_az_enabled=False))
    def test_no_database(self):self.bad(lambda m:m.pop("database"))
    def test_delete(self):self.bad_plan(lambda p:p["resource_changes"][0]["change"].update(actions=["delete"]))
    def test_replace(self):self.bad_plan(lambda p:p["resource_changes"][0]["change"].update(actions=["create","delete"]))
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

    def test_duplicate_key(self):
        from aws_foundation_gate import unique
        with self.assertRaises(ValueError):
            json.loads('{"a":1,"a":2}', object_pairs_hook=unique)


from aws_foundation_gate import DEV, plan_errors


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


    def test_wrong_account_and_namespace(self):
        m = dict(SAFE, aws_account_id="111122223333", state_namespace="iac-prod-111122223333")
        self.assertTrue(validate(m, PLAN, POLICY))

    def test_shared_account(self):
        p = dict(POLICY, accounts=dict(POLICY["accounts"], dev=SAFE["aws_account_id"]))
        self.assertTrue(validate(SAFE, PLAN, p))

    def test_missing_accounts(self):
        self.assertTrue(validate(SAFE, PLAN, dict(POLICY, accounts=None)))

    def test_policy_mutations(self):
        for k in ("allowed_regions", "allowed_resource_types", "required_tags", "allowed_environments"):
            self.assertTrue(validate(SAFE, PLAN, dict(POLICY, **{k:["unknown"]})))

    def test_identity_fields(self):
        for key in ("access_key", "secret_key", "session_token"):
            m = dict(SAFE, identity=dict(SAFE["identity"], **{key:"dummy"}))
            self.assertTrue(validate(m, PLAN, POLICY))

    def test_dev_controls(self):
        m = dict(SAFE, environment="dev", state_namespace="iac-dev-111122223333",
                 aws_account_id="111122223333", tags=dict(SAFE["tags"], Environment="dev"))
        self.assertFalse(validate(m, PLAN, POLICY))
        for key,value in (("replicas",0), ("replicas",True), ("backup_enabled",1)):
            self.assertTrue(validate(dict(m, database=dict(m["database"], **{key:value})), PLAN, POLICY))

    def test_account_map_consistency(self):
        import re
        hcl = (ROOT/"main.tf").read_text()
        self.assertEqual(dict(re.findall(r'(?m)^    (dev|staging|prod) += "([0-9]{12})"', hcl)), POLICY["accounts"])


class IdentityPreflightTests(unittest.TestCase):
    def invoke(self, case, rc, **extra):
        import tempfile, subprocess
        with tempfile.TemporaryDirectory() as folder:
            aws = Path(folder)/"aws"
            aws.write_text("""#!/bin/bash
[[ $1 == sts && $2 == get-caller-identity && $3 == --profile && $4 == sandbox && $5 == --region ]] || exit 7
echo "$6" >> "$LOG"
account=111122223333
role=SSO_ReadOnly
case "$CASE" in
  wrong) account=444455556666 ;;
  otherrole) role=SSO_ReadOnlyExtra ;;
  failed) if [[ $6 == us-west-2 ]]; then exit 9; fi ;;
  user) echo "iam-user"; exit 0 ;;
esac
printf '%s\\tarn:aws:sts::%s:assumed-role/%s/test-session\\n' "$account" "$account" "$role"
""")
            aws.chmod(0o700)
            log = Path(folder)/"log"
            env = dict(PATH=folder+":/bin:/usr/bin", AWS_PROFILE="sandbox",
                       EXPECTED_AWS_ACCOUNT_ID="111122223333", EXPECTED_AWS_ROLE="SSO_ReadOnly",
                       LOG=str(log), CASE=case)
            env.update(extra)
            r = subprocess.run(["bash", ROOT/"examples/aws-identity-preflight.sh.example"],
                               env=env, capture_output=True)
            self.assertEqual(r.returncode, rc, r.stderr)
            if rc == 2:
                self.assertFalse(log.exists())
            if rc == 0:
                self.assertEqual(log.read_text().splitlines(), ["us-east-1","us-west-2"])
            self.assertNotIn(b"test-session", r.stdout+r.stderr)

    def test_match(self): self.invoke("ok", 0)
    def test_account(self): self.invoke("wrong", 1)
    def test_role(self): self.invoke("otherrole", 1)
    def test_user(self): self.invoke("user", 1)
    def test_second_call(self): self.invoke("failed", 9)
    def test_format(self): self.invoke("ok", 2, EXPECTED_AWS_ACCOUNT_ID="123")
    def test_overrides(self):
        for k in ("AWS_ACCESS_KEY_ID","AWS_SECRET_ACCESS_KEY","AWS_ENDPOINT_URL_STS","AWS_ROLE_ARN"):
            self.invoke("ok", 2, **{k:"dummy"})


if __name__ == "__main__":
    unittest.main()
