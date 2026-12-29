"""Suggests the changed lines of a draft from the owner's answers. Runs inside the container; review.py starts it.

Rules: docs/features/007-requirement-review/spec.md, FR-009 to FR-011
"""

import re
import secrets
import sys
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from connections import Cancelled
from knowledge.answer import SHORTEST, about, shown
from knowledge.sources import Passage
from model import Model, WrongAnswer
from requirement_review import lines
from requirement_review.points import DRAFT, LONGEST, run
from root_cause.draft import RunRecord
from root_cause.graph import ask_model, request
from root_cause.rules import Answer


class Change(Answer):
    action: Literal["replace", "add"]
    first: int
    last: int
    # Empty deletes the lines.
    text: str
    answers: list[int]


class Decision(Answer):
    answer: int
    sentence: str
    criteria: list[str]


class Contradiction(Answer):
    answers: list[int]
    # 0 if two answers contradict each other.
    passage: int
    quote: str
    problem: str
    question: str


class Reply(Answer):
    changes: list[Change]
    decisions: list[Decision]
    contradictions: list[Contradiction]


class State(TypedDict, total=False):
    round: int
    reply: Reply | None
    # The last suggestion that code checked, without its wrong parts.
    kept: dict | None
    feedback: list[str]
    done: bool
    stopped: str


def criteria(text: str) -> list[str]:
    return re.findall(r"^- \*\*(AC-\d+):", text, re.MULTILINE)


def overlap(one: dict, other: dict) -> bool:
    if one["action"] == other["action"] == "add":
        return False
    if "add" in (one["action"], other["action"]):
        new, old = (one, other) if one["action"] == "add" else (other, one)
        return old["first"] <= new["first"] < old["last"]
    return one["first"] <= other["last"] and other["first"] <= one["last"]


def wrong_change(change: dict, good: list[dict], draft: str, numbers: set[int]) -> str | None:
    own = draft.splitlines()
    first, last, text = change["first"], change["last"], change["text"]
    if not change["answers"]:
        return "it names no answer"
    if unknown := set(change["answers"]) - numbers:
        return f"there is no answer {min(unknown)}"
    if not 1 <= first <= last <= len(own):
        return f"there are no lines {first} to {last}"
    if lines.protected(draft) & set(range(first, last + 1)):
        return "it touches a heading, Sources or Open questions, which only code changes"
    title = change["action"] == "replace" and first == 1
    if title and not text.startswith(own[0].partition(": ")[0] + ": "):
        return "it changes the number in the title"
    if any(line.startswith("#") for line in text.splitlines()[1 if title else 0 :]):
        return "it adds a heading"
    if not text.strip() if change["action"] == "add" else text.strip("\n").splitlines() == own[first - 1 : last]:
        return "it changes nothing"
    if any(overlap(change, other) for other in good):
        return "it overlaps with another change"
    found = criteria(lines.apply(draft, [*good, change]))
    if twice := next((name for name in found if found.count(name) > 1), None):
        return f"{twice} would be there twice"
    return None


def check_lines(reply: Reply, draft: str, numbers: set[int]) -> tuple[list[dict], list[dict], list[str]]:
    """Changes and decisions that belong together, and why others do not count."""
    changes, decisions, problems = [], [], []
    for change in (one.model_dump() for one in reply.changes):
        if why := wrong_change(change, changes, draft, numbers):
            problems.append(f'The change of lines {change["first"]} to {change["last"]}, "{change["text"]}": {why}')
        else:
            changes.append(change)
    known = criteria(lines.apply(draft, changes))
    for decision in (one.model_dump() for one in reply.decisions):
        sentence = decision["sentence"].strip()
        if decision["answer"] not in numbers:
            why = f"there is no answer {decision['answer']}"
        elif any(other["answer"] == decision["answer"] for other in decisions):
            why = "an answer cannot have two decisions"
        elif not sentence or len(sentence.splitlines()) > 1 or len(sentence) > LONGEST:
            why = f"it must be one sentence in one line, with at most {LONGEST} characters"
        elif missing := [name for name in decision["criteria"] if name not in known]:
            why = f"there is no {missing[0]}"
        else:
            decisions.append(decision)
            continue
        problems.append(f"The decision of answer {decision['answer']}: {why}")
    problems += [f"answer {number} changes a line but has no decision" for number in sorted({number for change in changes for number in change["answers"]} - {one["answer"] for one in decisions})]

    # A decision that never had a line confirms the text as it is. One that lost its line does not count.
    lined = {number for one in reply.changes for number in one.answers}
    # Dropping one may leave another alone, so until nothing changes.
    while True:
        decided = {one["answer"] for one in decisions}
        kept = [change for change in changes if decided.issuperset(change["answers"])]
        used, known = {number for change in kept for number in change["answers"]}, criteria(lines.apply(draft, kept))
        still = [one for one in decisions if (one["answer"] in used or one["answer"] not in lined) and set(one["criteria"]) <= set(known)]
        if (kept, still) == (changes, decisions):
            return changes, decisions, problems
        changes, decisions = kept, still


def wrong_contradiction(one: Contradiction, passages: list[Passage], answers: dict[int, dict], settled: list[dict]) -> str | None:
    if unknown := set(one.answers) - set(answers):
        return f"there is no answer {min(unknown)}"
    if not 0 <= one.passage <= len(passages):
        return f"there is no passage {one.passage}"
    if len(set(one.answers)) < (1 if one.passage else 2):
        return "it needs two answers, or an answer and a passage"
    if not one.problem.strip() or not one.question.strip() or max(len(one.problem), len(one.question)) > LONGEST:
        return f"it needs a problem and a question, each with at most {LONGEST} characters"
    path = ""
    if one.passage:
        passage = passages[one.passage - 1]
        path = passage.path
        if len(one.quote.strip()) < SHORTEST or not any(one.quote in line for line in passage.text.splitlines()):
            return f'the quote "{one.quote}" is shorter than {SHORTEST} characters or does not stand in one line of passage {one.passage}'
    # The owner also decided if the point they answered showed this passage.
    knew = path and any(quote["path"] == path for number in one.answers for quote in answers[number]["quotes"])
    if knew or any(set(entry["answers"]) == set(one.answers) and entry["path"] == path for entry in settled):
        return "the owner decided this already"
    return None


def as_point(one: Contradiction, passages: list[Passage], answers: dict[int, dict]) -> dict:
    numbers = sorted(set(one.answers))
    quotes = []
    for number in numbers:
        if (quote := answers[number]["quotes"][0]) not in quotes:
            quotes.append(quote)
    if one.passage:
        quotes.append({"quote": one.quote, **about(passages[one.passage - 1])})
    path = passages[one.passage - 1].path if one.passage else ""
    return {"kind": "conflict", "problem": one.problem, "question": one.question, "quotes": quotes, "settles": {"answers": numbers, "path": path}}


def suggest(draft: str, passages: list[Passage], given: list[dict], settled: list[dict], model: Model, record: RunRecord) -> dict:
    answers = {entry["number"]: entry for entry in given}
    numbered = "\n".join(f"{number}: {line}" for number, line in enumerate(draft.splitlines(), 1))

    def write(state: State) -> State:
        round = state["round"] + 1
        mark = secrets.token_hex(8)
        owner = "\n\n".join(
            "\n".join([f"ANSWER {number} {mark}", *(f"Quote from {'the draft' if quote['path'] == DRAFT else quote['path']}: {quote['quote']}" for quote in entry["quotes"]), f"Question: {entry['question']}", f"The owner's answer: {entry['answer']}"])
            for number, entry in answers.items()
        )  # fmt: skip
        earlier = "\n".join(f"- {text}" for text in state["feedback"])
        text = request(
            f"DRAFT {mark}, with line numbers\n{numbered}\n\n{owner}\n\n{shown(passages, mark)}",
            earlier and f"Earlier suggestions had these mistakes. Return the whole suggestion again, without them:\n{earlier}",
            mark=mark,
        )
        try:
            return {"round": round, "reply": ask_model(model, record, ["wording"], round, text, Reply)}
        except WrongAnswer as error:
            return {"round": round, "reply": None, "feedback": [*state["feedback"], str(error)]}
        except Cancelled as error:
            # What was checked before was paid for.
            if not state["kept"]:
                raise
            return {"round": round, "reply": None, "done": True, "stopped": str(error)}

    def check(state: State) -> State:
        reply = state["reply"]
        if not reply:
            return {}
        problems, points = [], []
        for one in reply.contradictions:
            if why := wrong_contradiction(one, passages, answers, settled):
                problems.append(f"The contradiction, {one.problem}: {why}")
            elif (point := as_point(one, passages, answers))["settles"] not in [other["settles"] for other in points]:
                points.append(point)
        refused = len(problems)
        changes, decisions, more = check_lines(reply, draft, set(answers))
        problems += more
        kept = {"changes": changes, "decisions": decisions, "contradictions": [], "leftOut": refused + len(reply.changes) - len(changes),
                "unused": sorted(set(answers) - {number for change in changes for number in change["answers"]})}  # fmt: skip
        if points:
            # The owner decides first. Wording made before would be paid for twice.
            kept = {"changes": [], "decisions": [], "contradictions": points, "leftOut": 0, "unused": []}
        done = bool(points) or not problems
        record.write("check", state["round"], "accepted" if done else "sent back", problems=problems)
        return {"kept": kept, "feedback": [*state["feedback"], *problems], "done": done}

    graph = StateGraph(State)
    for node in (write, check):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "write")
    graph.add_edge("write", "check")
    graph.add_conditional_edges("check", lambda state: END if state["done"] or state["round"] >= model.config.rounds else "write", ["write", END])
    start: State = {"round": 0, "kept": None, "feedback": [], "done": False, "stopped": ""}
    state = graph.compile().invoke(start, {"recursion_limit": 10 + 2 * model.config.rounds})
    if not state["kept"]:
        raise Cancelled("No answer had the required form")
    return {"result": "suggested", **state["kept"], "refused": state["feedback"], "stopped": state["stopped"], "rounds": state["round"]}


def main(arguments: list[str], model: Model | None = None) -> int:
    return run(arguments, model, lambda asked, passages, model, record: suggest(asked["draft"], passages, asked["answers"], asked["settled"], model, record))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
