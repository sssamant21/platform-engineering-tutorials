from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from contextlib import closing
from dataclasses import replace
from pathlib import Path
import tempfile, unittest, itertools, sqlite3
from portal import ROOT, read, plan, review, initialize, submit, NOW
from catalog_gate import CatalogRequest, validate
from retry_demo import run


def fixture(name):
    return read(ROOT / "fixtures" / (name + ".json"))


class Contract(unittest.TestCase):
    def setUp(self):
        self.r = CatalogRequest(
            "orders-api",
            "orders-team",
            "CC-100",
            "prod",
            "critical",
            "confidential",
            "v1.2.3",
            True,
            True,
            True,
            True,
            4000,
            5000,
            True,
            True,
            True,
            True,
            15,
            60,
            True,
        )

    def test_combinations(self):
        fields = [k for k, v in vars(self.r).items() if type(v) is bool]
        for bits in itertools.product([True, False], repeat=len(fields)):
            r = replace(self.r, **dict(zip(fields, bits)))
            self.assertEqual(validate(r)["decision"] == "REVIEW_READY", all(bits))

    def test_types(self):
        for k, v in vars(self.r).items():
            if type(v) is bool:
                for x in ["false", 1, None]:
                    self.assertEqual(
                        validate(replace(self.r, **{k: x}))["decision"], "NO_GO"
                    )
            elif type(v) is int:
                for x in [True, -1, 0.1, None, "1", float("inf")]:
                    with self.assertRaises(ValueError):
                        validate(replace(self.r, **{k: x}))

    def test_owner(self):
        for k, v in [
            ("owner", "other"),
            ("cost_center", "other"),
            ("tier", "standard"),
            ("service", "unknown"),
            ("data_class", "public"),
            ("template_version", "v9.0.0"),
            ("approved_budget", 5001),
            ("rto_minutes", 61),
        ]:
            self.assertEqual(validate(replace(self.r, **{k: v}))["decision"], "NO_GO")

    def test_dbre(self):
        self.assertIn(
            "dbre_approval",
            validate(replace(self.r, database_requested=False, dbre_approved=False))[
                "failed"
            ],
        )

    def test_critical_stage(self):
        for k in ["sre_approved", "security_approved", "dbre_approved"]:
            self.assertEqual(
                validate(replace(self.r, environment="stage", **{k: False}))[
                    "decision"
                ],
                "NO_GO",
            )


class Portal(unittest.TestCase):
    def setUp(self):
        self.f = fixture("orders")
        self.p = fixture("orders-review")

    def check(self):
        return review(self.f, "dev-11", self.p)

    def test_routes(self):
        for name, actor, roles in [
            ("orders", "dev-11", ["dbre", "platform", "security", "sre"]),
            ("search", "dev-22", ["platform"]),
        ]:
            f = fixture(name)
            self.assertEqual(plan(f, actor)["decision"], "AWAITING_REVIEW")
            r = review(f, actor, fixture(name + "-review"))
            self.assertEqual(r["decision"], "REVIEW_READY")
            self.assertEqual(r["bundle"]["roles"], roles)

    def test_catalog(self):
        b = self.check()["bundle"]
        self.assertEqual(b["entity"]["spec"]["owner"], "group:default/orders-team")
        self.assertEqual(b["entity"]["metadata"]["name"], "orders-api")
        self.assertEqual(b["proposal"]["monthly_usd"], 4000)

    def test_cross_team(self):
        for principal in ["dev-22", None, "platform-1", "orders-team"]:
            self.assertEqual(plan(self.f, principal)["code"], "access")

    def test_unknown(self):
        self.assertEqual(
            plan(dict(self.f, service="other"), "dev-11"), plan(self.f, "wrong")
        )

    def test_environment(self):
        for env in ["prod", "*", "stage ", "unknown"]:
            self.assertEqual(
                plan(dict(self.f, environment=env), "dev-11")["code"], "access"
            )

    def test_extra(self):
        for k in (
            "authorized",
            "dbre_approved",
            "owner",
            "estimated_monthly_cost",
            "source",
            "approved_budget",
            "data_class",
            "database_requested",
            "credentials",
        ):
            self.assertEqual(
                plan(dict(self.f, **{k: True}), "dev-11")["code"], "schema"
            )

    def test_missing(self):
        for k in self.f:
            self.assertEqual(
                plan({a: b for a, b in self.f.items() if a != k}, "dev-11")["code"],
                "schema",
            )

    def test_input(self):
        for v in ["", "req-1", "req-123\n", False, None, "../path"]:
            self.assertEqual(
                plan(dict(self.f, request_id=v), "dev-11")["code"], "schema"
            )

    def test_template(self):
        for v in ["latest", "v1.2.4", "v0.0.0"]:
            self.assertEqual(
                plan(dict(self.f, template=v), "dev-11")["code"], "template"
            )

    def test_residency(self):
        self.assertEqual(
            plan(dict(self.f, region="us-west-2"), "dev-11")["code"], "region"
        )

    def test_matrix(self):
        for name, actor, lo, hi in [
            ("orders", "dev-11", 3, 4),
            ("search", "dev-22", 2, 5),
        ]:
            for env, n in itertools.product(["dev", "stage", "prod"], range(9)):
                r = plan(dict(fixture(name), environment=env, replicas=n), actor)
                self.assertEqual(
                    r["decision"] == "AWAITING_REVIEW", env != "prod" and lo <= n <= hi
                )

    def test_state(self):
        b = plan(dict(self.f, environment="dev"), "dev-11")["bundle"]
        a = self.check()["bundle"]
        self.assertNotEqual(a["proposal"]["state_key"], b["proposal"]["state_key"])
        self.assertEqual(a["entity"], b["entity"])

    def test_input_types(self):
        for n in [True, None, 3.0, "3", []]:
            self.assertEqual(
                plan(dict(self.f, replicas=n), "dev-11")["code"], "replicas"
            )

    def test_actionable(self):
        r = plan(dict(self.f, replicas=5), "dev-11")
        self.assertEqual(r["code"], "budget")
        self.assertIn("FinOps", r["message"])

    def test_identity(self):
        self.p["reviews"]["sre"]["actor"] = "dev-11"
        self.assertEqual(self.check()["code"], "review")

    def test_expired(self):
        self.p["reviews"]["sre"]["expires"] = NOW
        self.assertEqual(self.check()["code"], "review")

    def test_future(self):
        self.p["reviews"]["sre"]["at"] = "2026-10-19T12:01:00Z"
        self.assertEqual(self.check()["code"], "review")

    def test_absent_role(self):
        for k in list(self.p["reviews"]):
            self.p = fixture("orders-review")
            del self.p["reviews"][k]
            self.assertEqual(self.check()["code"], "review")

    def test_approval_digest(self):
        self.p["reviews"]["dbre"]["digest"] = "0" * 64
        self.assertEqual(self.check()["code"], "review")

    def test_stale(self):
        self.f["replicas"] = 4
        self.assertEqual(self.check()["code"], "changed")

    def test_immutable(self):
        b = plan(self.f, "dev-11")
        self.f["replicas"] = 5
        self.assertEqual(b["bundle"]["form"]["replicas"], 3)

    def test_policy(self):
        for k in ["policy_passed", "rollback_documented"]:
            for v in [False, "true", 1, None]:
                self.p = fixture("orders-review")
                self.p[k] = v
                self.assertEqual(self.check()["code"], "policy")

    def test_json(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "f"
            for s in ['{"a":1,"a":2}', "NaN", "1.2", "Infinity"]:
                p.write_text(s)
                with self.assertRaises(ValueError):
                    read(p)


class Retry(unittest.TestCase):
    def test_reopen(self):
        self.assertEqual(
            run(), dict(created=True, retry_reused=True, changed="conflict", rows=1)
        )

    def test_concurrent(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "requests.db"
            with closing(sqlite3.connect(p)) as db:
                initialize(db)
            gate = Barrier(8)

            def task(i):
                with closing(sqlite3.connect(p)) as c:
                    gate.wait(timeout=10)
                    return submit(c, fixture("orders"), "dev-11")["reused"]

            with ThreadPoolExecutor(max_workers=8) as pool:
                self.assertEqual(sum(pool.map(task, range(8))), 7)
            with closing(sqlite3.connect(p)) as db:
                self.assertEqual(
                    db.execute("SELECT COUNT(*) FROM requests").fetchone()[0], 1
                )

    def test_denial(self):
        with closing(sqlite3.connect(":memory:")) as db:
            initialize(db)
            for f in [fixture("unsafe"), fixture("orders")]:
                self.assertEqual(submit(db, f, "dev-22")["decision"], "NO_GO")
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM requests").fetchone()[0], 0
            )

    def test_principal_scope(self):
        with closing(sqlite3.connect(":memory:")) as db:
            initialize(db)
            submit(db, fixture("orders"), "dev-11")
            other = submit(db, dict(fixture("search"), request_id="req-101"), "dev-22")
            self.assertFalse(other["reused"])
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM requests").fetchone()[0], 2
            )

    def test_no_overwrite(self):
        with closing(sqlite3.connect(":memory:")) as db:
            initialize(db)
            f = fixture("orders")
            first = submit(db, f, "dev-11")
            self.assertEqual(
                submit(db, dict(f, replicas=4), "dev-11")["code"], "conflict"
            )
            self.assertEqual(submit(db, f, "dev-11")["digest"], first["digest"])


class Artifact(unittest.TestCase):
    def test_change(self):
        from artifact import checksum, matches

        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "plan"
            p.write_bytes(b"synthetic")
            r = dict(engine="tofu", proposal_digest="1" * 64, plan_sha256=checksum(p))
            self.assertTrue(matches(p, "tofu", "1" * 64, r))
            self.assertFalse(matches(p, "terraform", "1" * 64, r))
            self.assertFalse(matches(p, "tofu", "2" * 64, r))
            p.write_bytes(b"changed")
            self.assertFalse(matches(p, "tofu", "1" * 64, r))

    def test_absent(self):
        from artifact import checksum, matches

        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "plan"
            self.assertFalse(matches(p, "tofu", "1" * 64, {}))
            p.touch()
            self.assertFalse(
                matches(
                    p,
                    "tofu",
                    "1" * 64,
                    dict(
                        engine="tofu", proposal_digest="1" * 64, plan_sha256=checksum(p)
                    ),
                )
            )
