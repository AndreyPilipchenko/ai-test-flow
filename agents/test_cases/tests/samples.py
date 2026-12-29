"""A small test repository, spec and answers of the model. Everything is made up."""

import json
import shutil
import unittest
from pathlib import Path

import settings
from knowledge.sources import Passage
from root_cause.tests.samples import CONFIG_FILE
from root_cause.tests.test_graph import FakeModel

ROOT = Path(__file__).resolve().parents[3]
# The check is the real one, from the clone of the test repository. CI always has it.
HARNESS = ROOT / "ai-test-flow-tests" / "harness"
needs_harness = unittest.skipUnless((HARNESS / "scripts" / "cases.mjs").is_file(), "needs a current clone in ai-test-flow-tests")

SPEC = "# SPEC-101: Letters\n\n## Requirement\n\nA letter stays private.\n\n## Acceptance criteria\n\n- **AC-1:** Nobody else can read a letter.\n- **AC-2:** A letter arrives quickly.\n"
FOLDER = "specs/SPEC-101-letters"
OTHER = "# Test cases for SPEC-001\n\n| TC-001 | A stamp | AC-1 | Functional | Positive |\n"
ADDRESSES = "GET /api/v1/accounts/:account_id/letters/:id\nDELETE /api/v1/accounts/:account_id/letters/:id\n"
FINDING = Passage("finding", "findings/F-001/finding.md", "Letters", "A letter was open to everybody.", 5, "https://github.com/x#L5", "2026-12-20")


class Fake(FakeModel):
    budget, seconds = 4.0, 900
    config = settings.load("test-cases", CONFIG_FILE)


def case(id="TC-002", criteria=("AC-1",), action="As Agent B, request `GET /api/v1/accounts/<account A>/letters/<id>`", expected=("The answer holds no text of the letter",)):
    return {
        "id": id, "title": "Nobody else can read a letter", "criteria": list(criteria), "testType": "Security", "scenarioType": "Negative",
        "prerequisites": "Agent A has a letter", "testData": "agent.b@staff.example.test",
        "steps": [{"action": "As Agent A, open the letter", "expected": ["Its text is visible"]}, {"action": action, "expected": list(expected)}],
    }  # fmt: skip


def proof(criterion="AC-1", id="TC-002", step=2):
    return {"criterion": criterion, "case": id, "step": step, "notices": "The answer holds the letter"}


ASKED = {"criterion": "AC-2", "question": "How many seconds are allowed?"}


def reply(*cases, proofs=None, questions=(ASKED,), used=(1,)):
    cases = cases or (case(),)
    return {"cases": list(cases), "proofs": [proof(id=one["id"]) for one in cases] if proofs is None else proofs, "questions": list(questions), "used": list(used)}


def changed(case, specFirst="", proofs=None, used=(1,)):
    """The answer to a wish."""
    return {"specFirst": specFirst, "case": case, "proofs": [proof(id=case["id"])] if case and proofs is None else proofs or [], "used": list(used)}


def objection(fault="Agent C could still read it"):
    return {"criterion": "AC-1", "case": "TC-002", "fault": fault, "why": "Only Agent B tries"}


def objections(*found):
    return {"objections": list(found)}


def write_checkout(folder: Path) -> None:
    for path, text in {f"{FOLDER}/spec.md": SPEC, "specs/SPEC-001-stamp/test-cases.md": OTHER, "api-addresses.txt": ADDRESSES}.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(text, encoding="utf-8", newline="\n")
    for path in ("scripts/cases.mjs", ".agents/skills/test-case-design/SKILL.md"):
        (folder / "harness" / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(HARNESS / path, folder / "harness" / path)


def read_json(file: Path):
    return json.loads(file.read_text(encoding="utf-8"))
