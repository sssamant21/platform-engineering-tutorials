import copy, json, unittest
from pathlib import Path
from dr import assess

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/dr-safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/dr-unsafe.json").read_text())


class DRTests(unittest.TestCase):
    def bad(self, fn):
        e = copy.deepcopy(SAFE)
        fn(e)
        self.assertTrue(assess(e))

    def test_safe(self):
        self.assertEqual(assess(SAFE), [])

    def test_unsafe(self):
        self.assertTrue(assess(UNSAFE))

    def test_invalid(self):
        self.assertTrue(assess([]))

    def test_lag_exceeded(self):
        self.bad(lambda e: e.update(replica_lag_minutes=20))

    def test_duration_inconsistent(self):
        self.bad(lambda e: e.update(restore_duration_minutes=61))

    def test_backup_integrity(self):
        self.bad(lambda e: e.update(backup_integrity=False))

    def test_restore_drill_passed(self):
        self.bad(lambda e: e.update(restore_drill_passed=False))

    def test_fencing_verified(self):
        self.bad(lambda e: e.update(fencing_verified=False))

    def test_quorum_healthy(self):
        self.bad(lambda e: e.update(quorum_healthy=False))

    def test_dbre_approved(self):
        self.bad(lambda e: e.update(dbre_approved=False))

    def test_encryption_key_available(self):
        self.bad(lambda e: e.update(encryption_key_available=False))

    def test_invalid_rpo_minutes(self):
        self.bad(lambda e: e.update(rpo_minutes=-1))

    def test_invalid_rto_minutes(self):
        self.bad(lambda e: e.update(rto_minutes=-1))

    def test_invalid_replica_lag_minutes(self):
        self.bad(lambda e: e.update(replica_lag_minutes=-1))

    def test_invalid_restore_duration_minutes(self):
        self.bad(lambda e: e.update(restore_duration_minutes=-1))

    def test_nonfinite(self):
        from dr import TIMES

        for key in TIMES:
            for v in [True, float("nan"), float("inf"), None, "0"]:
                self.bad(lambda e: e.update({key: v}))

    def test_rpo_even_with_zero_lag(self):
        self.assertEqual(
            assess(dict(SAFE, replica_lag_minutes=0, last_verified_minute=44)),
            ["RPO exceeded"],
        )

    def test_rto_even_with_fast_restore(self):
        self.assertEqual(
            assess(dict(SAFE, restore_duration_minutes=1, service_restored_minute=121)),
            ["RTO exceeded"],
        )

    def test_at_limits(self):
        self.assertEqual(
            assess(
                dict(
                    SAFE,
                    last_verified_minute=45,
                    service_restored_minute=120,
                    replica_lag_minutes=5,
                )
            ),
            [],
        )

    def test_bad_order(self):
        self.bad(lambda e: e.update(last_verified_minute=62))
        self.bad(lambda e: e.update(service_restored_minute=55))

    def test_lax_objectives(self):
        self.bad(lambda e: e.update(rto_minutes=999))

    def test_consistency(self):
        self.bad(lambda e: e.update(consistency_verified=False))

    def test_service(self):
        self.bad(lambda e: e.pop("service_probes_passed"))

    def test_failed_restore_unpublished(self):
        import sqlite3, tempfile
        from contextlib import closing
        from restore_lab import checksum, restore

        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp).resolve() / "backup.db"
            target = src.with_name("target.db")
            with closing(sqlite3.connect(src)) as db:
                db.execute("create table ledger(id integer,amount integer)")
                db.commit()
            with self.assertRaises(ValueError):
                restore(src, target, checksum(src), [(1, 100)])
            self.assertFalse(target.exists())

    def test_dangling_destination(self):
        import sqlite3, tempfile
        from contextlib import closing
        from restore_lab import checksum, restore

        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp).resolve() / "backup.db"
            target = src.with_name("target.db")
            other = src.with_name("other.db")
            target.symlink_to(other)
            with closing(sqlite3.connect(src)) as db:
                db.execute("create table ledger(id integer,amount integer)")
                db.commit()
            with self.assertRaises(ValueError):
                restore(src, target, checksum(src), [])
            self.assertFalse(other.exists())

    def test_local_restore(self):
        from restore_lab import exercise

        self.assertEqual(exercise(), [3])

    def test_good_checksum_wrong_rows(self):
        import sqlite3, tempfile
        from contextlib import closing
        from restore_lab import checksum, restore

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve() / "copy.db"
            with closing(sqlite3.connect(path)) as db:
                db.execute("create table ledger(id integer,amount integer)")
                db.commit()
            with self.assertRaisesRegex(ValueError, "ledger mismatch"):
                restore(path, path.with_name("target.db"), checksum(path), [(1, 100)])


if __name__ == "__main__":
    unittest.main()
