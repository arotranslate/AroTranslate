"""Editing a review must not erase the parts you did not edit.

The PATCH route used to read data.get("stars", []) and data.get("feedback", []),
so a client that sent neither -- which the edit page does when the reviewer only
changes a highlight -- wrote the empty list over both stored values. Reproduced
live before the fix: stars=5, feedback="initial" came back as [] and [].

The repository already skipped None fields, so the fix was to let None through.
These checks pin both halves: the route's defaults and the repository's skipping.
"""

import ast
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import load_functions, tree  # noqa: E402

REPO = "services/db_repository.py"


class Collection:
    def __init__(self, matched=1, modified=1):
        self.calls = []
        self._matched = matched
        self._modified = modified

    def update_one(self, query, update):
        self.calls.append((query, update))
        return types.SimpleNamespace(matched_count=self._matched, modified_count=self._modified)


def build_repo_update(matched=1, modified=1):
    collection = Collection(matched, modified)
    ns = load_functions(["update_annotation"], {
        "ObjectId": lambda v: f"oid:{v}",
        "logger": types.SimpleNamespace(warning=lambda *a: None, info=lambda *a: None, error=lambda *a: None),
    }, rel=REPO)
    fake_self = types.SimpleNamespace(_annotations_collection=collection)
    return ns["update_annotation"].__get__(fake_self), collection


class RepositorySkipsUntouchedFields(unittest.TestCase):
    def setUp(self):
        self.update, self.collection = build_repo_update()

    def fields_written(self):
        self.assertEqual(len(self.collection.calls), 1)
        return self.collection.calls[0][1]["$set"]

    def test_nothing_supplied_writes_nothing(self):
        result = self.update("id1", "secret")
        self.assertEqual(self.collection.calls, [])
        self.assertFalse(result["modified"])

    def test_only_the_supplied_field_is_written(self):
        self.update("id1", "secret", feedback="nou")
        self.assertEqual(self.fields_written(), {"feedback": "nou"})

    def test_a_rating_alone_does_not_touch_the_comment(self):
        self.update("id1", "secret", stars=5)
        self.assertEqual(self.fields_written(), {"stars": 5})
        self.assertNotIn("feedback", self.fields_written())

    def test_a_comment_alone_does_not_touch_the_rating(self):
        self.update("id1", "secret", feedback="doar text")
        self.assertNotIn("stars", self.fields_written())

    def test_annotations_alone_touch_neither(self):
        ann = types.SimpleNamespace(to_dict=lambda: {"start": 0, "end": 1, "level": "minor"})
        self.update("id1", "secret", annotations=[ann])
        written = self.fields_written()
        self.assertEqual(list(written), ["annotations"])
        self.assertEqual(written["annotations"], [{"start": 0, "end": 1, "level": "minor"}])

    def test_an_empty_annotation_list_does_clear_them(self):
        # distinct from None: the reviewer removed every highlight
        self.update("id1", "secret", annotations=[])
        self.assertEqual(self.fields_written(), {"annotations": []})

    def test_the_private_id_is_part_of_the_query(self):
        self.update("id1", "secret", feedback="x")
        query = self.collection.calls[0][0]
        self.assertEqual(query["private_id"], "secret")
        self.assertEqual(query["_id"], "oid:id1")

    def test_a_wrong_private_id_reports_no_match(self):
        update, _ = build_repo_update(matched=0, modified=0)
        self.assertFalse(update("id1", "gresit", feedback="x")["matched"])


class RouteDefaults(unittest.TestCase):
    """The route has to hand None down, not a placeholder."""

    def setUp(self):
        self.route = next(n for n in ast.walk(tree())
                          if isinstance(n, ast.FunctionDef) and n.name == "update_annotation")
        self.src = ast.unparse(self.route)

    def test_feedback_has_no_default(self):
        self.assertIn("feedback = data.get('feedback')", self.src)

    def test_no_empty_list_defaults_remain(self):
        self.assertNotIn("data.get('feedback', [])", self.src)
        self.assertNotIn("data.get('stars', [])", self.src)

    def test_the_rating_goes_through_normalisation(self):
        self.assertIn("normalize_stars(data.get('stars'))", self.src)

    def test_levels_are_validated_before_writing(self):
        self.assertIn("validate_annotation_levels(annotations)", self.src)

    def test_annotations_stay_none_when_absent(self):
        # so that the repository leaves the stored highlights alone
        self.assertIn("annotations_data = data.get('annotations')", self.src)
        self.assertIn("annotations = None", self.src)

    def test_the_create_route_still_defaults_sensibly(self):
        create = next(n for n in ast.walk(tree())
                      if isinstance(n, ast.FunctionDef) and n.name == "create_annotation")
        src = ast.unparse(create)
        self.assertIn("feedback = data.get('feedback', '')", src)
        self.assertIn("normalize_stars(data.get('stars'))", src)
        self.assertIn("validate_annotation_levels(annotations)", src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
