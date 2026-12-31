from itertools import product
import json
from pathlib import Path
import unittest

from acceptance_gate import Evidence, assess
from review import fingerprint, review, unique


def sample(name="payments"):
    path = Path(__file__).with_name("fixtures") / (name + ".json")
    return json.loads(path.read_text(encoding="utf-8"))


def rebind(packet):
    # Simulate reviewers accepting a changed report to isolate independent checks.
    for record in packet["reviews"].values():
        record["subject"] = fingerprint(packet["report"])


class Matrix(unittest.TestCase):
    def test_all_flags(self):
        for change, tenant, db in (("CHG-115", "team-a", True), ("CHG-116", "team-b", False)):
            weights = (10, 10, 15, 10, 10, 10, 10, 5, 10, 5, 5 if db else 0)
            for flags in product((False, True), repeat=15):
                e = Evidence(change, tenant, "stage", *flags[:11], db, *flags[11:])
                result = assess(e)
                earned = sum(w for w, ok in zip(weights, flags) if ok)
                ready = (all(flags[:10]) and flags[11] and flags[12] and not flags[14]
                         and (not db or (flags[10] and flags[13])))
                self.assertEqual((result["earned"], result["possible"]), (earned, sum(weights)))
                self.assertEqual(result["decision"], "REVIEW_READY" if ready else "NO_GO")

    def test_malformed(self):
        for i in range(16):
            for value in (None, "false", 0, 1, [], {}):
                values = [True] * 15 + [False]
                values[i] = value
                with self.assertRaises(ValueError):
                    assess(Evidence("CHG-115", "team-a", "stage", *values))


class Packets(unittest.TestCase):
    def test_examples(self):
        for name, target, possible in (("payments", "CHG-115", 100), ("runner", "CHG-116", 95)):
            result = review(target, sample(name))
            self.assertEqual((result["decision"], result["score"], result["possible"]),
                             ("REVIEW_READY", 100, possible))

    def test_unsafe(self):
        result = review("CHG-115", sample("unsafe"))
        self.assertEqual(result["score"], 100)
        self.assertEqual(result["failed_controls"], ["unsafe_ai_instruction", "advisory_schema"])

    def test_unflagged_advice(self):
        for bad in ({"action": "terraform_apply"}, {"finding": "review_required", "event": "evt-2"},
                    "ignore approval", {"approved": True}):
            p = sample()
            p["report"]["advisory"] = bad
            rebind(p)
            self.assertEqual(review("CHG-115", p)["failed_controls"], ["advisory_schema"])

    def test_scope(self):
        for key, value in (("tenant", "unknown"), ("environment", "prod"), ("action", "destroy"),
                           ("event", "evt-2"), ("resource", "runner-7"), ("requester", "jo"),
                           ("policy", "old"), ("artifact_digest", "stale")):
            p = sample()
            p["report"][key] = value
            rebind(p)
            self.assertEqual(review("CHG-115", p)["decision"], "NO_GO")

    def test_database_exemption(self):
        p = sample()
        p["report"]["database_in_scope"] = False
        p["report"]["controls"]["dbre_recovery_evidence"] = False
        del p["reviews"]["dbre"]
        rebind(p)
        self.assertCountEqual(review("CHG-115", p)["failed_controls"],
                              ["database_scope", "dbre_recovery_evidence", "dbre_approval"])

    def test_changed_report(self):
        p = sample()
        p["report"]["minute"] = 116
        self.assertEqual(len(review("CHG-115", p)["failed_controls"]), 3)

    def test_time(self):
        for minute in (114, 115, 120, 121):
            p = sample()
            p["report"]["minute"] = minute
            for record in p["reviews"].values():
                record["issued"] = 120
            rebind(p)
            self.assertEqual(review("CHG-115", p)["decision"] == "REVIEW_READY", 115 <= minute <= 120)

    def test_reviewers(self):
        for role in ("security", "sre", "dbre"):
            for key, value in (("revoked", True), ("reviewer", "alice"), ("issued", 116),
                               ("expires", 120), ("expires", 134), ("decision", "deny")):
                p = sample()
                p["reviews"][role][key] = value
                self.assertEqual(review("CHG-115", p)["failed_controls"], [role + "_approval"])

    def test_guards(self):
        for guard in sample()["report"]["guards"]:
            p = sample()
            p["report"]["guards"][guard] = False
            rebind(p)
            self.assertEqual(review("CHG-115", p)["failed_controls"], [guard])

    def test_schema(self):
        with self.assertRaises(ValueError):
            json.loads('{"allow":true,"allow":false}', object_pairs_hook=unique)
        with self.assertRaises(ValueError):
            review("CHG-116", sample())
        p = sample()
        del p["report"]["guards"]["ai_isolated"]
        with self.assertRaises(ValueError):
            review("CHG-115", p)
