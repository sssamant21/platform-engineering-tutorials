"""Exercise synthetic operation evidence and mock the optional CLI."""

from pathlib import Path
import copy
import os
import subprocess
import tempfile
import unittest
import botocore.session
from botocore.validate import validate_parameters
from stackset_gate import parse, validate
from test_stackset_gate import PARENT, CHILD, SAFE, POLICY
from review_operation import reconcile, STACKSET_ID

ROOT = Path(__file__).resolve().parent


def fixture(name):
    return parse((ROOT / "fixtures" / (name + ".json")).read_text())


class ContractTests(unittest.TestCase):
    def test_binding(self):
        p = copy.deepcopy(PARENT)
        p["Outputs"]["ChildProfileName"]["Value"]["Fn::GetAtt"][1] = "Outputs.Other"
        self.assertTrue(validate(p, CHILD, SAFE, POLICY))

    def test_wrong_parameter(self):
        c = copy.deepcopy(CHILD)
        c["Parameters"]["Environment"]["AllowedValues"] = ["prod"]
        self.assertTrue(validate(PARENT, c, SAFE, POLICY))

    def test_unknown_resource(self):
        c = copy.deepcopy(CHILD)
        c["Resources"]["Extra"] = {"Type": "AWS::IAM::Role"}
        self.assertTrue(validate(PARENT, c, SAFE, POLICY))

    def test_malformed_nested(self):
        p = copy.deepcopy(PARENT)
        p["Resources"]["NestedDemo"] = None
        self.assertTrue(validate(p, CHILD, SAFE, POLICY))

    def test_wrong_scope(self):
        for k, v in [
            ("permission_model", "SELF_MANAGED"),
            ("template", "parent-template.json"),
            ("regions", []),
            ("accounts", ["111122223333"]),
            ("ou_id", "other"),
        ]:
            m = copy.deepcopy(SAFE)
            m["deployment"][k] = v
            self.assertTrue(validate(PARENT, CHILD, m, POLICY))

    def test_weak_policy(self):
        p = copy.deepcopy(POLICY)
        del p["required_controls"]["operations"]
        self.assertTrue(validate(PARENT, CHILD, SAFE, p))

    def test_bool_is_not_count(self):
        m = copy.deepcopy(SAFE)
        m["deployment"]["preferences"]["FailureToleranceCount"] = False
        self.assertTrue(validate(PARENT, CHILD, m, POLICY))

    def test_duplicate_key(self):
        with self.assertRaises(ValueError):
            parse('{"name":0,"name":1}')


class OperationTests(unittest.TestCase):
    def setUp(self):
        self.d = fixture("complete")
        self.op = self.d["operation"]["StackSetOperation"]
        self.results = self.d["results"]["Summaries"]
        self.instances = self.d["instances"]["Summaries"]

    def check_hold(self):
        self.assertTrue(reconcile(self.d, "update-067-complete"))

    def test_model(self):
        model = botocore.session.get_session().get_service_model("cloudformation")
        for name in ("complete", "partial"):
            d = fixture(name)
            for section, api in [
                ("operation", "DescribeStackSetOperation"),
                ("results", "ListStackSetOperationResults"),
                ("instances", "ListStackInstances"),
            ]:
                validate_parameters(d[section], model.operation_model(api).output_shape)

    def test_complete(self):
        self.results.reverse()
        self.assertEqual(reconcile(self.d, "update-067-complete"), [])

    def test_unreviewed_deployment_targets(self):
        self.op["DeploymentTargets"] = {"Accounts": ["999999999999"]}
        self.check_hold()

    def test_failed_account_gate(self):
        self.results[0]["AccountGateResult"] = {"Status": "FAILED"}
        self.check_hold()

    def test_unreviewed_overrides(self):
        self.instances[0]["ParameterOverrides"] = [{"ParameterKey": "Tier", "ParameterValue": "prod"}]
        self.check_hold()

    def test_unexpected_summary(self):
        self.results[0]["extra"] = True
        self.check_hold()

    def test_partial(self):
        issues = reconcile(fixture("partial"), "update-067-partial")
        self.assertIn("444455556666/us-west-2 operation unsuccessful", issues)

    def test_missing(self):
        self.results.pop()
        self.check_hold()

    def test_duplicate(self):
        self.instances[1] = self.instances[0]
        self.check_hold()

    def test_extra(self):
        self.instances.append(dict(self.instances[0], Account="999999999999"))
        self.check_hold()

    def test_unfinished_page(self):
        self.d["results"]["NextToken"] = "more"
        self.check_hold()

    def test_instances_page(self):
        self.d["instances"]["NextToken"] = "more"
        self.check_hold()

    def test_stale(self):
        self.instances[0]["LastOperationId"] = "old"
        self.check_hold()

    def test_unrelated(self):
        self.op["StackSetId"] = "other"
        self.check_hold()

    def test_wrong_id(self):
        self.assertTrue(reconcile(self.d, "unknown"))

    def test_wrong_ou(self):
        self.results[1]["OrganizationalUnitId"] = "ou-xxxx-yyyyyyyy"
        self.check_hold()

    def test_cancelled(self):
        self.results[0]["Status"] = "CANCELLED"
        self.check_hold()

    def test_tolerated_failure(self):
        self.op["StatusDetails"]["FailedStackInstancesCount"] = 1
        self.op["OperationPreferences"]["FailureToleranceCount"] = 1
        self.results[-1]["Status"] = "FAILED"
        self.assertIn(
            "444455556666/us-west-2 operation unsuccessful",
            reconcile(self.d, "update-067-complete"),
        )

    def test_outdated(self):
        self.instances[0]["Status"] = "OUTDATED"
        self.check_hold()

    def test_drift(self):
        self.instances[0]["DriftStatus"] = "DRIFTED"
        self.check_hold()

    def test_inoperable(self):
        self.instances[0]["Status"] = "INOPERABLE"
        self.check_hold()

    def test_wrong_arn(self):
        self.instances[0]["StackId"] = self.instances[1]["StackId"]
        self.check_hold()

    def test_concurrency(self):
        self.op["OperationPreferences"]["ConcurrencyMode"] = "SOFT_FAILURE_TOLERANCE"
        self.check_hold()

    def test_malformed(self):
        self.results[0] = None
        self.check_hold()


class DiagnosticTests(unittest.TestCase):
    def simulate(self, caller="review", sid=STACKSET_ID, mode="SELF"):
        with tempfile.TemporaryDirectory() as d:
            stub = Path(d) / "aws"
            stub.write_text("""#!/bin/bash
echo "$*" >>"$LOG"
case "$7" in
 get-caller-identity) echo "$ACTUAL";;
 describe-stack-set) echo "$SID";;
esac
""")
            stub.chmod(0o700)
            log = Path(d) / "record"
            env = dict(
                PATH=d + ":/usr/bin:/bin",
                LOG=str(log),
                ACTUAL=caller,
                SID=sid,
                REVIEW_PROFILE="demo",
                REVIEW_CALLER_ARN="review",
                ADMIN_REGION="us-east-1",
                STACKSET_ID=STACKSET_ID,
                OPERATION_ID="update-067-complete",
                CALL_AS=mode,
            )
            r = subprocess.run(
                [
                    "/bin/bash",
                    str(ROOT / "examples/readonly-stackset-diagnostics.sh.example"),
                ],
                env=env,
                timeout=10,
                capture_output=True,
            )
            return r.returncode, log.read_text().splitlines() if log.exists() else []

    def test_cli(self):
        for mode in ("SELF", "DELEGATED_ADMIN"):
            rc, lines = self.simulate(mode=mode)
            self.assertEqual(rc, 0)
            self.assertEqual(
                [x.split()[6] for x in lines],
                [
                    "get-caller-identity",
                    "describe-stack-set",
                    "describe-stack-set-operation",
                    "list-stack-set-operation-results",
                    "list-stack-instances",
                ],
            )
            for x in lines[1:]:
                self.assertIn(
                    "--stack-set-name chapter067-offline --call-as " + mode, x
                )
            for x in lines[2:4]:
                self.assertIn("--operation-id update-067-complete", x)

    def test_wrong_caller(self):
        rc, lines = self.simulate(caller="unexpected")
        self.assertEqual((rc, len(lines)), (1, 1))

    def test_wrong_set(self):
        rc, lines = self.simulate(sid="unexpected")
        self.assertEqual((rc, len(lines)), (1, 2))

    def test_wrong_mode(self):
        self.assertEqual(self.simulate(mode="wrong"), (2, []))
