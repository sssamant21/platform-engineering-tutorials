import unittest
from evidence_chain import assess, digest, link


class ChainTests(unittest.TestCase):
    def setUp(self):
        a = {"control": "IAC-001", "status": "PASS"}
        b = {"control": "IAC-002", "status": "PASS"}
        first = link(a, "GENESIS")
        self.chain = [first, link(b, first["digest"])]
        self.head = self.chain[-1]["digest"]

    def check(self, items):
        return assess(items, expected_head=self.head, expected_count=2)

    def test_valid(self):
        self.assertEqual(self.check(self.chain), [])

    def test_invalid(self):
        self.assertTrue(self.check(None))

    def test_empty(self):
        self.assertTrue(self.check([]))

    def test_bad_entry(self):
        self.assertTrue(self.check([None]))

    def test_bad_payload(self):
        self.chain[0]["payload"] = []
        self.assertTrue(self.check(self.chain))

    def test_tamper(self):
        self.chain[0]["payload"]["status"] = "FAIL"
        self.assertTrue(self.check(self.chain))

    def test_digest(self):
        self.chain[1]["digest"] = "0" * 64
        self.assertTrue(self.check(self.chain))

    def test_link(self):
        self.chain[1]["previous_digest"] = "wrong"
        self.assertTrue(self.check(self.chain))

    def test_genesis(self):
        self.chain[0]["previous_digest"] = ""
        self.assertTrue(self.check(self.chain))

    def test_canonical(self):
        self.assertEqual(digest({"b": 2, "a": 1}), digest({"a": 1, "b": 2}))


if __name__ == "__main__":
    unittest.main()
