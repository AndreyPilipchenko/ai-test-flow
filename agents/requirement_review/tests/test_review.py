import io
import json
import os
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import settings
from connections import Cancelled
from knowledge import sources
from knowledge.sources import Passage
from requirement_review import points, review
from requirement_review.tests.test_points import DRAFT, Fake, point, reply
from root_cause import start
from root_cause.tests.samples import CONFIG_FILE

UNCLEAR = point()
NICE = point("testability", (0, "The letter looks nice."), problem="An opinion.", question="What must be visible?")
CONFLICT = point("conflict", (0, "The letter shows the sign-in address."), (1, "The letter hides the sign-in address."), problem="SPEC-001 says the opposite.", question="Which one is right?")


def passage(kind, path, text, title="Letters"):
    return Passage(kind, path, title, text, 5, f"https://github.com/{path}#L5", "2026-12-20")


RULE = passage("requirement", "ai-test-flow-tests/specs/SPEC-001-letter/spec.md", "- **AC-1:** The letter hides the sign-in address.")
OLD = passage("requirement", "ai-test-flow-tests/specs/SPEC-101-old-name/spec.md", "- **AC-1:** An older letter with a sign-in address.")
ARTICLE = passage("help center", "help-center/17-letters", "A letter shows who wrote it.")
FINDING = passage("finding", "findings/F-001/finding.md", "The letter showed the sign-in address.")
OTHERS = [passage(kind, f"x/{kind}.md", "A letter with a sign-in address that looks nice.") for kind in ("test", "result", "decision", "documentation")]


class ReviewTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.knowledge = self.root / "agent-runs" / "knowledge" / "search.db"
        self.draft = self.root / "drafts" / "SPEC-101-letters" / "spec.md"
        self.draft.parent.mkdir(parents=True)
        self.draft.write_text(DRAFT, encoding="utf-8")
        self.replies, self.requests = [reply(CONFLICT, UNCLEAR, NICE)], []
        for patch in (mock.patch.object(review, "KNOWLEDGE", self.knowledge), mock.patch.object(start, "ROOT", self.root), mock.patch.object(settings, "FILE", CONFIG_FILE),
                      mock.patch.object(start, "run_container", self.container), mock.patch.object(sources, "mask", side_effect=lambda texts: [text.replace("s3cret", "[REDACTED]") for text in texts])):  # fmt: skip
            patch.start()
            self.addCleanup(patch.stop)
        sources.build(self.knowledge, [RULE, OLD, ARTICLE, FINDING, *OTHERS])

    def container(self, evidence, output, arguments, module, agent):
        self.assertEqual((module, agent, sorted(path.name for path in evidence.iterdir())), ("requirement_review.points", "requirement-review", ["config.toml", "request.json"]))
        self.requests.append(json.loads((evidence / "request.json").read_text(encoding="utf-8")))
        points.main([*arguments, "--evidence", str(evidence), "--output", str(output)], Fake(*self.replies))

    def go(self, *typed, new=False):
        """Types these lines. When there are no more, the owner presses Ctrl+C."""
        with redirect_stdout(io.StringIO()) as output, mock.patch("builtins.input", side_effect=[*typed, KeyboardInterrupt]):
            code = review.main([str(self.draft), *(["--new"] if new else [])])
        return code, output.getvalue()

    def saved(self):
        return [json.loads(file.read_text(encoding="utf-8")) for file in sorted((self.root / "agent-runs" / "requirements").glob("*/review.json"))]

    def states(self):
        return [entry["state"] for entry in self.saved()[-1]["points"]]

    # Which passages the model gets

    def test_all_requirements_and_what_fits_but_no_tests_and_framework_documents(self):
        self.go()
        paths = [entry["path"] for entry in self.requests[0]["passages"]]
        self.assertEqual(paths[0], RULE.path)
        self.assertEqual(sorted(paths[1:]), sorted([ARTICLE.path, FINDING.path]))

    def test_the_number_of_passages_is_limited_but_no_requirement_is_lost(self):
        many = [passage("help center", f"help-center/{number}", f"A letter number {number} looks nice.") for number in range(60)]
        rules = [passage("requirement", f"ai-test-flow-tests/specs/SPEC-0{number}-x/spec.md", f"Rule {number} about pizza.") for number in range(10, 31)]
        sources.build(self.knowledge, many + rules)
        self.replies = [reply()]
        text = self.go()[1]
        kinds = [entry["kind"] for entry in self.requests[0]["passages"]]
        self.assertEqual((len(kinds), kinds.count("requirement")), (40, 21))
        self.assertIn("more than half", text)
        self.assertEqual(len({entry["path"] for entry in self.requests[0]["passages"]}), 40)

    # Starting

    def test_shows_points_with_quotes_places_date_and_cost(self):
        code, text = self.go()
        self.assertEqual(code, 0, text)
        for wanted in ("1. Conflict: SPEC-001 says the opposite.", "2. Clarification needed: It is not clear.", "3. Testability concern: An opinion.", "Does it include burning?",
                       'Draft, line 3: "The letter shows the sign-in address."', '"The letter hides the sign-in address."', "Letters (requirement, 2026-12-20)", RULE.link,
                       f"Knowledge base of {time.strftime('%Y-%m-%d')}", "Cost: $0.25"):  # fmt: skip
            self.assertIn(wanted, text)

    def test_no_points_does_not_mean_complete(self):
        self.replies = [reply()]
        code, text = self.go()
        self.assertEqual(code, 0)
        self.assertIn("No points found. This does not prove that the draft is complete", text)

    def test_at_most_ten_points_are_shown(self):
        lines = [f"- **AC-{number}:** Letter number {number:03} looks nice." for number in range(1, 14)]
        self.draft.write_text("# SPEC-101: Letters\n\n" + "\n".join(lines) + "\n", encoding="utf-8")
        self.replies = [reply(*(point("testability", (0, f"Letter number {number:03} looks nice.")) for number in range(1, 14)))]
        text = self.go()[1]
        self.assertEqual(len(self.saved()[0]["points"]), 10)
        self.assertIn("3 more points were found and are not shown", text)

    def test_says_how_many_points_were_left_out(self):
        wrong = point("clarification", (0, "Nobody can burn a letter."))
        self.replies = [reply(NICE, wrong), reply(wrong), reply(wrong)]
        self.assertIn("1 point was left out, because its quote could not be proven", self.go()[1])

    def test_refused_before_any_cost(self):
        def text(content):
            return lambda: self.draft.write_text(content, encoding="utf-8")

        for name, prepare, why in (
            ("rough idea", text("# Labels\n\nMaybe test labels.\n"), "heading must start with"),
            ("no criteria", text("# SPEC-101: Letters\n\nMaybe.\n"), "no acceptance criteria"),
            ("empty", text(""), "no acceptance criteria"),
            ("not text", lambda: self.draft.write_bytes(b"\xff\xfe\x00"), "cannot be read"),
            ("secret", text(DRAFT + "\nThe password is s3cret.\n"), "holds a real secret"),
            ("no file", lambda: self.draft.unlink(), "cannot be read"),
            ("no knowledge base", lambda: (text(DRAFT)(), self.knowledge.unlink()), "Run update first"),
        ):
            with self.subTest(name):
                prepare()
                code, output = self.go()
                self.assertEqual((code, self.requests, self.saved()), (2, [], []))
                self.assertIn(why, output)
                self.assertNotIn("s3cret", output)
        self.assertFalse((self.root / "agent-runs" / "requirements").exists())

    def test_the_examples_have_the_right_format_and_the_rough_idea_is_refused(self):
        examples = Path(review.__file__).parent / "examples"
        expected = json.loads((examples / "expected.json").read_text(encoding="utf-8"))
        self.assertEqual(sum(len(found) for found in expected["drafts"].values()), 10)
        for name, planted in expected["drafts"].items():
            text = review.read_draft(examples / name / "spec.md")
            for entry in planted:
                self.assertTrue(any(entry["quote"] in line for line in text.splitlines()), entry["quote"])
        with self.assertRaises(sources.Refused):
            review.read_draft(examples / expected["refused"]["draft"] / "spec.md")

    def test_a_cancelled_review_says_why_and_the_next_start_begins_again(self):
        self.replies = [Cancelled("The cost limit is reached")]
        code, text = self.go()
        self.assertEqual((code, self.saved()), (1, []))
        self.assertIn("The cost limit is reached", text)
        self.replies = [reply(NICE)]
        self.assertEqual(self.go()[0], 0)
        self.assertEqual(len(self.requests), 2)

    def test_a_secret_in_the_result_is_not_shown(self):
        self.replies = [reply(point(problem="It names s3cret."))]
        code, text = self.go()
        self.assertEqual((code, self.saved()), (2, []))
        self.assertNotIn("s3cret", text)
        self.assertNotIn("s3cret", "".join(path.read_text(encoding="utf-8") for path in (self.root / "agent-runs" / "requirements").rglob("*") if path.is_file()))

    def test_keeps_the_record_without_the_request_folder(self):
        self.go()
        folder, = (self.root / "agent-runs" / "requirements").iterdir()
        self.assertFalse((folder / "evidence").exists())
        self.assertIn('"step": "end"', (folder / "output" / "run.jsonl").read_text(encoding="utf-8"))

    # Answers

    def test_answers_are_saved_one_by_one_and_continuing_is_free(self):
        self.go("The address must be hidden")
        self.assertEqual(self.states(), ["answered", "open", "open"])
        self.assertEqual(self.saved()[0]["points"][0]["answer"], "The address must be hidden")
        code, text = self.go("ja, auch verbrennen", "/open")
        self.assertEqual((code, len(self.requests), len(self.saved())), (0, 1, 1))
        self.assertIn("Your answer: The address must be hidden", text)
        self.assertEqual(self.states(), ["answered", "answered", "left open"])

    def test_the_word_no_is_an_answer_and_not_a_choice(self):
        self.go("no", "/fine", "/OPEN")
        self.assertEqual(self.states(), ["answered", "not a problem", "left open"])
        self.assertEqual(self.saved()[0]["points"][0]["answer"], "no")

    def test_enter_means_later_and_an_unknown_choice_is_asked_again(self):
        text = self.go("", "/what", "because", "")[1]
        self.assertEqual(self.states(), ["open", "answered", "open"])
        self.assertIn("/open", text)

    def test_an_answer_can_be_changed(self):
        self.go("first", "second", "/fine", "1", "better", "3", "/open", "")
        self.assertEqual(self.states(), ["answered", "answered", "left open"])
        self.assertEqual(self.saved()[0]["points"][0]["answer"], "better")
        self.go("2", "/fine", "9", "x", "")
        self.assertEqual(self.states(), ["answered", "not a problem", "left open"])
        self.assertNotIn("answer", self.saved()[0]["points"][1])

    def test_enter_keeps_an_answer_that_was_chosen_for_a_change(self):
        self.go("first", "", "", "1", "", "")
        self.assertEqual(self.states(), ["answered", "open", "open"])

    def test_a_secret_in_an_answer_is_refused_and_asked_again(self):
        text = self.go("it is s3cret", "it is hidden")[1]
        self.assertIn("holds a real secret", text)
        self.assertEqual(self.saved()[0]["points"][0]["answer"], "it is hidden")

    def test_a_closed_terminal_ends_like_ctrl_c(self):
        with redirect_stdout(io.StringIO()) as output, mock.patch("builtins.input", side_effect=EOFError):
            self.assertEqual(review.main([str(self.draft)]), 0)
        self.assertIn("3 points are open", output.getvalue())

    # Changed drafts and new reviews

    def test_a_changed_draft_marks_points_whose_text_is_gone(self):
        self.go("hidden")
        self.draft.write_text(DRAFT.replace("Nobody can change a letter.", "Nobody can burn a letter."), encoding="utf-8")
        text = self.go("a blue frame")[1]
        self.assertIn("The draft changed since this review", text)
        self.assertIn("2. Clarification needed (outdated", text)
        self.assertEqual([entry["state"] for entry in self.saved()[0]["points"]], ["answered", "open", "answered"])
        self.assertEqual(len(self.requests), 1)

    def test_other_line_endings_are_no_change(self):
        self.go()
        self.draft.write_bytes(DRAFT.replace("\n", "\r\n").encode())
        self.assertNotIn("changed since", self.go()[1])

    def test_new_reviews_again_and_not_a_problem_stays_away(self):
        self.go("hidden", "/fine")
        text = self.go(new=True)[1]
        self.assertEqual((len(self.requests), len(self.saved())), (2, 2))
        self.assertEqual(self.requests[1]["notProblems"], [{"kind": "clarification", "quote": "Nobody can change a letter.", "others": []}])
        self.assertNotIn("It is not clear.", text)
        # Also in the review after the next one.
        self.go(new=True)
        self.assertEqual(len(self.requests[2]["notProblems"]), 1)
        self.assertEqual(self.go()[0], 0)
        self.assertEqual(len(self.requests), 3)

    def test_two_drafts_have_their_own_reviews(self):
        self.go("hidden")
        other = self.root / "drafts" / "SPEC-102-cards" / "spec.md"
        other.parent.mkdir()
        other.write_text(DRAFT.replace("SPEC-101", "SPEC-102"), encoding="utf-8")
        self.draft = other
        self.go()
        self.assertEqual((len(self.requests), len(self.saved())), (2, 2))

    def test_the_draft_itself_never_changes(self):
        before = os.stat(self.draft).st_mtime_ns
        self.go("hidden", "/open", "/fine", "")
        self.assertEqual((self.draft.read_text(encoding="utf-8"), os.stat(self.draft).st_mtime_ns), (DRAFT, before))


if __name__ == "__main__":
    unittest.main()
