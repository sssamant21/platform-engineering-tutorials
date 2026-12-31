"""Offline checks. The diagnostics test replaces aws with a recording stub."""

import copy
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import botocore.session
from botocore.validate import validate_parameters
from review_change import review
from template_gate import parse, validate
from test_template_gate import TEMPLATE, SAFE, POLICY

ROOT = Path(__file__).resolve().parent
CREATE = parse((ROOT / "fixtures/create-demo.json").read_text())
RDS = parse((ROOT / "fixtures/review-database.json").read_text())


class ContractTests(unittest.TestCase):
    def bad(self, section, value):
        doc = copy.deepcopy(TEMPLATE)
        doc[section] = value
        self.assertTrue(validate(doc, SAFE, POLICY))

    def test_unapproved_output(self):
        self.bad("Outputs", {"Credential": {"Value": "placeholder"}})

    def test_transform(self):
        self.bad("Transform", "Unreviewed")

    def test_conditions(self):
        self.bad("Conditions", {})

    def test_mapping(self):
        self.bad("Mappings", {})

    def test_parameters(self):
        self.bad("Parameters", {})

    def test_resource_type(self):
        self.bad("Resources", {"DemoParameter": {"Type": []}})

    def test_lifecycle(self):
        r = copy.deepcopy(TEMPLATE["Resources"])
        r["DemoParameter"].pop("UpdateReplacePolicy")
        self.bad("Resources", r)

    def test_weak_policy(self):
        p = copy.deepcopy(POLICY)
        p["required_controls"].pop("security")
        m = copy.deepcopy(SAFE)
        m.pop("security")
        self.assertTrue(validate(TEMPLATE, m, p))

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            parse('{"x":1,"x":2}')

    def test_nonfinite(self):
        with self.assertRaises(ValueError):
            parse('{"x":NaN}')

    def test_false_is_not_zero(self):
        m = copy.deepcopy(SAFE)
        m["change_set"]["destructive_action"] = 0
        self.assertTrue(validate(TEMPLATE, m, POLICY))

    def test_rds_controls(self):
        t = parse((ROOT / "examples/production-rds-policy.json.example").read_text())
        db = t["Resources"]["Database"]
        for key in ("DeletionPolicy", "UpdateReplacePolicy"):
            self.assertEqual(db[key], "Snapshot")
        props = db["Properties"]
        for key in (
            "StorageEncrypted",
            "ManageMasterUserPassword",
            "DeletionProtection",
        ):
            self.assertIs(props[key], True)
        self.assertIs(props["PubliclyAccessible"], False)
        self.assertNotIn("MasterUserPassword", props)
        self.assertTrue(validate(t, SAFE, POLICY))


class ResponseTests(unittest.TestCase):
    def test_sdk_shapes(self):
        model = botocore.session.get_session().get_service_model("cloudformation")
        shape = model.operation_model("DescribeChangeSet").output_shape
        for doc in (CREATE, RDS):
            validate_parameters(doc, shape)
            r = doc["Changes"][0]["ResourceChange"]
            for key in ("Action", "Replacement", "PolicyAction"):
                if key in r:
                    self.assertIn(
                        r[key], model.shape_for("ResourceChange").members[key].enum
                    )

    def test_only_demo(self):
        self.assertEqual(review(CREATE), [])

    def test_rds(self):
        self.assertIn("possible replacement", review(RDS))
        self.assertIn("DBRE review required", review(RDS))

    def test_scope(self):
        for key, value in [
            ("StackId", "unknown"),
            ("StackName", "prod"),
            ("ChangeSetId", "other"),
            ("ChangeSetName", "other"),
            ("CreationTime", "unknown"),
            ("Capabilities", ["CAPABILITY_IAM"]),
            ("IncludeNestedStacks", True),
            ("NextToken", "more"),
            ("Parameters", []),
            ("ExecutionStatus", "OBSOLETE"),
            ("Status", "FAILED"),
            ("Changes", []),
            ("Changes", CREATE["Changes"] * 2),
            ("Changes", [None]),
        ]:
            with self.subTest(key=key):
                self.assertTrue(review({**CREATE, key: value}))

    def test_actions(self):
        for action in ["Modify", "Remove", "Dynamic", "Import", "SyncWithActual", None]:
            d = copy.deepcopy(CREATE)
            d["Changes"][0]["ResourceChange"]["Action"] = action
            self.assertTrue(review(d))

    def test_replacement(self):
        for flag in ["Conditional", "True", True, None]:
            d = copy.deepcopy(CREATE)
            d["Changes"][0]["ResourceChange"]["Replacement"] = flag
            self.assertTrue(review(d))

    def test_missing_fields(self):
        for k in CREATE:
            d = CREATE.copy()
            del d[k]
            self.assertTrue(review(d))


class DiagnosticsTests(unittest.TestCase):
    def simulate(self, account="111122223333", caller="review", stack=None):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            stub = path / "aws"
            stub.write_text("""#!/bin/bash
echo "$*" >>"$RECORD"
if [[ $6 == sts ]]; then
  printf '%s\\tarn:aws:iam::111122223333:user/%s\\n' "$ACCOUNT" "$CALLER"
fi
""")
            stub.chmod(0o700)
            record = path / "calls"
            env = dict(
                PATH=folder + ":/usr/bin:/bin",
                RECORD=str(record),
                ACCOUNT=account,
                CALLER=caller,
                REVIEW_PROFILE="demo",
                REVIEW_CALLER_ARN="arn:aws:iam::111122223333:user/review",
                REVIEW_STACK_ARN=stack or CREATE["StackId"],
            )
            r = subprocess.run(
                ["/bin/bash", str(ROOT / "examples/readonly-diagnostics.sh.example")],
                env=env,
                capture_output=True,
                timeout=10,
            )
            return r.returncode, (
                record.read_text().splitlines() if record.exists() else []
            )

    def test_read_only(self):
        rc, lines = self.simulate()
        self.assertEqual(rc, 0)
        self.assertEqual(
            [x.split()[6] for x in lines],
            [
                "get-caller-identity",
                "validate-template",
                "describe-stacks",
                "describe-stack-events",
            ],
        )
        for x in lines:
            self.assertIn("--profile demo --region us-east-1", x)
        for x in lines[-2:]:
            self.assertIn("--stack-name " + CREATE["StackId"], x)

    def test_wrong_account(self):
        rc, lines = self.simulate(account="222233334444")
        self.assertEqual((rc, len(lines)), (1, 1))

    def test_wrong_principal(self):
        rc, lines = self.simulate(caller="other")
        self.assertEqual((rc, len(lines)), (1, 1))

    def test_truncated_stack_identifier(self):
        arn = CREATE["StackId"].rsplit("/", 1)[0] + "/a"
        self.assertEqual(self.simulate(stack=arn), (2, []))

    def test_invalid_stack_identifier(self):
        arn = CREATE["StackId"].rsplit("/", 1)[0] + "/--------"
        self.assertEqual(self.simulate(stack=arn), (2, []))

    def test_invalid_stack(self):
        self.assertEqual(self.simulate(stack="wrong"), (2, []))
