import copy
import json
import unittest
from pathlib import Path
from data_contract_policy import validate

ROOT=Path(__file__).parent
CONTRACT=json.loads((ROOT/"sample-contract.json").read_text(encoding="utf-8"))
POLICY=json.loads((ROOT/"data-contract-policy.json").read_text(encoding="utf-8"))

class DataContractTests(unittest.TestCase):
    def check_bad(self, transform):
        c=copy.deepcopy(CONTRACT);transform(c);self.assertTrue(validate(c,POLICY))
    def test_valid(self):self.assertEqual(validate(CONTRACT,POLICY),[])
    def test_bad_schema(self):self.check_bad(lambda c:c.update(schema_version=2))
    def test_bool_schema(self):self.check_bad(lambda c:c.update(schema_version=True))
    def test_bad_source(self):self.check_bad(lambda c:c.update(source_type="untrusted-script"))
    def test_bad_environment(self):self.check_bad(lambda c:c.update(environment="production"))
    def test_missing_owner(self):self.check_bad(lambda c:c.update(owner=""))
    def test_missing_ticket(self):self.check_bad(lambda c:c.update(change_ticket=""))
    def test_missing_identity(self):self.check_bad(lambda c:c.update(source_identity=None))
    def test_missing_subnet(self):self.check_bad(lambda c:c["subnets"].pop("primary"))
    def test_invalid_subnet(self):self.check_bad(lambda c:c["subnets"].update(primary="bad"))
    def test_duplicate_subnets(self):self.check_bad(lambda c:c["subnets"].update(primary=c["subnets"]["secondary"]))
    def test_missing_database(self):self.check_bad(lambda c:c.pop("database"))
    def test_missing_db_name(self):self.check_bad(lambda c:c["database"].update(name=""))
    def test_prod_backup_false(self):self.check_bad(lambda c:c["database"].update(backup_enabled=False))
    def test_prod_encryption_false(self):self.check_bad(lambda c:c["database"].update(encrypted=False))
    def test_null_backup(self):self.check_bad(lambda c:c["database"].update(backup_enabled=None))
    def test_secret_key(self):self.check_bad(lambda c:c.update(api_token="unsafe"))
    def test_nested_secret_key(self):self.check_bad(lambda c:c["database"].update(password="unsafe"))
    def test_unsafe_policy(self):
        p=copy.deepcopy(POLICY);p["require_prod_backup"]=False;self.assertTrue(validate(CONTRACT,p))
    def test_invalid_schema(self):self.assertTrue(validate([],POLICY))

    def test_environments_and_controls(self):
        from itertools import product
        envs = ("dev", "staging", "prod")
        flags = (True, False, None, 0, "true")
        for target, env, network, db, backup, encrypted in product(envs, envs, envs, envs, flags, flags):
            ticket = "CHG-DEMO-" + target.upper()
            data = dict(CONTRACT, environment=env, change_ticket=ticket,
                        subnets=dict(primary=f"subnet-lab-{network}-a", secondary=f"subnet-lab-{network}-b"),
                        database=dict(name=f"database-{db}", backup_enabled=backup, encrypted=encrypted))
            ok = (target == env == network == db and type(backup) is bool and type(encrypted) is bool
                  and (target != "prod" or (backup and encrypted)))
            self.assertEqual(not validate(data, POLICY, target, ticket), ok, data)

    def test_wrong_source(self):
        for value in ("network-module/v1", "lab-root/v2", "unverified"):
            self.assertTrue(validate(dict(CONTRACT, source_identity=value), POLICY))

    def test_stale_ticket(self):
        self.assertTrue(validate(CONTRACT, POLICY, "prod", "CHG-DEMO-OLD"))

    def test_unknown_fields(self):
        for key in ("root", "subnets", "database"):
            data = copy.deepcopy(CONTRACT)
            node = data if key == "root" else data[key]
            node["extra"] = {"secret": "do-not-echo"}
            errors = validate(data, POLICY)
            self.assertTrue(errors)
            self.assertNotIn("do-not-echo", str(errors))

    def test_malformed_policy(self):
        for patch in (dict(required_subnet_keys=[{}]), dict(supported_schema_versions=[True]),
                      dict(allowed_source_types=["approved-config-api"]), dict(require_prod_encryption=1)):
            self.assertTrue(validate(CONTRACT, dict(POLICY, **patch)))

    def test_duplicate_json_fields(self):
        from data_contract_policy import unique
        with self.assertRaises(ValueError):
            json.loads('{"database":{"encrypted":false,"encrypted":true}}', object_pairs_hook=unique)

    def test_missing_required_fields(self):
        for key in CONTRACT:
            data = copy.deepcopy(CONTRACT)
            del data[key]
            self.assertTrue(validate(data, POLICY), key)


if __name__ == "__main__":
    unittest.main()
