"""validate_annotation_levels -- the server-side half of the XSS fix.

Escaping in the browser protects whoever renders the data; rejecting unknown
level names keeps it out of the database in the first place, which also covers
clients that never run our JavaScript.
"""

import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import Aborted, load_functions  # noqa: E402

KNOWN = ["minor", "major", "gravã"]


def build(level_names=None):
    repo = types.SimpleNamespace(get_error_level_names=lambda: list(KNOWN if level_names is None else level_names))
    ns = load_functions(["validate_annotation_levels"], {"db_repo": repo})
    return ns["validate_annotation_levels"]


def ann(level):
    return types.SimpleNamespace(start=0, end=1, level=level)


class ValidateAnnotationLevels(unittest.TestCase):
    def setUp(self):
        self.validate = build()

    def assertRejected(self, annotations):
        with self.assertRaises(Aborted) as ctx:
            self.validate(annotations)
        self.assertEqual(ctx.exception.code, 400)
        return ctx.exception

    def test_no_annotations_is_fine(self):
        self.assertIsNone(self.validate([]))

    def test_known_levels_pass(self):
        self.assertIsNone(self.validate([ann("minor"), ann("major")]))

    def test_level_with_diacritics_passes(self):
        self.assertIsNone(self.validate([ann("gravã")]))

    def test_unknown_level_is_rejected(self):
        self.assertRejected([ann("catastrophic")])

    def test_matching_is_exact_not_case_insensitive(self):
        self.assertRejected([ann("Minor")])
        self.assertRejected([ann("MAJOR")])

    def test_markup_in_a_level_never_reaches_the_database(self):
        self.assertRejected([ann('x"><img src=q onerror=alert(1)>')])
        self.assertRejected([ann('x" onmouseover="alert(1)')])

    def test_css_breakout_in_a_level_is_rejected(self):
        self.assertRejected([ann("a;}b{color:red")])

    def test_a_bad_level_among_good_ones_is_caught(self):
        self.assertRejected([ann("minor"), ann("major"), ann("bogus")])

    def test_empty_level_is_rejected(self):
        self.assertRejected([ann("")])

    def test_rejection_names_the_offending_level(self):
        err = self.assertRejected([ann("bogus")])
        self.assertIn("bogus", str(err.description))

    def test_the_valid_set_comes_from_the_database(self):
        # an installation that renamed its levels must still validate
        validate = build(["usoara", "grava"])
        self.assertIsNone(validate([ann("usoara")]))
        with self.assertRaises(Aborted):
            validate([ann("minor")])

    def test_no_levels_configured_rejects_everything(self):
        validate = build([])
        with self.assertRaises(Aborted):
            validate([ann("minor")])


if __name__ == "__main__":
    unittest.main(verbosity=2)
