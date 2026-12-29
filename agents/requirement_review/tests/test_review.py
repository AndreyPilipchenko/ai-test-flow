import ast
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
from requirement_review import points, review, wording
from requirement_review.tests import test_wording
from requirement_review.tests.test_points import DRAFT, Fake, point, reply
from requirement_review.tests.test_wording import change, clash, decision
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
TODAY = time.strftime("%Y-%m-%d")
# Answers 1 and 2 change the lines 3 and 4. Point 3 is left open.
WORDING = test_wording.reply([change(3, "- **AC-1:** The letter hides the sign-in address.", 1), change(4, "- **AC-2:** Nobody can change or burn a letter.", 2)],
                             [decision(1, "The address is always hidden.", "AC-1"), decision(2, "Burning counts as a change.", "AC-2")])  # fmt: skip
ACCEPTED = DRAFT.replace("shows the sign-in", "hides the sign-in").replace("change a letter", "change or burn a letter") + f"""
## Sources

| Source | Used for |
|---|---|
| Decision of the owner, {TODAY} | The address is always hidden (AC-1) |
| Decision of the owner, {TODAY} | Burning counts as a change (AC-2) |

## Open questions

- What must be visible?
"""
OFFER = "Get new wording from your answers?"
DECIDED = ("hidden", "ja, auch verbrennen", "/open", "")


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
        self.wordings = [WORDING]
        for patch in (mock.patch.object(review, "KNOWLEDGE", self.knowledge), mock.patch.object(start, "ROOT", self.root), mock.patch.object(settings, "FILE", CONFIG_FILE),
                      mock.patch.object(start, "run_container", self.container), mock.patch.object(sources, "mask", side_effect=lambda texts: [text.replace("s3cret", "[REDACTED]") for text in texts])):  # fmt: skip
            patch.start()
            self.addCleanup(patch.stop)
        sources.build(self.knowledge, [RULE, OLD, ARTICLE, FINDING, *OTHERS])

    def container(self, evidence, output, arguments, module, agent):
        self.assertEqual((agent, sorted(path.name for path in evidence.iterdir())), ("requirement-review", ["config.toml", "request.json"]))
        self.requests.append(json.loads((evidence / "request.json").read_text(encoding="utf-8")))
        if module == "requirement_review.wording":
            wording.main([*arguments, "--evidence", str(evidence), "--output", str(output)], Fake(*self.wordings))
            return
        self.assertEqual(module, "requirement_review.points")
        points.main([*arguments, "--evidence", str(evidence), "--output", str(output)], Fake(*self.replies))

    def go(self, *typed, new=False):
        """Types these lines. When there are no more, the owner presses Ctrl+C."""
        with redirect_stdout(io.StringIO()) as output, mock.patch("builtins.input", side_effect=[*typed, KeyboardInterrupt]) as asked:
            code = review.main([str(self.draft), *(["--new"] if new else [])])
        # What the owner was asked stands after what was printed.
        return code, "\n".join([output.getvalue(), *(call.args[0] for call in asked.call_args_list if call.args)])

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

    # New wording

    def text(self):
        return self.draft.read_text(encoding="utf-8")

    def test_answers_become_lines_after_two_times_yes(self):
        code, text = self.go(*DECIDED, "y", "y")
        self.assertEqual((code, self.text(), len(self.requests)), (0, ACCEPTED, 2), text)
        for wanted in (f"{OFFER} This draws additional cost, at most $1.00.", "Line 3, from your answer 1: hidden", "  - - **AC-1:** The letter shows the sign-in address.", "  + - **AC-1:** The letter hides the sign-in address.",
                       "Line 4, from your answer 2: ja, auch verbrennen", "Burning counts as a change (AC-2)", "- What must be visible?", "Nothing was committed"):  # fmt: skip
            self.assertIn(wanted, text)

    def test_the_request_holds_answers_and_requirements_only(self):
        self.go(*DECIDED, "y", "n")
        asked = self.requests[1]
        self.assertEqual([(entry["number"], entry["question"], entry["answer"]) for entry in asked["answers"]], [(1, "Which one is right?", "hidden"), (2, "Does it include burning?", "ja, auch verbrennen")])
        self.assertEqual(([entry["path"] for entry in asked["passages"]], asked["settled"], asked["draft"]), ([RULE.path], [], DRAFT))

    def test_no_wording_without_a_yes_to_the_cost(self):
        for typed in ("n", "", "maybe"):
            with self.subTest(typed):
                self.go(*DECIDED, typed)
                self.assertEqual((len(self.requests), self.text()), (1, DRAFT))
                self.go("1", "/open", "2", "/fine", "3", "/fine", "")
                for path in (self.root / "agent-runs" / "requirements").glob("*/review.json"):
                    path.unlink()
                self.requests.clear()

    def test_no_offer_while_a_point_is_open_or_after_a_change_of_the_draft(self):
        self.assertNotIn(OFFER, self.go("hidden", "", "/open", "")[1])
        self.assertIn(OFFER, self.go("yes", "")[1])
        self.draft.write_text(DRAFT + "\nMore.\n", encoding="utf-8")
        self.assertNotIn(OFFER, self.go("")[1])
        self.assertEqual(len(self.requests), 1)

    def test_refused_wording_changes_nothing_and_is_shown_again_for_free(self):
        self.go(*DECIDED, "y", "n")
        self.assertEqual((self.text(), self.saved()[0]["suggestion"]["state"]), (DRAFT, "refused"))
        code, text = self.go("", "y")
        self.assertEqual((code, self.text(), len(self.requests)), (0, ACCEPTED, 2), text)

    def test_ctrl_c_at_the_wording_keeps_it(self):
        self.go(*DECIDED, "y")
        self.assertEqual(self.text(), DRAFT)
        self.go("", "y")
        self.assertEqual((self.text(), len(self.requests)), (ACCEPTED, 2))

    def test_a_changed_answer_needs_new_wording(self):
        self.go(*DECIDED, "y", "n")
        self.go("2", "no", "", "y", "n")
        self.assertEqual((len(self.requests), self.requests[2]["answers"][1]["answer"]), (3, "no"))

    def test_only_open_points_need_no_model(self):
        code, text = self.go("/open", "/fine", "/open", "", "y")
        self.assertEqual((code, len(self.requests), self.text()), (0, 1, DRAFT + "\n## Open questions\n\n- Which one is right?\n- What must be visible?\n"))
        self.assertNotIn(OFFER, text)

    def test_nothing_to_write_when_nothing_is_a_problem(self):
        self.go("/fine", "/fine", "/fine", "", "y")
        self.assertEqual((len(self.requests), self.text()), (1, DRAFT))

    def test_a_draft_that_changed_before_the_yes_is_not_overwritten(self):
        def typed(prompt):
            answer = next(lines)
            if "Write this" in prompt:
                self.draft.write_text(DRAFT + "Mine.\n", encoding="utf-8")
            return answer

        lines = iter([*DECIDED, "y", "y"])
        with redirect_stdout(io.StringIO()) as output, mock.patch("builtins.input", side_effect=typed):
            self.assertEqual(review.main([str(self.draft)]), 2)
        self.assertEqual(self.draft.read_text(encoding="utf-8"), DRAFT + "Mine.\n")
        self.assertIn("changed in the meantime", output.getvalue())

    def test_line_endings_stay(self):
        for ending in ("\n", "\r\n"):
            with self.subTest(repr(ending)):
                self.draft.write_bytes(DRAFT.replace("\n", ending).encode())
                self.go(*DECIDED, "y", "y", new=True)
                self.assertEqual(self.draft.read_bytes().decode(), ACCEPTED.replace("\n", ending))

    def test_mixed_line_endings_are_refused_before_the_cost(self):
        self.draft.write_bytes(DRAFT.replace("\n", "\r\n", 2).encode())
        code, text = self.go(*DECIDED, "y", "y")
        self.assertEqual((code, len(self.requests)), (2, 1))
        self.assertIn("mixed line endings", text)

    def test_wording_in_the_wrong_format_is_not_offered(self):
        gone = [change(line, "", 1) for line in range(3, 7)]
        self.wordings = [test_wording.reply(gone, [decision(1, "Nothing.")])]
        code, text = self.go(*DECIDED, "y", "y")
        self.assertEqual((code, self.text()), (2, DRAFT))
        self.assertIn("no acceptance criteria", text)

    def test_after_the_yes_no_more_answers_are_taken(self):
        self.go(*DECIDED, "y", "y")
        code, text = self.go("1", "other")
        self.assertEqual((code, len(self.requests), self.saved()[0]["points"][0]["answer"]), (0, 2, "hidden"))
        self.assertIn("You accepted the new wording", text)
        self.assertNotIn("outdated", text)
        self.assertNotIn("changed since", text)

    def test_contradicting_answers_are_asked_before_there_is_wording(self):
        self.wordings = [test_wording.reply(contradictions=[clash(1, 2)])]
        code, text = self.go(*DECIDED, "y", "the first one", "")
        self.assertEqual((code, self.text(), self.states()), (0, DRAFT, ["answered", "answered", "left open", "answered"]))
        self.assertIn("4. Conflict: Both cannot be true.", text)
        self.wordings = [WORDING]
        self.go("", "y", "y")
        self.assertEqual(self.requests[2]["settled"], [{"answers": [1, 2], "path": ""}])
        self.assertEqual(([entry["number"] for entry in self.requests[2]["answers"]], self.text()), ([1, 2, 4], ACCEPTED))

    def test_an_undecided_contradiction_keeps_its_answers_out(self):
        self.wordings = [test_wording.reply(contradictions=[clash(1, 2)])]
        self.go(*DECIDED, "y", "/open", "", "y")
        self.assertEqual((len(self.requests), self.text()), (2, DRAFT + "\n## Open questions\n\n- What must be visible?\n- Which one counts?\n"))

    def test_other_answers_are_used_while_a_contradiction_is_open(self):
        self.wordings = [test_wording.reply(contradictions=[clash(1, 2)])]
        self.go("hidden", "yes", "a blue frame", "", "y", "/open", "")
        self.wordings = [test_wording.reply([change(5, "- **AC-3:** The letter has a blue frame.", 3)], [decision(3, "A blue frame.", "AC-3")])]
        text = self.go("", "y", "y")[1]
        self.assertEqual([entry["number"] for entry in self.requests[2]["answers"]], [3])
        self.assertIn("Your answer 1 is not used", text)
        self.assertIn("The letter has a blue frame.", self.text())

    def test_a_contradiction_ends_when_one_of_its_answers_changes(self):
        self.wordings = [test_wording.reply(contradictions=[clash(1, 2)])]
        self.go(*DECIDED, "y")
        self.wordings = [WORDING]
        text = self.go("", "2", "yes", "", "y", "y")[1]
        self.assertEqual((self.text(), self.requests[2]["settled"], [entry["number"] for entry in self.requests[2]["answers"]]), (ACCEPTED, [], [1, 2]), text)
        self.assertIn("4. Conflict (outdated, an answer behind it changed)", self.go()[1])

    def test_a_decided_contradiction_is_no_point_that_is_not_a_problem(self):
        self.wordings = [test_wording.reply(contradictions=[clash(1, 2)])]
        self.go(*DECIDED, "y", "/fine", "")
        self.go(new=True)
        self.assertEqual(self.requests[2]["notProblems"], [])

    def test_cancelled_wording_keeps_the_answers(self):
        self.wordings = [Cancelled("The cost limit is reached")]
        code, text = self.go(*DECIDED, "y")
        self.assertEqual((code, self.text(), self.states()), (1, DRAFT, ["answered", "answered", "left open"]))
        self.assertIn("The cost limit is reached", text)

    def test_names_answers_that_changed_nothing(self):
        self.wordings = [test_wording.reply(WORDING["changes"][:1], WORDING["decisions"][:1])]
        self.assertIn("Your answer 2 changes no line", self.go(*DECIDED, "y", "n")[1])

    def test_a_confirming_answer_goes_into_sources_only(self):
        self.wordings = [test_wording.reply([], [decision(1, "The address is always shown.", "AC-1")])]
        text = self.go("yes, shown", "/fine", "/fine", "", "y", "y")[1]
        self.assertIn("Your answer 1 changes no line, but goes into Sources", text)
        self.assertEqual(self.text(), DRAFT + f"\n## Sources\n\n| Source | Used for |\n|---|---|\n| Decision of the owner, {TODAY} | The address is always shown (AC-1) |\n")

    def test_a_secret_in_the_wording_is_not_shown(self):
        self.wordings = [test_wording.reply([change(3, "- **AC-1:** It is s3cret.", 1)], [decision(1, "Hidden.", "AC-1")])]
        code, text = self.go(*DECIDED, "y", "y")
        self.assertEqual((code, self.text(), len(self.saved())), (2, DRAFT, 1))
        self.assertNotIn("s3cret", text)

    def test_old_reviews_use_their_start_as_the_date_of_an_answer(self):
        self.go(*DECIDED)
        path, = (self.root / "agent-runs" / "requirements").glob("*/review.json")
        old = json.loads(path.read_text(encoding="utf-8"))
        old["started"] = "2026-11-30T10:00:00+02:00"
        for entry in old["points"]:
            entry.pop("answered", None)
        path.write_text(json.dumps(old), encoding="utf-8")
        self.go("", "y", "y")
        self.assertIn("| Decision of the owner, 2026-11-30 | Burning", self.text())

    # What the command can reach (FR-014)

    def test_works_without_starting_programs_or_a_network(self):
        blocked = AssertionError("The command tried to leave the computer")
        with mock.patch("subprocess.Popen", side_effect=blocked), mock.patch("socket.socket.connect", side_effect=blocked), mock.patch("socket.create_connection", side_effect=blocked):
            code, text = self.go(*DECIDED, "y", "y")
        self.assertEqual((code, self.text()), (0, ACCEPTED), text)

    def test_imports_nothing_that_reaches_other_systems(self):
        allowed = {"argparse", "json", "re", "secrets", "shutil", "sys", "dataclasses", "datetime", "pathlib", "typing", "langgraph.graph", "settings", "connections", "model", "traceability",
                   "knowledge", "knowledge.answer", "knowledge.ask", "knowledge.sources", "requirement_review", "requirement_review.points",
                   "root_cause", "root_cause.draft", "root_cause.evidence", "root_cause.graph", "root_cause.rules", "root_cause.watch"}  # fmt: skip
        for file in Path(review.__file__).parent.glob("*.py"):
            for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
                names = [node.module] if isinstance(node, ast.ImportFrom) else [name.name for name in node.names] if isinstance(node, ast.Import) else []
                self.assertLessEqual(set(names), allowed, file.name)
                # The watcher can reach GitHub and Slack. Only these two parts of it are used.
                if isinstance(node, ast.ImportFrom) and node.module == "root_cause.watch":
                    self.assertEqual({name.name for name in node.names}, {"run_agent", "write_whole"})


if __name__ == "__main__":
    unittest.main()
