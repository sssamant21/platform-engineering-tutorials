import unittest
from pipeline_sim import Pipeline, ORDER, healthy


class PipelineTests(unittest.TestCase):
    def test_happy_path(self):
        p = Pipeline()
        for stage in ORDER:
            p.advance(stage, allowed=True, review="r1")
        self.assertEqual(tuple(p.stages), ORDER)

    def test_wrong_order(self):
        p = Pipeline()
        with self.assertRaises(ValueError):
            p.advance("promote")

    def test_fail_closed(self):
        p = Pipeline()
        with self.assertRaises(PermissionError):
            p.advance("validate", allowed=False, review="r1")
        with self.assertRaises(RuntimeError):
            p.advance("validate", allowed=True, review="r1")

    def test_repeated_stage(self):
        p = Pipeline()
        p.advance("validate", allowed=True, review="r1")
        with self.assertRaises(ValueError):
            p.advance("validate", allowed=True, review="r1")

    def test_reject_canary(self):
        p = Pipeline()
        for stage in ORDER[:3]:
            p.advance(stage, allowed=True, review="r1")
        with self.assertRaises(PermissionError):
            p.advance("canary", allowed=False, review="r1")

    def test_reject_health(self):
        p = Pipeline()
        for stage in ORDER[:4]:
            p.advance(stage, allowed=True, review="r1")
        with self.assertRaises(PermissionError):
            p.advance("health", allowed=False, review="r1")

    def test_extra_stage(self):
        p = Pipeline()
        for stage in ORDER:
            p.advance(stage, allowed=True, review="r1")
        with self.assertRaises(ValueError):
            p.advance("promote")

    def test_missing_verdict(self):
        with self.assertRaises(PermissionError):
            Pipeline().advance("validate", review="r1")

    def test_truthy_verdict(self):
        for value in (1, "false", "true", {}):
            with self.assertRaises(PermissionError):
                Pipeline().advance("validate", allowed=value, review="r1")

    def test_blank_review(self):
        with self.assertRaises(PermissionError):
            Pipeline().advance("validate", allowed=True, review=" ")

    def test_stale_approval(self):
        p = Pipeline()
        for stage in ORDER[:3]:
            p.advance(stage, allowed=True, review="r1")
        with self.assertRaises(PermissionError):
            p.advance("canary", allowed=True, review="r2")
        with self.assertRaises(RuntimeError):
            p.advance("canary", allowed=True, review="r1")

    def test_all_denials_terminal(self):
        for index, stage in enumerate(ORDER):
            p = Pipeline()
            for previous in ORDER[:index]:
                p.advance(previous, allowed=True, review="r1")
            with self.assertRaises(PermissionError):
                p.advance(stage, allowed=False, review="r1")
            with self.assertRaises(RuntimeError):
                p.advance(stage, allowed=True, review="r1")

    def test_terminal_none(self):
        p = Pipeline()
        for stage in ORDER:
            p.advance(stage, allowed=True, review="r1")
        with self.assertRaises(ValueError):
            p.advance(None, allowed=True, review="r1")

    def test_health_bounds(self):
        self.assertTrue(healthy(1000, 0.009, 250))
        for case in [
            (999, 0, 0),
            (1000, 0.01, 99),
            (1000, 0, 251),
            (1000, -0.1, 90),
            (1000, 0, -1),
        ]:
            self.assertFalse(healthy(*case))

    def test_invalid_telemetry(self):
        for value in [None, "0", False, float("inf"), float("nan")]:
            self.assertFalse(healthy(1000, value, 100))
            self.assertFalse(healthy(1000, 0, value))


if __name__ == "__main__":
    unittest.main()
