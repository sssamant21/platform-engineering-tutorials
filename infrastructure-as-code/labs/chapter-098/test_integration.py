from datetime import date, datetime, timedelta, timezone
from calendar import monthrange
from fractions import Fraction
from pathlib import Path
import unittest, itertools, subprocess, sys, tempfile
from billing_gate import ROOT, read, POLICY, validate, amount, money
from forecast import project
from anomaly import classify as anomaly
from budget_gate import evaluate, classify
from automation_gate import decide
from backtest import history, run, score, predict
from review import review, export_id


class Integration(unittest.TestCase):
    def setUp(self):
        self.doc, self.plan, self.change, self.receipt = [
            read(ROOT / (n + ".json"))
            for n in ["safe", "budget", "change-safe", "receipt"]
        ]
        self.days = self.doc["days"]

    def result(self):
        return review(self.doc, POLICY, self.plan, self.change, self.receipt)

    def test_revised_export_same_alert(self):
        self.days[-1]["cost_usd"] = "161"
        self.assertEqual(self.result()["projected"], "BREACH")
        self.assertEqual(self.result()["decision"], "QUARANTINE")

    def test_short_receipt_clock(self):
        self.receipt["received_at"] = "2026-10-08T3:53:00Z"
        self.assertEqual(self.result()["decision"], "QUARANTINE")

    def test_subcent_bias(self):
        self.assertEqual(score([(Fraction(1), Fraction(999, 1000))])["bias_usd"], "0.00")

    def test_month(self):
        r = self.result()
        self.assertEqual(
            (r["actual"], r["projected"], r["decision"]), ("OK", "BREACH", "HOLD")
        )
        self.assertEqual(r["projection"]["projected_total_usd"], "4030.00")

    def test_higher_severity(self):
        for row in self.days:
            row["cost_usd"] = "500"
        self.receipt["export_id"] = export_id(self.doc)
        self.assertEqual(self.result()["actual"], "WATCH")
        self.assertEqual(self.result()["decision"], "HOLD")
        self.receipt.update(signal="actual", state="WATCH")
        self.assertEqual(self.result()["decision"], "QUARANTINE")

    def test_horizon(self):
        self.assertTrue(project(self.doc, POLICY, 25)[0])
        self.assertFalse(project(self.doc, POLICY, 10)[1]["full_month"])

    def test_calendar(self):
        for year, month in itertools.product([2024, 2025], range(1, 13)):
            for n in range(7, monthrange(year, month)[1] + 1):
                now = datetime(year, month, n, 4, tzinfo=timezone.utc) + timedelta(
                    days=1
                )
                rows = [
                    dict(
                        self.days[0],
                        day=date(year, month, i).isoformat(),
                        source_id=f"CUR-098-{i}",
                    )
                    for i in range(1, n + 1)
                ]
                doc = dict(
                    self.doc, days=rows, exported_at=now.strftime("%Y-%m-%dT02:00:00Z")
                )
                errors, p = project(doc, POLICY, now=now)
                self.assertFalse(errors)
                self.assertEqual(p["days_projected"], monthrange(year, month)[1] - n)

    def test_partial(self):
        self.days[-1]["complete"] = False
        self.assertEqual(self.result()["decision"], "QUARANTINE")

    def test_reused_id(self):
        self.days[2]["source_id"] = self.days[1]["source_id"]
        self.assertTrue(validate(self.doc, POLICY))

    def test_wrong_cycle(self):
        for row in self.days:
            row["day"] = row["day"].replace("10-", "09-")
        self.assertTrue(validate(self.doc, POLICY))

    def test_bad_timestamp(self):
        for stamp in ["2026-10-08T05:00:00Z", "2026-10-07T23:00:00Z", "bad", None]:
            self.doc["exported_at"] = stamp
            self.assertTrue(validate(self.doc, POLICY))

    def test_false_age(self):
        self.doc["export_age_hours"] = 0
        self.assertTrue(validate(self.doc, POLICY))

    def test_thresholds(self):
        cases = [
            ("49.99", "OK"),
            ("50", "NOTICE"),
            ("79.99", "NOTICE"),
            ("80", "WATCH"),
            ("99.99", "WATCH"),
            ("100", "BREACH"),
            ("110", "BREACH"),
        ]
        for (a, x), (b, y) in itertools.product(cases, repeat=2):
            r = evaluate(a, b, 100)
            self.assertEqual((r["actual"], r["projected"]), (x, y))

    def test_precision(self):
        for value in ["1e900", "1.0000001", "NaN", "Infinity", True, 10**500]:
            self.assertEqual(classify(value, 20, 100), "UNKNOWN")
            self.assertEqual(anomaly(value, 20), "UNKNOWN")
        self.assertEqual(money(Fraction(1, 200)), "0.01")

    def test_unrounded(self):
        for r in self.days:
            r["cost_usd"] = "129.0322"
        result = self.result()
        self.assertEqual(result["projection"]["projected_total_usd"], "4000.00")
        self.assertEqual(result["projected"], "WATCH")

    def test_anomaly_boundary(self):
        self.assertEqual(anomaly(60, 40), "REVIEW")
        self.assertEqual(anomaly("59.99", 39.99), "REVIEW")
        self.assertEqual(anomaly("59.98", 39.99), "OK")
        self.assertEqual(anomaly(120, 100), "OK")

    def test_non_anomaly_budget(self):
        self.assertEqual(self.result()["anomaly"], "OK")

    def test_historical_baseline(self):
        self.days[-1]["cost_usd"] = "200"
        self.assertEqual(self.result()["baseline_usd"], "125.00")
        self.assertEqual(self.result()["anomaly"], "REVIEW")

    def test_zero_baseline(self):
        for row in self.days[:-1]:
            row["cost_usd"] = 0
        self.assertEqual(self.result()["decision"], "QUARANTINE")

    def test_receipt(self):
        for k in self.receipt:
            old = self.receipt[k]
            self.receipt[k] = "wrong"
            self.assertEqual(self.result()["decision"], "QUARANTINE")
            self.receipt[k] = old

    def test_delivery_timing(self):
        for t, expected in [
            ("03:49:59", "QUARANTINE"),
            ("03:55:00", "HOLD"),
            ("03:55:01", "QUARANTINE"),
        ]:
            self.receipt["received_at"] = "2026-10-08T" + t + "Z"
            self.assertEqual(self.result()["decision"], expected)

    def test_no_receipt(self):
        self.receipt = None
        self.assertEqual(self.result()["decision"], "QUARANTINE")

    def test_scope(self):
        for k in self.plan:
            old = self.plan[k]
            self.plan[k] = "other"
            self.assertEqual(self.result()["decision"], "QUARANTINE")
            self.plan[k] = old

    def test_no_mutation(self):
        self.change["database"] = True
        self.assertEqual(self.result()["decision"], "QUARANTINE")

    def test_unknown_key(self):
        self.change["override"] = True
        self.assertEqual(self.result()["decision"], "QUARANTINE")

    def test_history(self):
        results = run(history())
        self.assertEqual(results["weekday_repeat"]["n"], 71)
        self.assertEqual(results["month_end_after_day_7"]["n"], 3)
        self.assertEqual(results["mtd_mean"]["mae_usd"], "14.89")

    def test_gap(self):
        for series in [history()[:-1], history()[1:], history()[:35] + history()[36:]]:
            with self.assertRaises(ValueError):
                run(series)

    def test_zero_wape(self):
        self.assertIsNone(score([(Fraction(0), Fraction(1))])["wape_percent"])

    def test_held_out(self):
        rows = history()
        self.assertEqual(
            predict([amount(x[1]) for x in rows[:7]])["weekday_repeat"], rows[0][1]
        )
        modified = rows[:7] + [(rows[7][0], 10000)] + rows[8:]
        self.assertNotEqual(
            run(rows)["month_end_after_day_7"], run(modified)["month_end_after_day_7"]
        )

    def test_schema(self):
        for delta in [
            dict(extra=True),
            dict(schema_version=True),
            dict(export_age_hours=2.0),
        ]:
            self.assertTrue(validate(dict(self.doc, **delta), POLICY))

    def test_policy(self):
        for delta in [
            dict(extra=True),
            dict(schema_version=True),
            dict(thresholds=[50.0, 80, 100]),
        ]:
            self.assertTrue(validate(self.doc, dict(POLICY, **delta)))

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad"
            for raw in ['{"a":1,"a":2}', "NaN", "Infinity", "secret-marker"]:
                p.write_text(raw)
                out = subprocess.run(
                    [sys.executable, "billing_gate.py", p, "policy.json"],
                    cwd=ROOT.parent,
                    capture_output=True,
                )
                self.assertEqual(out.returncode, 2)
                self.assertNotIn(b"secret-marker", out.stdout + out.stderr)

    def test_matrix(self):
        for env, risk, flags in itertools.product(
            ["dev", "staging", "production"],
            ["low", "medium", "high", "critical"],
            itertools.product([True, False], repeat=10),
        ):
            delete, db, approved, finance, source, receipt, slo, rpo, rto, capacity = (
                flags
            )
            c = dict(
                environment=env,
                risk=risk,
                approved=approved,
                finance_approved=finance,
                source_complete=source,
                alert_delivered=receipt,
                slo_healthy=slo,
                rpo_healthy=rpo,
                rto_healthy=rto,
                destructive=delete,
                database=db,
                capacity_verified=capacity,
            )
            expected = "QUARANTINE"
            if (
                risk in ["low", "medium"]
                and all([source, receipt, rpo, rto, capacity])
                and not (delete or db)
            ):
                expected = (
                    "PROPOSAL_ONLY"
                    if env != "production"
                    and risk == "low"
                    and approved
                    and finance
                    and slo
                    else "HOLD"
                )
            self.assertEqual(decide(c), expected)
