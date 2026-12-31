"""Offline negative cases, with a stub for the optional Azure CLI."""

import copy
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from arm_review import check
from bicep_gate import ROOT, SOURCES, parse, validate
from test_bicep_gate import SAFE, POLICY


class ArmTests(unittest.TestCase):
    def setUp(self):
        data = parse((ROOT / "fixtures/reviewed-arm.json").read_text())
        self.t, self.p = data["template"], data["inputs"]
        self.module = self.t["resources"][0]
        self.child = self.module["properties"]["template"]
        self.account, self.service, self.container = self.child["resources"]

    def denied(self):
        self.assertTrue(check(self.t, self.p))

    def test_resource_metadata(self):
        self.module["properties"]["template"]["resources"][0]["properties"]["metadata"] = {"owner": "other"}
        self.denied()

    def test_unexpected_template_metadata(self):
        self.t["metadata"] = {"unreviewed": True}
        self.denied()

    def test_nested_metadata(self):
        self.module["properties"]["template"]["metadata"] = {"_generator": {"name": "other"}}
        self.denied()

    def test_parameter_metadata(self):
        self.t["parameters"]["environment"]["metadata"] = {"description": "unexpected"}
        self.denied()

    def test_approved(self):
        self.assertEqual(check(self.t, self.p), [])

    def test_network(self):
        self.account["properties"]["publicNetworkAccess"] = "Enabled"
        self.denied()

    def test_blob(self):
        self.account["properties"]["allowBlobPublicAccess"] = True
        self.denied()

    def test_tls(self):
        self.account["properties"]["minimumTlsVersion"] = "TLS1_0"
        self.denied()

    def test_http(self):
        self.account["properties"]["supportsHttpsTrafficOnly"] = False
        self.denied()

    def test_shared_key(self):
        self.account["properties"]["allowSharedKeyAccess"] = True
        self.denied()

    def test_anonymous(self):
        self.container["properties"]["publicAccess"] = "Blob"
        self.denied()

    def test_retention(self):
        self.service["properties"]["deleteRetentionPolicy"]["days"] = 1
        self.denied()

    def test_dependency(self):
        del self.container["dependsOn"]
        self.denied()

    def test_scope(self):
        self.module["subscriptionId"] = "other"
        self.denied()

    def test_complete(self):
        self.module["properties"]["mode"] = "Complete"
        self.denied()

    def test_added_resource(self):
        self.child["resources"].append(self.account)
        self.denied()

    def test_changed_output(self):
        self.child["outputs"]["storageResourceId"]["value"] = "unreviewed"
        self.denied()

    def test_invalid_name(self):
        self.p["parameters"]["storageAccountName"]["value"] = "BAD_name"
        self.denied()

    def test_parameters(self):
        self.p["parameters"]["environment"]["value"] = "dev"
        self.denied()

    def test_comment(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for name in SOURCES:
                target = root / name
                target.parent.mkdir(exist_ok=True)
                shutil.copyfile(ROOT / name, target)
            self.assertEqual(validate(SAFE, POLICY, root), [])
            p = root / "modules/storage.bicep"
            p.write_text(
                p.read_text().replace(
                    "publicNetworkAccess: 'Disabled'",
                    "publicNetworkAccess: 'Enabled' // publicNetworkAccess: 'Disabled'",
                )
            )
            self.assertTrue(validate(SAFE, POLICY, root))

    def test_missing_requirements(self):
        policy = copy.deepcopy(POLICY)
        del policy["required_controls"]["security"]
        m = copy.deepcopy(SAFE)
        del m["security"]
        self.assertTrue(validate(m, policy))

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            parse('{"tenant":1,"tenant":2}')

    def test_integer(self):
        m = copy.deepcopy(SAFE)
        m["deployment"]["destructive_change"] = 0
        self.assertTrue(validate(m, POLICY))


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
            ["account show", "group show", "deployment group list"],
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
