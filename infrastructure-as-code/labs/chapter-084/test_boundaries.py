import unittest, hashlib, json, subprocess, sys, shutil, tempfile
from pathlib import Path
from identity_gate import read, validate, ROOT
from test_identity_gate import SAFE, POLICY
import iam, rbac

I = read((ROOT / "iam-safe.json").read_bytes())
B = read((ROOT / "rbac-safe.json").read_bytes())
M = read((ROOT / "reader.json").read_bytes())
REQ = dict(
    namespace="demo-security",
    subject="system:serviceaccount:demo-security:app-reader",
    verb="get",
    resource="configmaps",
    name="app-settings",
    api_group="",
)


class Boundaries(unittest.TestCase):
    def test_version(self):
        for n in (1.0, True):
            self.assertTrue(validate(dict(SAFE, schema_version=n), POLICY))
            self.assertTrue(validate(SAFE, dict(POLICY, schema_version=n)))

    def test_extra(self):
        self.assertTrue(validate(dict(SAFE, override=True), POLICY))
        self.assertTrue(validate(SAFE, dict(POLICY, override=True)))

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            read(b'{"nested":{"k":1,"k":2}}')

    def test_valid_session(self):
        for t in (1000, 1899):
            self.assertFalse(validate(SAFE, POLICY, now=t))

    def test_outside_session(self):
        for t in (999, 1900, None):
            self.assertTrue(validate(SAFE, POLICY, now=t))

    def test_lifetime(self):
        for t in (True, 1901, "1900"):
            self.assertTrue(validate(dict(SAFE, expires_at=t), POLICY))

    def test_wrong_ticket(self):
        self.assertTrue(validate(dict(SAFE, ticket="CHG-084-OTHER"), POLICY))

    def test_digest(self):
        for k in ("artifact_digest", "iam_digest", "rbac_digest"):
            self.assertTrue(validate(dict(SAFE, **{k: "sha256:" + "0" * 64}), POLICY))

    def test_missing_and_rehashed(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "copy"
            shutil.copytree(ROOT, root)
            for name, key in [
                ("iam-safe", "iam_digest"),
                ("rbac-safe", "rbac_digest"),
                ("reader", "artifact_digest"),
            ]:
                p = root / (name + ".json")
                raw = p.read_bytes()
                p.unlink()
                self.assertTrue(validate(SAFE, POLICY, root=root))
                p.write_bytes(b"{}")
                self.assertTrue(
                    validate(
                        dict(
                            SAFE, **{key: "sha256:" + hashlib.sha256(b"{}").hexdigest()}
                        ),
                        POLICY,
                        root=root,
                    )
                )
                p.write_bytes(raw)

    def test_parse_error(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "x"
            f.write_text('{"demo":"marker"')
            r = subprocess.run(
                [
                    sys.executable,
                    ROOT.parent / "identity_gate.py",
                    f,
                    ROOT.parent / "policy.json",
                ],
                capture_output=True,
            )
            self.assertEqual(r.returncode, 2)
            self.assertNotIn(b"marker", r.stdout + r.stderr)

    def test_state_scope(self):
        for key in ("*", "prod/terraform.tfstate", "lab/terraform.tfstate.tflock"):
            self.assertTrue(
                iam.assess(dict(I, resource="arn:aws:s3:::iac-lab-state/" + key))
            )

    def test_writes(self):
        for action in ("s3:PutObject", "s3:DeleteObject", "iam:PassRole"):
            self.assertTrue(iam.assess(dict(I, actions=I["actions"] + [action])))

    def test_extra_role(self):
        self.assertTrue(iam.assess(dict(I, managed_role="AdministratorAccess")))

    def test_invalid_types(self):
        self.assertTrue(iam.assess(dict(I, passrole=0)))
        self.assertTrue(rbac.assess(dict(B, cluster_scope=0)))
        for v in ({}, [], None):
            self.assertTrue(rbac.assess(dict(B, verbs=[v])))

    def test_manifest(self):
        sa, role, link = M["items"]
        for obj in M["items"]:
            self.assertEqual(obj["metadata"]["namespace"], B["namespace"])
        self.assertIs(sa["automountServiceAccountToken"], False)
        self.assertEqual(sa["metadata"]["name"], B["service_account"])
        self.assertEqual(
            role["rules"],
            [
                dict(
                    apiGroups=[""],
                    resources=[B["resource"]],
                    verbs=B["verbs"],
                    resourceNames=[B["resource_name"]],
                )
            ],
        )
        self.assertEqual(
            link["roleRef"],
            dict(
                kind="Role",
                apiGroup="rbac.authorization.k8s.io",
                name=role["metadata"]["name"],
            ),
        )
        self.assertEqual(
            link["subjects"],
            [
                dict(
                    kind="ServiceAccount",
                    name=B["service_account"],
                    namespace=B["namespace"],
                )
            ],
        )

    def test_request(self):
        self.assertTrue(rbac.permits(B, **REQ))
        for k, values in dict(
            namespace=["default"],
            subject=[
                "system:serviceaccount:default:app-reader",
                "system:serviceaccount:demo-security:default",
            ],
            verb=["list", "watch", "patch", "delete"],
            resource=["secrets", "pods/exec"],
            name=["other", ""],
            api_group=["apps"],
        ).items():
            for v in values:
                with self.subTest(k=k, v=v):
                    self.assertFalse(rbac.permits(B, **dict(REQ, **{k: v})))

    def test_extra_grants(self):
        for change in (
            dict(verbs=["get", "list"]),
            dict(resource_name="*"),
            dict(role="cluster-admin"),
        ):
            self.assertTrue(rbac.assess(dict(B, **change)))
