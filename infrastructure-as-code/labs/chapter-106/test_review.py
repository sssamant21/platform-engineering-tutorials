import itertools, unittest, tempfile, shutil
from pathlib import Path
from unittest.mock import patch
from dataclasses import replace
from platform_gate import PlatformRequest, evaluate, CATALOG
from review import review, read, ROOT, digest, proposal, NOW


def load(name):
    return read(ROOT / "fixtures" / f"{name}.json")


class Policy(unittest.TestCase):
    def setUp(self):
        self.r = PlatformRequest(**load("payments")["request"])

    def test_team(self):
        self.assertIn(
            "owner", evaluate(replace(self.r, team="discovery"))["failed_controls"]
        )

    def test_unknown(self):
        self.assertIn(
            "catalog", evaluate(replace(self.r, service="other"))["failed_controls"]
        )

    def test_matrix(self):
        for name in ["payments", "search"]:
            request = PlatformRequest(**load(name)["request"])
            flags = [k for k, v in vars(request).items() if type(v) is bool]
            for bits in itertools.product([True, False], repeat=len(flags)):
                candidate = replace(request, **dict(zip(flags, bits)))
                expected = candidate == request or (
                    name == "search"
                    and candidate == replace(request, dbre_approved=True)
                )
                self.assertEqual(
                    evaluate(candidate)["decision"] == "REVIEW_READY", expected
                )

    def test_types(self):
        for k, v in vars(self.r).items():
            if type(v) is bool:
                for x in [1, None, "false", "true"]:
                    self.assertEqual(
                        evaluate(replace(self.r, **{k: x}))["decision"], "NO_GO"
                    )
            elif type(v) is str:
                for x in [" ", None, {}, " value"]:
                    with self.assertRaises(ValueError):
                        evaluate(replace(self.r, **{k: x}))

    def test_cost(self):
        for x in [True, 0.5, float("nan"), float("inf"), None, "500"]:
            with self.assertRaises(ValueError):
                evaluate(replace(self.r, cost_estimate_usd=x))

    def test_caps(self):
        for name, cap in [("payments", 10000), ("search", 2000)]:
            r = PlatformRequest(**load(name)["request"])
            for x in [0, cap, cap + 1]:
                self.assertEqual(
                    evaluate(replace(r, cost_estimate_usd=x))["decision"]
                    == "REVIEW_READY",
                    x <= cap,
                )

    def test_env(self):
        for v in ["dev", "stage", "prod", "unknown"]:
            self.assertEqual(
                evaluate(replace(self.r, environment=v))["decision"] == "REVIEW_READY",
                v in ["dev", "stage"],
            )

    def test_region(self):
        self.assertIn(
            "region", evaluate(replace(self.r, region="us-west-2"))["failed_controls"]
        )

    def test_downgrade(self):
        self.assertIn(
            "tier", evaluate(replace(self.r, tier="standard"))["failed_controls"]
        )

    def test_separation(self):
        for k in ("identity", "namespace", "state_key"):
            self.assertEqual(
                len(
                    {
                        proposal(s, e, 1)[k]
                        for s, e in itertools.product(CATALOG, ["dev", "stage"])
                    }
                ),
                4,
            )


class Review(unittest.TestCase):
    def setUp(self):
        self.d = load("payments")

    def deny(self, why=None):
        r = review(self.d)
        self.assertEqual(r["decision"], "NO_GO")
        if why:
            self.assertIn(why, r["failed_controls"])

    def test_paths(self):
        for name, roles in [
            ("payments", ["dbre", "platform", "security", "sre"]),
            ("search", ["platform", "sre"]),
        ]:
            self.assertEqual(review(load(name))["roles"], roles)

    def test_unsafe(self):
        self.assertEqual(
            set(review(load("unsafe"))["failed_controls"]),
            {"classification", "dbre_approval"},
        )

    def test_scope(self):
        self.d["requester"] = "dev-22"
        self.deny("requester")

    def test_proposal(self):
        for k in self.d["proposal"]:
            self.d = load("payments")
            self.d["proposal"][k] = "wrong"
            self.deny("proposal")

    def test_wrong_environment(self):
        self.d["request"]["environment"] = "dev"
        self.deny("proposal")

    def test_repricing(self):
        self.d["request"]["cost_estimate_usd"] = 5050
        self.d["proposal"]["monthly_usd"] = 5050
        self.deny("review_dbre")

    def test_version(self):
        self.d["proposal"]["module_version"] = "latest"
        self.deny("proposal")

    def test_release(self):
        for k in ("policy", "revision", "module_digest"):
            self.d = load("payments")
            self.d[k] = "unknown"
            self.deny("release")

    def test_module_drift(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            shutil.copytree(ROOT / "native", tmp / "native")
            with patch("review.ROOT", tmp):
                f = tmp / "native/main.tf"
                f.write_text(f.read_text() + "\n")
                self.deny("release")
                (tmp / "native/extra.tf").touch()
                self.deny("invalid_input")

    def test_destructive(self):
        for a in [
            [],
            ["delete"],
            ["delete", "create"],
            ["create", "delete"],
            ["create", "update"],
        ]:
            self.d["actions"] = a
            self.deny("change_type")

    def test_database(self):
        for k in self.d["database"]:
            self.d = load("payments")
            self.d["database"][k] = None
            self.deny("database")

    def test_database_added(self):
        self.d = load("search")
        self.d["database"] = load("payments")["database"]
        self.deny("database")

    def test_slo(self):
        self.d["service_level"]["rollback_tested"] = 1
        self.deny("service_level")

    def test_missing_role(self):
        for k in self.d["reviews"]:
            self.d = load("payments")
            del self.d["reviews"][k]
            self.deny("review_roles")

    def test_self_review(self):
        self.d["reviews"]["security"]["actor"] = self.d["requester"]
        self.deny("review_security")

    def test_conflict(self):
        self.d["reviews"]["sre"] = self.d["reviews"]["platform"]
        self.deny("review_sre")

    def test_time(self):
        for k, v in [
            ("at", "2026-10-19T12:00:01Z"),
            ("expires", NOW),
            ("expires", "2026-10-18T12:00:00Z"),
        ]:
            self.d = load("payments")
            self.d["reviews"]["dbre"][k] = v
            self.deny("review_dbre")

    def test_bool(self):
        self.d["reviews"]["platform"]["approved"] = "true"
        self.deny("review_platform")

    def test_digest(self):
        self.d["reviews"]["sre"]["digest"] = "0" * 64
        self.deny("review_sre")

    def test_revision(self):
        self.d["revision"] = "b" * 40
        self.deny("review_dbre")

    def test_unknown(self):
        self.d["request"]["skip_review"] = True
        self.deny("invalid_input")

    def test_absent(self):
        for k in self.d:
            self.assertEqual(
                review({a: b for a, b in self.d.items() if a != k})["decision"], "NO_GO"
            )

    def test_parse(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "input"
            for raw in ["NaN", "Infinity", "1.0", '{"a":1,"a":2}', "{"]:
                p.write_text(raw)
                with self.assertRaises(ValueError):
                    read(p)
