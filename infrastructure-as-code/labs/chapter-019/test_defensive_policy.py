import copy
import json
import unittest
from pathlib import Path
from defensive_policy import validate

ROOT = Path(__file__).parent
POLICY = json.loads((ROOT / "defensive-policy.json").read_text(encoding="utf-8"))
DEV = json.loads((ROOT / "environments/dev.tfvars.json").read_text(encoding="utf-8"))
PROD = json.loads((ROOT / "environments/prod.tfvars.json").read_text(encoding="utf-8"))

class DefensiveTests(unittest.TestCase):
    def test_dev(self): self.assertEqual(validate(DEV, POLICY), [])
    def test_prod(self): self.assertEqual(validate(PROD, POLICY), [])
    def test_invalid_environment(self):
        d=copy.deepcopy(DEV); d["environment"]="production"; self.assertTrue(validate(d,POLICY))
    def test_missing_owner(self):
        d=copy.deepcopy(DEV); d["owner"]=None; self.assertTrue(validate(d,POLICY))
    def test_missing_ticket(self):
        d=copy.deepcopy(DEV); d["change_ticket"]=""; self.assertTrue(validate(d,POLICY))
    def test_missing_backup(self):
        d=copy.deepcopy(PROD); del d["backup_enabled"]; self.assertTrue(validate(d,POLICY))
    def test_backup_false(self):
        d=copy.deepcopy(PROD); d["backup_enabled"]=False; self.assertTrue(validate(d,POLICY))
    def test_encryption_false(self):
        d=copy.deepcopy(PROD); d["encryption_enabled"]=False; self.assertTrue(validate(d,POLICY))
    def test_deletion_protection_false(self):
        d=copy.deepcopy(PROD); d["deletion_protection"]=False; self.assertTrue(validate(d,POLICY))
    def test_production_replicas(self):
        d=copy.deepcopy(PROD); d["replicas"]=2; self.assertTrue(validate(d,POLICY))
    def test_null_replicas(self):
        d=copy.deepcopy(PROD); d["replicas"]=None; self.assertTrue(validate(d,POLICY))
    def test_bool_replicas(self):
        d=copy.deepcopy(PROD); d["replicas"]=True; self.assertTrue(validate(d,POLICY))
    def test_nonboolean_backup(self):
        d=copy.deepcopy(PROD); d["backup_enabled"]="true"; self.assertTrue(validate(d,POLICY))
    def test_public_network(self):
        d=copy.deepcopy(DEV); d["network_cidr"]="8.8.8.0/24"; self.assertTrue(validate(d,POLICY))
    def test_invalid_network(self):
        d=copy.deepcopy(DEV); d["network_cidr"]="invalid"; self.assertTrue(validate(d,POLICY))
    def test_invalid_policy(self):
        p=copy.deepcopy(POLICY); p["min_production_replicas"]=1; self.assertTrue(validate(PROD,p))

    def test_controls(self):
        from itertools import product
        missing = object()
        for flags in product((missing, None, False, True, "true"), repeat=4):
            data = copy.deepcopy(PROD)
            for key, value in zip(("backup_enabled", "encryption_enabled", "deletion_protection", "db"), flags):
                obj, field = (data["database"], "backup_enabled") if key == "db" else (data, key)
                if value is missing:
                    del obj[field]
                else:
                    obj[field] = value
            self.assertEqual(not validate(data, POLICY), all(v is True for v in flags), flags)

    def test_counts(self):
        from itertools import product
        counts = (None, False, 0, 1, 2, 3, 3.5, 12, 13, "3")
        for a, b in product(counts, repeat=2):
            data = copy.deepcopy(PROD)
            data["replicas"], data["database"]["replicas"] = a, b
            self.assertEqual(not validate(data, POLICY), a in (3, 12) and b in (3, 12), (a, b))

    def test_nullable_dev(self):
        for obj in (None, {}, dict(engine=None, replicas=None, backup_enabled=None)):
            self.assertEqual(validate(dict(DEV, database=obj, display_name=None), POLICY), [])
            self.assertTrue(validate(dict(PROD, database=obj), POLICY))

    def test_required_fields(self):
        for key in PROD:
            data = copy.deepcopy(PROD)
            del data[key]
            self.assertTrue(validate(data, POLICY), key)
            data[key] = None
            self.assertTrue(validate(data, POLICY), key)

    def test_database_shape(self):
        for bad in ([], False, "text", {"extra": 1}, {"engine": " "}, {"replicas": 1.5}):
            self.assertTrue(validate(dict(DEV, database=bad), POLICY))

    def test_missing_nested(self):
        for key in ("backup_enabled", "replicas"):
            data = copy.deepcopy(PROD)
            del data["database"][key]
            self.assertTrue(validate(data, POLICY))

    def test_network_boundaries(self):
        for bad in ("127.0.0.0/8", "169.254.0.0/16", "192.0.2.0/24", "10.0.0.0/7",
                    "172.16.0.0/11", "192.168.1.1/24", "10.1.2.3", "fc00::/7"):
            self.assertTrue(validate(dict(PROD, network_cidr=bad), POLICY))
        for good in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"):
            self.assertEqual(validate(dict(PROD, network_cidr=good), POLICY), [])

    def test_weak_policy(self):
        for policy in ({}, dict(POLICY, require_private_ipv4=False),
                       dict(POLICY, min_production_replicas=2), dict(POLICY, allowed_environments=["prod", "x"])):
            self.assertTrue(validate(PROD, policy))

    def test_duplicate_key(self):
        from defensive_policy import unique
        with self.assertRaises(ValueError):
            json.loads('{"database":{"replicas":1,"replicas":3}}', object_pairs_hook=unique)

    def test_optional_display(self):
        for value in (None, " ", "Example"):
            self.assertEqual(validate(dict(PROD, display_name=value), POLICY), [])
        self.assertTrue(validate(dict(PROD, display_name=False), POLICY))


if __name__ == "__main__":
    unittest.main()
