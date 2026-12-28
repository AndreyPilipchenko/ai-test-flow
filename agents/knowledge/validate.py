"""Measures search and answers with fixed questions whose right places are known (FR-019).

Usage: python agents/knowledge/validate.py [--ref HEAD] [--final]   search only, free
       python agents/knowledge/validate.py --answers               asks all questions, draws additional cost
       python agents/knowledge/validate.py --judge                 the owner judges answers, free
       python agents/knowledge/validate.py --report                all numbers as Markdown, free
"""

import argparse
import json
import random
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]
from knowledge import search, sources  # noqa: E402

QUESTIONS = Path(__file__).with_name("questions.json")
FIRST = 5
JUDGED = 20
HELP_CENTER = "help-center/"
# One validation: its copy of the search file, the answers and what the owner judged. Move it away to start a new one.
FOLDER = sources.ROOT / "agent-runs" / "knowledge" / "validation"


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


def stored(name: str) -> dict:
    file = FOLDER / f"{name}.json"
    return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}


def ask_all(questions: list[dict]) -> int:
    """Goes on where it stopped, for example at the limit of a day. All days use the same copy of the search file."""
    # Here, because the free part runs without the packages of the bot.
    from knowledge import ask

    FOLDER.mkdir(parents=True, exist_ok=True)
    file, answers = FOLDER / "search.db", stored("answers")
    if not file.is_file():
        shutil.copyfile(ask.FILE, file)
    commit = sources.git(sources.ROOT, "rev-parse", "--short", "HEAD").strip()
    for question in questions:
        if question["id"] in answers:
            continue
        try:
            result = ask.answer(question["question"], file, validation=True)
        except (sources.Refused, ask.NoEvidence, ask.settings.Wrong) as reason:
            print(f"Stopped at {question['id']}: {reason}")
            break
        if result["result"] == "cancelled":
            print(f"Stopped at {question['id']}: {result['reason']}")
            break
        answers[question["id"]] = {**result, "commit": commit}
        ask.write_whole(FOLDER / "answers.json", answers)
        print(f"{question['id']}: {result['result']}, ${result['ai']['costUsd']:.2f}", flush=True)
    print(f"Answers: {len(answers)} of {len(questions)}")
    return 0 if len(answers) == len(questions) else 1


def to_judge(questions: list[dict], answers: dict) -> list[str]:
    """Always the same 20 answers, chosen by chance, and every answer to a question that has none: it may be a sourced correction."""
    shown = [question for question in questions if answers.get(question["id"], {}).get("statements")]
    known = sorted(question["id"] for question in shown if question["places"])
    return sorted(random.Random(0).sample(known, min(JUDGED, len(known)))) + [question["id"] for question in shown if not question["places"]]


def judge(questions: list[dict]) -> int:
    from knowledge import ask

    answers, judged = stored("answers"), stored("judged")
    if len(answers) < len(questions):
        print(f"Only {len(answers)} of {len(questions)} questions are answered. Run --answers first")
        return 1

    def yes(words: str) -> bool:
        while (reply := input(f"{words} [y/n] ").strip().lower()) not in ("y", "n"):
            pass
        return reply == "y"

    todo = [id for id in to_judge(questions, answers) if id not in judged]
    try:
        for number, id in enumerate(todo, 1):
            print(f"\n{number} of {len(todo)}: {answers[id]['question']}\n")
            supported = []
            for statement in answers[id]["statements"]:
                print(statement["text"], *(f'  "{source["quote"]}"\n{ask.place(source)}' for source in statement["sources"]), sep="\n")
                supported.append(yes("Does the source support this statement?"))
            judged[id] = {"supported": supported, "right": yes("Is the whole answer right?")}
            ask.write_whole(FOLDER / "judged.json", judged)
    except (KeyboardInterrupt, EOFError):
        print("\nStopped. The answers that are judged stay stored")
        return 1
    print("Everything is judged. --report shows the numbers")
    return 0


def report_all(questions: list[dict]) -> int:
    answers, judged, file = stored("answers"), stored("judged"), FOLDER / "search.db"
    if len(answers) < len(questions):
        print(f"Only {len(answers)} of {len(questions)} questions are answered. Run --answers first")
        return 1
    passages = {(passage.path, passage.line): passage for passage in search.all_passages(file)}
    known, unknown = [question for question in questions if question["places"]], [question for question in questions if not question["places"]]

    def given(question: dict) -> bool:
        return any(fits(passages[one["path"], one["line"]], place) for one in answers[question["id"]]["passages"] for place in question["places"])

    def share(good: int, all: int) -> str:
        return f"{good} of {all}" + (f" ({good / all:.0%})" if all else "")

    words = check_search(file, questions, final=True)
    missed = [question["id"] for question in known if not given(question)]
    held = [question for question in known if question["heldBack"]]
    silent = [question["id"] for question in known if not answers[question["id"]]["statements"]]
    talked = [question["id"] for question in unknown if answers[question["id"]]["statements"]]
    wrong_talk = [id for id in talked if not judged.get(id, {}).get("right")]
    quotes = [(id, source) for id, result in answers.items() for statement in result["statements"] for source in statement["sources"]]
    unreal = [id for id, source in quotes if source["quote"] not in getattr(passages.get((source["path"], source["line"])), "text", "")]
    sample = [id for id in to_judge(questions, answers) if id not in talked]
    done = [id for id in sample if id in judged]
    statements = [value for id in done for value in judged[id]["supported"]]
    costs, seconds = [result["ai"]["costUsd"] for result in answers.values()], [result["ai"]["durationSeconds"] for result in answers.values()]
    days = sorted({result["asked"][:10] for result in answers.values()})

    def sets(name: str) -> str:
        return ", ".join(sorted({str({**result, **result["ai"]}[name]) for result in answers.values()}))

    print(f"""Asked from {days[0]} to {days[-1]}. Model: {sets("model")} ({sets("provider")}, thinking {sets("thinking")}, instructions {sets("instructions")}). Commit: {sets("commit")}. Knowledge base of {sets("built")}, {len(passages)} passages.

| Measure | Result | Target | Judged by |
|---|---|---|---|
| A right place is among the passages that the model gets | {share(len(known) - len(missed), len(known))} | 36 of 40 | Code |
| The same, only questions that were held back | {share(sum(map(given, held)), len(held))} | None | Code |
| Word search alone: a right place in the first {FIRST} | {share(words.found, words.asked)}, average place {words.rank or 0:.1f} | None | Code |
| No answer in the sources: "not found" or a right correction | {share(len(unknown) - len(wrong_talk), len(unknown))} | 9 of 10 | Code, corrections by the owner |
| Wrongly "not found" | {share(len(silent), len(known))} | At most 4 of 40 | Code |
| Shown quotes that exist in their source | {share(len(quotes) - len(unreal), len(quotes))} | All | Code |
| Statements that their source supports, in {len(done)} of {len(sample)} answers | {share(sum(statements), len(statements))} | 95% | The owner |
| Right answers | {share(sum(judged[id]["right"] for id in done), len(done))} | 18 of 20 | The owner |
| Cost of a question | ${sum(costs) / len(costs):.2f} on average, ${max(costs):.2f} at most | $0.50 at most | Code |
| Time of the AI for a question | {sum(seconds) / len(seconds):.1f} s on average, {max(seconds):.1f} s at most | None | Code |
""")
    names = {question["id"]: question["question"] for question in questions}
    for words_, ids in (("No right place given", missed), ("Wrongly \"not found\"", silent), ("Answered without a source for it, or not judged yet", wrong_talk), ("Quote does not exist", unreal),
                        ("A statement is not supported", [id for id in done if not all(judged[id]["supported"])]), ("Wrong answer", [id for id in done if not judged[id]["right"]])):  # fmt: skip
        for id in dict.fromkeys(ids):
            print(f"- {words_}: {id}, {names[id]}")
    return 0


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Measures how often the search finds the right place.")
    parser.add_argument("--ref", default=sources.MAIN, help="commit of both repositories, for example HEAD in a pull request")
    parser.add_argument("--final", action="store_true", help="with the questions that are held back; only for the final report")
    what = parser.add_mutually_exclusive_group()
    what.add_argument("--answers", action="store_true", help="ask all questions; draws additional cost")
    what.add_argument("--judge", action="store_true", help="the owner judges answers")
    what.add_argument("--report", action="store_true", help="all numbers as Markdown")
    options = parser.parse_args(arguments)
    questions = load()
    if options.answers or options.judge or options.report:
        return (ask_all if options.answers else judge if options.judge else report_all)(questions)
    # Its text stays on the owner's computer, so a pull request check cannot search it.
    for question in questions:
        question["places"], left = [place for place in question["places"] if not place["path"].startswith(HELP_CENTER)], question["places"]
        question["helpCenter"] = bool(left) and not question["places"]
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
    print(f"About the help center, so not part of this: {sum(question['helpCenter'] for question in questions)}")
    print(f"Without an answer, so not part of this: {sum(not question['places'] and not question['helpCenter'] for question in questions)}")
    for place in places:
        print(f"A real secret was masked here, replace it: {place}")
    for place in report.gone:
        print(f"This place is gone, correct the question: {place}")
    return 1 if report.gone else 0


if __name__ == "__main__":
    # The Windows console may not know every character of a source.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
