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
from test_cases import addresses, draft, write
from test_cases.tests.samples import ADDRESSES, FINDING, FOLDER, HARNESS, OTHER, SPEC, Fake, case, needs_harness, objection, objections, proof, read_json, reply

APPROVED = "# Test cases for SPEC-101\n\n| TC-002 | Approved | AC-1 | Security | Negative |\n"


def passage(kind, path, text):
    return Passage(kind, path, "Letters", text, 5, f"https://github.com/{path}#L5", "2026-12-20")


OWN = passage("requirement", f"ai-test-flow-tests/{FOLDER}/spec.md", "Nobody else can read a letter, the approved version.")
STAMP = passage("requirement", "ai-test-flow-tests/specs/SPEC-001-stamp/spec.md", "Every letter has a stamp.")
DECISION = passage("decision", "docs/decisions/0009-letters.md", "A letter is read with the account of its owner.")
TELLS = passage("decision", "docs/features/008-test-cases/spec.md", "Who can read a letter of SPEC-101 is proved by TC-005.")
TEST = passage("test", "ai-test-flow-tests/specs/SPEC-001-stamp/test-cases.md", "Read a letter with a stamp.")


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
        self.assertEqual((module, agent), ("test_cases.draft", "test-cases"))
        self.requests.append(read_json(evidence / "request.json"))
        checkout = evidence / "checkout"
        self.checkouts.append({path.relative_to(checkout).as_posix(): path.read_text(encoding="utf-8") for path in checkout.rglob("*") if path.is_file()})
        draft.main(["--evidence", str(evidence), "--output", str(output)], Fake(*self.replies))

    def go(self, *more, code=0):
        with redirect_stdout(io.StringIO()) as output:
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

    def test_reaches_no_outside_system(self):
        for name in ("write.py", "draft.py", "addresses.py"):
            text = (Path(write.__file__).parent / name).read_text(encoding="utf-8")
            loaded = {alias.name.split(".")[0] for node in ast.walk(ast.parse(text)) if isinstance(node, ast.Import) for alias in node.names} | {(node.module or "").split(".")[0] for node in ast.walk(ast.parse(text)) if isinstance(node, ast.ImportFrom)}
            self.assertFalse(loaded & {"urllib", "http", "requests", "socket", "slack_sdk", "approvals"}, name)
            for command in ("push", "gh"):
                self.assertNotRegex(text, rf"""["']{command}["']""", name)
