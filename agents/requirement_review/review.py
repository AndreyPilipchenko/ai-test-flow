"""Reviews the draft of a Chatwoot spec before the owner approves it, and keeps the owner's answers.

Usage: uv run --locked --project approvals python agents/requirement_review/review.py <path of spec.md> [--new]
Rules: docs/features/007-requirement-review/spec.md. It never changes the draft, and never reaches GitHub, Slack or Azure DevOps.
"""

import argparse
import json
import re
import shutil
import sys
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]
sys.path.append(str(Path(__file__).resolve().parents[2] / "scripts"))
import settings  # noqa: E402
from knowledge import search, sources  # noqa: E402
from knowledge.ask import FILE as KNOWLEDGE  # noqa: E402
from knowledge.ask import place  # noqa: E402
from knowledge.sources import Passage, Refused  # noqa: E402
from root_cause import start  # noqa: E402
from root_cause.evidence import Refused as NoEvidence  # noqa: E402
from root_cause.watch import run_agent, write_whole  # noqa: E402
from traceability import check_format  # noqa: E402

AGENT = "requirement-review"
# In agent-runs/. One folder for each review.
REVIEWS = "requirements"
SHOWN = 10
# What describes Chatwoot. Tests and results never say what is right, and all other documents describe this framework.
KINDS = ("requirement", "finding", "probable finding", "help center")
NAMES = {"conflict": "Conflict", "clarification": "Clarification needed", "testability": "Testability concern"}
# With a slash, because "no" and "open" are normal answers to a question.
CHOICES = {"/open": "left open", "/fine": "not a problem"}
HELP = "Type an answer in any language, /open to leave it open, /fine if it is not a problem, or Enter to decide later"


def read_text(file: Path) -> str:
    try:
        return file.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise Refused(f"{file} cannot be read as text") from error


def check_draft(file: Path, text: str) -> None:
    if problems := check_format(f"{file.parent.name}/{file.name}", text)[0]:
        raise Refused("This is not a draft in the format of the test repository:\n" + "\n".join(f"- {problem}" for problem in problems))


def read_draft(file: Path) -> str:
    text = read_text(file)
    check_draft(file, text)
    return text


def hold_secret(*texts: str) -> bool:
    return sources.mask(list(texts)) != list(texts)


def choose(knowledge: Path, number: str, draft: str, most: int) -> list[Passage]:
    """Every approved requirement, then what word search finds for each criterion and for the requirement text."""

    def fits(passage: Passage) -> bool:
        # The approved version of the same spec is what the draft replaces.
        return passage.kind in KINDS and not passage.path.startswith(f"{sources.TESTS}/specs/{number}-")

    chosen = [passage for passage in search.all_passages(knowledge) if passage.kind == "requirement" and fits(passage)]
    section = re.search(r"^## Requirement\n(.*?)(?=^## |\Z)", draft, re.MULTILINE | re.DOTALL)
    questions = [*([section[1]] if section else []), *re.findall(r"^- \*\*AC-\d+:\*\* .+", draft, re.MULTILINE)]
    found = [[passage for passage in search.search(knowledge, question, 10 * most) if fits(passage)] for question in questions]
    # The best of each criterion first, so that one criterion cannot take all places.
    for rank in range(max(map(len, found), default=0)):
        for passages in found:
            if len(chosen) < most and rank < len(passages) and passages[rank] not in chosen:
                chosen.append(passages[rank])
    return chosen


def reviews(file: Path) -> list[Path]:
    """The reviews of this draft, the oldest first."""
    found = []
    for path in (start.ROOT / "agent-runs" / REVIEWS).glob("*/review.json"):
        saved = json.loads(path.read_text(encoding="utf-8"))
        if saved["file"] == str(file):
            found.append((datetime.fromisoformat(saved["started"]), path))
    return [path for _, path in sorted(found)]


def not_problems(file: Path) -> list[dict]:
    found = []
    for path in reviews(file):
        for point in json.loads(path.read_text(encoding="utf-8"))["points"]:
            if point["state"] == "not a problem":
                others = sorted({quote["path"] for quote in point["quotes"] if quote["path"] != "draft"})
                found += [{"kind": point["kind"], "quote": quote["quote"], "others": others} for quote in point["quotes"] if quote["path"] == "draft"]
    return found


def begin(file: Path, draft: str) -> Path | None:
    """Finds the points. Costs money. Everything that can be refused is refused before."""
    check_draft(file, draft)
    if not KNOWLEDGE.is_file():
        raise Refused("There is no knowledge base yet, so conflicts would be missed. Run update first: agents/knowledge/ask.py")
    if hold_secret(draft):
        raise Refused("The draft holds a real secret. It was not stored or sent")
    config = start.load_config(agent=AGENT)
    number = re.match(r"SPEC-\d+", file.parent.name)[0]
    passages = choose(KNOWLEDGE, number, draft, config.passages)
    if sum(passage.kind == "requirement" for passage in passages) > config.passages / 2:
        print("Approved requirements fill more than half of the passages. It is time to search them too, see docs/features/007-requirement-review/plan.md")
    built = datetime.fromtimestamp(KNOWLEDGE.stat().st_mtime).date().isoformat()
    print(f"Reviewing {file.parent.name} with {settings.counted(len(passages), 'passage')}. This draws additional cost, at most ${config.usd_per_step:.2f}")

    folder = start.new_folder(REVIEWS)
    evidence, output = folder / "evidence", folder / "output"
    evidence.mkdir()
    output.mkdir()
    started = datetime.now().astimezone().isoformat()
    try:
        write_whole(evidence / "request.json", {"draft": draft, "passages": [asdict(passage) for passage in passages], "notProblems": not_problems(file)})
        start.take_config(evidence, AGENT)
        reason = run_agent(evidence, output, [], module="requirement_review.points", agent=AGENT)
    except KeyboardInterrupt:
        reason = "Stopped by the owner"
    finally:
        # The record holds the request, so no second copy is needed.
        shutil.rmtree(evidence)
    result = output / "result.json"
    text = result.read_text(encoding="utf-8") if result.is_file() else json.dumps({"result": "cancelled", "reason": reason})
    if hold_secret(text):
        shutil.rmtree(folder)
        raise Refused("The result holds a real secret, so it is not shown, and its record was deleted")
    found = json.loads(text)
    if found["result"] == "cancelled":
        print(f"No review: {found['reason']}. Record: {output}")
        return None
    review = folder / "review.json"
    write_whole(review, {
        "file": str(file), "started": started, "built": built, "draft": draft, "points": [{**point, "state": "open"} for point in found["points"][:SHOWN]],
        "further": len(found["points"][SHOWN:]), "leftOut": found["leftOut"], "stopped": found["stopped"], "costUsd": found["ai"]["costUsd"],
    })  # fmt: skip
    return review


def outdated(point: dict, draft: str) -> bool:
    lines = draft.splitlines()
    return any(quote["path"] == "draft" and not any(quote["quote"] in line for line in lines) for quote in point["quotes"])


def show(number: int, point: dict, gone: bool) -> None:
    note = " (outdated, its text is no longer in the draft)" if gone else ""
    print(f"{number}. {NAMES[point['kind']]}{note}: {point['problem']}\n   {point['question']}")
    for quote in point["quotes"]:
        if quote["path"] == "draft":
            print(f'   Draft, line {quote["line"]}: "{quote["quote"]}"')
        else:
            print(f'   "{quote["quote"]}"', *(f"   {line}" for line in place(quote).splitlines()), sep="\n")
    if point["state"] == "answered":
        print(f"   Your answer: {point['answer']}")
    elif point["state"] != "open":
        print(f"   Your choice: {point['state']}")
    print()


def ask(point: dict) -> bool:
    """Changes the point. False if the owner wants to decide later."""
    while typed := input("   > ").strip():
        if typed.lower() in CHOICES:
            point.pop("answer", None)
            point["state"] = CHOICES[typed.lower()]
            return True
        if typed.startswith("/"):
            print(f"   {HELP}")
        elif hold_secret(typed):
            print("   This holds a real secret. It was not stored")
        else:
            point.update(state="answered", answer=typed)
            return True
    return False


def answers(path: Path, draft: str) -> None:
    """Shows the points and takes answers. Each one is saved at once."""
    review = json.loads(path.read_text(encoding="utf-8"))
    points = review["points"]
    gone = [outdated(point, draft) for point in points]
    print(f"\n{Path(review['file']).parent.name}, reviewed on {review['started'][:10]}\n")
    if draft != review["draft"]:
        print("The draft changed since this review. Start again with --new to review the present text; this draws additional cost\n")
    for number, point in enumerate(points, 1):
        show(number, point, gone[number - 1])
    if not points:
        print("No points found. This does not prove that the draft is complete\n")
    if review["further"]:
        print(f"{settings.counted(review['further'], 'more point')} {'was' if review['further'] == 1 else 'were'} found and {'is' if review['further'] == 1 else 'are'} not shown. Correct the draft first, then use --new")
    if left := review["leftOut"]:
        print(f"{settings.counted(left, 'point')} {'was' if left == 1 else 'were'} left out, because {'its quote' if left == 1 else 'their quotes'} could not be proven")
    if review["stopped"]:
        print(f"The review ended early, so points may be missing: {review['stopped']}")
    print(f"Knowledge base of {review['built']}. Cost: ${review['costUsd']:.2f}\n")
    if not points:
        return

    print(HELP)
    try:
        for number, point in enumerate(points, 1):
            if point["state"] == "open" and not gone[number - 1]:
                print(f"\n{number}. {point['question']}")
                if ask(point):
                    write_whole(path, review)
        while typed := input("\nNumber of a point to change, or Enter to finish: ").strip():
            if not typed.isdecimal() or not 1 <= int(typed) <= len(points):
                print(f"Type a number from 1 to {len(points)}")
                continue
            point = points[int(typed) - 1]
            print(f"{typed}. {point['question']}")
            if ask(point):
                write_whole(path, review)
    except (KeyboardInterrupt, EOFError):
        print()
    left = sum(point["state"] == "open" and not old for point, old in zip(points, gone, strict=True))
    print(f"Saved. {settings.counted(left, 'point')} {'is' if left == 1 else 'are'} open. The draft was not changed")


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Lists gaps, conflicts and untestable points of a draft. The first start and --new draw additional cost; continuing is free.")
    parser.add_argument("draft", type=Path, help="the spec.md, for example ai-test-flow-tests/specs/SPEC-003-name/spec.md")
    parser.add_argument("--new", action="store_true", help="review the present text again")
    options = parser.parse_args(arguments)
    file = options.draft.resolve()
    try:
        draft = read_text(file)
        earlier = reviews(file)
        path = begin(file, draft) if options.new or not earlier else earlier[-1]
        if not path:
            return 1
        answers(path, draft)
    except (Refused, NoEvidence, settings.Wrong) as reason:
        print(f"Refused: {reason}")
        return 2
    return 0


if __name__ == "__main__":
    # The Windows console may not know every character of a source.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
