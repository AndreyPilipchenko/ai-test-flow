"""What the model may answer, what may be claimed, and what a second run proves. Code decides this, not the model."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from root_cause.evidence import Evidence

Route = Literal["product-defect", "test-defect", "environment", "requirement-changed", "unknown"]


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Quote(Answer):
    file: str
    quote: str
    supports: bool


class Cause(Answer):
    route: Route
    summary: str = Field(min_length=1)
    evidence: list[Quote]
    check: str = Field(min_length=1)


class Proposal(Answer):
    causes: list[Cause] = Field(min_length=1, max_length=3)
    searches: list[str] = Field(max_length=3)


class Overview(Answer):
    groups: list[list[str]]


class SameCause(Answer):
    finding: str | None
    quote: str
    reason: str = Field(min_length=1)


class Review(Answer):
    disproved: bool
    reason: str = Field(min_length=1)
    quotes: list[Quote]
    doubts: list[str]


def check_quotes(quotes: list[Quote], evidence: Evidence) -> tuple[list[dict], list[str]]:
    good, problems = [], []
    for quote in quotes:
        found = evidence.find(quote.file, quote.quote)
        if isinstance(found, str):
            problems.append(found)
        else:
            good.append({"file": quote.file, "quote": found[0], "line": found[1], "supports": quote.supports})
    return good, problems


def not_allowed(route: str, evidence: Evidence) -> str | None:
    """Why this type of cause cannot explain the failure, whatever the quotes say."""
    if route == "product-defect":
        result = evidence.first.result(evidence.case)
        if not result or result["outcome"] != "failed":
            return "A product defect needs a failed check. This test did not fail at a check"
        if not (result["diagnostics"] or {}).get("healthy"):
            return "A product defect needs a healthy application after the test"
    return None


def check_cause(cause: Cause, evidence: Evidence) -> tuple[dict, list[str]]:
    quotes, problems = check_quotes(cause.evidence, evidence)
    if not any(quote["supports"] for quote in quotes):
        problems.append("No existing quote supports this cause")
    if problem := not_allowed(cause.route, evidence):
        problems.append(problem)
    return {"route": cause.route, "summary": cause.summary, "evidence": quotes, "nextCheck": cause.check}, problems


def not_comparable(evidence: Evidence) -> str | None:
    """Why the second run says nothing about the failure, or None if it does."""
    first, second, case = evidence.first, evidence.second, evidence.case
    if not second:
        return "There is no second run"
    result = second.result(case)
    if not result:
        return f"The second run does not contain {case}"
    if result["outcome"] != "passed":
        return f"{case} did not pass in the second run"
    if not second.health_checks or any(test["outcome"] != "passed" for test in second.health_checks):
        return "The application was not healthy in the second run"
    if not first.fingerprint(case) or first.fingerprint(case) != second.fingerprint(case):
        return "The two runs did not use the same approved test case"
    if not all((first.version, second.version, first.info.get("testsCommit"), second.info.get("testsCommit"))):
        return "The Chatwoot version or test commit of a run is not known"
    return None


def is_intermittent(evidence: Evidence) -> bool:
    """The test failed and passed on a healthy application, with nothing changed. This says what was seen, not why."""
    if not_comparable(evidence):
        return False
    first, second = evidence.first, evidence.second
    state = first.application(evidence.case)
    same = first.version == second.version and first.info["testsCommit"] == second.info["testsCommit"]
    return same and state is not None and state["healthy"] is True


def prove(route: str, evidence: Evidence) -> tuple[dict | None, str | None]:
    """The proof that the second run gives for this cause, or the reason why it gives none."""
    if route in ("unknown", "requirement-changed"):
        return None, "A second run cannot prove this cause"
    if reason := not_comparable(evidence):
        return None, reason
    if is_intermittent(evidence):
        return None, "The same test passed without any change. This shows that the failure is intermittent, not why"

    first, second, case = evidence.first, evidence.second, evidence.case
    versions, commits = (first.version, second.version), (first.info["testsCommit"], second.info["testsCommit"])
    failed = first.result(case)
    state = first.application(case)
    same_version, same_tests = versions[0] == versions[1], commits[0] == commits[1]
    healthy = state["healthy"] if state else None
    if route == "product-defect":
        proven = not same_version and same_tests and failed is not None and failed["outcome"] == "failed" and healthy is True
        check = f"The same test passed on {versions[1]}, and failed on {versions[0]}"
    elif route == "test-defect":
        proven = same_version and not same_tests
        check = f"The test passed on the same version after its code changed ({commits[0][:7]} to {commits[1][:7]})"
    else:
        proven = same_version and same_tests and healthy is False
        check = "The same test passed on the same version once the application was healthy"
    if not proven:
        return None, "What differs between the two runs does not prove this cause"
    return {"check": check, "evidence": [evidence.result_quote(second)]}, None
