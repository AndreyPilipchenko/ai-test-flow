"""Writes the cases of one spec, checks them and lets a new reviewer try to refute them. Runs inside the container; write.py starts it.

The model may read the checkout, and nothing else. Rules: docs/features/008-test-cases/spec.md, FR-002 to FR-013
"""

import argparse
import json
import re
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

import settings
from connections import Cancelled, Claude
from knowledge.answer import about, shown
from knowledge.sources import Passage
from model import Model, WrongAnswer
from root_cause.draft import RunRecord
from root_cause.graph import ask_model, recorded, request
from root_cause.rules import Answer
from test_cases import addresses

AGENT = "test-cases"
PROMPTS = Path(__file__).parent / "prompts"
CHECKOUT = "checkout"
ADDRESSES = "api-addresses.txt"
SKILL = "harness/.agents/skills/test-case-design/SKILL.md"
CHECK = "harness/scripts/cases.mjs"


# The first three have the form of the harness, see its docs/test-case-design.md.
class Step(Answer):
    action: str
    expected: list[str]


class Case(Answer):
    id: str
    title: str
    criteria: list[str]
    testType: Literal["Functional", "Accessibility", "Compatibility", "UIUX", "Security", "Performance", "Responsiveness", "Localization"]
    scenarioType: Literal["Positive", "Negative"]
    prerequisites: str
    testData: str
    steps: list[Step]


class Proof(Answer):
    criterion: str
    case: str
    step: int
    notices: str


class Question(Answer):
    criterion: str
    question: str


class Reply(Answer):
    cases: list[Case]
    proofs: list[Proof]
    questions: list[Question]
    # Numbers of passages.
    used: list[int]


class Objection(Answer):
    criterion: str
    case: str
    fault: str
    why: str


class Review(Answer):
    objections: list[Objection]


class State(TypedDict, total=False):
    round: int
    reply: Reply | None
    # The last version in the right form: the reply, its text, whether it was reviewed, and the objections.
    good: dict | None
    # What goes back to the writer.
    problems: list[str]
    done: bool
    stopped: str


def make_model(evidence: Path, change: bool = False) -> Model:
    config = settings.load(AGENT, evidence / settings.COPY)
    budget, minutes = (config.usd_per_change, config.minutes_per_change) if change else (config.usd_per_draft, config.minutes)
    return Model(config, budget, minutes * 60, Claude(config, folder=evidence / CHECKOUT))


def rules(checkout: Path) -> str:
    """The part of the harness's skill that says what good cases are. Its steps are done by code here."""
    found = re.search(r"^## Rules for cases$.*", (checkout / SKILL).read_text(encoding="utf-8"), re.MULTILINE | re.DOTALL)
    if not found:
        raise Cancelled(f"{SKILL} has no rules for cases")
    return found[0]


def harness(command: str, checkout: Path, spec: str, reply: Reply) -> tuple[bool, str]:
    """Runs the check of the harness, or its writer. True and the output, or False and the problems."""
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "draft.json"
        file.write_text(reply.model_dump_json(), encoding="utf-8")
        done = subprocess.run(["node", str(checkout / CHECK), command, str(checkout / spec), str(file)], capture_output=True, encoding="utf-8", timeout=60)
    if done.returncode not in (0, 1):
        raise Cancelled(f"The check of the harness failed: {done.stderr.strip()[-300:]}")
    return done.returncode == 0, done.stdout if done.returncode == 0 else done.stderr.strip()


def texts(case: Case) -> list[str]:
    return [case.title, case.prerequisites, case.testData, *(text for step in case.steps for text in (step.action, *step.expected))]


def problems(reply: Reply, asked: dict, checkout: Path) -> list[str]:
    good, output = harness("check", checkout, asked["spec"], reply)
    found = [] if good else output.splitlines()
    known = (checkout / ADDRESSES).read_text(encoding="utf-8")
    for case in reply.cases:
        # Others may be named too, for example the one that a control step proves.
        if not set(case.criteria) & set(asked["criteria"]):
            found.append(f"{case.id}: it names none of the criteria to cover: {', '.join(asked['criteria'])}")
        found += [f"{case.id}: {why}" for why in addresses.unknown(texts(case), known)]
    return found + [f"used: there is no passage {number}" for number in reply.used if not 1 <= number <= len(asked["passages"])]


def questions(reply: Reply) -> str:
    """For the reviewer, who would otherwise miss a case for each of them."""
    return "QUESTIONS that the owner gets with these cases:\n" + ("\n".join(f"- {one.criterion}: {one.question}" for one in reply.questions) or "None.")


def sent_back(objections: list[Objection]) -> list[str]:
    return [f"{one.case}, {one.criterion}. A reviewer says: this fault would not be noticed: {one.fault} Why: {one.why}" for one in objections]


def asker(asked: dict, checkout: Path, model: Model, record: RunRecord):
    """Asks the model with spec, passages and the rules of the harness. Also used by change.py."""
    passages = [Passage(**passage) for passage in asked["passages"]]
    spec = (checkout / asked["spec"]).read_text(encoding="utf-8")
    skill = rules(checkout)
    record.write("start", 0, "ready", commit=asked["commit"], passages=len(passages))

    def ask(prompt: str, round: int, answer, *parts: str):
        mark = secrets.token_hex(8)
        text = request(f"SPEC {mark}, {asked['spec']}\n{spec}\n\n{shown(passages, mark)}", *parts, mark=mark)
        return ask_model(model, record, [prompt], round, text, answer, skill)

    return ask


def write(asked: dict, checkout: Path, model: Model, record: RunRecord) -> dict:
    ask = asker(asked, checkout, model, record)

    def propose(state: State) -> State:
        round = state["round"] + 1
        earlier = ""
        if state["problems"]:
            last = state["reply"].model_dump_json() if state["reply"] else "It had no usable form."
            earlier = f"Your last draft:\n{last}\n\nThese problems were found. Return the whole draft again, corrected:\n" + "\n".join(f"- {text}" for text in state["problems"])
        try:
            reply = ask("write", round, Reply, f"Cover these criteria: {', '.join(asked['criteria'])}\nThe first free number: {asked['first']}", earlier)
        except WrongAnswer as error:
            return {"round": round, "reply": None, "problems": [str(error)]}
        except Cancelled as error:
            # What was finished before was paid for.
            if not state["good"]:
                raise
            return {"done": True, "stopped": str(error)}
        return {"round": round, "reply": reply, "problems": []}

    def check(state: State) -> State:
        if state["done"] or not state["reply"]:
            return {}
        found = problems(state["reply"], asked, checkout)
        record.write("check", state["round"], "sent back" if found else "accepted", problems=found)
        if found:
            return {"problems": found}
        text = harness("write", checkout, asked["spec"], state["reply"])[1]
        return {"good": {"reply": state["reply"], "text": text, "reviewed": False, "objections": []}}

    def review(state: State) -> State:
        """Only for a version in the right form."""
        if state["done"] or state["problems"]:
            return {}
        try:
            found = ask("review", state["round"], Review, f"THE CASES. Review only the new ones, from {asked['first']} on:\n{state['good']['text']}", questions(state["good"]["reply"])).objections
        except (Cancelled, WrongAnswer) as error:
            return {"done": True, "stopped": str(error)}
        good = {**state["good"], "reviewed": True, "objections": [one.model_dump() for one in found]}
        return {"good": good, "problems": sent_back(found), "done": not found}

    graph = StateGraph(State)
    for node in (propose, check, review):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "propose")
    graph.add_edge("propose", "check")
    graph.add_edge("check", "review")
    graph.add_conditional_edges("review", lambda state: END if state["done"] or state["round"] >= model.config.rounds else "propose", ["propose", END])
    start: State = {"round": 0, "reply": None, "good": None, "problems": [], "done": False, "stopped": ""}
    state = graph.compile().invoke(start, {"recursion_limit": 10 + 3 * model.config.rounds})
    good = state["good"]
    if not good:
        raise Cancelled("No draft had the right form. The last problems: " + "; ".join(state["problems"])[:1000])
    reply = good["reply"].model_dump()
    used = [about(Passage(**asked["passages"][number - 1])) for number in dict.fromkeys(reply.pop("used"))]
    return {"result": "written", **reply, "used": used, "text": good["text"], "reviewed": good["reviewed"], "objections": good["objections"], "stopped": state["stopped"], "rounds": state["round"]}


def run(arguments: list[str], model: Model | None, make, work, rounds: int | None = None) -> int:
    """Reads the request, does the work and leaves its record. Also used by change.py."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", type=Path, default=Path("/evidence"))
    parser.add_argument("--output", type=Path, default=Path("/output"))
    options = parser.parse_args(arguments)
    model = model or make(options.evidence)
    asked = json.loads((options.evidence / "request.json").read_text(encoding="utf-8"))
    outcome = recorded(options.output, model, lambda record: work(asked, options.evidence / CHECKOUT, model, record), rounds or model.config.rounds, PROMPTS)
    return 1 if outcome["result"] == "cancelled" else 0


def main(arguments: list[str], model: Model | None = None) -> int:
    return run(arguments, model, make_model, write)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
