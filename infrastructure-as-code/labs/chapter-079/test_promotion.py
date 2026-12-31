import unittest
from promotion import ENVIRONMENTS, STAGES, Promotion, healthy, ownership
from delivery_gate import EXPECTED


def decide(p, env, stage, **overrides):
    inputs = dict(
        review=env + "-r1", artifact=EXPECTED["image_digest"], freeze=False, passed=True
    )
    inputs.update(overrides)
    p.advance(env, stage, **inputs)


def before(stop=None):
    p = Promotion()
    for env in ENVIRONMENTS:
        for stage in STAGES:
            if (env, stage) == stop:
                return p
            decide(p, env, stage)
    return p


class PromotionTests(unittest.TestCase):
    def test_complete(self):
        p = before()
        self.assertEqual(p.promoted, ENVIRONMENTS)
        self.assertEqual(len(p.completed), 36)

    def test_skip_environment(self):
        with self.assertRaises(ValueError):
            decide(Promotion(), "prod", "validate")

    def test_skip_stage(self):
        with self.assertRaises(ValueError):
            decide(Promotion(), "dev", "diff")

    def test_repeat(self):
        with self.assertRaises(ValueError):
            decide(before(("dev", "inventory")), "dev", "validate")

    def test_terminal(self):
        with self.assertRaises(ValueError):
            decide(before(), "prod", "audit")

    def test_all_denials(self):
        for i, env in enumerate(ENVIRONMENTS):
            for stage in STAGES:
                with self.subTest(env=env, stage=stage):
                    p = before((env, stage))
                    with self.assertRaises(PermissionError):
                        decide(p, env, stage, passed=False)
                    self.assertEqual(p.promoted, ENVIRONMENTS[: i + (stage == "audit")])
                    with self.assertRaises(RuntimeError):
                        decide(p, env, stage)

    def test_no_default(self):
        with self.assertRaises(PermissionError):
            Promotion().advance(
                "dev", "validate", review="dev-r1", artifact="a", freeze=False
            )

    def test_nonboolean(self):
        for v in [1, "yes", None]:
            with self.assertRaises(PermissionError):
                decide(Promotion(), "dev", "validate", passed=v)

    def test_freeze(self):
        for v in [True, None, 0]:
            with self.assertRaises(PermissionError):
                decide(before(("prod", "promote")), "prod", "promote", freeze=v)

    def test_stale_review(self):
        with self.assertRaises(PermissionError):
            decide(before(("prod", "canary")), "prod", "canary", review="prod-r2")

    def test_reused_review(self):
        with self.assertRaises(PermissionError):
            decide(
                before(("prod", "validate")), "prod", "validate", review="staging-r1"
            )

    def test_changed_image(self):
        with self.assertRaises(PermissionError):
            decide(
                before(("prod", "validate")),
                "prod",
                "validate",
                artifact="sha256:" + "f" * 64,
            )

    def test_partial(self):
        p = before(("prod", "health"))
        with self.assertRaises(PermissionError):
            decide(p, "prod", "health", passed=healthy(1500, 2, 210, 45))
        self.assertEqual(p.promoted, ("dev", "staging"))
        self.assertIn(("prod", "canary"), p.completed)

    def test_single_writer(self):
        for name in ("argocd", "flux"):
            self.assertTrue(ownership((name,), name, False))

    def test_dual_writer(self):
        for writers in (("ci", "argocd"), ("argocd", "flux"), (), ("ci",)):
            self.assertFalse(ownership(writers, "argocd", False))

    def test_prune(self):
        for flag in (True, None, 0):
            self.assertFalse(ownership(("flux",), "flux", flag))

    def test_threshold(self):
        self.assertTrue(healthy(1000, 9, 250, 30))
        for case in [
            (999, 0, 0, 0),
            (1000, 10, 0, 0),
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


if __name__ == "__main__":
    unittest.main()
