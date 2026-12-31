import copy, json, unittest
from pathlib import Path
from stateful_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/stateful-safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/stateful-unsafe.json").read_text())
PLAN = json.loads((ROOT / "fixtures/plan-safe.json").read_text())
DESTRUCTIVE = json.loads((ROOT / "fixtures/plan-destructive.json").read_text())
POLICY = json.loads((ROOT / "stateful-policy.json").read_text())


class StatefulGateTests(unittest.TestCase):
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

    def test_account_short(self):
        self.bad(lambda m: m.update(aws_account_id="123"))

    def test_account_letters(self):
        self.bad(lambda m: m.update(aws_account_id="a" * 12))

    def test_primary_region(self):
        self.bad(lambda m: m.update(primary_region="eu-west-1"))

    def test_dr_region(self):
        self.bad(lambda m: m.update(dr_region="eu-west-1"))

    def test_same_region(self):
        self.bad(lambda m: m.update(dr_region="us-east-1"))

    def test_owner(self):
        self.bad(lambda m: m.update(owner=""))

    def test_ticket(self):
        self.bad(lambda m: m.update(change_ticket=""))

    def test_state_namespace(self):
        self.bad(lambda m: m.update(state_namespace="iac-dev"))

    def test_database_engine(self):
        self.bad(lambda m: m["database"].update(engine="mysql"))

    def test_database_multi_az(self):
        self.bad(lambda m: m["database"].update(multi_az=False))

    def test_database_encryption(self):
        self.bad(lambda m: m["database"].update(encrypted=False))

    def test_database_deletion_protection(self):
        self.bad(lambda m: m["database"].update(deletion_protection=False))

    def test_database_pitr(self):
        self.bad(lambda m: m["database"].update(pitr_enabled=False))

    def test_database_private(self):
        self.bad(lambda m: m["database"].update(private_subnets=False))

    def test_database_restore(self):
        self.bad(lambda m: m["database"].update(backup_restore_tested=False))

    def test_database_retention_low(self):
        self.bad(lambda m: m["database"].update(backup_retention_days=1))

    def test_database_retention_high(self):
        self.bad(lambda m: m["database"].update(backup_retention_days=36))

    def test_database_retention_bool(self):
        self.bad(lambda m: m["database"].update(backup_retention_days=True))

    def test_no_database(self):
        self.bad(lambda m: m.pop("database"))

    def test_s3_versioning(self):
        self.bad(lambda m: m["s3"].update(versioning=False))

    def test_s3_encryption(self):
        self.bad(lambda m: m["s3"].update(encrypted=False))

    def test_s3_public(self):
        self.bad(lambda m: m["s3"].update(public_access_blocked=False))

    def test_s3_lifecycle(self):
        self.bad(lambda m: m["s3"].update(lifecycle_reviewed=False))

    def test_s3_restore(self):
        self.bad(lambda m: m["s3"].update(restore_tested=False))

    def test_no_s3(self):
        self.bad(lambda m: m.pop("s3"))

    def test_ebs_encryption(self):
        self.bad(lambda m: m["volumes"].update(ebs_encrypted=False))

    def test_efs_encryption(self):
        self.bad(lambda m: m["volumes"].update(efs_encrypted=False))

    def test_ebs_snapshot(self):
        self.bad(lambda m: m["volumes"].update(ebs_snapshot_tested=False))

    def test_efs_restore(self):
        self.bad(lambda m: m["volumes"].update(efs_restore_tested=False))

    def test_no_volumes(self):
        self.bad(lambda m: m.pop("volumes"))

    def test_rpo_high(self):
        self.bad(lambda m: m["recovery"].update(rpo_minutes=1441))

    def test_rpo_negative(self):
        self.bad(lambda m: m["recovery"].update(rpo_minutes=-1))

    def test_rto_zero(self):
        self.bad(lambda m: m["recovery"].update(rto_minutes=0))

    def test_rto_bool(self):
        self.bad(lambda m: m["recovery"].update(rto_minutes=True))

    def test_cross_region_backup(self):
        self.bad(lambda m: m["recovery"].update(cross_region_backup=False))

    def test_writer_fencing(self):
        self.bad(lambda m: m["recovery"].update(writer_fencing_tested=False))

    def test_kms_decrypt(self):
        self.bad(lambda m: m["recovery"].update(kms_decrypt_tested=False))

    def test_dr_drill(self):
        self.bad(lambda m: m["recovery"].update(dr_drill_passed=False))

    def test_no_recovery(self):
        self.bad(lambda m: m.pop("recovery"))

    def test_cloudwatch(self):
        self.bad(lambda m: m["audit"].update(cloudwatch_enabled=False))

    def test_cloudtrail(self):
        self.bad(lambda m: m["audit"].update(cloudtrail_enabled=False))

    def test_security_review(self):
        self.bad(lambda m: m["audit"].update(security_reviewed=False))

    def test_dbre_approval(self):
        self.bad(lambda m: m["audit"].update(dbre_approved=False))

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

    def test_unapproved_type(self):
        self.bad_plan(lambda p: p["resource_changes"][0].update(type="aws_db_instance"))

    def test_missing_plan(self):
        self.assertTrue(validate(SAFE, {}, POLICY))

    def test_bad_manifest(self):
        self.assertTrue(validate([], PLAN, POLICY))

    def test_fail_open_policy(self):
        p = copy.deepcopy(POLICY)
        p["deny_destructive_actions"] = False
        self.assertTrue(validate(SAFE, PLAN, p))

    def test_noop_allowed(self):
        p = copy.deepcopy(PLAN)
        p["resource_changes"][0]["change"]["actions"] = ["no-op"]
        self.assertEqual(validate(SAFE, p, POLICY), [])

    def test_missing_observations(self):
        for k in ("observed_rpo_minutes", "observed_rto_minutes"):
            self.bad(lambda m: m["recovery"].pop(k))

    def test_observations(self):
        for k, limit in (("observed_rpo_minutes", 15), ("observed_rto_minutes", 60)):
            for v in (limit + 1, 180, -1, False, 0.5, None, "1"):
                self.bad(lambda m: m["recovery"].update({k: v}))
            self.assertFalse(
                validate(
                    dict(SAFE, recovery=dict(SAFE["recovery"], **{k: limit})),
                    PLAN,
                    POLICY,
                )
            )

    def test_stricter_targets(self):
        self.bad(lambda m: m["recovery"].update(rpo_minutes=0))
        self.bad(lambda m: m["recovery"].update(rto_minutes=46))

    def test_relaxed_targets(self):
        self.bad(lambda m: m["recovery"].update(rpo_minutes=16))
        self.bad(lambda m: m["recovery"].update(rto_minutes=61))

    def test_public_db(self):
        for v in (True, 0, None):
            self.bad(lambda m: m["database"].update(publicly_accessible=v))

    def test_engine_policy(self):
        self.assertTrue(
            validate(
                SAFE, PLAN, dict(POLICY, allowed_database_engines=["postgres", "other"])
            )
        )

    def test_retention_limits(self):
        for n in (7, 35):
            self.assertFalse(
                validate(
                    dict(
                        SAFE, database=dict(SAFE["database"], backup_retention_days=n)
                    ),
                    PLAN,
                    POLICY,
                )
            )

    def test_reverse_replacement(self):
        self.bad_plan(
            lambda p: p["resource_changes"][0]["change"].update(
                actions=["delete", "create"]
            )
        )

    def test_empty(self):
        self.bad_plan(lambda p: p.update(resource_changes=[]))

    def test_duplicate_address(self):
        self.bad_plan(
            lambda p: p["resource_changes"].__setitem__(2, p["resource_changes"][0])
        )

    def test_flags(self):
        for key, value in (
            ("errored", True),
            ("complete", False),
            ("applyable", False),
            ("format_version", "2.0"),
            ("deferred_changes", [{}]),
        ):
            self.bad_plan(lambda p: p.update({key: value}))

    def test_unexpected_actions(self):
        for actions in (["forget"], ["read", "update"], ["create"], ["update"]):
            self.bad_plan(
                lambda p: p["resource_changes"][0]["change"].update(actions=actions)
            )

    def test_duplicate_key(self):
        from stateful_gate import unique

        with self.assertRaises(ValueError):
            json.loads('{"a":1,"a":2}', object_pairs_hook=unique)


from stateful_gate import DEV, plan_errors


def initial():
    p = copy.deepcopy(PLAN)
    p["variables"] = {k: {"value": v} for k, v in DEV.items()}
    for r in p["resource_changes"]:
        r["change"] = {"actions": ["create"], "before": None}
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
        for k, v in (
            ("environment", "prod"),
            ("database_encrypted", 1),
            ("rto_minutes", 0),
        ):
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
        for line in (ROOT / "environments/dev.tfvars").read_text().splitlines():
            key, value = line.split("=", 1)
            self.assertEqual(DEV[key.strip()], json.loads(value))

    def test_wrong_account_and_namespace(self):
        m = dict(
            SAFE,
            aws_account_id="111122223333",
            state_namespace="iac-prod-111122223333-stateful",
        )
        self.assertTrue(validate(m, PLAN, POLICY))

    def test_shared_account(self):
        p = dict(POLICY, accounts=dict(POLICY["accounts"], dev=SAFE["aws_account_id"]))
        self.assertTrue(validate(SAFE, PLAN, p))

    def test_missing_accounts(self):
        self.assertTrue(validate(SAFE, PLAN, dict(POLICY, accounts=None)))

    def test_policy_mutations(self):
        for k in (
            "allowed_regions",
            "allowed_resource_types",
            "required_tags",
            "allowed_environments",
        ):
            self.assertTrue(validate(SAFE, PLAN, dict(POLICY, **{k: ["unknown"]})))

    def test_account_map_consistency(self):
        import re

        hcl = (ROOT / "main.tf").read_text()
        self.assertEqual(
            dict(re.findall(r'(?m)^    (dev|staging|prod) += "([0-9]{12})"', hcl)),
            POLICY["accounts"],
        )


class IdentityPreflightTests(unittest.TestCase):
    def invoke(self, case, rc, **extra):
        import tempfile, subprocess

        with tempfile.TemporaryDirectory() as folder:
            aws = Path(folder) / "aws"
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
            log = Path(folder) / "log"
            env = dict(
                PATH=folder + ":/bin:/usr/bin",
                AWS_PROFILE="sandbox",
                EXPECTED_AWS_ACCOUNT_ID="111122223333",
                EXPECTED_AWS_ROLE="SSO_ReadOnly",
                LOG=str(log),
                CASE=case,
            )
            env.update(extra)
            r = subprocess.run(
                ["bash", ROOT / "examples/aws-identity-preflight.sh.example"],
                env=env,
                capture_output=True,
            )
            self.assertEqual(r.returncode, rc, r.stderr)
            if rc == 2:
                self.assertFalse(log.exists())
            if rc == 0:
                self.assertEqual(
                    log.read_text().splitlines(), ["us-east-1", "us-west-2"]
                )
            self.assertNotIn(b"test-session", r.stdout + r.stderr)

    def test_match(self):
        self.invoke("ok", 0)

    def test_account(self):
        self.invoke("wrong", 1)

    def test_role(self):
        self.invoke("otherrole", 1)

    def test_user(self):
        self.invoke("user", 1)

    def test_second_call(self):
        self.invoke("failed", 9)

    def test_format(self):
        self.invoke("ok", 2, EXPECTED_AWS_ACCOUNT_ID="123")

    def test_overrides(self):
        for k in (
            "AWS_ACCESS_KEY_ID",
            "AWS_SECRET_ACCESS_KEY",
            "AWS_ENDPOINT_URL_STS",
            "AWS_ROLE_ARN",
        ):
            self.invoke("ok", 2, **{k: "dummy"})


if __name__ == "__main__":
    unittest.main()
