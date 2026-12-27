"""Measures the search with fixed questions whose right places are known (FR-019). Free, without AI.

Usage: python agents/knowledge/validate.py [--ref HEAD] [--final]
"""

import argparse
import json
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]
from knowledge import search, sources  # noqa: E402

QUESTIONS = Path(__file__).with_name("questions.json")
FIRST = 5


@dataclass
class Report:
    asked: int
    found: int
    # The average place of the first right passage, among those that were found.
    rank: float | None
    missed: list[str]
    # Places that no passage holds any more.
    gone: list[str]


def load() -> list[dict]:
    return json.loads(QUESTIONS.read_text(encoding="utf-8"))


def fits(passage: sources.Passage, place: dict) -> bool:
    return passage.path == place["path"] and place["text"] in passage.text


def check_search(file: Path, questions: list[dict], final: bool = False) -> Report:
    ranks, missed, gone = [], [], []
    everything = search.all_passages(file)
    for question in questions:
        for place in question["places"]:
            if not any(fits(passage, place) for passage in everything):
                gone.append(f'{question["id"]}: {place["path"]}, "{place["text"]}"')
        # Held back, so that the search is not made to fit them.
        if not question["places"] or (question["heldBack"] and not final):
            continue
        best = search.search(file, question["question"], FIRST)
        rank = next((number for number, passage in enumerate(best, 1) if any(fits(passage, place) for place in question["places"])), None)
        if rank:
            ranks.append(rank)
        else:
            missed.append(question["id"])
    return Report(len(ranks) + len(missed), len(ranks), sum(ranks) / len(ranks) if ranks else None, missed, gone)


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Measures how often the search finds the right place.")
    parser.add_argument("--ref", default=sources.MAIN, help="commit of both repositories, for example HEAD in a pull request")
    parser.add_argument("--final", action="store_true", help="with the questions that are held back; only for the final report")
    options = parser.parse_args(arguments)
    questions = load()
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            file = Path(folder) / "search.db"
            places = sources.build(file, sources.read(ref=options.ref))
            report = check_search(file, questions, options.final)
    except sources.Refused as reason:
        print(f"Refused: {reason}")
        return 2
    print(f"Right source among the first {FIRST}: {report.found} of {report.asked} questions")
    if report.rank:
        print(f"Its average place: {report.rank:.1f}")
    names = {question["id"]: question["question"] for question in questions}
    for id in report.missed:
        print(f"- Not found: {id}, {names[id]}")
    held = sum(question["heldBack"] and bool(question["places"]) for question in questions)
    if held and not options.final:
        print(f"Held back for the final report: {held}")
    print(f"Without an answer, so not part of this: {sum(not question['places'] for question in questions)}")
    for place in places:
        print(f"A real secret was masked here, replace it: {place}")
    for place in report.gone:
        print(f"This place is gone, correct the question: {place}")
    return 1 if report.gone else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
