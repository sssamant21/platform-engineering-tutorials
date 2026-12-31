import copy
import json
import unittest
from pathlib import Path
from state_dr_policy import validate
from snapshot_manifest import inspect

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "sample-dr-safe.json").read_text(encoding="utf-8"))
UNSAFE = json.loads((ROOT / "sample-dr-unsafe.json").read_text(encoding="utf-8"))
STATE = (ROOT / "sample-state.json").read_bytes()
POLICY = json.loads((ROOT / "dr-policy.json").read_text(encoding="utf-8"))

class StateDRPolicyTests(unittest.TestCase):
    def test_wrong_ticket(self):
        self.bad(lambda m: m.update(change_ticket="CHG-DEMO-OTHER"))

    def test_serial_overflow(self):
        from snapshot_manifest import parse
        with self.assertRaises(ValueError):
            parse(json.dumps(dict(json.loads(STATE), serial=2**64)).encode())

    def bad(self, fn):
        m = copy.deepcopy(SAFE); fn(m); self.assertTrue(validate(m, STATE, POLICY))
    def test_safe(self): self.assertEqual(validate(SAFE, STATE, POLICY), [])
    def test_unsafe(self): self.assertTrue(validate(UNSAFE, STATE, POLICY))
    def test_no_ticket(self): self.bad(lambda m: m.update(change_ticket=""))
    def test_bad_environment(self): self.bad(lambda m: m.update(environment="production"))
    def test_same_backend(self): self.bad(lambda m: m.update(destination_backend=m["source_backend"]))
    def test_missing_source(self): self.bad(lambda m: m.update(source_backend=""))
    def test_missing_snapshot(self): self.bad(lambda m: m.update(snapshot_id=""))
    def test_bad_sha(self): self.bad(lambda m: m.update(snapshot_sha256="bad"))
    def test_wrong_lineage(self): self.bad(lambda m: m.update(snapshot_lineage="wrong"))
    def test_wrong_serial(self): self.bad(lambda m: m.update(snapshot_serial=8))
    def test_negative_serial(self): self.bad(lambda m: m.update(snapshot_serial=-1))
    def test_low_retention(self): self.bad(lambda m: m.update(retention_days=1))
    def test_bad_rpo(self): self.bad(lambda m: m.update(rpo_minutes=61))
    def test_bad_rto(self): self.bad(lambda m: m.update(rto_minutes=241))
    def test_zero_rpo(self): self.bad(lambda m: m.update(rpo_minutes=0))
    def test_encryption_off(self): self.bad(lambda m: m["controls"].update(encrypted=False))
    def test_versioning_off(self): self.bad(lambda m: m["controls"].update(versioned=False))
    def test_lock_off(self): self.bad(lambda m: m["controls"].update(lock_verified=False))
    def test_freeze_off(self): self.bad(lambda m: m["controls"].update(writers_frozen=False))
    def test_restore_off(self): self.bad(lambda m: m["controls"].update(restore_tested=False))
    def test_integrity_off(self): self.bad(lambda m: m["controls"].update(integrity_verified=False))
    def test_missing_controls(self): self.bad(lambda m: m.pop("controls"))
    def test_bad_schema(self): self.assertTrue(validate([], STATE, POLICY))
    def test_bad_state_version(self):
        self.assertTrue(validate(SAFE, STATE.replace(b'"version": 4', b'"version": 5'), POLICY))
    def test_bad_policy(self):
        p = copy.deepcopy(POLICY); p["require_prod_ticket"] = False; self.assertTrue(validate(SAFE, STATE, p))
    def test_snapshot_metadata(self):
        m = inspect(ROOT / "sample-state.json"); self.assertEqual(m["serial"], 7); self.assertEqual(m["resource_count"], 2)
    def test_snapshot_digest_length(self): self.assertEqual(len(inspect(ROOT / "sample-state.json")["sha256"]), 64)


    def test_actual_digest(self):
        self.assertEqual(inspect(ROOT / "sample-state.json")["sha256"], SAFE["snapshot_sha256"])

    def test_bytes_changed(self):
        for raw in (STATE + b" ", STATE.replace(b"demo-db", b"demo-xx")):
            self.assertIn("snapshot checksum mismatch", validate(SAFE, raw, POLICY))

    def test_wrong_digest(self):
        self.bad(lambda m: m.update(snapshot_sha256="a" * 64))

    def test_older_rehashed_pair(self):
        import hashlib
        raw = STATE.replace(b'"serial": 7', b'"serial": 6')
        m = dict(SAFE, snapshot_serial=6, snapshot_sha256=hashlib.sha256(raw).hexdigest())
        self.assertEqual(len(validate(m, raw, POLICY)), 1)

    def test_different_history(self):
        import hashlib
        raw = STATE.replace(b"5db6c8c3", b"5db6c8c4")
        m = dict(SAFE, snapshot_lineage=json.loads(raw)["lineage"],
                 snapshot_sha256=hashlib.sha256(raw).hexdigest())
        self.assertTrue(validate(m, raw, POLICY))

    def test_lineage_without_uuid_variant(self):
        from snapshot_manifest import parse
        self.assertTrue(parse(STATE.replace(b"4a61-9b0d", b"0a61-1b0d")))

    def test_redirect(self):
        self.bad(lambda m: m.update(destination_backend="s3://other/key"))

    def test_environment_switch(self):
        self.bad(lambda m: m.update(environment="dev", change_ticket=""))

    def test_missing_anchor(self):
        self.assertTrue(validate(SAFE, STATE, dict(POLICY, approved=None)))

    def test_incomplete_policy(self):
        self.assertTrue(validate(SAFE, STATE, dict(POLICY, required_controls=["encrypted"])))

    def test_duplicate(self):
        self.assertTrue(validate(SAFE, b'{"version":4,' + STATE[1:], POLICY))

    def test_bad_metadata(self):
        from snapshot_manifest import parse
        for key, value in (("serial", True), ("serial", -1), ("lineage", {}),
                           ("terraform_version", "secret"), ("resources", [1])):
            with self.assertRaises(ValueError):
                parse(json.dumps(dict(json.loads(STATE), **{key: value})).encode())

    def test_boolean_limit(self):
        self.bad(lambda m: m.update(rpo_minutes=True))

    def test_limits(self):
        self.assertEqual(validate(dict(SAFE, retention_days=30, rpo_minutes=60,
                                       rto_minutes=240), STATE, POLICY), [])


if __name__ == "__main__":
    unittest.main()
