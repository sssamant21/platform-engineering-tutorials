import copy, itertools, subprocess, sys, tempfile, unittest
from pathlib import Path
from ledger_gate import ROOT, POLICY, read, validate
from allocate import allocate, distribute, split_capacity
from reconcile import audit, reconcile
from chargeback_gate import classify, decide
from showback import statement


class CloseTests(unittest.TestCase):
    def setUp(self):
        self.doc = read(ROOT / "safe.json")
        self.rows = self.doc["records"]
        self.result = allocate(self.doc, POLICY)[1]
        self.change = read(ROOT / "charge-safe.json")
        self.review = read(ROOT / "review.json")

    def decision(self):
        return decide(self.change, self.doc, POLICY, self.result, self.review)

    def test_close(self):
        self.assertEqual(self.decision(), "READY_FOR_REVIEW")

    def test_move_cent(self):
        for ledger in [
            self.result["ledger_cents"],
            self.result["entries"]["shared-k8s"],
        ]:
            ledger["payments"] -= 1
            ledger["analytics"] += 1
        self.assertEqual(reconcile(self.result), [])
        self.assertEqual(self.decision(), "QUARANTINE")

    def test_omission(self):
        self.rows.pop()
        self.assertTrue(allocate(self.doc, POLICY)[0])
        self.assertEqual(self.decision(), "QUARANTINE")

    def test_mixed_provider(self):
        self.rows[0]["provider"] = "azure"
        self.assertEqual(self.decision(), "QUARANTINE")

    def test_swapped_weights(self):
        self.rows[1]["weights"].update(payments=1, analytics=2)
        self.assertEqual(self.decision(), "QUARANTINE")

    def test_renamed_center(self):
        self.rows[0]["tags"]["cost_center"] = "__unallocated__"
        self.assertEqual(self.decision(), "QUARANTINE")

    def test_duplicate_pool(self):
        self.rows[2] = copy.deepcopy(self.rows[1])
        self.rows[2]["line_id"] = "unknown"
        self.assertEqual(self.decision(), "QUARANTINE")

    def test_replay(self):
        for rows in itertools.permutations(self.rows):
            doc = dict(self.doc, records=list(rows))
            self.assertEqual(allocate(doc, POLICY), ([], self.result))

    def test_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "source"
            self.assertTrue(validate(self.doc, POLICY, source=p))
            p.write_bytes((ROOT / "source.json").read_bytes() + b" ")
            self.assertTrue(validate(self.doc, POLICY, source=p))

    def test_wrong_age(self):
        self.doc["export_age_hours"] = 1
        self.assertTrue(validate(self.doc, POLICY))

    def test_wrong_approval(self):
        for key in [
            "source_digest",
            "month",
            "currency",
            "basis",
            "export_id",
            "policy_version",
            "account",
            "environment",
        ]:
            old = self.review[key]
            self.review[key] = "different"
            self.assertEqual(self.decision(), "QUARANTINE")
            self.review[key] = old

    def test_wrong_amount(self):
        self.review["authorized_team_cents"]["analytics"] += 1
        self.assertEqual(self.decision(), "QUARANTINE")

    def test_unresolved(self):
        self.review["residual_action"] = "spread"
        self.assertEqual(self.decision(), "HOLD")

    def test_retained_amount(self):
        self.review["retained_cents"] = 0
        self.assertEqual(self.decision(), "QUARANTINE")

    def test_open_dispute(self):
        self.review["dispute_open"] = True
        self.assertEqual(self.decision(), "HOLD")

    def test_self_approval(self):
        self.review["finance_reviewer"] = self.review["preparer"]
        self.assertEqual(self.decision(), "HOLD")

    def test_missing_finance(self):
        self.change["finance_approved"] = False
        self.assertEqual(self.decision(), "HOLD")

    def test_statement(self):
        a = statement("analytics-reader", "analytics", self.doc, POLICY, self.result)
        self.assertEqual(a["lines"], [dict(line_id="shared-k8s", cents=334)])
        self.assertEqual(a["total_cents"], 334)
        self.assertNotIn("payments", str(a))

    def test_unauthorized(self):
        for user, team in [
            ("analytics-reader", "payments"),
            ("payments-reader", "analytics"),
            ("guest", "analytics"),
            ("guest", None),
            ("analytics-reader", "__unallocated__"),
        ]:
            with self.assertRaises(PermissionError):
                statement(user, team, self.doc, POLICY, self.result)

    def test_tampered_statement(self):
        self.result["entries"]["compute-a"]["payments"] = 0
        with self.assertRaises(ValueError):
            statement("payments-reader", "payments", self.doc, POLICY, self.result)

    def test_rounding(self):
        for n, a, b, c in itertools.product(
            range(101), range(1, 6), range(1, 6), range(1, 6)
        ):
            w = dict(a=a, b=b, c=c)
            result = distribute(n, w)
            self.assertEqual(sum(result.values()), n)
            self.assertEqual(result, distribute(n, dict(reversed(list(w.items())))))
            for k, v in result.items():
                self.assertLess(abs(v * sum(w.values()) - w[k] * n), sum(w.values()))

    def test_idle(self):
        for idle in range(1002):
            ledger = split_capacity(1001, idle, dict(payments=2, analytics=1))
            self.assertEqual(sum(ledger.values()), 1001)
            self.assertEqual(ledger["__idle__"], idle)

    def test_bad_idle(self):
        for idle in [True, -1, 1002, 1.5]:
            with self.assertRaises(ValueError):
                split_capacity(1001, idle, dict(a=1))

    def test_bad_recipient(self):
        for name in [
            "__unallocated__",
            "__idle__",
            "Pay",
            " payments",
            "unallocated",
            "idle",
        ]:
            with self.assertRaises(ValueError):
                distribute(100, {name: 1})

    def test_schema(self):
        for changes in [
            dict(schema_version=True),
            dict(extra=True),
            dict(export_age_hours=3.0),
        ]:
            self.assertTrue(validate(dict(self.doc, **changes), POLICY))

    def test_policy(self):
        for changes in [
            dict(schema_version=True),
            dict(extra=True),
            dict(require_unique_lines=1),
        ]:
            self.assertTrue(validate(self.doc, dict(POLICY, **changes)))

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad"
            for raw in ['{"a":1,"a":2}', "NaN", "Infinity", "secret-marker"]:
                p.write_text(raw)
                out = subprocess.run(
                    [sys.executable, "ledger_gate.py", p, "policy.json"],
                    cwd=ROOT.parent,
                    capture_output=True,
                )
                self.assertEqual(out.returncode, 2)
                self.assertNotIn(b"secret-marker", out.stdout + out.stderr)

    def test_matrix(self):
        for env, risk, bits in itertools.product(
            ["dev", "staging", "production"],
            ["low", "medium", "high", "critical"],
            itertools.product([True, False], repeat=10),
        ):
            approved, finance, source, balanced, isolated, slo, rpo, rto, delete, db = (
                bits
            )
            c = dict(
                environment=env,
                risk=risk,
                approved=approved,
                finance_approved=finance,
                source_complete=source,
                ledger_reconciled=balanced,
                tenant_isolated=isolated,
                slo_healthy=slo,
                rpo_healthy=rpo,
                rto_healthy=rto,
                destructive=delete,
                database=db,
            )
            expected = "QUARANTINE"
            if (
                risk in ["low", "medium"]
                and all([source, balanced, isolated, rpo, rto])
                and not (delete or db)
            ):
                expected = (
                    "READY_FOR_REVIEW"
                    if env != "production"
                    and risk == "low"
                    and approved
                    and finance
                    and slo
                    else "HOLD"
                )
            self.assertEqual(classify(c), expected)
