import copy,json,unittest
from pathlib import Path
from security_gate import validate
ROOT=Path(__file__).parent
SAFE=json.loads((ROOT/"fixtures/security-safe.json").read_text())
UNSAFE=json.loads((ROOT/"fixtures/security-unsafe.json").read_text())
PLAN=json.loads((ROOT/"fixtures/plan-safe.json").read_text())
DESTRUCTIVE=json.loads((ROOT/"fixtures/plan-destructive.json").read_text())
POLICY=json.loads((ROOT/"security-policy.json").read_text())
class SecurityGateTests(unittest.TestCase):
    def bad(self,fn):
        m=copy.deepcopy(SAFE);fn(m);self.assertTrue(validate(m,PLAN,POLICY))
    def bad_plan(self,fn):
        p=copy.deepcopy(PLAN);fn(p);self.assertTrue(validate(SAFE,p,POLICY))
    def test_safe(self):self.assertEqual(validate(SAFE,PLAN,POLICY),[])
    def test_unsafe(self):self.assertTrue(validate(UNSAFE,DESTRUCTIVE,POLICY))
    def test_destructive(self):self.assertTrue(validate(SAFE,DESTRUCTIVE,POLICY))
    def test_environment(self):self.bad(lambda m:m.update(environment="invalid"))
    def test_account_short(self):self.bad(lambda m:m.update(aws_account_id="123"))
    def test_account_alpha(self):self.bad(lambda m:m.update(aws_account_id="a"*12))
    def test_owner(self):self.bad(lambda m:m.update(owner=""))
    def test_ticket(self):self.bad(lambda m:m.update(change_ticket=""))
    def test_state_namespace(self):self.bad(lambda m:m.update(state_namespace="iac-dev-444455556666"))
    def test_static_keys(self):self.bad(lambda m:m["identity"].update(static_access_keys=True))
    def test_no_short_lived(self):self.bad(lambda m:m["identity"].update(short_lived_credentials=False))
    def test_oidc_issuer(self):self.bad(lambda m:m["identity"].update(oidc_issuer="evil.example"))
    def test_oidc_audience(self):self.bad(lambda m:m["identity"].update(oidc_audience="other"))
    def test_oidc_wildcard(self):self.bad(lambda m:m["identity"].update(oidc_subject="repo:*"))
    def test_oidc_wrong_environment(self):self.bad(lambda m:m["identity"].update(oidc_subject="repo:example-org/platform-infra:environment:dev"))
    def test_oidc_branch(self):self.bad(lambda m:m["identity"].update(oidc_subject="repo:example-org/platform-infra:ref:refs/heads/main"))
    def test_least_privilege(self):self.bad(lambda m:m["identity"].update(least_privilege_reviewed=False))
    def test_passrole(self):self.bad(lambda m:m["identity"].update(passrole_restricted=False))
    def test_wildcard_admin(self):self.bad(lambda m:m["identity"].update(wildcard_admin=True))
    def test_no_identity(self):self.bad(lambda m:m.pop("identity"))
    def test_kms_customer_managed(self):self.bad(lambda m:m["kms"].update(customer_managed=False))
    def test_kms_rotation(self):self.bad(lambda m:m["kms"].update(rotation_enabled=False))
    def test_kms_policy(self):self.bad(lambda m:m["kms"].update(key_policy_reviewed=False))
    def test_kms_short_window(self):self.bad(lambda m:m["kms"].update(deletion_window_days=7))
    def test_kms_long_window(self):self.bad(lambda m:m["kms"].update(deletion_window_days=31))
    def test_kms_bool_window(self):self.bad(lambda m:m["kms"].update(deletion_window_days=True))
    def test_kms_unrestricted_decrypt(self):self.bad(lambda m:m["kms"].update(unrestricted_decrypt=True))
    def test_no_kms(self):self.bad(lambda m:m.pop("kms"))
    def test_plaintext_in_state(self):self.bad(lambda m:m["secrets"].update(plaintext_in_state=True))
    def test_secret_rotation(self):self.bad(lambda m:m["secrets"].update(rotation_enabled=False))
    def test_public_secret_policy(self):self.bad(lambda m:m["secrets"].update(resource_policy_public=True))
    def test_no_runtime_retrieval(self):self.bad(lambda m:m["secrets"].update(runtime_identity_retrieval=False))
    def test_no_secrets(self):self.bad(lambda m:m.pop("secrets"))
    def test_cloudtrail(self):self.bad(lambda m:m["audit"].update(cloudtrail_enabled=False))
    def test_config(self):self.bad(lambda m:m["audit"].update(config_enabled=False))
    def test_security_review(self):self.bad(lambda m:m["audit"].update(security_reviewed=False))
    def test_no_audit(self):self.bad(lambda m:m.pop("audit"))
    def test_environment_tag(self):self.bad(lambda m:m["tags"].update(Environment="dev"))
    def test_owner_tag(self):self.bad(lambda m:m["tags"].update(Owner=""))
    def test_managedby_tag(self):self.bad(lambda m:m["tags"].update(ManagedBy="manual"))
    def test_no_tags(self):self.bad(lambda m:m.pop("tags"))
    def test_delete(self):self.bad_plan(lambda p:p["resource_changes"][0]["change"].update(actions=["delete"]))
    def test_replace(self):self.bad_plan(lambda p:p["resource_changes"][0]["change"].update(actions=["create","delete"]))
    def test_bad_action(self):self.bad_plan(lambda p:p["resource_changes"][0]["change"].update(actions=["destroy"]))
    def test_unapproved_type(self):self.bad_plan(lambda p:p["resource_changes"][0].update(type="aws_kms_key"))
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
        from security_gate import unique
        with self.assertRaises(ValueError):
            json.loads('{"a":1,"a":2}', object_pairs_hook=unique)


from security_gate import DEV, INPUTS, plan_errors


def initial():
    p = copy.deepcopy(PLAN)
    p["variables"] = {k: {"value":v} for k,v in DEV.items()}
    for r in p["resource_changes"]:
        r["change"] = {"actions":["create"], "before":None}
        r["change"]["after"] = {"input":copy.deepcopy(INPUTS[r["address"]])}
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
        row = next(x for x in plan["resource_changes"] if x["address"] == "terraform_data.kms_contract")
        row["change"]["after_unknown"] = {"input": {"rotation_enabled": True}}
        self.assertTrue(plan_errors(plan, True))

    def test_wrong_repo(self):
        for subject in ("repo:example-org/other:environment:prod",
                        "repo:other/platform-infra:environment:prod",
                        "repo:example-org/*:environment:prod"):
            m = dict(SAFE, identity=dict(SAFE["identity"], oidc_subject=subject))
            self.assertTrue(validate(m, PLAN, POLICY))

    def test_every_environment(self):
        for env, account in POLICY["accounts"].items():
            m = dict(SAFE, environment=env, aws_account_id=account,
                     state_namespace=f"iac-{env}-{account}", tags=dict(SAFE["tags"], Environment=env),
                     identity=dict(SAFE["identity"], oidc_subject=POLICY["subjects"][env]))
            self.assertFalse(validate(m, PLAN, POLICY))

    def test_delete_bounds(self):
        for days in (14,30,13,31,14.1,True):
            m = dict(SAFE, kms=dict(SAFE["kms"], deletion_window_days=days))
            self.assertEqual(bool(validate(m, PLAN, POLICY)), days not in (14,30))

    def test_undeclared_plaintext(self):
        m = dict(SAFE, secrets=dict(SAFE["secrets"], secret_string="dummy"))
        self.assertTrue(validate(m, PLAN, POLICY))

    def test_boolean_controls(self):
        for group,field in (("kms","rotation_enabled"), ("secrets","plaintext_in_state"),
                            ("identity","static_access_keys"), ("audit","security_reviewed")):
            m = copy.deepcopy(SAFE)
            m[group][field] = int(m[group][field])
            self.assertTrue(validate(m, PLAN, POLICY))

    def test_plan_control_mutations(self):
        for i,k,v in ((0,"short_lived",False),(1,"rotation_enabled",False),
                      (2,"secret_values_in_state",True),(2,"secret_string","dummy"),
                      (3,"cloudtrail_enabled",False)):
            p = initial()
            p["resource_changes"][i]["change"]["after"]["input"][k] = v
            self.assertTrue(plan_errors(p, True))

    def test_no_echo(self):
        import tempfile, subprocess, sys
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"plan.json"
            p = initial()
            p["resource_changes"][2]["change"]["after"]["input"]["secret_string"] = "DUMMY_PRIVATE_MARKER"
            path.write_text(json.dumps(p))
            r = subprocess.run([sys.executable, ROOT/"security_gate.py","--initial-dev",path],
                               capture_output=True)
            self.assertEqual(r.returncode,1)
            self.assertNotIn(b"DUMMY_PRIVATE_MARKER",r.stdout+r.stderr)

    def test_trust_template(self):
        raw = (ROOT/"examples/oidc-trust-policy.json.example").read_text()
        statement, = json.loads(raw)["Statement"]
        self.assertEqual(set(statement), {"Effect","Action","Principal","Condition"})
        self.assertEqual(statement["Action"], "sts:AssumeRoleWithWebIdentity")
        self.assertEqual(statement["Effect"], "Allow")
        host = "token.actions.githubusercontent.com"
        self.assertEqual(statement["Principal"], {"Federated":"arn:aws:iam::REPLACE_ACCOUNT_ID:oidc-provider/"+host})
        self.assertEqual(statement["Condition"], {"StringEquals":{
            host+":aud":"sts.amazonaws.com", host+":sub":"REPLACE_EXACT_ENVIRONMENT_SUBJECT"}})

    def test_initial(self):
        self.assertFalse(plan_errors(initial(), True))

    def test_fixture_rejected_for_apply(self):
        self.assertTrue(plan_errors(PLAN, True))

    def test_wrong_inputs(self):
        for k,v in (("environment","prod"), ("kms_rotation_enabled",1), ("kms_deletion_window_days",7)):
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
        for k in ("allowed_oidc_issuers","allowed_oidc_audiences", "allowed_resource_types", "required_tags", "allowed_environments"):
            self.assertTrue(validate(SAFE, PLAN, dict(POLICY, **{k:["unknown"]})))

    def test_identity_fields(self):
        for key in ("access_key", "secret_key", "session_token"):
            m = dict(SAFE, identity=dict(SAFE["identity"], **{key:"dummy"}))
            self.assertTrue(validate(m, PLAN, POLICY))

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
            r = subprocess.run(["bash", ROOT/"examples/identity-preflight.sh.example"],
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
