"""Answers one question from the passages that word search finds. Runs inside the container; ask.py starts it.

Rules: docs/features/006-knowledge-base/spec.md, FR-009 to FR-011
"""

import argparse
import json
import secrets
import sys
from dataclasses import asdict
from pathlib import Path
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

import settings
from knowledge import search
from knowledge.sources import KINDS, Passage
from model import Model, WrongAnswer
from root_cause.draft import RunRecord
from root_cause.graph import ask_model, recorded, request
from root_cause.rules import Answer

AGENT = "knowledge"
PROMPTS = Path(__file__).parent / "prompts"
# A shorter quote proves nothing.
SHORTEST = 10


class Guess(Answer):
    text: str


class Source(Answer):
    passage: int
    quote: str


class Statement(Answer):
    text: str
    sources: list[Source]


class Reply(Answer):
    statements: list[Statement]
    missing: str


class State(TypedDict, total=False):
    round: int
    guess: str
    passages: list[Passage]
    reply: Reply | None
    # The statements of the best try, and how many of its statements were wrong.
    good: list[dict]
    wrong: int
    missing: str
    refused: list[str]
    done: bool


def make_model(folder: Path) -> Model:
    config = settings.load(AGENT, folder / settings.COPY)
    return Model(config, config.usd_per_question, config.minutes * 60)


def about(passage: Passage) -> dict:
    """Everything but the text."""
    return {name: value for name, value in asdict(passage).items() if name != "text"}


def problem(statement: Statement, passages: list[Passage]) -> str | None:
    if not statement.text.strip() or not statement.sources:
        return "it has no text or no source"
    for source in statement.sources:
        if not 1 <= source.passage <= len(passages):
            return f"there is no passage {source.passage}"
        if len(source.quote.strip()) < SHORTEST:
            return f'the quote "{source.quote}" is shorter than {SHORTEST} characters'
        if not any(source.quote in line for line in passages[source.passage - 1].text.splitlines()):
            return f'the quote "{source.quote}" does not stand in one line of passage {source.passage}'
    return None


def shown(passages: list[Passage], mark: str) -> str:
    # With the random number of the request, so that no passage can pretend to be another one.
    heads = (f"PASSAGE {number} {mark}, {', '.join(part for part in (one.kind, one.path, one.title, one.date, one.version) if part)}" for number, one in enumerate(passages, 1))
    return "\n\n".join(f"{head}\n{passage.text}" for head, passage in zip(heads, passages, strict=True))


def answer(question: str, file: Path, model: Model, record: RunRecord) -> dict:
    asked = f"Question: {question}"

    def guess(state: State) -> State:
        try:
            return {"guess": ask_model(model, record, ["guess"], 0, asked, Guess).text}
        except WrongAnswer:
            return {"guess": ""}

    def find(state: State) -> State:
        passages = search.search(file, f"{question} {state['guess']}", model.config.passages)
        return {"passages": passages, "done": not passages}

    def reply(state: State) -> State:
        round = state["round"] + 1
        earlier = "\n".join(f"- {text}" for text in state["refused"])
        order = f"The kinds, those that count more first: {', '.join(KINDS)}"
        mark = secrets.token_hex(8)
        text = request(shown(state["passages"], mark), order, asked, earlier and f"Earlier statements were sent back:\n{earlier}", mark=mark)
        try:
            return {"round": round, "reply": ask_model(model, record, ["answer"], round, text, Reply)}
        except WrongAnswer as error:
            return {"round": round, "reply": None, "refused": [*state["refused"], str(error)]}

    def check(state: State) -> State:
        if not state["reply"]:
            return {}
        good, problems = [], []
        for statement in state["reply"].statements:
            if why := problem(statement, state["passages"]):
                problems.append(f"{statement.text}: {why}")
            else:
                sources = [{"quote": source.quote, **about(state["passages"][source.passage - 1])} for source in statement.sources]
                good.append({"text": statement.text, "sources": sources})
        record.write("check", state["round"], "sent back" if problems else "accepted", problems=problems)
        change: State = {"refused": [*state["refused"], *problems], "done": not problems}
        # A second try without anything right does not replace the first.
        if good or not state["good"]:
            change |= {"good": good, "wrong": len(problems), "missing": state["reply"].missing}
        return change

    graph = StateGraph(State)
    for node in (guess, find, reply, check):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "guess")
    graph.add_edge("guess", "find")
    graph.add_conditional_edges("find", lambda state: END if state["done"] else "reply", ["reply", END])
    graph.add_edge("reply", "check")
    graph.add_conditional_edges("check", lambda state: END if state["done"] or state["round"] >= model.config.rounds else "reply", ["reply", END])
    state = graph.compile().invoke({"round": 0, "good": [], "wrong": 0, "missing": "", "refused": [], "done": False}, {"recursion_limit": 10 + 2 * model.config.rounds})
    return {
        "result": "answered" if state["good"] else "not found", "statements": state["good"], "leftOut": state["wrong"], "missing": state["missing"],
        "refused": state["refused"], "guess": state["guess"], "passages": [about(passage) for passage in state["passages"]], "rounds": state["round"],
    }  # fmt: skip


def main(arguments: list[str], model: Model | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", type=Path, default=Path("/evidence"))
    parser.add_argument("--output", type=Path, default=Path("/output"))
    options = parser.parse_args(arguments)
    model = model or make_model(options.evidence)
    question = json.loads((options.evidence / "question.json").read_text(encoding="utf-8"))["question"]
    outcome = recorded(options.output, model, lambda record: answer(question, options.evidence / "search.db", model, record), model.config.rounds, PROMPTS)
    return 1 if outcome["result"] == "cancelled" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
