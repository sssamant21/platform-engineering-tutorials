import json, unittest
from pathlib import Path
from change_gate import decide

SAFE = json.loads((Path(__file__).parent / "fixtures/change-safe.json").read_text())


def evaluate(change):
    return decide(change, alert="OK", budget_exhausted=False)


class ChangeGateTests(unittest.TestCase):
    def result(self, expected, **changes):
        self.assertEqual(evaluate(dict(SAFE, **changes)), expected)

    def test_safe(self):
        self.result("PROCEED")

    def test_production(self):
        self.result("HOLD", environment="production")

    def test_medium(self):
        self.result("HOLD", risk="medium")

    def test_destructive(self):
        self.result("QUARANTINE", destructive=True)

    def test_database(self):
        self.result("QUARANTINE", database=True)

    def test_high(self):
        self.result("QUARANTINE", risk="high")

    def test_critical(self):
        self.result("QUARANTINE", risk="critical")

    def test_stale(self):
        self.result("QUARANTINE", telemetry_fresh=False)

    def test_no_state(self):
        self.result("QUARANTINE", state_preserved=False)

    def test_incident(self):
        self.result("HOLD", critical_incident=True)

    def test_slo(self):
        self.result("HOLD", slo_healthy=False)

    def test_approval(self):
        self.result("HOLD", approved=False)

    def test_invalid(self):
        self.assertEqual(evaluate(None), "QUARANTINE")

    def test_missing(self):
        self.assertEqual(evaluate({}), "QUARANTINE")

    def test_bool_type(self):
        self.result("QUARANTINE", destructive="false")

    def test_unknown_env(self):
        self.result("QUARANTINE", environment="unknown")


if __name__ == "__main__":
    unittest.main()
