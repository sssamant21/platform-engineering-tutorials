import unittest

from stock import report, unavailable


class StockTests(unittest.TestCase):
    def test_local_ids(self):
        result = report({"A": lambda: [(42, 2)], "B": lambda: [(42, 0)]})
        self.assertEqual(result["stock"], {("A", 42): 2, ("B", 42): 0})
        self.assertTrue(result["complete"])

    def test_timeout_is_unknown(self):
        result = report({"A": unavailable, "B": lambda: [(42, 1)]})
        self.assertFalse(result["complete"])
        self.assertEqual(result["missing"], ["A"])
        self.assertNotIn(("A", 42), result["stock"])

    def test_all_missing(self):
        self.assertFalse(report({"A": unavailable})["complete"])

    def test_empty_response(self):
        self.assertTrue(report({"A": list})["complete"])

    def test_empty_configuration(self):
        with self.assertRaises(ValueError):
            report({})

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            report({"A": lambda: [(1, 1), (1, 2)]})

    def test_invalid_quantity(self):
        for quantity in (-1, True, 1.5):
            with self.subTest(quantity=quantity), self.assertRaises(ValueError):
                report({"A": lambda: [(1, quantity)]})

    def test_invalid_id(self):
        with self.assertRaises(ValueError):
            report({"A": lambda: [(False, 2)]})
