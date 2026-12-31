import json
import unittest
from itertools import product
from pathlib import Path
from platform_acceptance import PlatformAcceptance, assess
from review import digest, review, unique

HERE = Path(__file__).parent


def fixture(name="orders"):
    return json.loads((HERE / "fixtures" / (name + ".json")).read_text())


def rebind(packet):
    for item in packet["approvals"].values():
        item["report"] = digest(packet["report"])


class Scores(unittest.TestCase):
    def test_matrix(self):
        # Independent oracle in dataclass order, including all scope/signature bits.
        for bits in product((False, True), repeat=15):
            db = bits[14]
            maximum = 100 if db else 90
            weights = (10, 10, 15, 10, 10, 5, 10, 10, 10 if db else 0, 5, 5)
            earned = sum(w for w, ok in zip(weights, bits) if ok)
            required = (0, 2, 3, 4, 5, 6, 7, 9, 11, 12) + ((8, 13) if db else ())
            ready = earned >= (90 if db else 81) and all(bits[i] for i in required)
            result = assess(PlatformAcceptance("lab", *bits))
            self.assertEqual((result["earned"], result["possible"]), (earned, maximum))
            self.assertEqual(result["decision"], "REVIEW_READY" if ready else "NO_GO", bits)

    def test_types(self):
        for i in range(15):
            for bad in (None, 0, 1, "false", [], {}):
                args = [True] * 15
                args[i] = bad
                with self.assertRaises(ValueError):
                    assess(PlatformAcceptance("lab", *args))

    def test_exclusion(self):
        result = review("billing", fixture("billing"))
        self.assertEqual(result["score"], 100)
        self.assertEqual(result["failed"], [])
        self.assertEqual(result["not_applicable"], ["database_recovery_verified"])


class Review(unittest.TestCase):
    def test_catalog(self):
        for target in ("orders", "billing", "search"):
            for other in ("orders", "billing", "search"):
                self.assertEqual(review(target, fixture(other))["decision"],
                                 "REVIEW_READY" if target == other else "NO_GO")

    def test_unsafe(self):
        result = review("orders", fixture("unsafe"))
        self.assertEqual(result["decision"], "NO_GO")
        self.assertIn("dbre_signed", result["missing_signatures"])

    def test_scope_with_matching_records(self):
        for k, v in (("database", False), ("plan", "bad"), ("environment", "prod"),
                     ("cloud", "azure"), ("requester", "alex"), ("target", "search")):
            p = fixture()
            p["report"][k] = v
            rebind(p)
            self.assertIn("scope_or_plan", review("orders", p)["release_blockers"])

    def test_approvals(self):
        for role in ("security", "sre", "dbre"):
            for key, value in (("reviewer", "orders-ci"), ("decision", "deny"),
                               ("report", "obsolete")):
                p = fixture()
                p["approvals"][role][key] = value
                self.assertEqual(review("orders", p)["missing_signatures"], [role + "_signed"])

    def test_changed_report(self):
        p = fixture()
        p["report"]["minute"] += 1
        self.assertEqual(len(review("orders", p)["missing_signatures"]), 3)

    def test_clock(self):
        for minute in (1194, 1195, 1200, 1201):
            p = fixture()
            p["report"]["minute"] = minute
            rebind(p)
            self.assertEqual(review("orders", p)["decision"] == "REVIEW_READY",
                             minute in (1195, 1200))

    def test_overlay(self):
        for name in ("budget_available", "telemetry_complete", "incident_rehearsed",
                     "golden_path_versioned"):
            p = fixture()
            r = p["report"]
            (r if name in r else r["checks"])[name] = False
            rebind(p)
            result = review("orders", p)
            self.assertEqual(result["scorecard_decision"], "REVIEW_READY")
            self.assertEqual(result["decision"], "NO_GO")

    def test_missing(self):
        p = fixture()
        del p["report"]["checks"]["tenant_isolation"]
        with self.assertRaises(ValueError):
            review("orders", p)

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            json.loads('{"scope":true,"scope":false}', object_pairs_hook=unique)
