"""Changes the text of a draft. Without a model or LangGraph, because both review.py and the container use it."""

import re

SOURCES, QUESTIONS = "Sources", "Open questions"
TABLE = ["| Source | Used for |", "|---|---|"]


def is_heading(line: str, name: str = "") -> bool:
    return line.startswith("## ") and (not name or line[3:].strip().casefold() == name.casefold())


def apply(draft: str, changes: list[dict]) -> str:
    """The changes must not overlap. An empty text deletes the lines."""
    result = draft.split("\n")

    def place(change: dict) -> tuple[int, bool]:
        # A line added after line 5 stands before what replaces line 6.
        return (change["first"], False) if change["action"] == "add" else (change["first"] - 1, True)

    # From the end, so that the numbers of the lines before stay right.
    for change in reversed(sorted(changes, key=place)):
        start = place(change)[0]
        result[start : start if change["action"] == "add" else change["last"]] = change["text"].strip("\n").splitlines() if change["text"].strip() else []
    return "\n".join(result)


def protected(draft: str) -> set[int]:
    """The numbers of the lines that only code changes: headings, and the sections Sources and Open questions."""
    found, inside = set(), False
    for number, line in enumerate(draft.split("\n"), 1):
        if is_heading(line):
            inside = is_heading(line, SOURCES) or is_heading(line, QUESTIONS)
        if inside or line.startswith("##"):
            found.add(number)
    return found


def fill(draft: str, name: str, before: str, change) -> str:
    """Changes the body of one section. A missing one is added before the section `before`, or at the end."""
    lines = draft.split("\n")
    start = next((index for index, line in enumerate(lines) if is_heading(line, name)), None)
    if start is None:
        start = end = next((index for index, line in enumerate(lines) if before and is_heading(line, before)), len(lines))
        heading, body = f"## {name}", []
    else:
        end = next((index for index in range(start + 1, len(lines)) if is_heading(lines[index])), len(lines))
        heading, body = lines[start], "\n".join(lines[start + 1 : end]).strip("\n").splitlines()
    if [line.strip().rstrip(".").casefold() for line in body] == ["none"]:
        body = []
    parts = ("\n".join(lines[:start]), "\n".join([heading, "", *change(body)]), "\n".join(lines[end:]))
    return "\n\n".join(text for part in parts if (text := part.strip("\n"))) + "\n"


def add_sources(draft: str, rows: list[str]) -> str:
    def add(body: list[str]) -> list[str]:
        new = [text for text in dict.fromkeys(rows) if text not in body]
        last = max((index for index, line in enumerate(body, 1) if line.startswith("|")), default=0)
        if last:
            return [*body[:last], *new, *body[last:]]
        return [*body, *([""] if body else []), *TABLE, *new]

    return fill(draft, SOURCES, QUESTIONS, add) if rows else draft


def add_questions(draft: str, questions: list[str]) -> str:
    items = list(dict.fromkeys(f"- {' '.join(question.split())}" for question in questions))

    def add(body: list[str]) -> list[str]:
        new = [item for item in items if item not in body]
        return [*body, *([""] if new and body and not re.match(r"\s*[-*] ", body[-1]) else []), *new]

    return fill(draft, QUESTIONS, "", add) if items else draft


def row(date: str, decision: dict) -> str:
    """The owner's decision as a line of the table in Sources."""
    text = decision["sentence"].strip().rstrip(".").replace("|", r"\|")
    criteria = f" ({', '.join(decision['criteria'])})" if decision["criteria"] else ""
    return f"| Decision of the owner, {date} | {text}{criteria} |"
