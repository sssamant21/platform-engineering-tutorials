import unittest
from scorecard import WEIGHTS, weighted_score

class ScorecardTests(unittest.TestCase):
    def test_perfect_score(self):
        self.assertEqual(weighted_score({k: 5 for k in WEIGHTS}), 5.0)

    def test_minimum_score(self):
        self.assertEqual(weighted_score({k: 1 for k in WEIGHTS}), 1.0)

    def test_invalid_weight_sum(self):
        with self.assertRaises(ValueError):
            weighted_score({k: 3 for k in WEIGHTS}, {k: 1 for k in WEIGHTS})

    def test_missing_criterion(self):
        with self.assertRaises(ValueError):
            weighted_score({"coverage": 5})

    def test_invalid_score(self):
        with self.assertRaises(ValueError):
            weighted_score({k: (6 if k == "coverage" else 3) for k in WEIGHTS})

    def test_example_profiles(self):
        for values, expected in [
            ([5,4,4,4,4,5,4,4], 4.30),
            ([4,5,4,4,4,4,5,2], 4.15),
            ([2,4,4,4,5,4,5,3], 3.75),
        ]:
            self.assertEqual(weighted_score(dict(zip(WEIGHTS, values))), expected)

    def test_invalid_weights(self):
        for value in ("100", None, True, -1, float("inf"), float("nan")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                weighted_score({"a": 4, "b": 3}, {"a": value, "b": 99})

    def test_invalid_scores(self):
        for value in (True, None, "4", float("inf"), float("nan"), 0):
            with self.subTest(value=value), self.assertRaises(ValueError):
                weighted_score({"a": value}, {"a": 100})

    def test_wrong_containers(self):
        for scores, weights in [(None, {"a": 100}), ({"a": 2}, [100])]:
            with self.assertRaises(ValueError):
                weighted_score(scores, weights)

    def test_zero_weight_and_fraction(self):
        self.assertEqual(weighted_score({"a": 1, "b": 4.5}, {"a": 0, "b": 100}), 4.5)

if __name__ == "__main__":
    unittest.main()
