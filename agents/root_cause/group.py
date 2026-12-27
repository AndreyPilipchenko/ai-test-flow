"""Explains several failed tests of one run. Each cause gets one full analysis; a test with the same cause is added to it.

Runs inside the container. The evidence folder also holds specs/<case>/ and, if there are findings, known.json.
"""

import argparse
import json
import sys
from pathlib import Path

from pydantic import BaseModel

import settings
from root_cause.draft import RunRecord, add_case, write_draft
from root_cause.evidence import Evidence
from root_cause.graph import AGENT, analyse, ask_model, recorded, request
from root_cause.model import Cancelled, Model, WrongAnswer
from root_cause.rules import Overview, SameCause, not_allowed

LONGEST_FAILURE = 5_000


class Found(BaseModel):
    """The leading cause of a finding: made in this run, or read from known.json."""

    finding: str
    case: str
    version: str | None
    route: str
    summary: str
    errors: list[str]


class Spending:
    """Gives each step its own model with its own limits, and adds up what the whole run cost."""

    def __init__(self, config: settings.Config, make=None):
        self.config = config
        self.make = make or (lambda budget, seconds: Model(config, budget, seconds))
        self.models = []
        self.budget = config.usd_per_run
        # Each analysis has its own time limit.
        self.seconds = None

    @property
    def calls(self) -> list[dict]:
        return [call for model in self.models for call in model.calls]

    @property
    def spent(self) -> float:
        return sum(model.spent for model in self.models)

    def model(self):
        left = self.budget - self.spent
        # As in Model.ask: a call that probably won't fit is not started.
        if left < max([0.01, *(call["costUsd"] or 0 for call in self.calls)]):
            raise Cancelled("The cost limit of the run is reached")
        self.models.append(self.make(min(self.config.usd_per_analysis, left), self.config.minutes * 60))
        return self.models[-1]


def failure(evidence: Evidence) -> str:
    result = evidence.first.result(evidence.case)
    if not result:
        return f"{evidence.case}: no result, because the run crashed"
    state = evidence.first.application(evidence.case)
    healthy = {True: "healthy", False: "not healthy"}.get(state and state["healthy"], "not known")
    text = "\n".join([f"{evidence.case}, {result['title']}", f"Outcome: {result['outcome']}. Application after the test: {healthy}", *result["errors"]])
    return text if len(text) <= LONGEST_FAILURE else f"{text[:LONGEST_FAILURE]}\n(cut)"


def overview(tests: dict[str, Evidence], spending: Spending, record: RunRecord) -> list[str]:
    """The order of the tests: one of each suggested group first, so that a limit costs the fewest causes."""
    text = request("\n\n".join(failure(evidence) for evidence in tests.values()))
    try:
        groups = ask_model(spending.model(), record, ["group"], 0, text, Overview).groups
    except WrongAnswer:
        groups = []
    places = sorted(((place, case) for group in groups for place, case in enumerate(group)), key=lambda item: item[0])
    # A test that the answer forgets still gets its turn, and an invented one does not.
    return list(dict.fromkeys([*(case for _, case in places if case in tests), *tests]))


def same_cause(evidence: Evidence, causes: list[Found], spending: Spending, record: RunRecord) -> dict | None:
    """The cause that also explains this test, or None if it needs its own analysis."""
    offered = [cause for cause in causes if cause.route != "unknown" and not not_allowed(cause.route, evidence)]
    if not offered or not evidence.first.result(evidence.case):
        return None
    known = [f"{cause.finding}: {cause.route}. {cause.summary}\nIt made {cause.case} fail with:\n"
             + "\n".join(cause.errors)[:LONGEST_FAILURE] for cause in offered]  # fmt: skip
    text = request("\n\n".join(["The test:", failure(evidence), "The findings:", *known]))
    try:
        answer = ask_model(spending.model(), record, ["same-cause"], 0, text, SameCause)
    except WrongAnswer:
        return None
    if answer.finding is None:
        return None
    found = evidence.find_in_failure(answer.quote)
    problem = found if isinstance(found, str) else None
    if answer.finding not in [cause.finding for cause in offered]:
        problem = f"{answer.finding} was not offered"
    if problem:
        record.write("check", 0, "sent back", case=evidence.case, problems=[problem])
        return None
    return {"result": "same cause", "finding": answer.finding, "file": "outcomes.json", "quote": found[0], "line": found[1], "reason": answer.reason}


def explain(tests: dict[str, Evidence], known: list[Found], first: int, output: Path, spending: Spending, record: RunRecord) -> dict:
    causes = list(known)
    results, order = {}, list(tests)

    def full_analysis(case: str, evidence: Evidence) -> dict:
        finding = f"F-{first + sum(result['result'] == 'analysed' for result in results.values()):03}"
        model = spending.model()
        folder = output / finding
        folder.mkdir()

        def work(own_record: RunRecord) -> dict:
            outcome = analyse(evidence, model, own_record)
            write_draft(folder / "draft", finding, evidence, outcome, own_record.summary(model, outcome))
            return outcome

        outcome = recorded(folder, model, work, spending.config.rounds)
        if "causes" not in outcome:
            raise Cancelled(outcome["reason"])
        leading = outcome["causes"][0]
        errors = (evidence.first.result(case) or {"errors": []})["errors"]
        causes.append(Found(finding=finding, case=case, version=evidence.first.version, errors=errors, route=leading["route"], summary=leading["summary"]))
        return {"result": "analysed", "finding": finding}

    stopped = None
    try:
        if len(tests) > 1:
            order = overview(tests, spending, record)
        for case in order:
            results[case] = same_cause(tests[case], causes, spending, record) or full_analysis(case, tests[case])
            draft = output / results[case]["finding"] / "draft"
            # An earlier finding is not here and stays as it is; result.json names the test.
            if results[case]["result"] == "same cause" and draft.is_dir():
                add_case(draft, case, results[case])
            record.write("test", 0, results[case]["result"], case=case, finding=results[case]["finding"])
    except Cancelled as error:
        # Also after the limit of a single analysis: the owner decides whether it goes on.
        stopped = str(error)
        for case in order:
            if case not in results:
                results[case] = {"result": "not analysed", "reason": stopped}
                record.write("test", 0, "not analysed", case=case, reason=stopped)
    return {"result": "incomplete" if stopped else "finished", "reason": stopped, "tests": results}


def main(arguments: list[str], make=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", required=True, nargs="+")
    parser.add_argument("--finding", required=True, help="first free number; each further finding gets the next one")
    parser.add_argument("--evidence", type=Path, default=Path("/evidence"))
    parser.add_argument("--output", type=Path, default=Path("/output"))
    options = parser.parse_args(arguments)
    spending = Spending(settings.load(AGENT, options.evidence / settings.COPY), make)

    def work(record: RunRecord) -> dict:
        tests = {case: Evidence(options.evidence, case, options.evidence / "specs" / case) for case in options.cases}
        version = next(iter(tests.values())).first.version
        file = options.evidence / "known.json"
        known = [Found.model_validate(entry) for entry in json.loads(file.read_text(encoding="utf-8"))] if file.is_file() else []
        known = [cause for cause in known if version and cause.version == version]
        return explain(tests, known, int(options.finding.removeprefix("F-")), options.output, spending, record)

    outcome = recorded(options.output, spending, work)
    return {"incomplete": 1, "cancelled": 1, "refused": 2}.get(outcome["result"], 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
