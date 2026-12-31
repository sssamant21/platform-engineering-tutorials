import json, sqlite3, tempfile, unittest, subprocess, sys, itertools
from pathlib import Path
from contextlib import closing
from acceptance_gate import ROOT, read, validate, POLICY
from restore_lab import drill, verify
from remediation_assess import decide
from drift_assess import assess
from incident_assess import candidates

E = read(ROOT / "safe.json")


class Gate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.records = {
            n: read(ROOT / (n + ".json"))
            for n in [
                "drift",
                "rescan",
                "incident",
                "recovery",
                "observations",
                "change-safe",
            ]
        }
        self.o, self.c, self.r, self.i, self.a = [
            self.records[n]["data"]
            for n in ["observations", "change-safe", "recovery", "incident", "rescan"]
        ]

    def result(self, **changes):
        for k, v in self.records.items():
            (self.root / (k + ".json")).write_text(json.dumps(v))
        return validate(dict(E, **changes), POLICY, root=self.root)

    def test_summary(self):
        for k in [
            "inventory_age_minutes",
            "telemetry_age_minutes",
            "rpo_minutes",
            "rto_minutes",
            "error_budget_consumed_percent",
        ]:
            self.assertTrue(self.result(**{k: 0}))

    def test_mixed_run(self):
        for record in self.records.values():
            for k, v in list(record["subject"].items()):
                record["subject"][k] = "other"
                self.assertTrue(self.result())
                record["subject"][k] = v

    def test_absent(self):
        self.assertFalse(self.result())
        for name in self.records:
            (self.root / (name + ".json")).unlink()
            self.assertTrue(validate(E, POLICY, root=self.root))
            self.assertFalse(self.result())

    def test_inventory(self):
        self.a["complete"] = False
        self.assertTrue(self.result())

    def test_rescan(self):
        self.a["actual"]["db"]["class"] = "large"
        self.assertTrue(self.result())

    def test_baseline(self):
        for k in ["desired", "managed", "actual"]:
            self.a[k] = {}
        self.assertTrue(self.result())

    def test_nested_types(self):
        self.assertTrue(assess({"x": [True]}, {"x": [1]}, {"x": [1]})[1])

    def test_orphan(self):
        self.o["orphan_ids"] = ["rogue"]
        self.assertTrue(self.result())

    def test_cleanup(self):
        self.o["access_revoked"] = False
        self.assertTrue(self.result())

    def test_skipped_verification(self):
        self.r["events"].pop(4)
        self.assertTrue(self.result())

    def test_integrity(self):
        self.r["integrity_verified"] = False
        self.assertTrue(self.result())

    def test_slow_notification(self):
        self.r["events"][3]["timestamp"] = "2026-10-19T20:07:00Z"
        self.assertTrue(self.result())

    def test_wrong_receiver(self):
        self.r["receiver"] = "triage"
        self.assertTrue(self.result())

    def test_short_stability(self):
        self.r["events"][-1]["timestamp"] = "2026-10-19T20:39:00Z"
        self.assertTrue(self.result())

    def test_duplicate(self):
        self.i["changes"].append(self.i["changes"][0])
        self.assertTrue(self.result())

    def test_wrong_scope(self):
        self.i["changes"][0]["environment"] = "production"
        self.assertEqual(candidates(**self.i), ([], []))
        self.assertTrue(self.result())

    def test_onset(self):
        self.i["incident"]["onset"] = "2026-10-19T20:01:00Z"
        self.assertTrue(self.result())

    def test_exhausted(self):
        self.o["bad"] = 1000
        self.assertTrue(self.result(error_budget_consumed_percent=100))

    def test_fast_page(self):
        for k, v in zip(["5m", "30m", "1h", "6h", "3d"], [15, 75, 150, 150, 150]):
            self.o["windows"][k][1] = v
        self.assertIn("alert or insufficient data", self.result())

    def test_slow_page(self):
        self.o["bad"] = 400
        for k, v in zip(["30m", "1h", "6h", "3d"], [30, 35, 300, 300]):
            self.o["windows"][k][1] = v
        self.assertIn(
            "alert or insufficient data", self.result(error_budget_consumed_percent=40)
        )

    def test_ticket(self):
        self.o["bad"] = 300
        self.o["windows"]["6h"][1] = 50
        self.o["windows"]["3d"][1] = 250
        self.assertTrue(self.result(error_budget_consumed_percent=30))

    def test_sparse(self):
        self.o["windows"]["5m"] = [99, 0]
        self.assertTrue(self.result())

    def test_nested(self):
        self.o["windows"]["30m"][1] = 4
        self.assertTrue(self.result())

    def test_missing(self):
        self.o["windows"].pop("3d")
        self.assertTrue(self.result())

    def test_incident(self):
        self.c["active_incident"] = True
        self.assertTrue(self.result())

    def test_matrix(self):
        for env, risk, bits in itertools.product(
            ["dev", "staging", "production"],
            ["low", "medium", "high", "critical"],
            itertools.product([True, False], repeat=8),
        ):
            destructive, db, fresh, complete, approved, healthy, active, preserved = (
                bits
            )
            x = dict(
                environment=env,
                risk=risk,
                destructive=destructive,
                database=db,
                telemetry_fresh=fresh,
                inventory_complete=complete,
                approved=approved,
                slo_healthy=healthy,
                active_incident=active,
                state_preserved=preserved,
            )
            expected = "QUARANTINE"
            if (
                risk in ["low", "medium"]
                and fresh
                and complete
                and preserved
                and not (destructive or db)
            ):
                expected = (
                    "PROPOSAL_ONLY"
                    if env != "production"
                    and risk == "low"
                    and approved
                    and healthy
                    and not active
                    else "HOLD"
                )
            self.assertEqual(decide(x), expected)

    def test_schema(self):
        for delta in [
            dict(extra=True),
            dict(schema_version=True),
            dict(missing_evidence=0.0),
        ]:
            self.assertTrue(self.result(**delta))

    def test_policy(self):
        for delta in [
            dict(extra=True),
            dict(schema_version=True),
            dict(max_missing_evidence=False),
        ]:
            self.assertTrue(validate(E, dict(POLICY, **delta)))

    def test_restore(self):
        self.assertEqual(drill(), ([(1, 100), (2, 250)], [3]))

    def test_same_total_wrong_rows(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE payments(id,cents)")
            db.executemany("INSERT INTO payments VALUES(?,?)", [(1, 101), (2, 249)])
            with self.assertRaises(ValueError):
                verify(db)

    def test_json(self):
        p = self.root / "bad"
        for raw in ['{"a":1,"a":2}', "NaN", "Infinity", "secret-marker"]:
            p.write_text(raw)
            r = subprocess.run(
                [sys.executable, "acceptance_gate.py", p, "policy.json"],
                cwd=ROOT.parent,
                capture_output=True,
            )
            self.assertEqual(r.returncode, 2)
            self.assertNotIn(b"secret-marker", r.stdout + r.stderr)
