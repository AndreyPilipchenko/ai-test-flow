"""One analysis: propose, check, try to disprove, a limited number of rounds. Runs inside the container; start.py starts it."""

import argparse
import json
import secrets
import sys
from pathlib import Path
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

import settings
from root_cause.draft import PROMPTS, RunRecord, write_draft
from root_cause.evidence import NOTHING, Evidence, Refused
from model import Cancelled, Model, WrongAnswer
from root_cause.rules import Proposal, Review, check_cause, check_quotes, is_intermittent, prove

AGENT = "root-cause"
PLAIN = "Here is the evidence of a failed automated test. What caused the failure?"


class State(TypedDict, total=False):
    round: int
    evidence: str
    proposal: Proposal | None
    causes: list[dict]
    next_check: str
    feedback: list[str]
    doubts: list[str]
    ruled_out: list[str]
    done: bool


def make_model(folder: Path) -> Model:
    """With the limits of the copy that lies next to the evidence."""
    config = settings.load(AGENT, folder / settings.COPY)
    return Model(config, config.usd_per_analysis, config.minutes * 60)


def request(evidence_text: str, *parts: str, mark: str = "") -> str:
    # Random, so that no text in the evidence can pretend to end it.
    mark = f"=== EVIDENCE {mark or secrets.token_hex(8)} ==="
    return "\n\n".join([f"{mark}\n{evidence_text}\n{mark}", *(part for part in parts if part)])


def read_hint(folder: Path) -> str:
    """The owner's note for a new version. It stands apart from the evidence, and Evidence never reads its file."""
    file = folder / "hint.json"
    if not file.is_file():
        return ""
    hint = json.loads(file.read_text(encoding="utf-8"))
    return "\n".join([f"The owner's note, a hint and not evidence:\n{hint['note']}", *(["The earlier causes:", *(f"- {text}" for text in hint["earlier"])] if hint["earlier"] else [])])


def ask_model(model: Model, record: RunRecord, prompts: list[str], round: int, text: str, answer, *more: str):
    """One recorded model call. The first prompt gives the step its name. More instructions can follow the prompts."""
    instructions = "\n".join([*((record.prompts / f"{name}.md").read_text(encoding="utf-8") for name in prompts), *more])
    with record.step(prompts[0], round, model, text) as entry:
        result = model.ask(instructions, text, answer)
        entry["answer"] = result.model_dump()
        return result


def analyse(evidence: Evidence, model: Model, record: RunRecord, hint: str = "") -> dict:
    case = f"The test that did not pass: {evidence.case}"
    extra = ["intermittent"] if is_intermittent(evidence) else []

    def ask(step: str, state: State, text: str, answer, *more: str):
        return ask_model(model, record, [step, *extra, *more], state["round"], text, answer)

    def propose(state: State) -> State:
        state = {**state, "round": state["round"] + 1}
        earlier = "\n".join(f"- {text}" for text in state["feedback"])
        text = request(state["evidence"], case, hint, earlier and f"Earlier answers were sent back:\n{earlier}")
        try:
            return {"round": state["round"], "proposal": ask("propose", state, text, Proposal, *(["hint"] if hint else [])), "causes": []}
        except WrongAnswer as error:
            return {"round": state["round"], "proposal": None, "causes": [], "feedback": [*state["feedback"], str(error)]}

    def check(state: State) -> State:
        if not state["proposal"]:
            return {}
        causes, feedback = [], []
        for position, cause in enumerate(state["proposal"].causes):
            checked, problems = check_cause(cause, evidence)
            feedback += [f"{cause.route}: {problem}" for problem in problems]
            if problems and position == 0:
                break
            if not problems:
                causes.append(checked)
        searches = state["proposal"].searches
        change: State = {"causes": causes, "feedback": [*state["feedback"], *feedback], "next_check": state["proposal"].causes[0].check}
        record.write("check", state["round"], "accepted" if causes else "sent back", problems=feedback, searches=len(searches))
        if searches:
            found = evidence.search(searches)
            change["evidence"] = f"{state['evidence']}\n\nMore lines for {json.dumps(searches, ensure_ascii=False)}:\n{found}"
            # "Unknown" is final only when a search brought nothing new.
            if causes and causes[0]["route"] == "unknown" and found != NOTHING:
                change["causes"] = []
        return change

    def review(state: State) -> State:
        leading = state["causes"][0]
        if leading["route"] == "unknown":
            return {"done": True}
        claim = f"Claim: {leading['route']}. {leading['summary']}\nQuotes:\n"
        claim += "\n".join(f"- {quote['file']}, line {quote['line']}: {quote['quote']}" for quote in leading["evidence"])
        try:
            answer = ask("disprove", state, request(state["evidence"], case, claim), Review)
        except WrongAnswer as error:
            return {"causes": [], "feedback": [*state["feedback"], f"The review failed: {error}"]}
        quotes, problems = check_quotes(answer.quotes, evidence)
        against = [quote for quote in quotes if not quote["supports"]]
        disproved = answer.disproved and bool(against)
        record.write("review", state["round"], "disproved" if disproved else "not disproved", problems=problems, reason=answer.reason)
        if disproved:
            ruled_out = f"{leading['route'].replace('-', ' ').capitalize()}: {leading['summary']} Reason: {answer.reason}"
            feedback = f"{leading['route']}: {leading['summary']} Disproved: {answer.reason}"
            return {"causes": [], "feedback": [*state["feedback"], feedback], "ruled_out": [*state["ruled_out"], ruled_out]}
        doubts = [*answer.doubts, *([f"The review disagreed, but without a real quote: {answer.reason}"] if answer.disproved else [])]
        known = {(quote["file"], quote["quote"]) for quote in leading["evidence"]}
        leading = {**leading, "evidence": [*leading["evidence"], *(q for q in against if (q["file"], q["quote"]) not in known)]}
        return {"done": True, "causes": [leading, *state["causes"][1:]], "doubts": doubts}

    def after(state: State) -> str:
        if state.get("done"):
            return END
        return "propose" if state["round"] < model.config.rounds else END

    graph = StateGraph(State)
    for node in (propose, check, review):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "propose")
    graph.add_edge("propose", "check")
    graph.add_conditional_edges("check", lambda state: "review" if state["causes"] else after(state), ["propose", "review", END])
    graph.add_conditional_edges("review", after, ["propose", END])
    start: State = {"round": 0, "evidence": evidence.select(), "feedback": [], "doubts": [], "ruled_out": [], "next_check": "", "done": False}
    return conclude(graph.compile().invoke(start, {"recursion_limit": 10 + 3 * model.config.rounds}), evidence, model.config.rounds)


def conclude(state: State, evidence: Evidence, rounds: int) -> dict:
    """Code adds what the model may not decide: "confirmed" or "probable"."""
    causes, doubts = state["causes"], state["doubts"]
    if not state["done"]:
        causes = [{
            "route": "unknown",
            "summary": f"No cause passed both checks within {settings.counted(rounds, "round")}.",
            "evidence": [evidence.result_quote(evidence.first)],
            "nextCheck": state["next_check"] or "Run the same test again on the same version, and collect its evidence",
        }]  # fmt: skip
    unknown = causes[0]["route"] == "unknown"
    if unknown:
        doubts = state["feedback"]
    for position, cause in enumerate(causes):
        proof, reason = prove(cause["route"], evidence) if position == 0 else (None, "Only the leading cause was reviewed")
        cause["confidence"] = "confirmed" if proof else "probable"
        if proof:
            cause["proof"] = proof
            del cause["nextCheck"]
        else:
            cause["whyProbable"] = reason
    ruled_out = list(dict.fromkeys(state["ruled_out"]))
    return {"result": "unknown" if unknown else "finished", "causes": causes, "doubts": doubts, "ruledOut": ruled_out, "rounds": state["round"]}


def plain(evidence: Evidence, model: Model, record: RunRecord) -> dict:
    """The comparison of SC-007: one request without our instructions, checks and review."""
    text = request(evidence.select(), PLAIN)
    with record.step("plain", 1, model, text) as entry:
        answer = model.ask("Answer from the evidence.", text, Proposal)
        entry["answer"] = answer.model_dump()
    problems = [problem for cause in answer.causes for problem in check_quotes(cause.evidence, evidence)[1]]
    return {"result": "plain", "causes": [cause.model_dump() for cause in answer.causes], "wrongQuotes": problems, "rounds": 1}


def recorded(output: Path, model, work, rounds: int | None = None, prompts: Path = PROMPTS) -> dict:
    """Does the work and leaves its record and result.json, however it ends."""
    record = RunRecord(output, prompts)
    try:
        outcome = work(record)
    except (Refused, Cancelled) as error:
        outcome = {"result": "refused" if isinstance(error, Refused) else "cancelled", "reason": str(error)}
    except Exception as error:
        record.finish({"result": "cancelled", "reason": f"Unexpected error: {type(error).__name__}: {error}"}, model, rounds)
        raise
    record.finish(outcome, model, rounds)
    return outcome


def main(arguments: list[str], model: Model | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", required=True)
    parser.add_argument("--finding", required=True)
    parser.add_argument("--evidence", type=Path, default=Path("/evidence"))
    parser.add_argument("--output", type=Path, default=Path("/output"))
    parser.add_argument("--plain", action="store_true")
    options = parser.parse_args(arguments)

    model = model or make_model(options.evidence)

    def work(record: RunRecord) -> dict:
        evidence = Evidence(options.evidence, options.case)
        outcome = plain(evidence, model, record) if options.plain else analyse(evidence, model, record, read_hint(options.evidence))
        if not options.plain:
            write_draft(options.output / "draft", options.finding, evidence, outcome, record.summary(model, outcome))
        return outcome

    outcome = recorded(options.output, model, work, 1 if options.plain else model.config.rounds)
    return {"cancelled": 1, "refused": 2}.get(outcome["result"], 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
