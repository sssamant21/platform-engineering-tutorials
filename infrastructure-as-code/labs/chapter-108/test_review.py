from dataclasses import replace
from pathlib import Path
import itertools, tempfile, unittest
from tenant_gate import AccessRequest, authorize, DIRECTORY
from review import read, review, ROOT, digest, POLICY, NOW
from kube import render


def fixture(name):
    return read(ROOT / "fixtures" / (name + ".json"))


class Roles(unittest.TestCase):
    def setUp(self):
        self.r = AccessRequest(
            "ci-orders",
            "orders",
            "orders",
            "prod",
            "apply",
            "operator",
            True,
            True,
            True,
            True,
            True,
            True,
            True,
            False,
            False,
            0,
        )

    def test_matrix(self):
        expected = {
            "reader": ["read"],
            "operator": ["read", "plan", "apply"],
            "admin": ["read", "plan", "apply", "destroy"],
        }
        self.assertEqual(len(DIRECTORY), 18)
        for actor, (owner, home, bound) in DIRECTORY.items():
            for target, env, role, action in itertools.product(
                ["orders", "billing"],
                ["dev", "stage", "prod"],
                expected,
                expected["admin"],
            ):
                r = replace(
                    self.r,
                    principal=actor,
                    principal_tenant=owner,
                    resource_tenant=target,
                    environment=env,
                    role=role,
                    action=action,
                    destruction_approved=True,
                )
                ready = (
                    target == owner
                    and env == home
                    and role == bound
                    and action in expected[bound]
                )
                self.assertEqual(authorize(r)["decision"] == "REVIEW_READY", ready)

    def test_roles(self):
        for k, v in [
            ("principal", "unknown"),
            ("role", "admin"),
            ("environment", "stage"),
            ("action", "other"),
        ]:
            self.assertEqual(authorize(replace(self.r, **{k: v}))["decision"], "DENY")

    def test_relabel(self):
        self.assertIn(
            "identity",
            authorize(
                replace(self.r, principal_tenant="billing", resource_tenant="billing")
            )["failed"],
        )

    def test_destroy(self):
        admin = replace(
            self.r, principal="orders-prod-admin", role="admin", action="destroy"
        )
        self.assertIn("destruction", authorize(admin)["failed"])
        self.assertEqual(
            authorize(replace(admin, destruction_approved=True))["decision"],
            "REVIEW_READY",
        )

    def test_flag_types(self):
        for k, v in vars(self.r).items():
            if type(v) is bool:
                for x in ["false", 1, None]:
                    self.assertEqual(
                        authorize(replace(self.r, **{k: x}))["decision"], "DENY"
                    )
            elif type(v) is str:
                for x in [" ", " orders", None, []]:
                    with self.assertRaises(ValueError):
                        authorize(replace(self.r, **{k: x}))

    def test_ttl(self):
        for x in [True, -1, None, 1.5, "0"]:
            with self.assertRaises(ValueError):
                authorize(replace(self.r, emergency_expires_in_minutes=x))

    def test_emergency_matrix(self):
        for emergency, ticket, ttl in itertools.product(
            [True, False], [True, False], [0, 1, 60, 61]
        ):
            result = authorize(
                replace(
                    self.r,
                    emergency_access=emergency,
                    emergency_ticket_valid=ticket,
                    emergency_expires_in_minutes=ttl,
                )
            )
            self.assertEqual(
                result["decision"] == "REVIEW_READY",
                (emergency and ticket and 1 <= ttl <= 60)
                or (not emergency and not ticket and ttl == 0),
            )

    def test_no_override(self):
        for k in (
            "policy_passed",
            "security_approved",
            "dbre_approved",
            "approval_bound_to_plan",
            "change_approved",
            "workload_identity",
        ):
            r = replace(
                self.r,
                emergency_access=True,
                emergency_ticket_valid=True,
                emergency_expires_in_minutes=1,
                **{k: False}
            )
            self.assertEqual(authorize(r)["decision"], "DENY")


class Evidence(unittest.TestCase):
    def setUp(self):
        self.d = fixture("orders")

    def refresh(self):
        ref = digest(
            {
                k: self.d[k]
                for k in ["principal", "resource", "action", "plan", "emergency"]
            }
            | {"version": POLICY}
        )
        self.d["policy"]["digest"] = ref
        for a in self.d["reviews"].values():
            a["digest"] = ref

    def deny(self, reason=None):
        r = review(self.d)
        self.assertEqual(r["decision"], "DENY")
        if reason:
            self.assertIn(reason, r["failed"])

    def test_good(self):
        for name in ("orders", "billing", "retire", "emergency"):
            self.assertEqual(review(fixture(name))["decision"], "REVIEW_READY")

    def test_cross(self):
        self.d = fixture("unsafe")
        self.deny("tenant_or_environment")

    def test_wrong_env(self):
        self.d["principal"] = "orders-stage-operator"
        self.deny("tenant_or_environment")

    def test_wrong_scope(self):
        for k in list(self.d["plan"]["resource"]):
            self.d = fixture("orders")
            self.d["plan"]["resource"][k] = "other"
            self.refresh()
            self.deny("plan_scope")

    def test_reclassify(self):
        self.d["plan"]["resource"]["kind"] = "web"
        del self.d["reviews"]["dbre"]
        self.refresh()
        self.deny("plan_scope")

    def test_wrong_policy(self):
        for k, v in [
            ("version", "old"),
            ("result", "unknown"),
            ("digest", "wrong"),
            ("evaluated", "2026-10-19T11:54:59Z"),
            ("evaluated", "2026-10-19T12:00:01Z"),
        ]:
            self.d = fixture("orders")
            self.d["policy"][k] = v
            self.deny("policy")

    def test_policy_boundary(self):
        self.d["policy"]["evaluated"] = "2026-10-19T11:55:00Z"
        self.assertEqual(review(self.d)["decision"], "REVIEW_READY")

    def test_omissions(self):
        for k in self.d:
            self.assertEqual(
                review({a: b for a, b in self.d.items() if a != k})["decision"], "DENY"
            )

    def test_untrusted(self):
        for k in ["role", "principal_tenant", "database_resource", "approved"]:
            self.d = fixture("orders")
            self.d[k] = "override"
            self.deny()

    def test_missing_approval(self):
        for role in list(self.d["reviews"]):
            self.d = fixture("orders")
            del self.d["reviews"][role]
            self.deny("review_set")

    def test_retirement(self):
        self.d = fixture("retire")
        del self.d["reviews"]["retirement"]
        self.deny("review_set")

    def test_conflicting_approval(self):
        self.d["reviews"]["dbre"] = self.d["reviews"]["change"]
        self.deny("review_dbre")

    def test_expiry(self):
        for k, v in [
            ("expires", NOW),
            ("at", "2026-10-19T12:00:01Z"),
            ("at", "2026-10-19T11:56:59Z"),
            ("approved", "yes"),
            ("digest", "wrong"),
        ]:
            self.d = fixture("orders")
            self.d["reviews"]["dbre"][k] = v
            self.deny("review_dbre")

    def test_ticket(self):
        for k, v in [
            ("issued", "2026-10-19T11:29:59Z"),
            ("expires", NOW),
            ("revoked", True),
            ("revoked", 0),
            ("id", ""),
            ("authorized_by", "unknown"),
        ]:
            self.d = fixture("emergency")
            self.d["emergency"][k] = v
            self.refresh()
            self.deny("emergency")

    def test_expiring(self):
        self.d = fixture("emergency")
        self.d["emergency"]["expires"] = "2026-10-19T12:00:01Z"
        self.refresh()
        self.assertEqual(review(self.d)["decision"], "REVIEW_READY")

    def test_emergency_cross(self):
        self.d = fixture("emergency")
        self.d["resource"] = "billing/stage/web"
        self.refresh()
        self.deny("tenant_or_environment")

    def test_no_role_upgrade(self):
        self.d = fixture("emergency")
        self.d["principal"] = "orders-stage-reader"
        self.refresh()
        self.deny("role_scope")

    def test_no_replay(self):
        self.d["action"] = "plan"
        self.d["plan"]["action"] = "plan"
        self.deny("policy")

    def test_invalid_utc(self):
        for v in [None, NOW[:-1], NOW[:-1] + "+05:00", "2026-02-29T10:00:00Z"]:
            self.d["policy"]["evaluated"] = v
            self.deny()

    def test_parser(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "input"
            for s in ['{"a":1,"a":2}', "NaN", "Infinity", "1.0", "{"]:
                p.write_text(s)
                with self.assertRaises(ValueError):
                    read(p)


class Manifests(unittest.TestCase):
    def setUp(self):
        self.items = render()["items"]

    def test_scope(self):
        self.assertEqual(len(self.items), 14)
        self.assertEqual(
            {x["metadata"]["name"] for x in self.items if x["kind"] == "Namespace"},
            {"orders-stage", "billing-stage"},
        )
        for o in self.items:
            if o["kind"] != "Namespace":
                self.assertIn(
                    o["metadata"]["namespace"], ["orders-stage", "billing-stage"]
                )

    def test_bindings(self):
        for ns in ["orders-stage", "billing-stage"]:
            objects = {
                x["kind"]: x for x in self.items if x["metadata"].get("namespace") == ns
            }
            binding = objects["RoleBinding"]
            self.assertEqual(
                binding["subjects"],
                [dict(kind="ServiceAccount", namespace=ns, name="observer")],
            )
            self.assertEqual(
                binding["roleRef"]["name"], objects["Role"]["metadata"]["name"]
            )
            self.assertEqual(
                objects["Role"]["rules"],
                [
                    dict(
                        apiGroups=[""],
                        resources=["configmaps"],
                        resourceNames=["status"],
                        verbs=["get"],
                    )
                ],
            )
            self.assertFalse(objects["ServiceAccount"]["automountServiceAccountToken"])

    def test_policies(self):
        for o in self.items:
            if o["kind"] == "NetworkPolicy":
                self.assertEqual(
                    o["spec"], dict(podSelector={}, policyTypes=["Ingress", "Egress"])
                )
            if o["kind"] == "Namespace":
                self.assertEqual(
                    o["metadata"]["labels"]["pod-security.kubernetes.io/enforce"],
                    "restricted",
                )
            if o["kind"] == "ResourceQuota":
                self.assertEqual(o["spec"]["hard"]["pods"], "8")
