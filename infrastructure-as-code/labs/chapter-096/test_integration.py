import itertools, json, sys, subprocess, tempfile, unittest
from decimal import Decimal, ROUND_HALF_EVEN
from pathlib import Path
from billing_gate import read, ROOT, POLICY, verify, validate, micros
from allocate import allocate, split_shared
from bridge import reconcile
from anomaly import classify
from optimization import decide


class BillingTests(unittest.TestCase):
    def setUp(self):
        self.doc = read(ROOT / "safe.json")
        self.rows = self.doc["records"]
        self.inv = read(ROOT / "invoice.json")

    def test_missing_provider(self):
        self.rows.pop()
        self.assertTrue(validate(self.doc, POLICY))

    def test_reorder(self):
        self.rows.reverse()
        self.assertEqual(verify(self.doc, POLICY), [])

    def test_altered_amount(self):
        self.rows[0]["cost_usd"] = "12.41"
        self.assertTrue(allocate(self.doc, POLICY)[0])

    def test_export(self):
        self.rows[0]["export_id"] = "EXPORT-OTHER"
        self.assertTrue(validate(self.doc, POLICY))

    def test_digest(self):
        self.rows[0]["source_digest"] = "sha256:" + "b" * 64
        self.assertTrue(validate(self.doc, POLICY))

    def test_source_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "other"
            self.assertTrue(verify(self.doc, POLICY, p))
            p.write_bytes((ROOT / "source.json").read_bytes() + b" ")
            self.assertTrue(verify(self.doc, POLICY, p))

    def test_clock(self):
        self.doc["export_age_hours"] = 1
        self.assertTrue(verify(self.doc, POLICY))

    def test_unknown_center(self):
        self.rows[1]["tags"]["cost_center"] = "ghost"
        self.assertTrue(allocate(self.doc, POLICY)[0])
        e, out = allocate(self.doc, POLICY, diagnostic=True)
        self.assertFalse(e)
        self.assertEqual(out["unallocated_usd"], "4.10")
        self.assertTrue(out["diagnostic_only"])

    def test_missing_tags(self):
        self.rows[0].pop("tags")
        self.assertEqual(
            allocate(self.doc, POLICY, diagnostic=True)[1]["unallocated_micros"],
            12400000,
        )

    def test_subcent_unknown(self):
        self.rows[0].update(cost_usd="0.000001", tags={})
        self.assertEqual(
            allocate(self.doc, POLICY, diagnostic=True)[1]["unallocated_micros"], 1
        )

    def test_precision(self):
        for bad in [
            True,
            1.5,
            "1e1000",
            "0.0000001",
            "1.",
            "-3",
            "NaN",
            "Infinity",
            "1_000",
            10**12,
        ]:
            with self.assertRaises(ValueError):
                micros(bad)

    def test_half_cent(self):
        for r in self.rows:
            r["cost_usd"] = "0.005"
        result = allocate(self.doc, POLICY, diagnostic=True)[1]
        self.assertEqual(result["total_usd"], "0.02")
        self.assertEqual(result["by_cost_center"], {"data": "0.01", "platform": "0.01"})

    def test_rounding_matrix(self):
        for amounts in itertools.product(
            [
                "0",
                "0.000001",
                "0.0049",
                "0.005",
                "0.0051",
                "0.015",
                "1.23",
                "999999999999.999999",
            ],
            repeat=3,
        ):
            for row, value in zip(self.rows, amounts):
                row["cost_usd"] = value
            r = allocate(self.doc, POLICY, diagnostic=True)[1]
            expected = sum(map(Decimal, amounts)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_EVEN
            )
            self.assertEqual(Decimal(r["total_usd"]), expected)
            self.assertEqual(sum(map(Decimal, r["by_cost_center"].values())), expected)

    def test_shared(self):
        for cents in range(101):
            weights = {"platform": 2, "data": 1}
            x = split_shared(cents, weights)
            self.assertEqual(sum(x.values()), cents)
            self.assertEqual(
                x, split_shared(cents, dict(reversed(list(weights.items()))))
            )

    def test_tie(self):
        self.assertEqual(
            split_shared(1, {"platform": 1, "data": 1}), {"data": 1, "platform": 0}
        )

    def test_bad_weights(self):
        for w in [{}, {"a": True}, {"x": 0}, {"y": -1}, {"z": 1.2}]:
            with self.assertRaises(ValueError):
                split_shared(25, w)

    def test_net(self):
        groups, total = reconcile(self.inv)
        self.assertEqual(total, 97500000)
        self.assertEqual(groups["credit"], -10000000)

    def test_duplicate_refund(self):
        self.inv["lines"].append(self.inv["lines"][3])
        self.inv["invoice_usd"] = "95.00"
        with self.assertRaises(ValueError):
            reconcile(self.inv)

    def test_signed_credit(self):
        self.inv["lines"][2]["magnitude_usd"] = "-10"
        with self.assertRaises(ValueError):
            reconcile(self.inv)

    def test_mixed_basis(self):
        with self.assertRaises(ValueError):
            reconcile(dict(self.inv, basis="amortized"))

    def test_tax_omitted(self):
        self.inv["lines"].pop()
        with self.assertRaises(ValueError):
            reconcile(self.inv)

    def test_invoice_variance(self):
        with self.assertRaises(ValueError):
            reconcile(dict(self.inv, invoice_usd="97.500001"))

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
            dict(max_unallocated_percent=False),
        ]:
            self.assertTrue(validate(self.doc, dict(POLICY, **delta)))

    def test_json(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bad"
            for raw in ['{"a":1,"a":2}', "NaN", "Infinity", "secret-marker"]:
                p.write_text(raw)
                r = subprocess.run(
                    [sys.executable, "billing_gate.py", p, "policy.json"],
                    cwd=ROOT.parent,
                    capture_output=True,
                )
                self.assertEqual(r.returncode, 2)
                self.assertNotIn(b"secret-marker", r.stdout + r.stderr)

    def test_anomaly(self):
        self.assertEqual(classify(15.15, 10.10), "REVIEW")
        self.assertEqual(classify(10**500, 1), "UNKNOWN")

    def test_unknown_fields(self):
        self.assertEqual(
            decide(dict(read(ROOT / "change-safe.json"), extra=True)), "QUARANTINE"
        )

    def test_matrix(self):
        for env, risk, bits in itertools.product(
            ["dev", "staging", "production"],
            ["low", "medium", "high", "critical"],
            itertools.product([True, False], repeat=9),
        ):
            delete, db, slo, rpo, rto, approved, fresh, capacity, state = bits
            c = dict(
                environment=env,
                risk=risk,
                destructive=delete,
                database=db,
                slo_healthy=slo,
                rpo_healthy=rpo,
                rto_healthy=rto,
                approved=approved,
                billing_fresh=fresh,
                capacity_verified=capacity,
                state_preserved=state,
            )
            outcome = "QUARANTINE"
            if (
                risk in ["low", "medium"]
                and all([rpo, rto, fresh, capacity, state])
                and not (delete or db)
            ):
                outcome = (
                    "REVIEW_ONLY"
                    if env != "production" and risk == "low" and approved and slo
                    else "HOLD"
                )
            self.assertEqual(decide(c), outcome)
