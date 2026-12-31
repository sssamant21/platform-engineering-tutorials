import copy
import json
import unittest
from pathlib import Path
from provider_policy import validate

ROOT = Path(__file__).parent
POLICY = json.loads((ROOT / "provider-policy.json").read_text(encoding="utf-8"))
GOOD = json.loads((ROOT / "provider-manifest-good.json").read_text(encoding="utf-8"))
BAD = json.loads((ROOT / "provider-manifest-bad.json").read_text(encoding="utf-8"))

class ProviderPolicyTests(unittest.TestCase):
    def test_good(self): self.assertEqual(validate(GOOD,POLICY),[])
    def test_bad(self): self.assertTrue(validate(BAD,POLICY))
    def test_source(self):
        d=copy.deepcopy(GOOD);d["providers"][0]["source"]="evil/aws";self.assertTrue(validate(d,POLICY))
    def test_duplicate_alias(self):
        d=copy.deepcopy(GOOD);d["providers"][1]["alias"]=None;self.assertTrue(any("duplicate" in e for e in validate(d,POLICY)))
    def test_invalid_alias(self):
        d=copy.deepcopy(GOOD);d["providers"][0]["alias"]="Bad Alias";self.assertTrue(validate(d,POLICY))
    def test_missing_ticket(self):
        d=copy.deepcopy(GOOD);d["change_ticket"]="";self.assertTrue(validate(d,POLICY))
    def test_missing_owner(self):
        d=copy.deepcopy(GOOD);d["owner"]="";self.assertTrue(validate(d,POLICY))
    def test_wrong_region(self):
        d=copy.deepcopy(GOOD);d["providers"][0]["region"]="moon";self.assertTrue(validate(d,POLICY))
    def test_inline_secret(self):
        d=copy.deepcopy(GOOD);d["providers"][0]["client_secret"]="unsafe";self.assertTrue(validate(d,POLICY))
    def test_identity(self):
        d=copy.deepcopy(GOOD);d["providers"][0]["identity_ref"]="static-key";self.assertTrue(validate(d,POLICY))
    def test_version(self):
        d=copy.deepcopy(GOOD);d["providers"][0]["constraint"]="latest";self.assertTrue(validate(d,POLICY))
    def test_empty_providers(self):
        d=copy.deepcopy(GOOD);d["providers"]=[];self.assertTrue(validate(d,POLICY))
    def test_invalid_environment(self):
        d=copy.deepcopy(GOOD);d["environment"]="production";self.assertTrue(validate(d,POLICY))
    def test_invalid_policy(self):
        p=copy.deepcopy(POLICY);p["allowed_sources"]=[];self.assertTrue(validate(GOOD,p))
    def test_unsafe_policy(self):
        p=copy.deepcopy(POLICY);p["require_prod_ticket"]=False;self.assertTrue(validate(GOOD,p))
    def test_invalid_schema(self): self.assertTrue(validate([],POLICY))

    def test_binding_matrix(self):
        from itertools import product
        for aliases, regions, refs in product(
                product((None, "dr", "primary"), repeat=2),
                product(("us-east-1", "us-west-2", "eastus"), repeat=2),
                product(("oidc://ci/platform-prod", "oidc://  ", "role://other"), repeat=2)):
            data = copy.deepcopy(GOOD)
            for i, entry in enumerate(data["providers"]):
                entry.update(alias=aliases[i], region=regions[i], identity_ref=refs[i])
            expected = ((aliases, regions) in (
                ((None, "dr"), ("us-east-1", "us-west-2")),
                (("dr", None), ("us-west-2", "us-east-1")))
                and refs == ("oidc://ci/platform-prod",) * 2)
            self.assertEqual(not validate(data, POLICY), expected, (aliases, regions, refs))

    def test_missing_config(self):
        for i in range(2):
            data = copy.deepcopy(GOOD)
            del data["providers"][i]
            self.assertTrue(validate(data, POLICY))

    def test_missing_fields(self):
        for i in range(2):
            for key in GOOD["providers"][i]:
                data = copy.deepcopy(GOOD)
                del data["providers"][i][key]
                self.assertTrue(validate(data, POLICY))

    def test_unreviewed_constraints(self):
        for constraint in (">= 0", "~> 5.0.0", ">= 6, < 5", "~> 6.0", None, []):
            data = copy.deepcopy(GOOD)
            for provider in data["providers"]:
                provider["constraint"] = constraint
            self.assertTrue(validate(data, POLICY))

    def test_unexpected_fields(self):
        for field in ("session_token", "CLIENT_SECRET", "access_key", "auth", "credentials"):
            for location in ("root", 0, 1):
                data = copy.deepcopy(GOOD)
                obj = data if location == "root" else data["providers"][location]
                obj[field] = {"token": "do-not-echo"}
                errors = validate(data, POLICY)
                self.assertTrue(errors)
                self.assertNotIn("do-not-echo", str(errors))

    def test_malformed_alias(self):
        for alias in (True, {}, [], "", "default"):
            data = copy.deepcopy(GOOD)
            data["providers"][0]["alias"] = alias
            self.assertTrue(validate(data, POLICY))

    def test_duplicate_json_fields(self):
        from provider_policy import unique
        with self.assertRaises(ValueError):
            json.loads('{"providers":[{"alias":null,"alias":"dr"}]}', object_pairs_hook=unique)

    def test_policy_baseline(self):
        for key in POLICY:
            p = copy.deepcopy(POLICY)
            del p[key]
            self.assertTrue(validate(GOOD, p))
        self.assertTrue(validate(GOOD, dict(POLICY, require_prod_ticket=1)))


if __name__ == "__main__":
    unittest.main()
