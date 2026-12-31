import copy,json,unittest
from pathlib import Path
from acceptance_gate import validate as gate, check_snapshot
from snapshot_summary import decode, parse
import hashlib
ROOT=Path(__file__).parent
SAFE=json.loads((ROOT/"fixtures/acceptance-safe.json").read_text())
UNSAFE=json.loads((ROOT/"fixtures/acceptance-unsafe.json").read_text())
PLAN=json.loads((ROOT/"fixtures/plan-safe.json").read_text())
DESTRUCTIVE=json.loads((ROOT/"fixtures/plan-destructive.json").read_text())
POLICY=json.loads((ROOT/"policy/acceptance-policy.json").read_text())
RAW = (ROOT / "fixtures/state.json").read_bytes()


def validate(m, plan, policy):
    return gate(m, plan, policy, RAW)


class CapstoneTests(unittest.TestCase):
    def test_serial_overflow(self):
        with self.assertRaises(ValueError):
            parse(json.dumps(dict(parse(RAW), serial=2**64)).encode())

    def bad(self,fn):
        m=copy.deepcopy(SAFE);fn(m);self.assertTrue(validate(m,PLAN,POLICY))
    def bad_plan(self,fn):
        p=copy.deepcopy(PLAN);fn(p);self.assertTrue(validate(SAFE,p,POLICY))
    def test_safe(self): self.assertEqual(validate(SAFE,PLAN,POLICY),[])
    def test_unsafe(self): self.assertTrue(validate(UNSAFE,DESTRUCTIVE,POLICY))
    def test_destructive(self): self.assertTrue(validate(SAFE,DESTRUCTIVE,POLICY))
    def test_ticket(self): self.bad(lambda m:m.update(change_ticket=""))
    def test_environment(self): self.bad(lambda m:m.update(environment="invalid"))
    def test_same_backend(self): self.bad(lambda m:m.update(dr_backend=m["source_backend"]))
    def test_no_source(self): self.bad(lambda m:m.update(source_backend=""))
    def test_no_dr(self): self.bad(lambda m:m.update(dr_backend=""))
    def test_bad_lineage(self): self.bad(lambda m:m.update(lineage="wrong"))
    def test_mismatched_lineage(self): self.bad(lambda m:m.update(snapshot_lineage="wrong"))
    def test_bad_serial(self): self.bad(lambda m:m.update(serial=-1))
    def test_bool_serial(self): self.bad(lambda m:m.update(serial=True))
    def test_mismatched_serial(self): self.bad(lambda m:m.update(snapshot_serial=13))
    def test_bad_digest(self): self.bad(lambda m:m.update(snapshot_sha256="no"))
    def test_retention(self): self.bad(lambda m:m.update(retention_days=1))
    def test_rpo(self): self.bad(lambda m:m.update(rpo_minutes=61))
    def test_rto(self): self.bad(lambda m:m.update(rto_minutes=241))
    def test_zero_rpo(self): self.bad(lambda m:m.update(rpo_minutes=0))
    def test_no_addresses(self): self.bad(lambda m:m.update(resource_addresses=[]))
    def test_duplicate_address(self): self.bad(lambda m:m["resource_addresses"].append("terraform_data.database"))
    def test_invalid_address(self): self.bad(lambda m:m.update(resource_addresses=[None]))
    def test_missing_controls(self): self.bad(lambda m:m.pop("controls"))
    def test_no_backup(self): self.bad(lambda m:m["controls"].update(state_backup_verified=False))
    def test_no_lock(self): self.bad(lambda m:m["controls"].update(exclusive_lock_verified=False))
    def test_no_freeze(self): self.bad(lambda m:m["controls"].update(writers_frozen=False))
    def test_no_encryption(self): self.bad(lambda m:m["controls"].update(encryption_verified=False))
    def test_no_versioning(self): self.bad(lambda m:m["controls"].update(versioning_verified=False))
    def test_no_audit(self): self.bad(lambda m:m["controls"].update(audit_verified=False))
    def test_no_restore(self): self.bad(lambda m:m["controls"].update(restore_tested=False))
    def test_no_identity(self): self.bad(lambda m:m["controls"].update(identity_scoped=False))
    def test_no_health(self): self.bad(lambda m:m["controls"].update(application_health_verified=False))
    def test_delete(self): self.bad_plan(lambda p:p["resource_changes"][0]["change"].update(actions=["delete"]))
    def test_reverse_replace(self): self.bad_plan(lambda p:p["resource_changes"][0]["change"].update(actions=["create","delete"]))
    def test_invalid_actions(self): self.bad_plan(lambda p:p["resource_changes"][0]["change"].update(actions=["destroy"]))
    def test_unapproved_type(self): self.bad_plan(lambda p:p["resource_changes"][0].update(type="aws_db_instance"))
    def test_missing_plan(self): self.assertTrue(validate(SAFE,{},POLICY))
    def test_bad_manifest(self): self.assertTrue(validate([],PLAN,POLICY))
    def test_fail_open_policy(self):
        p=copy.deepcopy(POLICY);p["deny_destructive_actions"]=False;self.assertTrue(validate(SAFE,PLAN,p))
    def test_noop_allowed(self):
        p=copy.deepcopy(PLAN);p["resource_changes"][0]["change"]["actions"]=["no-op"];self.assertEqual(validate(SAFE,p,POLICY),[])

    def test_empty(self):
        self.bad_plan(lambda p: p.update(resource_changes=[]))

    def test_duplicate(self):
        self.bad_plan(lambda p: p["resource_changes"].__setitem__(2, p["resource_changes"][0]))

    def test_flags(self):
        for key, value in (("errored", True), ("complete", False), ("applyable", False),
                           ("applyable", 1), ("format_version", "9.0"), ("deferred_changes", [{}])):
            with self.subTest(key=key):
                self.bad_plan(lambda p: p.update({key: value}))

    def test_missing_flags(self):
        for key in PLAN:
            self.bad_plan(lambda p: p.pop(key))

    def test_other_actions(self):
        for a in (["update", "read"], ["forget"], ["create"], ["read"], ["no-op"], []):
            self.bad_plan(lambda p: p["resource_changes"][1]["change"].update(actions=a))

    def test_move(self):
        self.bad_plan(lambda p: p["resource_changes"][0].update(previous_address="terraform_data.old"))

    def test_import(self):
        self.bad_plan(lambda p: p["resource_changes"][0]["change"].update(importing={"id": "demo"}))

    def test_wrong_address(self):
        self.bad_plan(lambda p: p["resource_changes"][0].update(address="terraform_data.other"))

    def test_plan_order(self):
        self.assertFalse(validate(SAFE, dict(PLAN, resource_changes=PLAN["resource_changes"][::-1]), POLICY))

    def test_changed_bytes(self):
        self.assertTrue(gate(SAFE, PLAN, POLICY, RAW + b" "))

    def test_fake_digest(self):
        self.bad(lambda m: m.update(snapshot_sha256="a"*64))

    def test_stale_bundle(self):
        raw = json.dumps(dict(parse(RAW), serial=11)).encode()
        m = dict(SAFE, serial=11, snapshot_serial=11, snapshot_sha256=hashlib.sha256(raw).hexdigest())
        self.assertFalse(check_snapshot(raw, m))
        self.assertTrue(gate(m, PLAN, POLICY, raw))

    def test_duplicate_id(self):
        raw = RAW.replace(b"demo-network", b"demo-database")
        self.assertTrue(check_snapshot(raw, dict(SAFE, snapshot_sha256=hashlib.sha256(raw).hexdigest())))

    def test_missing_object(self):
        raw = json.dumps(dict(parse(RAW), resources=[])).encode()
        self.assertTrue(check_snapshot(raw, dict(SAFE, snapshot_sha256=hashlib.sha256(raw).hexdigest())))

    def test_metadata(self):
        for key, value in (("serial", True), ("lineage", {}), ("terraform_version", "private")):
            with self.assertRaises(ValueError):
                parse(json.dumps(dict(parse(RAW), **{key: value})).encode())

    def test_duplicate_key(self):
        with self.assertRaises(ValueError):
            decode(b'{"serial":1,"serial":2}')

    def test_control_number(self):
        self.bad(lambda m: m["controls"].update(audit_verified=1))

    def test_weak_policy(self):
        self.assertTrue(validate(SAFE, PLAN, dict(POLICY, required_controls=["audit_verified"])))

    def test_missing_approval(self):
        self.assertTrue(validate(SAFE, PLAN, dict(POLICY, approved=None)))

    def test_limits(self):
        self.assertFalse(validate(dict(SAFE, retention_days=30, rpo_minutes=60, rto_minutes=240), PLAN, POLICY))


if __name__ == "__main__":
    unittest.main()
