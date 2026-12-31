import unittest
from promotion import Promotion, STAGES


class PromotionTests(unittest.TestCase):
    def test_success(self):
        p = Promotion()
        for s in STAGES:
            p.advance(s, True)
        self.assertEqual(tuple(p.completed), STAGES)

    def test_skip(self):
        with self.assertRaises(ValueError):
            Promotion().advance("approve", True)

    def test_duplicate(self):
        p = Promotion()
        p.advance("source", True)
        with self.assertRaises(ValueError):
            p.advance("source", True)

    def test_halted(self):
        p = Promotion()
        with self.assertRaises(PermissionError):
            p.advance("source", False)
        with self.assertRaises(RuntimeError):
            p.advance("source", True)

    def test_extra(self):
        p = Promotion()
        for s in STAGES:
            p.advance(s, True)
        with self.assertRaises(ValueError):
            p.advance("destroy", True)

    def test_failed_source(self):
        p = Promotion()
        for stage in STAGES[:0]:
            p.advance(stage, True)
        with self.assertRaises(PermissionError):
            p.advance("source", False)

    def test_failed_scan(self):
        p = Promotion()
        for stage in STAGES[:1]:
            p.advance(stage, True)
        with self.assertRaises(PermissionError):
            p.advance("scan", False)

    def test_failed_attest(self):
        p = Promotion()
        for stage in STAGES[:2]:
            p.advance(stage, True)
        with self.assertRaises(PermissionError):
            p.advance("attest", False)

    def test_failed_policy(self):
        p = Promotion()
        for stage in STAGES[:3]:
            p.advance(stage, True)
        with self.assertRaises(PermissionError):
            p.advance("policy", False)

    def test_failed_approve(self):
        p = Promotion()
        for stage in STAGES[:4]:
            p.advance(stage, True)
        with self.assertRaises(PermissionError):
            p.advance("approve", False)

    def test_failed_backup(self):
        p = Promotion()
        for stage in STAGES[:5]:
            p.advance(stage, True)
        with self.assertRaises(PermissionError):
            p.advance("backup", False)

    def test_failed_restore(self):
        p = Promotion()
        for stage in STAGES[:6]:
            p.advance(stage, True)
        with self.assertRaises(PermissionError):
            p.advance("restore", False)

    def test_failed_canary(self):
        p = Promotion()
        for stage in STAGES[:7]:
            p.advance(stage, True)
        with self.assertRaises(PermissionError):
            p.advance("canary", False)

    def test_failed_slo(self):
        p = Promotion()
        for stage in STAGES[:8]:
            p.advance(stage, True)
        with self.assertRaises(PermissionError):
            p.advance("slo", False)

    def test_failed_promote(self):
        p = Promotion()
        for stage in STAGES[:9]:
            p.advance(stage, True)
        with self.assertRaises(PermissionError):
            p.advance("promote", False)

    def test_failed_audit(self):
        p = Promotion()
        for stage in STAGES[:10]:
            p.advance(stage, True)
        with self.assertRaises(PermissionError):
            p.advance("audit", False)


if __name__ == "__main__":
    unittest.main()
