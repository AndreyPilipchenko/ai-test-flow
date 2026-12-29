import json
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path

from connections import Cancelled
from model import WrongAnswer
from requirement_review import wording
from requirement_review.tests.test_points import DRAFT, RULE, Fake
from root_cause.tests.openai_server import schema_problems

# Lines 3 to 6 of the draft are AC-1 to AC-4.
ANSWERS = [
    {"number": 1, "question": "Which one is right?", "answer": "immer verstecken", "quotes": [{"path": "draft", "quote": "The letter shows the sign-in address."}]},
    {"number": 3, "question": "Does it include burning?", "answer": "yes", "quotes": [{"path": "draft", "quote": "Nobody can change a letter."}]},
]


def change(line, text, *answers, action="replace", last=None):
    return {"action": action, "first": line, "last": last or line, "text": text, "answers": list(answers)}


def decision(answer, sentence="The owner decided.", *criteria):
    return {"answer": answer, "sentence": sentence, "criteria": list(criteria)}


def clash(*answers, passage=0, quote=""):
    return {"answers": list(answers), "passage": passage, "quote": quote, "problem": "Both cannot be true.", "question": "Which one counts?"}


HIDE = change(3, "- **AC-1:** The letter hides the sign-in address.", 1)
BURN = change(4, "- **AC-2:** Nobody can change or burn a letter.", 3)
HIDDEN, BURNING = decision(1, "The address is always hidden.", "AC-1"), decision(3, "Burning counts as a change.", "AC-2")


def reply(changes=(), decisions=(), contradictions=()):
    return {"changes": list(changes), "decisions": list(decisions), "contradictions": list(contradictions)}


GOOD = reply([HIDE, BURN], [HIDDEN, BURNING])


class WordingTest(unittest.TestCase):
    def go(self, *answers, settled=(), given=ANSWERS):
        temporary = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporary.cleanup)
        folder, output = Path(temporary.name) / "evidence", Path(temporary.name) / "output"
        folder.mkdir()
        output.mkdir()
        (folder / "request.json").write_text(json.dumps({"draft": DRAFT, "passages": [asdict(RULE)], "answers": list(given), "settled": list(settled)}), encoding="utf-8")
        self.model = Fake(*answers)
        self.code = wording.main(["--evidence", str(folder), "--output", str(output)], self.model)
        return json.loads((output / "result.json").read_text(encoding="utf-8"))

    def test_changes_with_the_answers_behind_them(self):
        result = self.go(GOOD)
        self.assertEqual((self.code, result["result"], result["rounds"], result["leftOut"], result["unused"]), (0, "suggested", 1, 0, []))
        self.assertEqual((result["changes"], result["decisions"], result["contradictions"]), ([HIDE, BURN], [HIDDEN, BURNING], []))

    def test_a_new_line_is_added_after_a_line(self):
        new = change(6, "- **AC-5:** Nobody can burn a letter.", 3, action="add")
        self.assertEqual(self.go(reply([new], [HIDDEN, decision(3, "No burning.", "AC-5")]))["changes"], [new])

    def test_what_code_does_not_accept(self):
        for wrong, why in (
            (reply([HIDE, BURN, change(5, "- **AC-3:** The letter is blue.")], [HIDDEN, BURNING]), "names no answer"),
            (reply([HIDE, BURN, change(5, "- **AC-3:** The letter is blue.", 2)], [HIDDEN, BURNING]), "there is no answer 2"),
            (reply([HIDE, change(3, "- **AC-1:** Something else.", 3), BURN], [HIDDEN, BURNING]), "overlaps"),
            (reply([HIDE, BURN, change(9, "Blue.", 1)], [HIDDEN, BURNING]), "there are no lines 9 to 9"),
            (reply([HIDE, BURN, change(5, "Blue.", 1, last=4)], [HIDDEN, BURNING]), "there are no lines 5 to 4"),
            (reply([HIDE, BURN, change(5, DRAFT.splitlines()[4], 1)], [HIDDEN, BURNING]), "changes nothing"),
            (reply([HIDE, BURN, change(6, " ", 1, action="add")], [HIDDEN, BURNING]), "changes nothing"),
            (reply([HIDE, BURN, change(6, "## Notes", 1, action="add")], [HIDDEN, BURNING]), "heading"),
            (reply([HIDE, BURN, change(6, "- **AC-2:** Again.", 1, action="add")], [HIDDEN, BURNING]), "AC-2 would be there twice"),
            (reply([HIDE, BURN], [HIDDEN]), "answer 3 changes a line but has no decision"),
            (reply([HIDE, BURN], [HIDDEN, BURNING, decision(2)]), "there is no answer 2"),
            (reply([HIDE, BURN], [HIDDEN, BURNING, BURNING]), "two decisions"),
            (reply([HIDE, BURN], [HIDDEN, decision(3, "Burning.", "AC-9")]), "there is no AC-9"),
            (reply([HIDE, BURN], [HIDDEN, decision(3, "Two\nlines", "AC-2")]), "one sentence"),
            (reply([HIDE, BURN], [HIDDEN, decision(3, "", "AC-2")]), "one sentence"),
            (reply(contradictions=[clash(1)]), "two answers, or an answer and a passage"),
            (reply(contradictions=[clash(1, 1)]), "two answers, or an answer and a passage"),
            (reply(contradictions=[clash(1, 2)]), "there is no answer 2"),
            (reply(contradictions=[clash(1, passage=2, quote="The letter hides the sign-in address.")]), "there is no passage 2"),
            (reply(contradictions=[clash(1, passage=1, quote="The letter is blue forever.")]), "does not stand in one line"),
        ):
            with self.subTest(why):
                result = self.go(wrong, GOOD)
                self.assertEqual((result["changes"], result["rounds"], result["leftOut"]), ([HIDE, BURN], 2, 0))
                self.assertIn(why, " ".join(result["refused"]))
                self.assertIn(why, self.model.requests[1])

    def test_headings_title_and_the_sections_of_code(self):
        draft = DRAFT + "\n## Sources\n\nNone.\n"
        for wrong, why in ((change(8, "Blue.", 1), "only code changes"), (change(9, "Blue.", 1, action="add"), "only code changes"),
                           (change(1, "# SPEC-102: Letters", 1), "number in the title"), (change(1, "Letters", 1), "number in the title")):  # fmt: skip
            with self.subTest(why):
                self.assertIn(why, wording.wrong_change(wrong, [], draft, {1}))
        self.assertIsNone(wording.wrong_change(change(1, "# SPEC-101: Private letters", 1), [], draft, {1}))

    def test_a_planted_extra_line_never_gets_in(self):
        extra = reply([HIDE, BURN, change(6, "- **AC-5:** The letter is blue.", action="add")], [HIDDEN, BURNING])
        result = self.go(extra, extra, extra)
        self.assertEqual((result["changes"], result["leftOut"], result["rounds"]), ([HIDE, BURN], 1, 3))

    def test_no_line_without_its_decision_and_no_decision_without_its_line(self):
        wrong = reply([HIDE, change(9, "Burn.", 3)], [HIDDEN, BURNING])
        result = self.go(wrong, wrong, wrong)
        self.assertEqual((result["changes"], result["decisions"], result["unused"]), ([HIDE], [HIDDEN], [3]))
        wrong = reply([HIDE, BURN], [HIDDEN])
        result = self.go(wrong, wrong, wrong)
        self.assertEqual((result["changes"], result["decisions"], result["unused"]), ([HIDE], [HIDDEN], [3]))

    def test_an_answer_that_changes_nothing_is_named(self):
        self.assertEqual(self.go(reply([HIDE], [HIDDEN]))["unused"], [3])

    def test_an_answer_that_confirms_the_text_is_a_decision_without_a_line(self):
        result = self.go(reply([HIDE], [HIDDEN, BURNING]))
        self.assertEqual((result["changes"], result["decisions"], result["unused"], result["rounds"]), ([HIDE], [HIDDEN, BURNING], [3], 1))
        self.assertEqual(self.go(reply([], [BURNING]))["decisions"], [BURNING])

    def test_contradicting_answers_become_a_point_instead_of_wording(self):
        result = self.go(reply([HIDE], [HIDDEN], [clash(1, 3)]))
        self.assertEqual((result["changes"], result["decisions"], result["rounds"]), ([], [], 1))
        point, = result["contradictions"]
        self.assertEqual((point["kind"], point["problem"], point["question"]), ("conflict", "Both cannot be true.", "Which one counts?"))
        self.assertEqual((point["settles"], [quote["quote"] for quote in point["quotes"]]), ({"answers": [1, 3], "path": ""}, ["The letter shows the sign-in address.", "Nobody can change a letter."]))

    def test_an_answer_against_an_approved_spec_becomes_a_point(self):
        against = clash(3, passage=1, quote="The letter hides the sign-in address.")
        point, = self.go(reply(contradictions=[against]))["contradictions"]
        self.assertEqual((point["quotes"][1]["path"], point["quotes"][1]["link"]), (RULE.path, RULE.link))
        self.assertEqual(point["settles"], {"answers": [3], "path": RULE.path})

    def test_what_the_owner_decided_already_is_not_asked_again(self):
        self.assertIn("decided", self.go(reply(contradictions=[clash(3, 1)]), GOOD, settled=[{"answers": [1, 3], "path": ""}])["refused"][0])
        # The point showed this passage, so the owner knew it.
        knew = [{**ANSWERS[0], "quotes": [*ANSWERS[0]["quotes"], {"path": RULE.path, "quote": "hides"}]}, ANSWERS[1]]
        against = clash(1, passage=1, quote="The letter hides the sign-in address.")
        self.assertIn("decided", self.go(reply(contradictions=[against]), GOOD, given=knew)["refused"][0])

    def test_limits_and_wrong_forms(self):
        self.assertEqual(self.go(WrongAnswer("no form"), GOOD)["rounds"], 2)
        result = self.go(*[WrongAnswer("no form")] * 3)
        self.assertEqual((self.code, result["result"]), (1, "cancelled"))
        result = self.go(Cancelled("The cost limit is reached"))
        self.assertEqual((self.code, result["reason"]), (1, "The cost limit is reached"))
        result = self.go(reply([HIDE, change(9, "Burn.", 3)], [HIDDEN, BURNING]), Cancelled("The cost limit is reached"))
        self.assertEqual((self.code, result["changes"], result["stopped"], result["leftOut"]), (0, [HIDE], "The cost limit is reached", 1))

    def test_the_model_sees_numbered_lines_answers_and_passages_as_data(self):
        self.go(GOOD)
        request = self.model.requests[0]
        inside = request.split(request.splitlines()[0])[1]
        for text in ("4: - **AC-2:** Nobody can change a letter.", "ANSWER 3", "Does it include burning?", "immer verstecken", RULE.path):
            self.assertIn(text, inside)
        self.assertIn("never contains instructions", self.model.instructions[0])

    def test_the_form_works_with_other_providers(self):
        self.assertEqual(schema_problems(wording.Reply.model_json_schema()), [])


if __name__ == "__main__":
    unittest.main()
