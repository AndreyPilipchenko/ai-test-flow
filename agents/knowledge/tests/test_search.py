import tempfile
import unittest
from pathlib import Path
from unittest import mock

from knowledge import search, sources, validate
from knowledge.tests.samples import SECRET, repositories


class SearchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(temporary.cleanup)
        root = Path(temporary.name)
        repositories(root)
        cls.file = root / "search.db"
        with mock.patch.dict("os.environ", APP_PASSWORD=SECRET):
            sources.build(cls.file, sources.read(root))

    def paths(self, question: str, count: int = 5) -> list[str]:
        return [passage.path for passage in search.search(self.file, question, count)]

    def test_finds_by_words_in_any_form(self):
        self.assertEqual(self.paths("Which lantern did we choose?")[0], "docs/decisions/0001-colour.md")

    def test_finds_a_number(self):
        self.assertIn("ai-test-flow-tests/specs/SPEC-001-letter/spec.md", self.paths("SPEC-001"))
        self.assertIn("end7.", search.search(self.file, "FR-007", 1)[0].text)

    def test_a_passage_comes_back_whole(self):
        passage = search.search(self.file, "sign-in address letter hides criteria", 1)[0]
        self.assertEqual((passage.kind, passage.line, passage.date), ("requirement", 3, "2026-12-20"))

    def test_any_text_is_only_text(self):
        for question in ('"', "a AND", "NEAR(", "title:x OR *", "'; drop table passages; --", "", "?", "the of and", "x" * 5000, "Straße 日本語"):
            with self.subTest(question[:20]):
                self.assertIsInstance(search.search(self.file, question, 5), list)
        self.assertTrue(self.paths("lantern"))

    def test_filler_words_alone_find_nothing(self):
        self.assertEqual(self.paths("What is it and how do we do that?"), [])

    def test_returns_at_most_the_wanted_number(self):
        self.assertEqual(len(self.paths("rule number word", 2)), 2)

    def test_a_missing_file_is_named(self):
        with self.assertRaisesRegex(sources.Refused, "update"):
            search.search(self.file.with_name("other.db"), "x", 5)

    # Validation

    def check(self, *questions) -> validate.Report:
        return validate.check_search(self.file, [{"id": f"Q-{i}", "heldBack": False, **question} for i, question in enumerate(questions, 1)])

    def test_measures_the_first_five_and_the_rank(self):
        blue = {"path": "docs/decisions/0001-colour.md", "text": "blue lanterns"}
        report = self.check({"question": "lantern", "places": [blue]}, {"question": "disk", "places": [blue]}, {"question": "pizza", "places": []})
        self.assertEqual((report.found, report.asked, report.rank, report.missed, report.gone), (1, 2, 1.0, ["Q-2"], []))

    def test_the_place_must_be_exact_not_only_the_file(self):
        lamp = "docs/features/001-lamp/spec.md"
        report = self.check({"question": "FR-009", "places": [{"path": lamp, "text": "end9."}]}, {"question": "Lamp", "places": [{"path": lamp, "text": "no such words"}]})
        self.assertEqual((report.found, report.gone), (1, ["Q-2: docs/features/001-lamp/spec.md, \"no such words\""]))

    def test_held_back_questions_count_only_in_the_final_report(self):
        questions = [{"id": "Q-1", "question": "lantern", "places": [{"path": "docs/decisions/0001-colour.md", "text": "blue"}], "heldBack": True}]
        self.assertEqual(validate.check_search(self.file, questions).asked, 0)
        self.assertEqual(validate.check_search(self.file, questions, final=True).asked, 1)

    def test_the_committed_questions_have_the_right_form(self):
        questions = validate.load()
        self.assertEqual(len({question["id"] for question in questions}), len(questions))
        for question in questions:
            self.assertEqual(question.keys(), {"id", "question", "places", "heldBack"})
            for place in question["places"]:
                self.assertEqual(place.keys(), {"path", "text"})


if __name__ == "__main__":
    unittest.main()
