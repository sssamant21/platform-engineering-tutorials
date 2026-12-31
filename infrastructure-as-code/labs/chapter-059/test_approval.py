"""Exercise independent changes to a simulated trusted review record."""

import unittest
from copy import deepcopy
from functools import partial
from pathlib import Path
from approval import permit as authorize, policy, digest, SOURCES

permit = partial(authorize, state_root=Path("/lab"))


class ApprovalTests(unittest.TestCase):
    def setUp(self):
        self.rules = policy()
        self.current = dict(
            environment="dev",
            unit="database",
            source={name: digest(name.encode()) for name in SOURCES},
            backend="/lab/dev/database/terraform.tfstate",
            state=None,
            upstream=digest(b"network"),
            plan=digest(b"plan"),
            terragrunt="0.93.8",
            opentofu="1.11.5",
        )
        self.review = dict(
            evidence=deepcopy(self.current),
            approved=True,
            event="reviewed_commit",
            cloud_credentials=False,
            issued=1000,
        )

    def test_last_valid_second(self):
        self.assertTrue(permit(self.rules, self.review, self.current, 1899))

    def test_expiry_boundary(self):
        self.assertFalse(permit(self.rules, self.review, self.current, 1900))

    def test_future(self):
        self.assertFalse(permit(self.rules, self.review, self.current, 999))

    def test_prod_even_if_review_matches(self):
        self.current["environment"] = "prod"
        self.review["evidence"] = self.current
        self.assertFalse(permit(self.rules, self.review, self.current, 1000))

    def test_disabled_gate(self):
        self.assertFalse(
            permit(
                dict(self.rules, require_approval=False),
                self.review,
                self.current,
                1000,
            )
        )

    def test_extended_expiry(self):
        self.assertFalse(
            permit(
                dict(self.rules, max_age_seconds=901), self.review, self.current, 1000
            )
        )

    def test_missing_review_fields(self):
        for k in self.review:
            r = dict(self.review)
            del r[k]
            self.assertFalse(permit(self.rules, r, self.current, 1000))

    def test_missing_evidence_fields(self):
        for k in self.current:
            c = dict(self.current)
            del c[k]
            self.assertFalse(permit(self.rules, self.review, c, 1000))


def matched_invalid(key, value):
    def test(self):
        current = dict(self.current, **{key: value})
        record = dict(self.review, evidence=deepcopy(current))
        self.assertFalse(permit(self.rules, record, current, 1000))

    return test


for case, key, value in (
    ("prod_path", "backend", "/lab/prod/database/terraform.tfstate"),
    ("other_root", "backend", "/other/dev/database/terraform.tfstate"),
    ("traversal", "backend", "/lab/staging/../dev/database/terraform.tfstate"),
    ("bad_plan", "plan", 1),
    ("bad_upstream", "upstream", "missing"),
    ("bad_source", "source", True),
    ("partial", "source", {"root.hcl": digest(b"source")}),
    ("bad_hash", "source", dict.fromkeys(SOURCES, "z" * 64)),
    ("extra", "source", dict.fromkeys((*SOURCES, "database/x.tf"), digest(b"x"))),
):
    setattr(ApprovalTests, "test_matching_" + case, matched_invalid(key, value))


def mutation(target, key, value):
    def test(self):
        getattr(self, target)[key] = value
        self.assertFalse(permit(self.rules, self.review, self.current, 1000))

    return test


for target, cases in [
    (
        "review",
        dict(approved=1, event="pull_request", cloud_credentials=True, issued=True),
    ),
    (
        "current",
        dict(
            environment="staging",
            unit="network",
            source={"root.hcl": digest(b"edited")},
            backend="/lab/prod/database/terraform.tfstate",
            state=digest(b"applied"),
            upstream=digest(b"new"),
            plan=digest(b"modified"),
            terragrunt="latest",
            opentofu="latest",
        ),
    ),
]:
    for key, value in cases.items():
        setattr(ApprovalTests, "test_changed_" + key, mutation(target, key, value))
