import ast
import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import settings
from connections import Cancelled
from knowledge import sources
from knowledge.sources import Passage
from requirement_review import review
from root_cause import start
from root_cause.tests.samples import CONFIG_FILE
from test_cases import addresses, change, draft, write
from test_cases.tests.samples import ADDRESSES, FINDING, FOLDER, HARNESS, OTHER, SPEC, Fake, case, changed, needs_harness, objection, objections, proof, read_json, reply

APPROVED = "# Test cases for SPEC-101\n\n| TC-002 | Approved | AC-1 | Security | Negative |\n"


def passage(kind, path, text):
    return Passage(kind, path, "Letters", text, 5, f"https://github.com/{path}#L5", "2026-12-20")


OWN = passage("requirement", f"ai-test-flow-tests/{FOLDER}/spec.md", "Nobody else can read a letter, the approved version.")
STAMP = passage("requirement", "ai-test-flow-tests/specs/SPEC-001-stamp/spec.md", "Every letter has a stamp.")
DECISION = passage("decision", "docs/decisions/0009-letters.md", "A letter is read with the account of its owner.")
TELLS = passage("decision", "docs/features/008-test-cases/spec.md", "Who can read a letter of SPEC-101 is proved by TC-005.")
TEST = passage("test", "ai-test-flow-tests/specs/SPEC-001-stamp/test-cases.md", "Read a letter with a stamp.")

NEW = case(expected=["The answer holds no text and no stamp of the letter"])


@needs_harness
class WriteTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.tests = self.root / "ai-test-flow-tests"
        self.knowledge = self.root / "agent-runs" / "knowledge" / "search.db"
        self.spec = self.root / "work" / "SPEC-101-letters" / "spec.md"
        self.spec.parent.mkdir(parents=True)
        self.spec.write_text(SPEC, encoding="utf-8")
        self.on_main({"specs/SPEC-001-stamp/test-cases.md": OTHER, "harness/scripts/cases.mjs": (HARNESS / "scripts/cases.mjs").read_text(encoding="utf-8"), draft.SKILL: (HARNESS / ".agents/skills/test-case-design/SKILL.md").read_text(encoding="utf-8")})
        self.replies, self.requests, self.checkouts = [reply(), objections()], [], []
        for patch in (mock.patch.object(review, "KNOWLEDGE", self.knowledge), mock.patch.object(start, "ROOT", self.root), mock.patch.object(settings, "FILE", CONFIG_FILE), mock.patch.object(addresses, "load", return_value=ADDRESSES),
                      mock.patch.object(start, "run_container", self.container), mock.patch.object(sources, "mask", side_effect=lambda texts: [text.replace("s3cret", "[REDACTED]") for text in texts])):  # fmt: skip
            patch.start()
            self.addCleanup(patch.stop)
        sources.build(self.knowledge, [OWN, STAMP, FINDING, DECISION, TELLS, TEST])

    def git(self, *arguments):
        subprocess.run(["git", "-C", str(self.tests), "-c", "user.name=x", "-c", "user.email=x@example.test", *arguments], check=True, capture_output=True)

    def on_main(self, files):
        if not self.tests.exists():
            self.tests.mkdir()
            self.git("init", "-q", "-b", "main")
        for path, text in files.items():
            (self.tests / path).parent.mkdir(parents=True, exist_ok=True)
            (self.tests / path).write_text(text, encoding="utf-8", newline="\n")
        self.git("add", *files)
        self.git("commit", "-q", "-m", "x")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")

    def container(self, evidence, output, arguments, module, agent):
        self.assertEqual(agent, "test-cases")
        self.requests.append(read_json(evidence / "request.json"))
        checkout = evidence / "checkout"
        self.checkouts.append({path.relative_to(checkout).as_posix(): path.read_text(encoding="utf-8") for path in checkout.rglob("*") if path.is_file()})
        work = {"test_cases.draft": draft, "test_cases.change": change}[module]
        work.main(["--evidence", str(evidence), "--output", str(output)], Fake(*self.replies))

    def go(self, *more, typed=(), code=0):
        """What is typed can be a function, which runs when the question comes."""
        waiting = iter([*typed, EOFError()])

        def answer(question):
            self.questions.append(question)
            found = next(waiting)
            if isinstance(found, BaseException):
                raise found
            return found() or "y" if callable(found) else found

        self.questions = []
        with redirect_stdout(io.StringIO()) as output, mock.patch("builtins.input", side_effect=answer):
            found = write.main([str(self.spec), *more])
        self.assertEqual(found, code, output.getvalue())
        return output.getvalue()

    def refused(self, *more):
        text = self.go(*more, code=2)
        self.assertEqual(self.requests, [])
        self.assertEqual(list((self.root / "agent-runs").glob("test-cases/*/")), [])
        return text

    # What the owner sees

    def test_shows_questions_first_then_the_proof_of_each_criterion(self):
        text = self.go()
        places = [text.index(part) for part in ("How many seconds are allowed?", "AC-1: Nobody else can read a letter.", "TC-002, step 2: The answer holds no text of the letter", "Would notice: The answer holds the letter", STAMP.link)]
        self.assertEqual(places, sorted(places))
        file = next((self.root / "agent-runs" / "test-cases").glob("*/draft.md"))
        self.assertIn(str(file), text)
        self.assertIn("| TC-002 |", file.read_text(encoding="utf-8"))
        self.assertIn("at most $4.00", text)
        self.assertIn("Knowledge base of 20", text)
        self.assertFalse((self.spec.parent / "test-cases.md").exists())

    def test_shows_objections_and_what_was_not_reviewed(self):
        self.replies = [reply(), objections(objection()), Cancelled("The cost limit is reached")]
        text = self.go()
        self.assertLess(text.index("Agent C could still read it"), text.index("AC-1: Nobody"))
        self.assertIn("The cost limit is reached", text)
        self.replies = [reply(), Cancelled("The time limit is reached")]
        self.assertIn("was not reviewed", self.go("--new"))

    def test_says_when_no_passage_was_used(self):
        self.replies[0] = reply(used=())
        self.assertIn("No passage of the knowledge base was used", self.go())

    def test_continuing_is_free_and_names_what_changed(self):
        self.go()
        text = self.go()
        self.assertEqual(len(self.requests), 1)
        self.assertIn("How many seconds are allowed?", text)
        self.assertNotIn("outdated", text)
        self.spec.write_text(SPEC.replace("quickly", "in a second"), encoding="utf-8")
        self.assertIn("The spec changed", self.go())
        self.spec.write_text(SPEC, encoding="utf-8")
        (self.spec.parent / "test-cases.md").write_text(APPROVED, encoding="utf-8")
        self.assertIn("test-cases.md changed", self.go())
        self.assertEqual(len(self.requests), 1)

    def test_a_run_without_a_draft(self):
        self.replies = [Cancelled("The cost limit is reached")]
        self.assertIn("The cost limit is reached", self.go(code=1))
        self.replies = [reply(), objections()]
        self.go()
        self.assertEqual(len(self.requests), 2)

    # What the model gets

    def test_the_checkout_is_main_with_the_own_spec_and_without_history(self):
        self.on_main({f"{FOLDER}/spec.md": "# SPEC-101: Old\n"})
        self.go()
        files = self.checkouts[0]
        self.assertEqual(sorted(files), sorted(["api-addresses.txt", "specs/SPEC-001-stamp/test-cases.md", f"{FOLDER}/spec.md", "harness/scripts/cases.mjs", draft.SKILL]))
        self.assertEqual((files[f"{FOLDER}/spec.md"], files["api-addresses.txt"]), (SPEC, ADDRESSES))
        self.assertRegex(self.requests[0]["commit"], r"^[0-9a-f]{40}$")
        # Nothing of it stays behind.
        self.assertEqual(list((self.root / "agent-runs").rglob("cases.mjs")), [])

    def test_only_uncovered_criteria_and_the_next_free_number(self):
        (self.spec.parent / "test-cases.md").write_text(APPROVED, encoding="utf-8")
        self.replies[0] = reply(case(id="TC-003", criteria=["AC-2"]), proofs=[proof("AC-2", "TC-003")], questions=[])
        text = self.go()
        self.assertEqual((self.requests[0]["criteria"], self.requests[0]["first"]), (["AC-2"], "TC-003"))
        self.assertIn("AC-1: Nobody else can read a letter.\n   Already covered by TC-002", text)

    def test_passages_are_everything_but_tests_and_the_own_spec(self):
        self.go()
        self.assertEqual({one["path"] for one in self.requests[0]["passages"]}, {STAMP.path, FINDING.path, DECISION.path, TELLS.path})

    def test_measuring_hides_the_approved_cases_and_what_names_the_spec(self):
        self.on_main({f"{FOLDER}/spec.md": SPEC, f"{FOLDER}/test-cases.md": APPROVED})
        (self.spec.parent / "test-cases.md").write_text(APPROVED, encoding="utf-8")
        text = self.go("--measure")
        self.assertNotIn(f"{FOLDER}/test-cases.md", self.checkouts[0])
        self.assertNotIn("Approved", json.dumps(self.checkouts[0]))
        self.assertNotIn(TELLS.path, [one["path"] for one in self.requests[0]["passages"]])
        self.assertEqual((self.requests[0]["criteria"], self.requests[0]["first"]), (["AC-1", "AC-2"], "TC-002"))
        self.assertIn("only for measuring", text)
        # It is no draft to go on with.
        self.assertIn("AC-2", self.requests[0]["criteria"])
        self.replies = [reply(case(id="TC-003", criteria=["AC-2"]), proofs=[proof("AC-2", "TC-003")], questions=[]), objections()]
        self.go()
        self.assertEqual(len(self.requests), 2)

    # What is refused before any cost

    def test_wrong_starts(self):
        for text, named in (("# Notes\n", "SPEC-101"), (SPEC + "\ns3cret\n", "secret")):
            self.spec.write_text(text, encoding="utf-8")
            self.assertIn(named, self.refused())
        self.spec.write_text(SPEC, encoding="utf-8")
        (self.spec.parent / "test-cases.md").write_text(APPROVED.replace("AC-1", "AC-1, AC-2"), encoding="utf-8")
        self.assertIn("Every criterion has a case", self.refused())
        (self.spec.parent / "test-cases.md").unlink()
        self.on_main({f"{FOLDER}/test-cases.md": APPROVED})
        self.assertIn("TC-002", self.refused())

    def test_no_knowledge_base(self):
        self.knowledge.unlink()
        self.assertIn("Run update first", self.refused())

    def test_says_when_main_could_not_be_fetched(self):
        self.assertIn("could not be fetched", self.go())

    def test_a_secret_in_the_result(self):
        self.replies[0] = reply(case(expected=["s3cret"]))
        self.assertIn("secret", self.go(code=2))
        self.assertEqual(list((self.root / "agent-runs").glob("test-cases/*/output")), [])

    # Changing a case

    def saved(self):
        file = next((self.root / "agent-runs" / "test-cases").glob("*/draft.json"))
        return read_json(file), file.with_name("draft.md").read_text(encoding="utf-8")

    def test_a_change_shows_the_difference_and_can_be_taken_back(self):
        self.go()
        self.replies = [changed(NEW), objections(objection())]
        self.replies.append(changed(NEW))
        text = self.go(typed=["tc-002", "Also check the stamp", "y", "y", ""])
        old, new = "The answer holds no text of the letter", "no text and no stamp"
        self.assertRegex(text, rf"  - .*{old}.*\n  \+ .*{new}")
        self.assertIn("at most $1.50", "".join(self.questions))
        self.assertIn("Agent C could still read it", text)
        self.assertIn("was not reviewed again", text)
        found, table = self.saved()
        self.assertIn(new, table)
        self.assertEqual((found["cases"], found["unreviewed"]), ([NEW], ["TC-002"]))
        asked = self.requests[1]
        self.assertEqual((asked["case"], asked["wish"], asked["passages"]), ("TC-002", "Also check the stamp", self.requests[0]["passages"]))
        # Another day, for free.
        text = self.go()
        self.assertIn("TC-002 was not reviewed again", text)
        self.assertIn(new, text)
        self.assertEqual(len(self.requests), 2)
        # The next change is reviewed, but the owner does not want it.
        self.replies = [changed(case()), objections()]
        self.go(typed=["TC-002", "Without the stamp", "y", "n", ""])
        self.assertEqual((self.saved()[0]["cases"], self.saved()[0]["unreviewed"]), ([NEW], ["TC-002"]))
        self.assertIn(new, self.saved()[1])
        self.go(typed=["TC-002", "Without the stamp", "y", "y", ""])
        self.assertEqual((self.saved()[0]["cases"], self.saved()[0]["unreviewed"], self.saved()[0]["objections"]), ([case()], [], []))

    def test_a_change_costs_only_after_a_yes(self):
        self.go()
        text = self.go(typed=["TC-009", "TC-002", "", "TC-002", "Use s3cret", "TC-002", "Also check the stamp", "n", ""])
        self.assertIn("TC-002", text)
        self.assertIn("real secret", text)
        self.assertEqual(len(self.requests), 1)

    def test_a_wish_that_needs_another_spec_and_a_run_that_fails(self):
        self.go()
        before = self.saved()[0]
        self.replies = [changed(None, specFirst="AC-1 says nobody")]
        self.assertIn("The spec has to change first: AC-1 says nobody", self.go(typed=["TC-002", "Let the postman read it", "y", ""]))
        self.replies = [Cancelled("The cost limit is reached")]
        self.assertIn("The cost limit is reached", self.go(typed=["TC-002", "Also check the stamp", "y", ""]))
        after = self.saved()[0]
        self.assertEqual([after[name] for name in ("cases", "proofs", "text", "unreviewed")], [before[name] for name in ("cases", "proofs", "text", "unreviewed")])
        self.assertEqual([one["result"] for one in after["changes"]], ["spec first", "cancelled"])

    def test_other_objections_stay(self):
        other = {**objection("The second one"), "case": "TC-002 and TC-003"}
        self.replies = [reply(), objections(objection("The first one"), other), Cancelled("The cost limit is reached")]
        self.go()
        self.replies = [changed(NEW), objections()]
        self.go(typed=["TC-002", "Also check the stamp", "y", "y", ""])
        self.assertEqual([one["fault"] for one in self.saved()[0]["objections"]], ["The second one"])

    # Accepting

    @property
    def cases(self):
        return self.spec.parent / "test-cases.md"

    def test_yes_writes_only_the_cases(self):
        self.go()
        text = self.go(typed=["y", "n", ""])
        self.assertIn("  + | TC-002 | Nobody else can read a letter", text)
        self.assertFalse(self.cases.exists())
        files = {path for path in self.root.rglob("*") if path.is_file() and "agent-runs" not in path.parts}
        text = self.go(typed=["y", "y"])
        self.assertEqual({path for path in self.root.rglob("*") if path.is_file() and "agent-runs" not in path.parts} - files, {self.cases})
        self.assertEqual(self.cases.read_text(encoding="utf-8"), self.saved()[1])
        self.assertIn("AC-2 has no case", text)
        self.assertIn("Nothing was committed", text)
        # It is over, and nothing is asked again.
        text = self.go()
        self.assertEqual((self.questions, len(self.requests)), ([], 1))
        self.assertIn("You accepted this draft", text)
        self.assertNotIn("outdated", text)
        self.assertNotIn("Nothing was written", text)

    def test_existing_text_and_line_endings_stay(self):
        before = APPROVED.replace("\n", "\r\n").encode() + b"\r\n"
        self.cases.write_bytes(before)
        self.replies[0] = reply(case(id="TC-003", criteria=["AC-2"]), proofs=[proof("AC-2", "TC-003")], questions=[])
        text = self.go(typed=["y", "y"])
        after = self.cases.read_bytes()
        self.assertTrue(after.startswith(before.rstrip(b"\r\n") + b"\r\n\r\n|"))
        self.assertEqual(after.count(b"\n"), after.count(b"\r\n"))
        self.assertNotIn("has no case", text)
        self.assertNotIn("  - ", text)
        # A new file gets the endings of the spec.
        self.cases.unlink()
        self.spec.write_bytes(SPEC.replace("\n", "\r\n").encode())
        self.replies = [reply(), objections()]
        self.go("--new", typed=["y", "y"])
        self.assertIn(b"\r\n", self.cases.read_bytes())

    def test_nothing_is_written_over_a_change_in_the_meantime(self):
        self.go()
        spec = SPEC.replace("quickly", "in a second")
        text = self.go(typed=["y", lambda: self.spec.write_text(spec, encoding="utf-8") and None], code=2)
        self.assertIn("changed in the meantime", text)
        self.assertFalse(self.cases.exists())
        self.spec.write_text(SPEC, encoding="utf-8")
        self.assertIn("changed in the meantime", self.go(typed=["y", lambda: self.cases.write_text(APPROVED, encoding="utf-8") and None], code=2))
        self.assertEqual(self.cases.read_text(encoding="utf-8"), APPROVED)
        # An outdated draft is not offered at all.
        self.go()
        self.assertEqual(self.questions, [])

    def test_a_number_that_was_taken_in_the_meantime(self):
        self.go()
        self.on_main({"specs/SPEC-002-parcel/test-cases.md": OTHER.replace("001", "002")})
        for typed in (["y"], ["TC-002", "Also check the stamp", "y"]):
            self.assertIn("TC-002 is taken", self.go(typed=typed, code=2))
        self.assertEqual((self.cases.exists(), len(self.requests)), (False, 1))

    def test_a_draft_for_measuring_is_never_offered(self):
        self.go("--measure")
        self.assertEqual(self.questions, [])

    def test_reaches_no_outside_system(self):
        files = sorted(path.name for path in Path(write.__file__).parent.glob("*.py"))
        self.assertIn("change.py", files)
        reads = {"fetch", "rev-parse", "ls-tree", "show", "archive"}
        for name in files:
            text = (Path(write.__file__).parent / name).read_text(encoding="utf-8")
            calls = [node for node in ast.walk(ast.parse(text)) if isinstance(node, ast.Call)]
            for call in calls:
                if getattr(call.func, "attr", "") == "git":
                    self.assertIn(call.args[1].value, reads, name)
            for one in ast.walk(ast.parse(text)):
                if isinstance(one, ast.List) and one.elts and getattr(one.elts[0], "value", "") == "git":
                    self.assertTrue({getattr(part, "value", "") for part in one.elts} & reads, name)
            loaded = {alias.name.split(".")[0] for node in ast.walk(ast.parse(text)) if isinstance(node, ast.Import) for alias in node.names} | {(node.module or "").split(".")[0] for node in ast.walk(ast.parse(text)) if isinstance(node, ast.ImportFrom)}
            # check_reading.py plays the AI service for itself, in a container without network.
            loaded -= {"http"} if name == "check_reading.py" else set()
            self.assertFalse(loaded & {"urllib", "http", "requests", "socket", "slack_sdk", "approvals"}, name)
            for command in ("push", "gh"):
                self.assertNotRegex(text, rf"""["']{command}["']""", name)
