"""Changes one case of a draft as the owner asks, and lets a new reviewer look at it. Runs inside the container; write.py starts it.

Rules: docs/features/008-test-cases/spec.md, FR-012, FR-013 and FR-015
"""

import sys
from pathlib import Path
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from connections import Cancelled
from knowledge.answer import about
from knowledge.sources import Passage
from model import Model, WrongAnswer
from root_cause.draft import RunRecord
from root_cause.rules import Answer
from test_cases import draft

# It is sent back once at most.
ROUNDS = 2


class Reply(Answer):
    # Why the spec has to change before this wish. Empty if the wish fits.
    specFirst: str
    case: draft.Case | None
    proofs: list[draft.Proof]
    # Numbers of passages.
    used: list[int]


class State(TypedDict, total=False):
    round: int
    reply: Reply | None
    # The last version in the right form: the whole draft, its text, whether it was reviewed, and the objections.
    good: dict | None
    # What goes back to the writer.
    problems: list[str]
    spec_first: str
    done: bool
    stopped: str


def make_model(evidence: Path) -> Model:
    return draft.make_model(evidence, change=True)


def change(asked: dict, checkout: Path, model: Model, record: RunRecord) -> dict:
    ask = draft.asker(asked, checkout, model, record)
    id, old = asked["case"], draft.Reply(**asked["draft"], used=[])
    wish = f"The owner's wish for {id}, in their own words:\n{asked['wish']}"
    open = "\n".join(f"- {one['case']}, {one['criterion']}: {one['fault']}" for one in asked["objections"])

    def wrong(reply: Reply) -> list[str]:
        if not reply.case:
            return [f"{id} is missing"]
        others = {reply.case.id, *(proof.case for proof in reply.proofs)} - {id}
        return [f"Only {id} may change, not {other}" for other in sorted(others)]

    def merged(reply: Reply) -> draft.Reply:
        """The draft with this one case. All others stay, whatever the model does."""
        return draft.Reply(
            cases=[reply.case if case.id == id else case for case in old.cases],
            proofs=sorted([*(proof for proof in old.proofs if proof.case != id), *reply.proofs], key=lambda proof: proof.case),
            questions=old.questions, used=reply.used,
        )  # fmt: skip

    def propose(state: State) -> State:
        round = state["round"] + 1
        earlier = ""
        if state["problems"]:
            last = state["reply"].model_dump_json() if state["reply"] else "It had no usable form."
            earlier = f"Your last answer:\n{last}\n\nThese problems were found. Answer again, corrected:\n" + "\n".join(f"- {text}" for text in state["problems"])
        try:
            reply = ask("change", round, Reply, f"THE DRAFT:\n{old.model_dump_json(exclude={'used'})}", open and f"Open objections of the last reviewer:\n{open}", wish, earlier)
        except WrongAnswer as error:
            return {"round": round, "reply": None, "problems": [str(error)]}
        except Cancelled as error:
            # What was finished before was paid for.
            if not state["good"]:
                raise
            return {"done": True, "stopped": str(error)}
        return {"round": round, "reply": reply, "problems": [], "spec_first": reply.specFirst.strip(), "done": bool(reply.specFirst.strip())}

    def check(state: State) -> State:
        if state["done"] or not state["reply"]:
            return {}
        found = wrong(state["reply"]) or draft.problems(merged(state["reply"]), asked, checkout)
        record.write("check", state["round"], "sent back" if found else "accepted", problems=found)
        if found:
            return {"problems": found}
        whole = merged(state["reply"])
        # An objection to the version before stays, because nobody looks again whether it is solved.
        before = state["good"]["objections"] if state["good"] else []
        return {"good": {"reply": whole, "text": draft.harness("write", checkout, asked["spec"], whole)[1], "reviewed": False, "objections": before}, "done": bool(before)}

    def review(state: State) -> State:
        """Only once, and only for a version in the right form."""
        if state["done"] or state["problems"]:
            return {}
        good = state["good"]
        try:
            found = ask("review", state["round"], draft.Review, f"THE CASES. Review only {id} and its criteria. The others show what is covered elsewhere:\n{good['text']}", draft.questions(good["reply"]), wish).objections
        except (Cancelled, WrongAnswer) as error:
            return {"done": True, "stopped": str(error)}
        return {"good": {**good, "reviewed": True, "objections": [one.model_dump() for one in found]}, "problems": draft.sent_back(found), "done": not found}

    graph = StateGraph(State)
    for node in (propose, check, review):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "propose")
    graph.add_edge("propose", "check")
    graph.add_edge("check", "review")
    graph.add_conditional_edges("review", lambda state: END if state["done"] or state["round"] >= ROUNDS else "propose", ["propose", END])
    start: State = {"round": 0, "reply": None, "good": None, "problems": [], "spec_first": "", "done": False, "stopped": ""}
    state = graph.compile().invoke(start, {"recursion_limit": 10 + 3 * ROUNDS})
    if state["spec_first"]:
        return {"result": "spec first", "reason": state["spec_first"]}
    good = state["good"]
    if not good:
        raise Cancelled("The changed case had no right form. The last problems: " + "; ".join(state["problems"])[:1000])
    reply = good["reply"].model_dump()
    used = [about(Passage(**asked["passages"][number - 1])) for number in dict.fromkeys(reply.pop("used"))]
    return {"result": "changed", **reply, "used": used, "text": good["text"], "reviewed": good["reviewed"], "objections": good["objections"], "stopped": state["stopped"]}


def main(arguments: list[str], model: Model | None = None) -> int:
    return draft.run(arguments, model, make_model, change, ROUNDS)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
