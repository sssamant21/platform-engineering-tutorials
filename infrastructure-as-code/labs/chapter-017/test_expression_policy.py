import copy
import json
import unittest
from pathlib import Path
from expression_policy import validate

ROOT = Path(__file__).parent
POLICY = json.loads((ROOT / "expression-policy.json").read_text(encoding="utf-8"))
DEV = json.loads((ROOT / "environments/dev.tfvars.json").read_text(encoding="utf-8"))
PROD = json.loads((ROOT / "environments/prod.tfvars.json").read_text(encoding="utf-8"))

class ExpressionTests(unittest.TestCase):
    def test_dev(self): self.assertEqual(validate(DEV, POLICY), [])
    def test_prod(self): self.assertEqual(validate(PROD, POLICY), [])
    def test_environment(self):
        d=copy.deepcopy(DEV);d["environment"]="production";self.assertTrue(validate(d,POLICY))
    def test_owner(self):
        d=copy.deepcopy(DEV);d["owner"]="";self.assertTrue(validate(d,POLICY))
    def test_name(self):
        d=copy.deepcopy(DEV);d["service"]="INVALID";self.assertTrue(validate(d,POLICY))
    def test_empty_services(self):
        d=copy.deepcopy(DEV);d["services"]={};self.assertTrue(validate(d,POLICY))
    def test_duplicate_canonical_name(self):
        d=copy.deepcopy(DEV);d["services"]["API"]=d["services"]["api"];self.assertTrue(any("duplicate" in e for e in validate(d,POLICY)))
    def test_bad_replicas(self):
        d=copy.deepcopy(DEV);d["services"]["api"]["replicas"]=0;self.assertTrue(validate(d,POLICY))
    def test_prod_min_replicas(self):
        d=copy.deepcopy(PROD);d["services"]["api"]["replicas"]=2;self.assertTrue(any("production replica" in e for e in validate(d,POLICY)))
    def test_public_cidr(self):
        d=copy.deepcopy(DEV);d["network_cidr"]="8.8.8.0/24";self.assertTrue(validate(d,POLICY))
    def test_invalid_cidr(self):
        d=copy.deepcopy(DEV);d["network_cidr"]="not-cidr";self.assertTrue(validate(d,POLICY))
    def test_enabled_boolean(self):
        d=copy.deepcopy(DEV);d["services"]["api"]["enabled"]="yes";self.assertTrue(validate(d,POLICY))

    def test_capacity_matrix(self):
        from itertools import product
        for env, first, second, n in product(("dev", "staging", "prod"), (True, False),
                                             (True, False), range(14)):
            data = copy.deepcopy(PROD)
            data["environment"] = env
            data["services"]["api"].update(enabled=first, replicas=n)
            data["services"]["worker"]["enabled"] = second
            floor = 3 if first and env == "prod" else 1
            with self.subTest(env=env, api=first, worker=second, replicas=n):
                self.assertEqual(not validate(data, POLICY), (first or second) and floor <= n <= 12)

    def test_private_ranges(self):
        for cidr in ("10.0.0.0/8", "172.16.0.0/12", "172.31.255.0/24", "192.168.0.0/16"):
            self.assertEqual(validate(dict(DEV, network_cidr=cidr), POLICY), [])

    def test_network_boundaries(self):
        for cidr in ("127.0.0.0/8", "169.254.0.0/16", "192.0.2.0/24", "10.0.0.0/7",
                     "172.16.0.0/11", "172.32.0.0/16", "192.168.0.0/15", "10.0.0.1",
                     "10.0.0.1/24", "fc00::/7", None, 0, [], {}, "10.0.0.0/255.0.0.0"):
            with self.subTest(cidr=cidr):
                self.assertTrue(validate(dict(DEV, network_cidr=cidr), POLICY))

    def test_tier(self):
        for tier in ("", None, "   ", 42):
            data = copy.deepcopy(PROD)
            data["services"]["api"]["tier"] = tier
            self.assertTrue(validate(data, POLICY))

    def test_policy_settings(self):
        for bad in ({}, dict(POLICY, require_private_ipv4=False),
                    dict(POLICY, min_production_replicas=2), dict(POLICY, allowed_environments="dev")):
            self.assertTrue(validate(DEV, bad))

    def test_duplicate_json(self):
        from expression_policy import unique
        with self.assertRaises(ValueError):
            json.loads('{"services":{"api":1,"api":2}}', object_pairs_hook=unique)

    def test_bad_fields(self):
        for bad in (dict(DEV, tags=None), dict(DEV, tags={"a": False}), dict(DEV, tag={})):
            self.assertTrue(validate(bad, POLICY))

    def test_replica_types(self):
        for n in (True, 2.5, "3", None):
            data = copy.deepcopy(DEV)
            data["services"]["api"]["replicas"] = n
            self.assertTrue(validate(data, POLICY))


if __name__ == "__main__":
    unittest.main()
