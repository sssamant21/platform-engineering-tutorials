import copy
import json
import unittest
from pathlib import Path
from backend_security import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "backend-inventory.json").read_text(encoding="utf-8"))
UNSAFE = json.loads((ROOT / "backend-inventory-unsafe.json").read_text(encoding="utf-8"))
POLICY = json.loads((ROOT / "backend-policy.json").read_text(encoding="utf-8"))

class BackendSecurityTests(unittest.TestCase):
    def bad(self, fn):
        d = copy.deepcopy(SAFE); fn(d); self.assertTrue(validate(d, POLICY))
    def test_safe(self): self.assertEqual(validate(SAFE, POLICY), [])
    def test_unsafe(self): self.assertTrue(validate(UNSAFE, POLICY))
    def test_local_prod(self): self.bad(lambda d: d["backends"][0].update(backend_type="local"))
    def test_public(self): self.bad(lambda d: d["backends"][0].update(public_access=True))
    def test_null_public(self): self.bad(lambda d: d["backends"][0].update(public_access=None))
    def test_wildcard(self): self.bad(lambda d: d["backends"][0].update(permissions=["*"]))
    def test_empty_permissions(self): self.bad(lambda d: d["backends"][0].update(permissions=[]))
    def test_static_identity(self): self.bad(lambda d: d["backends"][0].update(identity_ref="STATIC"))
    def test_missing_identity(self): self.bad(lambda d: d["backends"][0].pop("identity_ref"))
    def test_bad_environment(self): self.bad(lambda d: d["backends"][0].update(environment="production"))
    def test_bad_key(self): self.bad(lambda d: d["backends"][0].update(state_key="wrong/terraform.tfstate"))
    def test_duplicate_key(self): self.bad(lambda d: d["backends"][1].update(state_key=d["backends"][0]["state_key"]))
    def test_access_key(self): self.bad(lambda d: d["backends"][0].update(access_key="unsafe"))
    def test_missing_controls(self): self.bad(lambda d: d["backends"][0].pop("controls"))
    def test_encryption_off(self): self.bad(lambda d: d["backends"][0]["controls"].update(encryption=False))
    def test_versioning_off(self): self.bad(lambda d: d["backends"][0]["controls"].update(versioning=False))
    def test_locking_off(self): self.bad(lambda d: d["backends"][0]["controls"].update(locking=False))
    def test_tls_off(self): self.bad(lambda d: d["backends"][0]["controls"].update(tls=False))
    def test_audit_off(self): self.bad(lambda d: d["backends"][0]["controls"].update(audit_logging=False))
    def test_restore_off(self): self.bad(lambda d: d["backends"][0]["controls"].update(restore_tested=False))
    def test_empty_backends(self): self.bad(lambda d: d.update(backends=[]))
    def test_bad_entry(self): self.bad(lambda d: d["backends"].append(None))
    def test_bad_schema(self): self.assertTrue(validate([], POLICY))
    def test_policy_fail_open(self):
        p = copy.deepcopy(POLICY); p["require_private"] = False; self.assertTrue(validate(SAFE, p))
    def test_policy_no_controls(self):
        p = copy.deepcopy(POLICY); p["required_controls"] = []; self.assertTrue(validate(SAFE, p))

    def test_control_matrix(self):
        from itertools import product
        keys = POLICY["required_controls"]
        for row in SAFE["backends"]:
            original = row["controls"]
            try:
                for values in product((True, False, 1, None), repeat=len(keys)):
                    row["controls"] = dict(zip(keys, values))
                    self.assertEqual(not validate(SAFE, POLICY), all(v is True for v in values))
            finally:
                row["controls"] = original

    def test_s3_action_matrix(self):
        from itertools import combinations
        rights = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject", "s3:*"]
        subsets = [list(v) for size in range(5) for v in combinations(rights, size)]
        for state in subsets:
            for lock in subsets:
                data = copy.deepcopy(SAFE)
                data["backends"][0]["permissions"].update(state=state, lock=lock)
                self.assertEqual(not validate(data, POLICY), state == rights[:2] and lock == rights[:3])

    def test_cross_environment(self):
        for i in range(4):
            for field in ("state_key", "identity_ref", "storage", "lock_method", "permissions"):
                self.bad(lambda d: d["backends"][i].update({field: d["backends"][(i+1)%4][field]}))

    def test_extra_fields(self):
        for name in ("session_token", "client_secret", "credentials"):
            self.bad(lambda d: d.update({name:"fictional"}))
            self.bad(lambda d: d["backends"][0]["controls"].update({name:"fictional"}))

    def test_required_control_policy(self):
        for name in POLICY["required_controls"]:
            policy = copy.deepcopy(POLICY)
            policy["required_controls"].remove(name)
            self.assertTrue(validate(SAFE, policy))

    def test_lock_paths(self):
        for i in (0, 2):
            self.bad(lambda d: d["backends"][i].pop("lock_key"))
            self.bad(lambda d: d["backends"][i].update(lock_key=d["backends"][i]["state_key"]))

    def test_missing_target(self):
        for i in range(4):
            self.bad(lambda d: d["backends"].pop(i))

    def test_duplicate_json(self):
        from backend_security import unique
        with self.assertRaises(ValueError):
            json.loads('{"locking":false,"locking":true}', object_pairs_hook=unique)

    def test_lock_contention_model(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            lock = Path(tmp) / "fictional.lock"
            with lock.open("x") as writer:
                writer.write("writer-a")
            with self.assertRaises(FileExistsError):
                with lock.open("x"):
                    self.fail("second writer acquired the same marker")
            self.assertEqual(lock.read_text(), "writer-a")
            lock.unlink()
            with lock.open("x") as writer:
                writer.write("writer-b")


if __name__ == "__main__":
    unittest.main()
