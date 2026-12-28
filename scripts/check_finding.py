"""Checks root cause findings: every conclusion quotes evidence that exists, and "confirmed" has a proving check.

It cannot judge whether the reasoning is right; a person does that in review.
Usage: python3 check_finding.py [findings/F-001 ...]   (default: all findings)
"""
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

ROUTES = ["product-defect", "test-defect", "environment", "requirement-changed", "unknown"]
MIN_QUOTE = 10
TITLED = re.compile(r"# \S.*\n+\S")


def read(path: Path) -> str:
    return path.read_bytes().decode(errors="replace").replace("\r\n", "\n")


def no_number(name: str) -> None:
    raise ValueError(f"{name} is not valid JSON")


def read_json(path: Path) -> Any:
    # Python would accept NaN and Infinity.
    return json.loads(read(path), parse_constant=no_number)


def too_short(quote: Any) -> bool:
    return len(str(quote or "").strip()) < MIN_QUOTE


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def was_healthy(result: dict[str, Any]) -> bool:
    return (result.get("diagnostics") or {}).get("healthy") is True


def check_quote(label: str, evidence: Path, cite: dict[str, Any]) -> list[str]:
    file, quote = str(cite.get("file")), cite.get("quote")
    path = Path(os.path.abspath(evidence / file))
    if not path.is_relative_to(evidence):
        return [f"{label}: {file} is outside the evidence folder"]
    if not path.exists():
        return [f"{label}: evidence file {file} does not exist"]
    if too_short(quote):
        return [f"{label}: quote from {file} is too short"]
    return [] if str(quote) in read(path) else [f"{label}: quote not found in {file}"]


def check_cause(label: str, evidence: Path, finding: dict[str, Any], cause: dict[str, Any], tests: list[dict[str, Any]]) -> list[str]:
    problems = []
    route, confidence, proof = cause.get("route"), cause.get("confidence"), cause.get("proof") or {}
    cites = cause.get("evidence") or []
    if route not in ROUTES:
        problems.append(f"{label}: route must be one of {', '.join(ROUTES)}")
    if not cause.get("summary"):
        problems.append(f"{label}: summary is missing")
    if confidence not in ("confirmed", "probable"):
        problems.append(f"{label}: confidence must be confirmed or probable")
    if not any(cite.get("supports") is True for cite in cites):
        problems.append(f"{label} has no supporting evidence")
    for cite in [*cites, *(proof.get("evidence") or [])]:
        problems += check_quote(label, evidence, cite)
    if confidence == "confirmed":
        if route == "unknown":
            problems.append(f"{label}: an unknown cause cannot be confirmed")
        if not proof.get("check") or not proof.get("evidence"):
            problems.append(f'{label}: "confirmed" needs a proving check')
    if route == "product-defect":
        case = finding.get("case")
        result = next((test for test in tests if test.get("id") == case), None)
        if not result or result.get("outcome") == "passed":
            problems.append(f"{label}: a product defect is claimed, but {case} did not fail in the evidence")
        elif (result.get("outcome") != "failed" or not was_healthy(result)) and confidence != "confirmed":
            # Other outcomes, or an app that was down, usually mean an environment or test problem.
            problems.append(f"{label}: a product defect must be proven when the outcome is {result.get('outcome')} or the app was not healthy")
    return problems


def check_also_cases(finding: dict[str, Any], route: str | None, tests: list[dict[str, Any]]) -> list[str]:
    """Each other test with the same cause needs a quote from its own errors, and a cause that can explain it."""
    also = finding.get("alsoCases")
    if also is None:
        return []
    if not isinstance(also, list):
        return ["alsoCases must be a list"]
    problems = []
    if also and route == "unknown":
        problems.append("An unknown cause cannot explain other tests")
    names = [finding.get("case"), *(entry.get("case") for entry in also)]
    if len(set(names)) < len(names):
        problems.append("alsoCases names a test twice")
    for entry in also:
        case, quote = entry.get("case"), entry.get("quote")
        result = next((test for test in tests if test.get("id") == case), None)
        if not result or result.get("outcome") == "passed":
            problems.append(f"alsoCases: {case} did not fail in the evidence")
            continue
        if route == "product-defect" and (result.get("outcome") != "failed" or not was_healthy(result)):
            problems.append(f"alsoCases: {case} cannot be a product defect when the outcome is {result.get('outcome')} or the app was not healthy")
        if entry.get("file") != "outcomes.json":
            problems.append(f"alsoCases: the quote of {case} must come from outcomes.json")
        if too_short(quote):
            problems.append(f"alsoCases: the quote of {case} is too short")
        # Quotes are kept as they stand in the file, so the errors are compared in the same form.
        elif not any(str(quote) in json.dumps(error, ensure_ascii=False) for error in result.get("errors") or []):
            problems.append(f"alsoCases: quote not in the errors of {case}")
    return problems


def check_texts(folder: Path, causes: list[dict[str, Any]], defects: list[dict[str, Any]]) -> list[str]:
    bug, task = (read(folder / name) if (folder / name).exists() else None for name in ("bug.md", "task.md"))
    problems = []
    if causes and causes[0].get("route") == "unknown":
        if not TITLED.match(task or ""):
            problems.append('task.md must start with "# <title>", followed by the text of the task')
        if bug is not None:
            problems.append("A finding with an unknown cause must not have a bug.md")
        return problems
    if task is not None:
        problems.append("A finding with a known cause must not have a task.md")
    if defects and not TITLED.match(bug or ""):
        problems.append('bug.md must start with "# <title>", followed by the bug text')
    elif defects and all(cause.get("confidence") != "confirmed" for cause in defects) and "probable" not in (bug or "").lower():
        problems.append("bug.md must say that the cause is probable")
    return problems


def check_finding(folder: Path, finding: dict[str, Any]) -> list[str]:
    evidence = Path(os.path.abspath(folder / "evidence"))
    causes = finding.get("causes") or []
    defects = [cause for cause in causes if cause.get("route") == "product-defect"]
    # Other causes need no result, so a damaged file of a crashed run does not matter for them.
    needed = (defects or finding.get("alsoCases")) and (evidence / "outcomes.json").exists()
    run = read_json(evidence / "outcomes.json") if needed else {"tests": []}
    problems = [] if causes else ["The finding has no causes"]
    for index, cause in enumerate(causes, 1):
        problems += check_cause(f"cause {index}", evidence, finding, cause, run["tests"])
    problems += check_also_cases(finding, causes[0].get("route") if causes else None, run["tests"])
    if defects:
        affected, fixed = finding.get("affectedVersion"), finding.get("fixedVersion")
        if not affected or affected != run.get("version"):
            problems.append("affectedVersion must be the version in outcomes.json")
        if fixed and fixed == affected:
            problems.append("fixedVersion must differ from affectedVersion")
    problems += check_texts(folder, causes, defects)
    ai = finding.get("ai") or {}
    if not ai.get("model") or not ai.get("result") or not is_number(ai.get("durationSeconds")) or not is_number(ai.get("costUsd")):
        problems.append("The AI run record needs model, durationSeconds, costUsd and result")
    return problems


def main(folders: list[Path]) -> int:
    failed = False
    for folder in folders:
        for problem in check_finding(folder, read_json(folder / "finding.json")):
            print(f"{folder}: {problem}", file=sys.stderr)
            failed = True
    print(f"Checked {len(folders)} findings.")
    return 1 if failed else 0


if __name__ == "__main__":
    # Windows would otherwise use another encoding when a program reads this output.
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main([Path(name) for name in sys.argv[1:]] or sorted(Path("findings").glob("F-*"))))
