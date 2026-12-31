import itertools, unittest, tempfile, sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from pathlib import Path
from unittest.mock import patch
from dataclasses import replace
from failover_gate import FailoverEvidence, decide
from rehearsal import review, read, inspect, utc, FLAGS
from authority import initialize, write, transition, ledger, demonstrate

ROOT = Path(__file__).parent / "fixtures"


class Evidence(unittest.TestCase):
    def setUp(self):
        self.d = read(ROOT / "safe.json")
        self.e = FailoverEvidence(**self.d["gate"])
        self.t = self.d["timeline"]
        self.f = self.d["fence_receipt"]

    def deny(self, reason=None):
        with patch("rehearsal.demonstrate") as demo:
            r = review(self.d)
            self.assertEqual(r["decision"], "BLOCK")
            demo.assert_not_called()
            if reason:
                self.assertIn(reason, r["failed"])

    def test_valid(self):
        r = review(self.d)
        self.assertEqual(
            (r["decision"], r["gap_seconds"], r["recovery_seconds"]),
            ("REHEARSAL_READY", 10, 1500),
        )
        self.assertEqual(
            r["ledger"],
            [("order-1", "east", 1), ("order-2", "west", 2), ("order-3", "east", 3)],
        )

    def test_unreachable(self):
        self.d = read(ROOT / "unsafe.json")
        self.deny("fencing")

    def test_types(self):
        for k, v in vars(self.e).items():
            if type(v) is bool:
                for x in [1, "false", "true", None]:
                    self.assertEqual(
                        decide(replace(self.e, **{k: x}))["decision"], "BLOCK"
                    )

    def test_lag(self):
        for k in ["max_lag_seconds", "replica_lag_seconds"]:
            for x in [-1, True, 1.5, "1", None, float("inf")]:
                with self.assertRaises(ValueError):
                    decide(replace(self.e, **{k: x}))

    def test_gate_matrix(self):
        names = [k for k, v in vars(self.e).items() if type(v) is bool]
        for b in itertools.product([True, False], repeat=len(names)):
            for lag in [0, 15, 16]:
                r = decide(
                    replace(self.e, **dict(zip(names, b)), replica_lag_seconds=lag)
                )
                self.assertEqual(
                    r["decision"] == "REHEARSAL_READY", all(b) and lag <= 15
                )

    def test_policy(self):
        self.d["gate"]["max_lag_seconds"] = 999
        self.deny("lag_policy")

    def test_scope(self):
        for k, v in [
            ("source", "west"),
            ("target", "east"),
            ("environment", "production"),
            ("epoch", True),
            ("incident", "other"),
        ]:
            original = self.d["scope"][k]
            self.d["scope"][k] = v
            self.deny("scope")
            self.d["scope"][k] = original

    def test_approval(self):
        for k in self.d["approvals"]:
            old = self.d["approvals"][k]
            self.d["approvals"][k] = "requester"
            self.deny("approvals")
            self.d["approvals"][k] = old

    def test_mandatory(self):
        self.d["score"] = 100
        for bits in itertools.product([True, False], repeat=len(FLAGS)):
            self.d["controls"] = dict(zip(FLAGS, bits))
            self.assertEqual(
                inspect(self.d)["decision"] == "REHEARSAL_READY", all(bits)
            )

    def test_score(self):
        for v in (True, 89, 90, 100, 101, 95.0):
            self.d["score"] = v
            self.assertEqual(
                inspect(self.d)["decision"] == "REHEARSAL_READY", v in [90, 100]
            )

    def test_stale_lag(self):
        for stamp in ("12:09:49", "12:10:01"):
            self.d["lag_sampled"] = "2026-10-19T" + stamp + "Z"
            self.deny("stale_lag")

    def test_missing_lag(self):
        self.d["gate"]["replica_lag_seconds"] = None
        self.deny()

    def test_conflicting_reconcilers(self):
        self.d["controls"]["gitops_scoped"] = False
        self.deny("gitops_scoped")

    def test_weak_fence(self):
        for k, v in [
            ("incident", "other"),
            ("method", "DNS"),
            ("epoch", True),
            ("epoch", 0),
            ("observer", "ic-1"),
            ("result", "timeout"),
            ("observed_at", "2026-10-19T12:09:44Z"),
        ]:
            old = self.f[k]
            self.f[k] = v
            self.deny("fence_receipt")
            self.f[k] = old

    def test_stale(self):
        self.t["promoted"] = "2026-10-19T12:10:15Z"
        self.d["lag_sampled"] = "2026-10-19T12:10:10Z"
        self.assertFalse(inspect(self.d)["failed"])
        self.t["promoted"] = "2026-10-19T12:10:15.000001Z"
        self.deny("fence_window")

    def test_early(self):
        self.t["promoted"] = self.t["observed"]
        self.deny("fence_window")

    def test_route(self):
        self.t["routed"] = self.t["fenced"]
        self.deny()

    def test_marker(self):
        self.d["marker"] = "2026-10-19T11:59:30Z"
        self.assertFalse(inspect(self.d)["failed"])
        self.d["marker"] = "2026-10-19T11:59:29.999999Z"
        self.deny("rpo")

    def test_future_marker(self):
        self.d["marker"] = self.t["detected"]
        self.deny()

    def test_rto(self):
        self.t["validated"] = "2026-10-19T13:00:00Z"
        self.assertFalse(inspect(self.d)["failed"])
        self.t["validated"] = "2026-10-19T13:00:00.000001Z"
        self.deny("rto")

    def test_schema(self):
        for k in self.d:
            self.assertEqual(
                review({a: b for a, b in self.d.items() if a != k})["decision"], "BLOCK"
            )

    def test_clock(self):
        for v in (
            True,
            None,
            "2026-10-19T12:00:00",
            "2026-02-29T12:00:00Z",
            "2026-10-19T12:00:00.0000001Z",
        ):
            with self.assertRaises(ValueError):
                utc(v)

    def test_db_error(self):
        with patch("rehearsal.demonstrate", side_effect=sqlite3.OperationalError()):
            self.assertEqual(review(self.d)["decision"], "BLOCK")

    def test_json(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "input"
            for s in ["1.0", "Infinity", "NaN", '{"a":1,"a":2}']:
                p.write_text(s)
                with self.assertRaises(ValueError):
                    read(p)


class Authority(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "local.db"
        initialize(self.path)

    def race(self, fn):
        barrier = Barrier(8)

        def task(i):
            barrier.wait(timeout=10)
            return fn(i)

        with ThreadPoolExecutor(max_workers=8) as pool:
            return list(pool.map(task, range(8)))

    def test_simultaneous(self):
        for epoch in range(1, 5):
            old, new = ("east", "west") if epoch % 2 else ("west", "east")
            self.assertEqual(
                sum(self.race(lambda i: transition(self.path, old, epoch, "fence"))), 1
            )
            self.assertEqual(
                sum(
                    self.race(
                        lambda i: transition(self.path, new, epoch + 1, "promote")
                    )
                ),
                1,
            )
            results = self.race(
                lambda i: write(
                    self.path,
                    new if i % 2 else old,
                    epoch + 1 if i % 2 else epoch,
                    str((epoch, i)),
                )
            )
            self.assertEqual(results, [False, True] * 4)
        self.assertEqual(len(ledger(self.path)), 16)

    def test_retry(self):
        self.assertEqual(
            sum(self.race(lambda i: write(self.path, "east", 1, "same-order"))), 1
        )
        self.assertEqual(len(ledger(self.path)), 1)

    def test_no_shortcut(self):
        for epoch in (1, 2, 3):
            self.assertFalse(transition(self.path, "west", epoch, "promote"))

    def test_wrong_target(self):
        self.assertTrue(transition(self.path, "east", 1, "fence"))
        self.assertFalse(transition(self.path, "east", 2, "promote"))
        self.assertFalse(transition(self.path, "west", 3, "promote"))

    def test_no_writer(self):
        self.assertTrue(transition(self.path, "east", 1, "fence"))
        for region, epoch in itertools.product(["east", "west", "none"], [1, 2, 3]):
            self.assertFalse(write(self.path, region, epoch, "order"))

    def test_old_token(self):
        for epoch, old, new in [(1, "east", "west"), (2, "west", "east")]:
            self.assertTrue(transition(self.path, old, epoch, "fence"))
            self.assertTrue(transition(self.path, new, epoch + 1, "promote"))
        self.assertFalse(write(self.path, "east", 1, "delayed"))
        self.assertTrue(write(self.path, "east", 3, "fresh"))

    def test_last_representable_handoff(self):
        last = 2**63 - 1
        db = sqlite3.connect(self.path)
        try:
            with db:
                db.execute("UPDATE authority SET epoch=?", (last - 1,))
        finally:
            db.close()
        self.assertTrue(transition(self.path, "east", last - 1, "fence"))
        self.assertTrue(transition(self.path, "west", last, "promote"))
        self.assertFalse(write(self.path, "east", last - 1, "stale"))
        self.assertTrue(write(self.path, "west", last, "final"))
        self.assertFalse(transition(self.path, "west", last, "fence"))

    def test_invalid_epoch(self):
        for x in [0, True, 1.0, "1", None, 2**64]:
            self.assertFalse(transition(self.path, "east", x, "fence"))
            self.assertFalse(write(self.path, "east", x, "wrong"))

    def test_client_retry(self):
        self.assertTrue(write(self.path, "east", 1, "order"))
        transition(self.path, "east", 1, "fence")
        transition(self.path, "west", 2, "promote")
        self.assertFalse(write(self.path, "west", 2, "order"))
        self.assertEqual(len(ledger(self.path)), 1)
