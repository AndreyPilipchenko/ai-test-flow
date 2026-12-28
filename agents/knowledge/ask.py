"""The owner's commands for the knowledge base.

Usage: uv run --locked --project approvals python agents/knowledge/ask.py update
       uv run --locked --project approvals python agents/knowledge/ask.py sync
       uv run --locked --project approvals python agents/knowledge/ask.py search <words>
       uv run --locked --project approvals python agents/knowledge/ask.py ask <question>
       uv run --locked --project approvals python agents/knowledge/ask.py metrics --days 7
"""

import argparse
import json
import math
import re
import shutil
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]
import settings  # noqa: E402
from knowledge import help_center, search, sources  # noqa: E402
from root_cause import start, stats  # noqa: E402
from root_cause.evidence import Refused as NoEvidence  # noqa: E402
from root_cause.publish import NotAllowed, Unavailable  # noqa: E402
from root_cause.watch import TestRuns, Watcher, fetch, keys, run_agent, write_whole  # noqa: E402

FILE = sources.ROOT / "agent-runs" / "knowledge" / "search.db"
HELP_CENTER = FILE.with_name("help-center.json")
SHOWN = 5
AGENT = "knowledge"
# In agent-runs/. One folder for each question.
QUESTIONS = "knowledge/questions"
NOTHING = "No information about this in the knowledge base."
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
    passages += help_center.passages(HELP_CENTER)
    if not HELP_CENTER.is_file():
        print("Without the Chatwoot help center. Run sync to read it")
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


def answer(question: str, file: Path | None = None, **notes) -> dict:
    """The checked result, as answer.py wrote it. Costs money. The notes go into the record: the id of a Slack message, or that it is a validation."""
    file = file or FILE
    question = question.strip()
    if not question or len(question) > LONGEST_QUESTION:
        raise sources.Refused(f"Ask a question of at most {LONGEST_QUESTION} characters")
    if not file.is_file():
        raise sources.Refused("There is no knowledge base yet. Run update first")
    if sources.mask([question]) != [question]:
        raise sources.HoldsSecret("The question holds a real secret. It was not stored or sent")
    config = start.load_config(agent=AGENT)
    if spent_today(config.usd_per_question) + config.usd_per_question > config.usd_per_day:
        raise sources.Refused(f"The limit of today, ${config.usd_per_day:.2f}, leaves no room for another question")

    folder = start.new_folder(QUESTIONS)
    evidence, output = folder / "evidence", folder / "output"
    evidence.mkdir()
    output.mkdir()
    built = datetime.fromtimestamp(file.stat().st_mtime).date().isoformat()
    asked = {"question": question, "asked": datetime.now().astimezone().isoformat(timespec="seconds"), "built": built, **notes}
    try:
        for place in (folder, evidence):
            (place / "question.json").write_text(json.dumps(asked, ensure_ascii=False), encoding="utf-8")
        shutil.copyfile(file, evidence / "search.db")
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


def name(source: dict) -> str:
    version = f", {source['version']}" if source["version"] else ""
    told = ", what users are told" if source["kind"] == "help center" else ""
    return f"{source['title'] or source['path']} ({source['kind']}{told}, {source['date']}{version})"


def place(source: dict) -> str:
    return f"  {name(source)}\n  {source['link']}"


def ending(result: dict) -> str:
    left = result["leftOut"]
    out = f"{settings.counted(left, 'statement')} {'was' if left == 1 else 'were'} left out, because {'its source' if left == 1 else 'their sources'} could not be proven\n\n"
    return f"{out if left else ''}Knowledge base of {result['built']}. Cost: ${result['ai']['costUsd']:.2f}"


def tell(result: dict) -> int:
    print(f"{result['question']}\n")
    if result["result"] == "cancelled":
        print(f"No answer: {result['reason']}")
        return 1
    for statement in result["statements"]:
        print(statement["text"], *(f'  "{source["quote"]}"\n{place(source)}' for source in statement["sources"]), sep="\n", end="\n\n")
    if not result["statements"]:
        print(f"{NOTHING} {result['missing']}".strip(), end="\n\n")
        if result["passages"]:
            print("Closest places, not an answer:", *(place(passage) for passage in result["passages"][:CLOSEST]), sep="\n", end="\n\n")
    print(ending(result))
    return 0


def message(result: dict) -> dict:
    """The same for Slack. Contract: docs/features/004-slack-approvals/contracts/local-messages.md"""
    if result["result"] == "cancelled":
        return {"kind": "no-answer", "parts": [], "text": result["reason"]}

    def shown(source: dict) -> dict:
        return {"name": name(source), "quote": source.get("quote", ""), "link": source["link"]}

    parts = [{"text": statement["text"], "sources": [shown(source) for source in statement["sources"]]} for statement in result["statements"]]
    if not parts:
        parts = [{"text": f"{NOTHING} {result['missing']}".strip(), "sources": []}]
        if closest := result["passages"][:CLOSEST]:
            parts.append({"text": "Closest places, not an answer:", "sources": [shown(source) for source in closest]})
    return {"kind": "answer", "parts": parts, "text": ending(result)}


def answer_slack(inbox: Path) -> None:
    """Answers the questions of /ask, one after the other. Each one is tried once, because it costs money."""
    for path in sorted(inbox.glob("ask-*.answer.json"), key=lambda path: path.stat().st_mtime_ns):
        found = re.fullmatch(r"ask-([0-9a-f]{12})\.answer\.json", path.name)
        if not found or (inbox / f"answer-{found[1]}.json").exists():
            continue
        try:
            asked = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        question = asked.get("question") if isinstance(asked, dict) else None
        if not isinstance(question, str) or not question.strip() or asked.get("id") != f"ask-{found[1]}" or asked.get("answer") != "ask":
            continue
        id, started = f"answer-{found[1]}", inbox / f"ask-{found[1]}.started"
        try:
            if started.exists():
                raise sources.Refused("The watcher was stopped while it worked on this question. Ask again")
            started.touch()
            content = message(answer(question, slack=id))
        except sources.HoldsSecret as reason:
            question = "(removed, because it holds a real secret)"
            write_whole(path, {**asked, "question": question})
            content = {"kind": "no-answer", "parts": [], "text": f"{reason}. Delete it in Slack too, and replace the secret"}
        except (sources.Refused, NoEvidence, settings.Wrong) as reason:
            content = {"kind": "no-answer", "parts": [], "text": str(reason)}
        except Exception as error:
            content = {"kind": "no-answer", "parts": [], "text": f"The question failed: {type(error).__name__}. Its record is in agent-runs/{QUESTIONS}"}
        write_whole(inbox / f"{id}.json", {"id": id, "run": 0, "question": question, **content})


def metrics(days: int) -> None:
    """The numbers of FR-018, from the records on this computer. Free."""
    runs, since = start.ROOT / "agent-runs", datetime.now().astimezone() - timedelta(days=days)
    results, buttons, costs = [], Counter(), []
    for file in (runs / QUESTIONS).glob("*/question.json"):
        asked = json.loads(file.read_text(encoding="utf-8"))
        # The fixed questions of validate.py say nothing about how it is used.
        if datetime.fromisoformat(asked["asked"]) < since or asked.get("validation"):
            continue
        output = file.parent / "output" / "result.json"
        results.append(json.loads(output.read_text(encoding="utf-8")) if output.is_file() else {"result": "cancelled"})
        costs.append(cost(file.parent, math.nan))
        pressed = runs / "inbox" / f"{asked.get('slack')}.answer.json"
        buttons[json.loads(pressed.read_text(encoding="utf-8"))["answer"] if pressed.is_file() else "none"] += 1
    print(f"Questions of the last {settings.counted(days, 'day')}: {len(results)}")
    if not results:
        return
    counts = Counter(result["result"] for result in results)
    print(*(f"{kind.capitalize()}: {counts[kind]} ({counts[kind] / len(results):.0%})" for kind in ("answered", "not found", "cancelled")), sep="\n")
    print(f"Statements sent back by the check: {sum(len(result.get('refused', [])) for result in results)}, left out in the end: {sum(result.get('leftOut', 0) for result in results)}")
    print(f"Helpful: {buttons['helpful']}, Wrong: {buttons['wrong']}, no button: {buttons['none']}")
    if seconds := [result["ai"]["durationSeconds"] for result in results if result["result"] != "cancelled"]:
        print(f"Time of the AI for each answer: {sum(seconds) / len(seconds):.1f} s on average, {max(seconds):.1f} s at most")
    known = [value for value in costs if not math.isnan(value)]
    unknown = len(costs) - len(known)
    print(f"Cost: ${sum(known):.2f}" + (f", and {settings.counted(unknown, 'question')} with unknown cost" if unknown else ""))


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Finds places in the documentation, findings and tests of this project.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("update", help="read the merged files again")
    commands.add_parser("sync", help="read new and changed articles of the Chatwoot help center, then update")
    commands.add_parser("search", help="show the best places, without AI").add_argument("words", nargs="+")
    commands.add_parser("ask", help="answer a question with sources; draws additional cost").add_argument("words", nargs="+")
    commands.add_parser("metrics", help="how the knowledge base was used").add_argument("--days", type=int, default=7, choices=range(1, 3651), metavar="DAYS")
    options = parser.parse_args(arguments)
    try:
        if options.command in ("update", "sync"):
            if options.command == "sync":
                help_center.sync(HELP_CENTER)
            update()
        elif options.command == "ask":
            return tell(answer(" ".join(options.words)))
        elif options.command == "metrics":
            metrics(options.days)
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
