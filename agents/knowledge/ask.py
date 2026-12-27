"""The owner's commands for the knowledge base.

Usage: uv run --locked --project approvals python agents/knowledge/ask.py update
       uv run --locked --project approvals python agents/knowledge/ask.py search <words>
       uv run --locked --project approvals python agents/knowledge/ask.py ask <question>
"""

import argparse
import json
import shutil
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]
import settings  # noqa: E402
from knowledge import search, sources  # noqa: E402
from root_cause import start, stats  # noqa: E402
from root_cause.evidence import Refused as NoEvidence  # noqa: E402
from root_cause.publish import NotAllowed, Unavailable  # noqa: E402
from root_cause.watch import TestRuns, Watcher, fetch, keys, run_agent  # noqa: E402

FILE = sources.ROOT / "agent-runs" / "knowledge" / "search.db"
SHOWN = 5
AGENT = "knowledge"
# In agent-runs/. One folder for each question.
QUESTIONS = "knowledge/questions"
LONGEST_QUESTION = 1_000
CLOSEST = 3


def test_runs() -> Watcher:
    """Only to read test runs, so it gets no other right."""
    return Watcher(TestRuns(*keys()), None, None)


def update() -> None:
    for repository in sources.FILES:
        fetch(sources.ROOT / repository)
    passages = sources.read(sources.ROOT)
    try:
        passages += sources.results(test_runs())
    except (Unavailable, NotAllowed, NoEvidence, OSError) as reason:
        print(f"Without the latest test results: {reason}")
    places = sources.build(FILE, passages)
    counts = Counter(passage.kind for passage in passages)
    print(f"Built from {len(passages)} passages: {', '.join(f'{counts[kind]} {kind}' for kind in sources.KINDS if counts[kind])}")
    if places:
        print("A real secret was masked here. Replace it, because others may have seen it:", *(f"- {place}" for place in places), sep="\n")


def show(question: str) -> None:
    best = search.search(FILE, question, SHOWN)
    if not best:
        print("Not found")
    for number, passage in enumerate(best, 1):
        version = f", {passage.version}" if passage.version else ""
        print(f"{number}. {passage.title or passage.path}\n   {passage.kind}, {passage.date}{version}\n   {passage.link}\n")
        print("\n".join(f"   | {line}" for line in passage.text.splitlines()), end="\n\n")


def cost(folder: Path, most: float) -> float:
    """What a question cost. An unknown cost counts as the whole limit of a question."""
    output = folder / "output"
    if not any(output.glob("*-request.txt")):
        return 0.0
    lines = stats.record(output) if (output / "run.jsonl").is_file() else []
    costs = [line["costUsd"] for line in lines if "seconds" in line]
    finished = any(line["step"] == "end" for line in lines)
    return sum(costs) if finished and None not in costs else most


def spent_today(most: float) -> float:
    today = datetime.now().date()
    files = (start.ROOT / "agent-runs" / QUESTIONS).glob("*/question.json")
    asked = {file.parent: json.loads(file.read_text(encoding="utf-8"))["asked"] for file in files}
    return sum(cost(folder, most) for folder, at in asked.items() if datetime.fromisoformat(at).astimezone().date() == today)


def answer(question: str) -> dict:
    """The checked result, as answer.py wrote it. Costs money."""
    question = question.strip()
    if not question or len(question) > LONGEST_QUESTION:
        raise sources.Refused(f"Ask a question of at most {LONGEST_QUESTION} characters")
    if not FILE.is_file():
        raise sources.Refused("There is no knowledge base yet. Run update first")
    if sources.mask([question]) != [question]:
        raise sources.Refused("The question holds a real secret. It was not stored or sent")
    config = start.load_config(agent=AGENT)
    if spent_today(config.usd_per_question) + config.usd_per_question > config.usd_per_day:
        raise sources.Refused(f"The limit of today, ${config.usd_per_day:.2f}, leaves no room for another question")

    folder = start.new_folder(QUESTIONS)
    evidence, output = folder / "evidence", folder / "output"
    evidence.mkdir()
    output.mkdir()
    built = datetime.fromtimestamp(FILE.stat().st_mtime).date().isoformat()
    asked = {"question": question, "asked": datetime.now().astimezone().isoformat(timespec="seconds"), "built": built}
    try:
        for place in (folder, evidence):
            (place / "question.json").write_text(json.dumps(asked, ensure_ascii=False), encoding="utf-8")
        shutil.copyfile(FILE, evidence / "search.db")
        start.take_config(evidence, AGENT)
        reason = run_agent(evidence, output, [], module="knowledge.answer", agent=AGENT)
    except KeyboardInterrupt:
        reason = "Stopped by the owner"
    finally:
        # The record names the passages, so no copy of all texts is needed.
        shutil.rmtree(evidence)
    file = output / "result.json"
    text = file.read_text(encoding="utf-8") if file.is_file() else json.dumps({"result": "cancelled", "reason": reason})
    if sources.mask([text]) != [text]:
        raise sources.Refused("The answer holds a real secret, so it is not shown")
    return {**asked, **json.loads(text)}


def place(source: dict) -> str:
    version = f", {source['version']}" if source["version"] else ""
    return f"  {source['title'] or source['path']} ({source['kind']}, {source['date']}{version})\n  {source['link']}"


def tell(result: dict) -> int:
    print(f"{result['question']}\n")
    if result["result"] == "cancelled":
        print(f"No answer: {result['reason']}")
        return 1
    for statement in result["statements"]:
        print(statement["text"], *(f'  "{source["quote"]}"\n{place(source)}' for source in statement["sources"]), sep="\n", end="\n\n")
    if not result["statements"]:
        print(f"Not found. {result['missing']}".strip(), end="\n\n")
        if result["passages"]:
            print("Closest places, not an answer:", *(place(passage) for passage in result["passages"][:CLOSEST]), sep="\n", end="\n\n")
    if left := result["leftOut"]:
        print(f"{settings.counted(left, 'statement')} {'was' if left == 1 else 'were'} left out, because {'its source' if left == 1 else 'their sources'} could not be proven\n")
    print(f"Knowledge base of {result['built']}. Cost: ${result['ai']['costUsd']:.2f}")
    return 0


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Finds places in the documentation, findings and tests of this project.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("update", help="read the merged files again")
    commands.add_parser("search", help="show the best places, without AI").add_argument("words", nargs="+")
    commands.add_parser("ask", help="answer a question with sources; draws additional cost").add_argument("words", nargs="+")
    options = parser.parse_args(arguments)
    try:
        if options.command == "update":
            update()
        elif options.command == "ask":
            return tell(answer(" ".join(options.words)))
        else:
            show(" ".join(options.words))
    except (sources.Refused, NoEvidence, settings.Wrong, Unavailable) as reason:
        print(f"Refused: {reason}")
        return 2
    return 0


if __name__ == "__main__":
    # The Windows console may not know every character of a source.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
