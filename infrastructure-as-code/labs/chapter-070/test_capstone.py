from recovery import assess
import copy
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from multicloud_gate import ROOT, SOURCES, parse, validate
from test_multicloud_gate import SAFE, POLICY
from review_rollout import review
from arm_review import check


def fixture(name):
    return parse((ROOT / "fixtures" / (name + ".json")).read_text())


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.rows = fixture("complete")

    def test_complete(self):
        self.assertEqual(review(self.rows), "")

    def test_unhealthy(self):
        self.assertIn("error rate", review(fixture("unhealthy")))

    def test_partial(self):
        self.assertIn("azure / provisioning", review(fixture("partial")))

    def test_continued(self):
        self.assertIn("later activity", review(fixture("continued")))

    def test_exact_limits(self):
        self.rows[0].update(requests=1000, errors=1, p99_ms=250)
        self.assertFalse(review(self.rows))

    def test_latency(self):
        self.rows[-1]["p99_ms"] = 251
        self.assertIn("p99", review(self.rows))

    def test_fraction_not_rounded(self):
        self.rows[-1].update(requests=9999, errors=10)
        self.assertIn("error rate", review(self.rows))

    def test_low_volume(self):
        self.rows[0].update(requests=999, errors=0)
        self.assertIn("telemetry", review(self.rows))

    def test_malformed_metrics(self):
        for k, v in [
            ("errors", True),
            ("seconds", 299),
            ("requests", 0),
            ("errors", -1),
            ("errors", 10001),
            ("p99_ms", None),
            ("p99_ms", 0),
            ("seconds", 301),
        ]:
            rows = copy.deepcopy(self.rows)
            rows[-1][k] = v
            self.assertIn("telemetry", review(rows))

    def test_missing(self):
        del self.rows[1]["seconds"]
        self.assertTrue(review(self.rows))

    def test_wrong_order(self):
        self.assertTrue(review(self.rows[::-1]))

    def test_missing_wave(self):
        self.assertTrue(review(self.rows[1:]))

    def test_missing_azure(self):
        self.assertTrue(review(self.rows[:-1]))

    def test_extra(self):
        self.assertTrue(review(self.rows + self.rows))

    def test_wrong_subscription(self):
        self.rows[-1]["target"]["subscription"] = "unexpected"
        self.assertTrue(review(self.rows))

    def test_wrong_region(self):
        self.rows[0]["target"]["region"] = "us-west-2"
        self.assertTrue(review(self.rows))

    def test_wrong_operation(self):
        self.rows[-1]["operation"] = "old"
        self.assertTrue(review(self.rows))

    def test_no_preview(self):
        self.rows[0]["preview"] = "unknown"
        self.assertTrue(review(self.rows))


class ContractTests(unittest.TestCase):
    def test_action(self):
        for action in ["deleteAll", "deleteResources", "unknown", None]:
            m = copy.deepcopy(SAFE)
            m["plan"]["actionOnUnmanage"] = action
            self.assertTrue(validate(m, POLICY))

    def test_unexpected_action(self):
        m = copy.deepcopy(SAFE)
        m["azure"]["actionOnUnmanage"] = "deleteResources"
        self.assertTrue(validate(m, POLICY))

    def test_concurrency(self):
        m = copy.deepcopy(SAFE)
        m["plan"]["maxConcurrency"] = True
        self.assertTrue(validate(m, POLICY))

    def test_weak_policy(self):
        p = copy.deepcopy(POLICY)
        del p["required_controls"]["operations"]
        self.assertTrue(validate(SAFE, p))

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            parse('{"x":true,"x":false}')

    def test_tamper(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in SOURCES:
                dest = root / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, dest)
            self.assertEqual(validate(SAFE, POLICY, root), [])
            for name in SOURCES:
                p = root / name
                data = p.read_bytes()
                p.write_bytes(data + b" ")
                self.assertTrue(validate(SAFE, POLICY, root))
                p.write_bytes(data)

    def test_nested_bindings(self):
        parent = parse((ROOT / "aws/parent-template.json").read_text())
        child = parse((ROOT / "aws/child-template.json").read_text())
        nested = parent["Resources"]["NestedDemo"]
        self.assertEqual(nested["Type"], "AWS::CloudFormation::Stack")
        self.assertEqual(
            nested["Properties"]["TemplateURL"],
            "https://example.invalid/chapter070/child-template.json",
        )
        self.assertEqual(parent["Parameters"], child["Parameters"])
        self.assertEqual(
            nested["Properties"]["Parameters"], {"Environment": {"Ref": "Environment"}}
        )
        for output in parent["Outputs"].values():
            name, field = output["Value"]["Fn::GetAtt"]
            self.assertEqual(name, "NestedDemo")
            self.assertIn(field, ["Outputs." + k for k in child["Outputs"]])

    def test_lifecycle(self):
        r = parse((ROOT / "aws/child-template.json").read_text())["Resources"][
            "DemoProfile"
        ]
        self.assertEqual(r["Type"], "AWS::SSM::Parameter")
        self.assertEqual(
            (r["DeletionPolicy"], r["UpdateReplacePolicy"]), ("Delete", "Delete")
        )


class ArmTests(unittest.TestCase):
    def setUp(self):
        self.t = fixture("reviewed-arm")
        self.module = self.t["resources"][0]
        self.props = self.module["properties"]
        self.inputs = {
            "parameters": {
                k: {"value": v}
                for k, v in dict(
                    environment="lab",
                    location="eastus",
                    resourceGroupName="rg-ch070-lab",
                    storageAccountName="ch070labstorage001",
                ).items()
            }
        }

    def deny(self):
        self.assertTrue(check(self.t, self.inputs, "azure"))

    def test_resource_metadata(self):
        self.module["properties"]["template"]["resources"][0]["properties"]["metadata"] = {"owner": "other"}
        self.deny()

    def test_unexpected_template_metadata(self):
        self.t["metadata"] = {"unreviewed": True}
        self.deny()

    def test_nested_metadata(self):
        self.module["properties"]["template"]["metadata"] = {"_generator": {"name": "other"}}
        self.deny()

    def test_parameter_metadata(self):
        self.t["parameters"]["environment"]["metadata"] = {"description": "unexpected"}
        self.deny()

    def test_valid(self):
        self.assertFalse(check(self.t, self.inputs, "azure"))

    def test_wrong_group(self):
        self.module["resourceGroup"] = "wrong"
        self.deny()

    def test_override(self):
        self.module["subscriptionId"] = "unexpected"
        self.deny()

    def test_network(self):
        self.props["template"]["resources"][0]["properties"][
            "publicNetworkAccess"
        ] = "Enabled"
        self.deny()

    def test_parameters(self):
        self.inputs["parameters"]["location"]["value"] = "other"
        self.deny()

    def test_mode(self):
        self.props["mode"] = "Complete"
        self.deny()


class DiagnosticTests(unittest.TestCase):
    def simulate(self, **overrides):
        with tempfile.TemporaryDirectory() as folder:
            d = Path(folder)
            stub = d / "az"
            stub.write_text("""#!/bin/bash
echo "$*" >>"$LOG"
if [[ $1 == account ]]; then
  printf '%s\\t%s\\t%s\\t%s\\n' "$TENANT" "$SUB" "$USER_ID" "$STATE"
elif [[ $1 == group ]]; then
  echo "/subscriptions/$SUB/resourceGroups/$GROUP"
fi
""")
            stub.chmod(0o700)
            aws = d / "aws"
            aws.write_text("""#!/bin/bash
echo "$*" >>"$LOG"
if [[ $7 == get-caller-identity ]]; then
  printf '%s\\t%s\\n' "$ACCOUNT" "$CALLER"
fi
""")
            aws.chmod(0o700)
            log = d / "calls"
            tenant = "11111111-1111-1111-1111-111111111111"
            sub = "22222222-2222-2222-2222-222222222222"
            env = dict(
                PATH=folder + ":/usr/bin:/bin",
                LOG=str(log),
                REVIEW_PROFILE="demo",
                REVIEW_CALLER_ARN="reviewer",
                REVIEW_STACK_ARN="arn:aws:cloudformation:us-east-1:111122223333:stack/demo/aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
                ACCOUNT="111122223333",
                CALLER="reviewer",
                REVIEW_TENANT=tenant,
                REVIEW_SUBSCRIPTION=sub,
                REVIEW_PRINCIPAL="review",
                REVIEW_GROUP="rg-demo",
                TENANT=tenant,
                SUB=sub,
                USER_ID="review",
                STATE="Enabled",
                GROUP="rg-demo",
            )
            env.update(overrides)
            result = subprocess.run(
                [
                    "/bin/bash",
                    str(ROOT / "examples/readonly-cloud-diagnostics.sh.example"),
                ],
                env=env,
                capture_output=True,
                timeout=10,
            )
            return result.returncode, (
                log.read_text().splitlines() if log.exists() else []
            )

    def test_read_only(self):
        rc, lines = self.simulate()
        self.assertEqual(rc, 0)
        self.assertEqual(len(lines), 5)
        self.assertIn("sts get-caller-identity", lines[0])
        self.assertIn("cloudformation describe-stacks --stack-name arn:aws:", lines[3])
        for i, op in [
            (1, "account show"),
            (2, "group show"),
            (4, "deployment sub list"),
        ]:
            self.assertTrue(
                lines[i].startswith(
                    op + " --subscription 22222222-2222-2222-2222-222222222222"
                )
            )

    def test_aws_identity(self):
        for key in ("ACCOUNT", "CALLER"):
            rc, lines = self.simulate(**{key: "other"})
            self.assertEqual((rc, len(lines)), (1, 1))

    def test_azure_identity(self):
        for key in ("USER_ID", "SUB", "TENANT", "STATE"):
            rc, lines = self.simulate(**{key: "other"})
            self.assertEqual((rc, len(lines)), (1, 2))

    def test_group(self):
        rc, lines = self.simulate(GROUP="other")
        self.assertEqual((rc, len(lines)), (1, 3))

    def test_arn(self):
        self.assertEqual(self.simulate(REVIEW_STACK_ARN="bad"), (2, []))


class RecoveryTests(unittest.TestCase):
    def test_outage_miss(self):
        self.assertEqual(assess(fixture("recovery")), (240, 2040, True, False))

    def test_exact_limits(self):
        r = dict(
            fixture("recovery"),
            recovered_through="2026-01-01T13:55:00Z",
            service_ready="2026-01-01T14:30:00Z",
        )
        self.assertEqual(assess(r), (300, 1800, True, True))

    def test_loss_miss(self):
        r = dict(
            fixture("recovery"),
            recovered_through="2026-01-01T13:54:59Z",
            service_ready="2026-01-01T14:20:00Z",
        )
        self.assertEqual(assess(r), (301, 1200, False, True))

    def test_inconsistent_clocks(self):
        with self.assertRaises(ValueError):
            assess(dict(fixture("recovery"), service_ready="2026-01-01T13:59:00Z"))

    def test_unreconciled(self):
        with self.assertRaises(ValueError):
            assess(dict(fixture("recovery"), data_reconciled=1))

    def test_missing_time(self):
        r = fixture("recovery")
        del r["last_acknowledged"]
        with self.assertRaises(ValueError):
            assess(r)
