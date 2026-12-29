import unittest

from organizer import plan, preview

DAY = "2024-02-29"


class PlanTests(unittest.TestCase):
    def test_month(self):
        self.assertEqual(plan([("a.jpg", DAY)]), {"a.jpg": "2024-02/a.jpg"})

    def test_no_work(self):
        self.assertEqual(plan([]), {})
        self.assertEqual(plan([("2024-02/a.jpg", DAY)]), {})

    def test_second_pass(self):
        photos = [("a.jpg", DAY), ("b.png", "2024-03-01")]
        self.assertEqual(plan(preview(photos)), {})
        self.assertEqual(photos[0][0], "a.jpg")

    def test_invalid_date(self):
        for day in ("", "2023-02-29", "20240229"):
            with self.subTest(day=day), self.assertRaises(ValueError):
                plan([("a.jpg", day)])

    def test_invalid_source(self):
        for path in ("../a.jpg", "/a.jpg", "a.txt", "x//a.png"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                plan([(path, DAY)])

    def test_collision(self):
        with self.assertRaises(ValueError):
            plan([("park/a.jpg", DAY), ("beach/a.jpg", DAY)])

    def test_occupied(self):
        with self.assertRaises(ValueError):
            plan([("a.jpg", DAY), ("2024-02/a.jpg", "2024-03-01")])

    def test_repeat(self):
        with self.assertRaises(ValueError):
            plan([("a.jpg", DAY), ("a.jpg", DAY)])
