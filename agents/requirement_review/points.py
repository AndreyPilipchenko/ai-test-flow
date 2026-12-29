"""Finds the gaps, conflicts and untestable points of one draft. Runs inside the container; review.py starts it.

Rules: docs/features/007-requirement-review/spec.md, FR-002 to FR-005
"""

import argparse
import json
import secrets
import sys
from pathlib import Path
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

import settings
from connections import Cancelled
from knowledge.answer import SHORTEST, about, shown
from knowledge.sources import KINDS, Passage
from model import Model, WrongAnswer
from root_cause.draft import RunRecord
from root_cause.graph import ask_model, recorded, request
from root_cause.rules import Answer

AGENT = "requirement-review"
PROMPTS = Path(__file__).parent / "prompts"
DRAFT = "draft"
# Characters of a problem or a question. The instructions ask for three sentences.
LONGEST = 500


class Quote(Answer):
    # 0 is the draft, every other number a passage.
    place: int
    quote: str


class Point(Answer):
    kind: Literal["conflict", "clarification", "testability"]
    problem: str
    question: str
    quotes: list[Quote]


class Reply(Answer):
    points: list[Point]


class State(TypedDict, total=False):
    round: int
    reply: Reply | None
    good: list[Point]
    # How many points of the last try were wrong.
    wrong: int
    feedback: list[str]
    # The model answered at least once in the right form.
    answered: bool
    done: bool
    stopped: str


def make_model(folder: Path) -> Model:
    config = settings.load(AGENT, folder / settings.COPY)
    return Model(config, config.usd_per_step, config.minutes * 60)


def problem(point: Point, draft: str, passages: list[Passage]) -> str | None:
    if not point.problem.strip() or not point.question.strip():
        return "it has no problem or no question"
    if max(len(point.problem), len(point.question)) > LONGEST:
        return f"its problem or question is longer than {LONGEST} characters"
    for quote in point.quotes:
        if not 0 <= quote.place <= len(passages):
            return f"there is no passage {quote.place}"
        if len(quote.quote.strip()) < SHORTEST:
            return f'the quote "{quote.quote}" is shorter than {SHORTEST} characters'
        text, name = (passages[quote.place - 1].text, f"passage {quote.place}") if quote.place else (draft, "the draft")
        if not any(quote.quote in line for line in text.splitlines()):
            return f'the quote "{quote.quote}" does not stand in one line of {name}'
    if all(quote.place for quote in point.quotes):
        return "it quotes nothing from the draft"
    if point.kind == "conflict" and len({(quote.place, quote.quote) for quote in point.quotes}) < 2:
        return "a conflict needs two places"
    return None


def place(quote: Quote, draft: str, passages: list[Passage]) -> dict:
    if quote.place:
        return {"quote": quote.quote, **about(passages[quote.place - 1])}
    line = next(number for number, line in enumerate(draft.splitlines(), 1) if quote.quote in line)
    return {"quote": quote.quote, "path": DRAFT, "line": line}


def same(point: Point) -> tuple:
    return point.kind, frozenset((quote.place, quote.quote) for quote in point.quotes)


def settled(point: Point, passages: list[Passage], not_problems: list[dict]) -> bool:
    """The owner called it no problem before. A conflict with another place is a new one."""
    own = {quote.quote for quote in point.quotes if not quote.place}
    others = {passages[quote.place - 1].path for quote in point.quotes if quote.place}
    return any(entry["kind"] == point.kind and entry["quote"] in own and (point.kind != "conflict" or set(entry["others"]) == others) for entry in not_problems)


def review(draft: str, passages: list[Passage], not_problems: list[dict], model: Model, record: RunRecord) -> dict:
    calm = "\n".join(f"- {entry['kind']}{' with ' + ', '.join(entry['others']) if entry['others'] else ''}: {entry['quote']}" for entry in not_problems)

    def find(state: State) -> State:
        round = state["round"] + 1
        earlier = "\n".join(f"- {text}" for text in state["feedback"])
        mark = secrets.token_hex(8)
        text = request(
            f"DRAFT {mark}, place 0\n{draft}\n\n{shown(passages, mark)}",
            f"The kinds of passages, those that count more first: {', '.join(KINDS)}",
            calm and f"The owner said that these are not a problem:\n{calm}",
            earlier and f"These points were sent back. Return only them, corrected, or leave them out. All others are kept:\n{earlier}",
            mark=mark,
        )
        try:
            return {"round": round, "reply": ask_model(model, record, ["points"], round, text, Reply), "answered": True}
        except WrongAnswer as error:
            return {"round": round, "reply": None, "feedback": [*state["feedback"], str(error)]}
        except Cancelled as error:
            # What was found and checked before was paid for.
            if not state["answered"]:
                raise
            return {"round": round, "reply": None, "done": True, "stopped": str(error)}

    def check(state: State) -> State:
        if not state["reply"]:
            return {}
        good, problems = list(state["good"]), []
        known = {same(point) for point in good}
        for point in state["reply"].points:
            if why := problem(point, draft, passages):
                problems.append(f"{point.kind}, {point.problem}: {why}")
            elif same(point) not in known and not settled(point, passages, not_problems):
                known.add(same(point))
                good.append(point)
        record.write("check", state["round"], "sent back" if problems else "accepted", problems=problems)
        return {"good": good, "wrong": len(problems), "feedback": [*state["feedback"], *problems], "done": not problems}

    graph = StateGraph(State)
    for node in (find, check):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "find")
    graph.add_edge("find", "check")
    graph.add_conditional_edges("check", lambda state: END if state["done"] or state["round"] >= model.config.rounds else "find", ["find", END])
    start: State = {"round": 0, "good": [], "wrong": 0, "feedback": [], "answered": False, "done": False, "stopped": ""}
    state = graph.compile().invoke(start, {"recursion_limit": 10 + 2 * model.config.rounds})
    if not state["answered"]:
        # Without this, a review that failed would look like a draft without problems.
        raise Cancelled("No answer had the required form")
    found = [{**point.model_dump(), "quotes": [place(quote, draft, passages) for quote in point.quotes]} for point in state["good"]]
    return {"result": "reviewed", "points": found, "leftOut": state["wrong"], "refused": state["feedback"], "stopped": state["stopped"], "rounds": state["round"]}


def run(arguments: list[str], model: Model | None, work) -> int:
    """Reads the request, does the work and leaves its record. Also used by wording.py."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", type=Path, default=Path("/evidence"))
    parser.add_argument("--output", type=Path, default=Path("/output"))
    options = parser.parse_args(arguments)
    model = model or make_model(options.evidence)
    asked = json.loads((options.evidence / "request.json").read_text(encoding="utf-8"))
    passages = [Passage(**passage) for passage in asked["passages"]]
    outcome = recorded(options.output, model, lambda record: work(asked, passages, model, record), model.config.rounds, PROMPTS)
    return 1 if outcome["result"] == "cancelled" else 0


def main(arguments: list[str], model: Model | None = None) -> int:
    return run(arguments, model, lambda asked, passages, model, record: review(asked["draft"], passages, asked["notProblems"], model, record))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
