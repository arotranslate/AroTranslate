"""normalize_stars -- the rating used to reach the database as whatever the
client sent. Radio inputs send strings, and an empty form sent [], which then
overwrote a stored rating with a list."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import Aborted, load_functions  # noqa: E402

normalize_stars = load_functions(["normalize_stars"])["normalize_stars"]


class NormalizeStars(unittest.TestCase):
    def assertRejected(self, value):
        with self.assertRaises(Aborted) as ctx:
            normalize_stars(value)
        self.assertEqual(ctx.exception.code, 400)
        return ctx.exception

    def test_absent_rating_stays_absent(self):
        self.assertIsNone(normalize_stars(None))

    def test_whole_numbers_pass_through(self):
        for n in (1, 2, 3, 4, 5):
            self.assertEqual(normalize_stars(n), n)

    def test_strings_from_radio_inputs_become_numbers(self):
        for text, number in (("1", 1), ("2", 2), ("3", 3), ("4", 4), ("5", 5)):
            value = normalize_stars(text)
            self.assertEqual(value, number)
            self.assertIsInstance(value, int)
            self.assertNotIsInstance(value, str)

    def test_surrounding_spaces_are_tolerated(self):
        self.assertEqual(normalize_stars(" 4 "), 4)

    def test_empty_list_is_rejected(self):
        # the shape the form sent when nothing was selected
        self.assertRejected([])

    def test_other_containers_are_rejected(self):
        self.assertRejected({})
        self.assertRejected([3])
        self.assertRejected(("3",))

    def test_booleans_are_rejected(self):
        # bool is a subclass of int, so this needs its own guard
        self.assertRejected(True)
        self.assertRejected(False)

    def test_out_of_range_is_rejected(self):
        for n in (0, 6, -1, 100, -100):
            self.assertRejected(n)

    def test_non_numeric_text_is_rejected(self):
        for text in ("", " ", "abc", "3.7", "0x3", "five", "٤٤٤٤"):
            self.assertRejected(text)

    def test_floats_are_truncated_into_range(self):
        self.assertEqual(normalize_stars(3.7), 3)
        self.assertEqual(normalize_stars(5.0), 5)

    def test_float_below_one_is_rejected(self):
        self.assertRejected(0.9)

    def test_rejection_explains_itself(self):
        err = self.assertRejected(9)
        self.assertIn("between 1 and 5", str(err.description))

    def test_zero_and_none_are_not_confused(self):
        # falsy both, but only one of them means "no rating given"
        self.assertIsNone(normalize_stars(None))
        self.assertRejected(0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
