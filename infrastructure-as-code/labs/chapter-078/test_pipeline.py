import unittest
from pipeline import Promotion, STAGES, TTL


def before(stage=None):
    p = Promotion()
    for s in STAGES:
        if s == stage:
            break
        p.advance(s, True, review="r1", now=10)
    return p


class PipelineTests(unittest.TestCase):
    def test_success(self):
        self.assertEqual(before().completed, STAGES)

    def test_skip(self):
        with self.assertRaises(ValueError):
            before("preview").advance("approve")

    def test_repeat(self):
        with self.assertRaises(ValueError):
            before("policy").advance("preview")

    def test_terminal(self):
        with self.assertRaises(ValueError):
            before().advance(None)

    def test_stop(self):
        for stage in STAGES:
            with self.subTest(stage=stage):
                p = before(stage)
                with self.assertRaises(PermissionError):
                    p.advance(stage, False, review="r1", now=10)
                self.assertEqual("promote" in p.completed, stage == "audit")
                with self.assertRaises(RuntimeError):
                    p.advance(stage, True, review="r1", now=10)

    def test_missing(self):
        with self.assertRaises(PermissionError):
            before("approve").advance("approve", review="r1", now=10)

    def test_type(self):
        for v in (1, "yes", "false"):
            with self.assertRaises(PermissionError):
                before("approve").advance("approve", v, review="r1", now=10)

    def test_wrong_review(self):
        with self.assertRaises(PermissionError):
            before("revalidate").advance("revalidate", True, review="r2", now=11)

    def test_clock(self):
        for t in [9, False, None, 10.1]:
            with self.assertRaises(PermissionError):
                before("canary").advance("canary", True, review="r1", now=t)

    def test_expiry(self):
        for stage in ("approve", "canary", "revalidate", "promote"):
            with self.assertRaises(PermissionError):
                before(stage).advance(stage, True, review="r1", now=10 + TTL)

    def test_fresh(self):
        before("promote").advance("promote", True, review="r1", now=9 + TTL)

    def test_health_stop(self):
        p = before("health")
        with self.assertRaises(PermissionError):
            p.advance("health", False, review="r1", now=11)
        self.assertIn("canary", p.completed)
        self.assertNotIn("promote", p.completed)


if __name__ == "__main__":
    unittest.main()
