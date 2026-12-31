import unittest
from orchestrator import Rollout, ORDER, TARGETS, healthy, recovery


def run_until(stop=None):
    r = Rollout()
    for cloud in TARGETS:
        for stage in ORDER:
            if (cloud, stage) == stop:
                return r
            r.advance(cloud, stage, passed=True, review=cloud + "-r1")
    return r


class RolloutTests(unittest.TestCase):
    def test_happy_path(self):
        r = run_until()
        self.assertEqual(r.promoted, TARGETS)
        self.assertEqual(len(r.completed), 27)

    def test_each_denial(self):
        for i, cloud in enumerate(TARGETS):
            for stage in ORDER:
                with self.subTest(cloud=cloud, stage=stage):
                    r = run_until((cloud, stage))
                    with self.assertRaises(PermissionError):
                        r.advance(cloud, stage, passed=False, review=cloud + "-r1")
                    self.assertEqual(r.promoted, TARGETS[: i + (stage == "audit")])
                    with self.assertRaises(RuntimeError):
                        r.advance(cloud, stage, passed=True, review=cloud + "-r1")

    def test_skip_preview(self):
        with self.assertRaises(ValueError):
            Rollout().advance("aws", "approve")

    def test_repeated(self):
        with self.assertRaises(ValueError):
            run_until(("aws", "preview")).advance("aws", "validate")

    def test_wrong_target(self):
        with self.assertRaises(ValueError):
            Rollout().advance("azure", "validate")

    def test_terminal(self):
        with self.assertRaises(ValueError):
            run_until().advance("gcp", "audit")

    def test_stale_approval(self):
        with self.assertRaises(PermissionError):
            run_until(("azure", "canary")).advance(
                "azure", "canary", passed=True, review="azure-r2"
            )

    def test_cross_target_review(self):
        with self.assertRaises(PermissionError):
            run_until(("azure", "validate")).advance(
                "azure", "validate", passed=True, review="aws-r1"
            )

    def test_no_default(self):
        with self.assertRaises(PermissionError):
            Rollout().advance("aws", "validate", review="aws-r1")

    def test_missing_review(self):
        with self.assertRaises(PermissionError):
            Rollout().advance("aws", "validate", passed=True)

    def test_nonboolean(self):
        for v in [1, "true", "false", None]:
            with self.assertRaises(PermissionError):
                Rollout().advance("aws", "validate", passed=v, review="aws-r1")

    def test_partial(self):
        r = run_until(("azure", "health"))
        with self.assertRaises(PermissionError):
            r.advance(
                "azure",
                "health",
                passed=healthy(1000, 0.002, 200, 45),
                review="azure-r1",
            )
        self.assertEqual(r.promoted, ("aws",))

    def test_health(self):
        self.assertTrue(healthy(1000, 0.009, 250, 30))
        for case in [
            (999, 0, 0, 0),
            (1000, 0.01, 0, 0),
            (1000, 0, 251, 0),
            (1000, 0, 0, 31),
        ]:
            self.assertFalse(healthy(*case))

    def test_bad_metrics(self):
        for v in [None, False, -1, float("nan"), float("inf"), "0"]:
            for i in range(4):
                values = [1000, 0, 5, 1]
                values[i] = v
                self.assertFalse(healthy(*values))

    def test_recovery(self):
        self.assertEqual(
            recovery(60, 300, 2220),
            dict(loss_s=240, elapsed_s=1920, rpo_met=True, rto_met=False),
        )

    def test_objectives(self):
        self.assertTrue(recovery(0, 300, 2100)["rto_met"])
        self.assertTrue(recovery(0, 300, 2100)["rpo_met"])
        self.assertFalse(recovery(0, 301, 301)["rpo_met"])

    def test_timeline(self):
        for case in [(0, 2, 1), (2, 1, 3), (None, 0, 1), (-1, 2, 3), (False, 1, 2)]:
            with self.assertRaises(ValueError):
                recovery(*case)


if __name__ == "__main__":
    unittest.main()
