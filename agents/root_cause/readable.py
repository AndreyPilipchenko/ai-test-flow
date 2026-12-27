"""Writes finding.md, the page a person reads, from finding.json. Standard library only.

After a change to finding.json: python agents/root_cause/readable.py findings/F-001
"""

import json
import re
import sys
from pathlib import Path

HEALTH = {True: "healthy", False: "not healthy"}


def plain(text: str) -> str:
    """Text of the model must not become a link, picture or HTML."""
    return re.sub(r"([\\`*_\[\]<>|])", r"\\\1", " ".join(str(text).split()))


def block(text: str) -> str:
    longest = max((len(marks) for marks in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}text\n{text}\n{fence}"


def link(quote: dict) -> str:
    # GitHub shows line numbers of a Markdown file only in its plain view.
    view = "?plain=1" if quote["file"].endswith(".md") else ""
    return f"[{quote['file']}, line {quote['line']}](evidence/{quote['file']}{view}#L{quote['line']})"


def read_criteria(folder: Path) -> dict[str, tuple[int, str]]:
    """Line and text of each criterion in the spec as it was tested."""
    spec = folder / "evidence" / "spec.md"
    lines = spec.read_text(encoding="utf-8").split("\n") if spec.is_file() else []
    found = ((number, re.match(r"- \*\*(AC-\d+):\*\* (.+)", line)) for number, line in enumerate(lines, 1))
    return {match[1]: (number, match[2]) for number, match in found if match}


def linked(text: str, criteria: dict[str, tuple[int, str]]) -> str:
    """Safe text in which each known criterion leads to its line in the spec."""

    def to_link(match: re.Match) -> str:
        return f"[{match[0]}](evidence/spec.md?plain=1#L{criteria[match[0]][0]})" if match[0] in criteria else match[0]

    return re.sub(r"\bAC-\d+\b", to_link, plain(text))


def quotes(title: str, items: list[dict]) -> list[str]:
    return [f"**{title}**", *(f"{link(item)}\n\n{block(item['quote'])}" for item in items)] if items else []


def cause_parts(number: int, cause: dict, criteria: dict) -> list[str]:
    parts = [f"## Cause {number}: {name(cause)}", linked(cause["summary"], criteria)]
    if "proof" in cause:
        parts += [f"**Why it is confirmed:** {plain(cause['proof']['check'])}", *quotes("Proof", cause["proof"]["evidence"])]
    if "whyProbable" in cause:
        parts.append(f"**Why it is only probable:** {plain(cause['whyProbable'])}")
    if "nextCheck" in cause:
        parts.append(f"**What would prove or disprove it:** {plain(cause['nextCheck'])}")
    parts += quotes("Speaks for it", [quote for quote in cause["evidence"] if quote["supports"]])
    return parts + quotes("Speaks against it", [quote for quote in cause["evidence"] if not quote["supports"]])


def name(cause: dict) -> str:
    return f"{cause['route'].replace('-', ' ').capitalize()}, {cause['confidence']}"


def text(folder: Path) -> str:
    finding = json.loads((folder / "finding.json").read_text(encoding="utf-8"))
    results = folder / "evidence" / "outcomes.json"
    tests = json.loads(results.read_text(encoding="utf-8"))["tests"] if results.is_file() else []
    test = next((test for test in tests if test["id"] == finding["case"]), {"title": finding["case"], "errors": []})
    files = [("Bug text", "bug.md"), ("Task text", "task.md"), ("Task created", "receipts/task.json"), ("Filed", "receipts/file.json"), ("Closed", "receipts/close.json"), ("Prevention", "prevention.md")]
    criteria = read_criteria(folder)
    case, spec = finding["case"], finding["spec"]
    if (folder / "evidence" / "test-cases.md").is_file():
        case = f"[{case}](evidence/test-cases.md)"
    if (folder / "evidence" / "spec.md").is_file():
        heading = (folder / "evidence" / "spec.md").read_text(encoding="utf-8").split("\n")[0]
        spec = f"[{plain(heading.removeprefix('# '))}](evidence/spec.md)"
    healthy = (finding.get("application") or {}).get("healthy")
    also = finding.get("alsoCases", [])
    rows = [
        ("Status", finding["status"]),
        ("Leading cause", name(finding["causes"][0])),
        ("Behaviour", finding.get("intermittent") and "Intermittent: the same test also passed, although nothing changed"),
        ("Test case", f"{case} of {spec}"),
        ("Also fails", ", ".join(plain(item["case"]) for item in also)),
        ("Fails on", finding.get("affectedVersion")),
        ("Passes on", finding.get("fixedVersion")),
        ("Application after the test", HEALTH.get(healthy, "not known")),
        ("More", ", ".join(f"[{label}]({file})" for label, file in files if (folder / file).is_file())),
    ]
    ai = finding["ai"]
    parts = [
        f"# {finding['id']}: {plain(test['title'].removeprefix(finding['case'] + ': '))}",
        "\n".join(["| | |", "|---|---|", *(f"| **{label}** | {value} |" for label, value in rows if value)]),
    ]
    broken = [linked(id, criteria) + (f": {plain(criteria[id][1])}" if id in criteria else "") for id in finding["criteria"]]
    parts += ["## What should be true", "The acceptance criteria (AC) that this finding is about:", "\n".join(f"- {line}" for line in broken)]
    if test["errors"]:
        parts += ["## What the test reported", *(block(error) for error in test["errors"])]
    for number, cause in enumerate(finding["causes"], 1):
        parts += cause_parts(number, cause, criteria)
    if also:
        parts += ["## Other tests with this cause", *(part for item in also for part in quotes(plain(item["case"]), [item]))]
    if finding["doubts"]:
        parts += ["## Doubts from the review", "\n".join(f"- {linked(doubt, criteria)}" for doubt in finding["doubts"])]
    if finding["notRead"]:
        unread = "\n".join(f"- {file}: {count}" for file, count in finding["notRead"].items())
        parts += ["## Lines the AI did not read", f"<details><summary>{sum(finding['notRead'].values())} lines</summary>\n\n{unread}\n\n</details>"]
    # Findings from before the configuration file name only the model.
    used = f"{ai['provider']}, {ai['model']}, thinking level {ai['thinking']}" if "provider" in ai else ai["model"]
    calculated = " calculated" if ai.get("costFrom") == "calculated" else ""
    parts.append(
        f"---\n\nCauses proposed by AI ({used}, {ai['calls']} calls, {ai['durationSeconds']} s, ${ai['costUsd']:.2f}{calculated}). "
        "Code checked that each quote exists. Made from [finding.json](finding.json), which the checks use."
    )
    return "\n\n".join(parts) + "\n"


def write(folder: Path) -> None:
    (folder / "finding.md").write_text(text(folder), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    for folder in sys.argv[1:]:
        write(Path(folder))
