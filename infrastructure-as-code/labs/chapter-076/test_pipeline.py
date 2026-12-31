import unittest
from gate import STAGES
from pipeline import Delivery, reconcile


def before(stage=None):
    d = Delivery()
    for s in STAGES:
        if s == stage:
            break
        d.advance(s, True, review="r1")
    return d


class PipelineTests(unittest.TestCase):
    def test_happy_path(self):
        self.assertEqual(before().completed, STAGES)

    def test_skip(self):
        with self.assertRaises(ValueError):
            Delivery().advance("plan", True, review="r1")

    def test_repeated(self):
        with self.assertRaises(ValueError):
            before("unit").advance("lint", True, review="r1")

    def test_terminal(self):
        for x in (None, "destroy"):
            with self.assertRaises(ValueError):
                before().advance(x, True, review="r1")

    def test_all_denials(self):
        for stage in STAGES:
            with self.subTest(stage=stage):
                d = before(stage)
                with self.assertRaises(PermissionError):
                    d.advance(stage, False, review="r1")
                with self.assertRaises(RuntimeError):
                    d.advance(stage, True, review="r1")
                self.assertEqual("promote" in d.completed, stage == "audit")

    def test_missing_decision(self):
        with self.assertRaises(PermissionError):
            before("approval").advance("approval", review="r1")

    def test_non_boolean(self):
        for v in ("yes", "false", 1, []):
            with self.assertRaises(PermissionError):
                Delivery().advance("lint", v, review="r1")

    def test_missing_review(self):
        with self.assertRaises(PermissionError):
            Delivery().advance("lint", True)

    def test_stale_approval(self):
        with self.assertRaises(PermissionError):
            before("canary").advance("canary", True, review="r2")

    def test_changed_after_health(self):
        with self.assertRaises(PermissionError):
            before("promote").advance("promote", True, review="r2")

    def test_canary_already_started(self):
        d = before("slo")
        with self.assertRaises(PermissionError):
            d.advance("slo", False, review="r1")
        self.assertIn("canary", d.completed)
        self.assertNotIn("promote", d.completed)


class GitOpsTests(unittest.TestCase):
    def test_conflict(self):
        for owners in [(), ("ci", "argocd"), ("flux", "argocd")]:
            self.assertEqual(
                reconcile("v1", "v1", writers=owners, auto_sync=True, self_heal=True),
                "ownership-conflict",
            )

    def test_self_heal(self):
        self.assertEqual(
            reconcile("v2", "v1", writers=("argocd",), auto_sync=True, self_heal=True),
            "reconcile-from-git",
        )

    def test_manual(self):
        for a, h in [(True, False), (False, True), (False, False)]:
            self.assertEqual(
                reconcile("v2", "v1", writers=("argocd",), auto_sync=a, self_heal=h),
                "review-drift",
            )

    def test_in_sync(self):
        self.assertEqual(
            reconcile("v2", "v2", writers=("argocd",), auto_sync=True, self_heal=True),
            "in-sync",
        )

    def test_missing_image(self):
        with self.assertRaises(ValueError):
            reconcile("", None, writers=("argocd",), auto_sync=True, self_heal=True)

    def test_bad_flag(self):
        with self.assertRaises(ValueError):
            reconcile(
                "v2", "v1", writers=("argocd",), auto_sync="false", self_heal=True
            )


if __name__ == "__main__":
    unittest.main()
