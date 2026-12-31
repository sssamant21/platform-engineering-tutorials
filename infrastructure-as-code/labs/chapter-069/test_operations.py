import copy
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from deployment_gate import ROOT, SOURCES, parse, validate
from test_deployment_gate import SAFE, POLICY
from arm_review import check
from review_rollout import review


def fixture(name):
    return parse((ROOT / "fixtures" / (name + ".json")).read_text())


class GovernanceTests(unittest.TestCase):
    def deny(self, **changes):
        m = copy.deepcopy(SAFE)
        m["plan"].update(changes)
        self.assertTrue(validate(m, POLICY))

    def test_delete_resources(self):
        self.deny(actionOnUnmanage="deleteResources")

    def test_delete_all(self):
        self.deny(actionOnUnmanage="deleteAll")

    def test_no_deny(self):
        self.deny(denySettingsMode="none")

    def test_unknown_action(self):
        m = copy.deepcopy(SAFE)
        m["deployment"]["actionOnUnmanage"] = "deleteResources"
        self.assertTrue(validate(m, POLICY))

    def test_concurrency(self):
        self.deny(maxConcurrency=2)

    def test_bool(self):
        self.deny(maxConcurrency=True)

    def test_swapped_targets(self):
        self.deny(targets=SAFE["plan"]["targets"][::-1])

    def test_removed_controls(self):
        p = copy.deepcopy(POLICY)
        del p["required_controls"]["governance"]
        self.assertTrue(validate(SAFE, p))

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            parse('{"scope":0,"scope":1}')

    def test_comment(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for name in SOURCES:
                p = root / name
                p.parent.mkdir(exist_ok=True)
                shutil.copyfile(ROOT / name, p)
            self.assertFalse(validate(SAFE, POLICY, root))
            p = root / "main.bicep"
            p.write_text(
                p.read_text().replace(
                    "scope: targetRg",
                    "scope: resourceGroup('other') // scope: targetRg",
                )
            )
            self.assertTrue(validate(SAFE, POLICY, root))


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
                    resourceGroupName="rg-ch069-lab",
                    storageAccountName="ch069labstorage001",
                ).items()
            }
        }

    def deny(self):
        self.assertTrue(check(self.t, self.inputs, "canary"))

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
        self.assertFalse(check(self.t, self.inputs, "canary"))

    def test_wrong_stage(self):
        self.assertTrue(check(self.t, self.inputs, "wave"))

    def test_unapproved_subscription(self):
        self.module["subscriptionId"] = "other"
        self.deny()

    def test_wrong_group(self):
        self.module["resourceGroup"] = "other"
        self.deny()

    def test_complete_mode(self):
        self.props["mode"] = "Complete"
        self.deny()

    def test_output(self):
        self.t["outputs"]["secret"] = {"type": "string", "value": "placeholder"}
        self.deny()

    def test_network(self):
        self.props["template"]["resources"][0]["properties"][
            "publicNetworkAccess"
        ] = "Enabled"
        self.deny()

    def test_unknown_region(self):
        self.inputs["parameters"]["location"]["value"] = "other"
        self.deny()


class RolloutTests(unittest.TestCase):
    def setUp(self):
        self.rows = fixture("complete")

    def test_complete(self):
        self.assertFalse(review(self.rows))

    def test_partial(self):
        self.assertIn("wave provisioning failed", review(fixture("partial")))

    def test_health(self):
        self.assertIn("canary health failed", review(fixture("canary-failed")))

    def test_after_failure(self):
        self.assertIn(
            "later activity", review(fixture("canary-failed") + self.rows[1:])
        )

    def test_missing(self):
        self.assertIn("missing", review(self.rows[:1]))

    def test_duplicate(self):
        self.assertTrue(review(self.rows + self.rows[:1]))

    def test_reverse(self):
        self.assertTrue(review(self.rows[::-1]))

    def test_malformed(self):
        self.assertTrue(review([None]))

    def test_stale(self):
        self.rows[1]["operation"] = "stale"
        self.assertTrue(review(self.rows))

    def test_wrong_tenant(self):
        self.rows[0]["tenant"] = "other"
        self.assertTrue(review(self.rows))

    def test_subscription(self):
        self.rows[1]["subscription"] = self.rows[0]["subscription"]
        self.assertTrue(review(self.rows))

    def test_missing_preview(self):
        del self.rows[1]["preview"]
        self.assertTrue(review(self.rows))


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
            log = d / "calls"
            tenant = "11111111-1111-1111-1111-111111111111"
            sub = "22222222-2222-2222-2222-222222222222"
            env = dict(
                PATH=folder + ":/usr/bin:/bin",
                LOG=str(log),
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
                    str(ROOT / "examples/readonly-azure-diagnostics.sh.example"),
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
        self.assertEqual(
            [x.split(" --")[0] for x in lines],
            ["account show", "group show", "deployment sub list"],
        )
        for x in lines:
            self.assertIn("--subscription 22222222-2222-2222-2222-222222222222", x)

    def test_identity(self):
        for field in ["TENANT", "SUB", "USER_ID", "STATE"]:
            rc, lines = self.simulate(**{field: "other"})
            self.assertEqual((rc, len(lines)), (1, 1))

    def test_wrong_group(self):
        rc, lines = self.simulate(GROUP="other")
        self.assertEqual((rc, len(lines)), (1, 2))

    def test_invalid_id(self):
        self.assertEqual(self.simulate(REVIEW_SUBSCRIPTION="unknown"), (2, []))
