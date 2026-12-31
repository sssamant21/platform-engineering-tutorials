import unittest
from dataclasses import replace
from itertools import product
from recovery_gate import DrillEvidence, assess
from drill import SCOPE, EVIDENCE, OUTCOME, preflight, review
from worker_drill import run


def check(**updates):
    return review("DR-118", SCOPE, EVIDENCE, replace(OUTCOME, **updates))


class Safety(unittest.TestCase):
    def test_all_flags(self):
        names = list(DrillEvidence.__annotations__)[10:]
        self.assertEqual(len(names), 14)
        for flags in product((False, True), repeat=14):
            evidence = replace(EVIDENCE, **dict(zip(names, flags)))
            result = assess(evidence)
            self.assertEqual(result["decision"] == "REVIEW_READY",
                             all(flags[:12]) and not any(flags[12:]))
            self.assertEqual(result["score"], 20 + 10 * sum(flags[:8]))

    def test_types(self):
        for field, value in vars(EVIDENCE).items():
            for bad in {bool: (None, 0, "false"), int: (True, 1.2, "0"), str: (" ", None)}[type(value)]:
                with self.assertRaises(ValueError):
                    assess(replace(EVIDENCE, **{field: bad}))

    def test_binding(self):
        for changes in (dict(environment="dev"), dict(tenant="other", authorized_tenant="other"),
                        dict(approved_fault="unknown", proposed_fault="unknown"),
                        dict(measured_rpo_seconds=61, target_rpo_seconds=62),
                        dict(measured_rto_seconds=301, target_rto_seconds=302)):
            self.assertEqual(assess(replace(EVIDENCE, **changes))["decision"], "NO_GO")

    def test_scope(self):
        self.assertFalse(preflight("DR-118", SCOPE))
        for field, value in vars(SCOPE).items():
            new = {bool: not value, str: "wrong", int: 99}[type(value)]
            self.assertTrue(preflight("DR-118", replace(SCOPE, **{field: new})), field)

    def test_bounds(self):
        for targets, duration, env in product((0, 1, 2), (0, 1, 60, 61), ("dev", "stage", "prod")):
            scope = replace(SCOPE, targets=targets, duration_seconds=duration, environment=env)
            self.assertEqual(not preflight("DR-118", scope),
                             targets == 1 and 1 <= duration <= 60 and env == "stage")

    def test_objectives(self):
        for elapsed, gap in product((299, 300, 301), (59, 60, 61)):
            evidence = replace(EVIDENCE, measured_rto_seconds=elapsed, measured_rpo_seconds=gap)
            outcome = replace(OUTCOME, service_verified=1000 + elapsed, last_recovered_commit=1000 - gap)
            result = review("DR-118", SCOPE, evidence, outcome)
            self.assertEqual(result["decision"] == "REVIEW_READY", elapsed <= 300 and gap <= 60)

    def test_zero_rpo(self):
        scope = replace(SCOPE, drill_id="DR-LOCAL", tenant="team-b", resource="ledger-stage",
                        fault="worker_exit")
        evidence = replace(EVIDENCE, drill_id="DR-LOCAL", tenant="team-b", authorized_tenant="team-b",
                           proposed_fault="worker_exit", approved_fault="worker_exit",
                           target_rpo_seconds=0, measured_rpo_seconds=0,
                           target_rto_seconds=30, measured_rto_seconds=10)
        outcome = replace(OUTCOME, resource="ledger-stage", drill_id="DR-LOCAL", fault_duration=1,
                          all_acknowledged_present=True, service_verified=1010, fenced=0, promoted=0)
        self.assertEqual(review("DR-LOCAL", scope, evidence, outcome)["decision"], "REVIEW_READY")
        missing = replace(outcome, all_acknowledged_present=False, last_recovered_commit=1000)
        self.assertIn("zero_loss", review("DR-LOCAL", scope, evidence, missing)["failed_controls"])

    def test_observation_overrides(self):
        for changes in (dict(fenced=1100), dict(promoted=1049), dict(sequence_verified=False),
                        dict(old_writer_denied=False), dict(telemetry_continuous=False),
                        dict(abort_triggered=True), dict(baseline_restored=False),
                        dict(resource="other"), dict(fault_duration=61), dict(service_verified=1301),
                        dict(last_recovered_commit=939)):
            result = check(**changes)
            self.assertEqual((result["score"], result["decision"]), (100, "NO_GO"))

    def test_bad_timeline(self):
        for changes in (dict(last_recovered_commit=1001), dict(service_verified=999),
                        dict(abort_triggered=None), dict(promoted=True)):
            with self.assertRaises(ValueError):
                check(**changes)

    def test_worker_exit(self):
        for checkpoint in ("after_debit", "before_commit"):
            self.assertEqual(run(checkpoint), ([100, 100], [1]))
        self.assertEqual(run("after_commit"), ([75, 125], [1, 2]))
