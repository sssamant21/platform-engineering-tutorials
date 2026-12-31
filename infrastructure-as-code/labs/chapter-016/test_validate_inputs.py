import itertools
import json
import unittest
from pathlib import Path
from validate_inputs import parse, validate

ROOT = Path(__file__).parent
POLICY = json.loads((ROOT / "input-policy.json").read_text(encoding="utf-8"))

def fixture(name):
    return parse((ROOT / "environments" / f"{name}.tfvars").read_text(encoding="utf-8"))

class InputTests(unittest.TestCase):
    def test_dev_valid(self):
        values, errors = fixture("dev")
        self.assertEqual(errors + validate(values, POLICY), [])
    def test_prod_valid(self):
        values, errors = fixture("prod")
        self.assertEqual(errors + validate(values, POLICY), [])
    def test_prod_replicas_denied(self):
        values, _ = fixture("prod"); values["db_replicas"] = 1
        self.assertTrue(any("replica" in e for e in validate(values, POLICY)))
    def test_prod_encryption_denied(self):
        values, _ = fixture("prod"); values["db_encrypted"] = False
        self.assertTrue(any("encryption" in e for e in validate(values, POLICY)))
    def test_prod_backup_denied(self):
        values, _ = fixture("prod"); values["db_backup_enabled"] = False
        self.assertTrue(any("backup" in e for e in validate(values, POLICY)))
    def test_invalid_environment(self):
        values, _ = fixture("dev"); values["environment"] = "production"
        self.assertTrue(validate(values, POLICY))
    def test_missing_ticket(self):
        values, _ = fixture("dev"); values["change_ticket"] = ""
        self.assertTrue(validate(values, POLICY))
    def test_missing_owner(self):
        values, _ = fixture("dev"); values["owner"] = ""
        self.assertTrue(validate(values, POLICY))
    def test_duplicate_key(self):
        _, errors = parse('environment = "dev"\nenvironment = "prod"')
        self.assertTrue(any("duplicate" in e for e in errors))
    def test_unsupported_syntax(self):
        _, errors = parse('database = { encrypted = true }')
        self.assertTrue(any("unsupported" in e for e in errors))
    def test_fractional_number_rejected(self):
        _, errors = parse('replicas = 2.5')
        self.assertTrue(errors)

    def test_matrix(self):
        for env, n, encrypted, backup, count in itertools.product(
                ("dev", "prod"), (0, 1, 2, 3), (True, False), (True, False), (0, 1, 12, 13)):
            values, _ = fixture(env)
            values.update(db_replicas=n, db_encrypted=encrypted,
                          db_backup_enabled=backup, replicas=count)
            expected = 1 <= count <= 12 and (env == "dev" or (n >= 2 and encrypted and backup))
            with self.subTest(inputs=values):
                self.assertEqual(not validate(values, POLICY), expected)

    def test_service(self):
        values, _ = fixture("dev")
        for name in ("BAD", "-api", "1api", "bad_name"):
            self.assertTrue(validate(dict(values, service=name), POLICY))

    def test_default_ticket(self):
        values, _ = fixture("prod")
        self.assertTrue(validate(dict(values, change_ticket=" CHG-DEMO-DEFAULT "), POLICY))

    def test_policy(self):
        values, _ = fixture("prod")
        for policy in [None, [], {}, dict(POLICY, production_min_db_replicas=1),
                       dict(POLICY, require_owner=False), dict(POLICY, require_change_ticket=1)]:
            self.assertTrue(validate(values, policy))

    def test_strict_minimum(self):
        values, _ = fixture("prod")
        self.assertTrue(validate(values, dict(POLICY, production_min_db_replicas=3)))

    def test_templates(self):
        for value in ("${var.owner}", "%{ if true }", r"team\n"):
            self.assertTrue(parse('owner = "' + value + '"')[1])

    def test_required_fields(self):
        values, _ = fixture("prod")
        for k in values:
            self.assertTrue(validate({a: b for a, b in values.items() if a != k}, POLICY))

    def test_duplicate_policy(self):
        from validate_inputs import unique
        with self.assertRaises(ValueError):
            json.loads('{"require_owner":true,"require_owner":false}', object_pairs_hook=unique)

if __name__ == "__main__":
    unittest.main()
