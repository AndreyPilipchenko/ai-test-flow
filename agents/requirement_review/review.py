"""Reviews the draft of a Chatwoot spec before the owner approves it, keeps the owner's answers, and turns them into lines.

Usage: uv run --locked --project approvals python agents/requirement_review/review.py <path of spec.md> [--new]
Rules: docs/features/007-requirement-review/spec.md. It changes the draft only after the owner's yes,
and never reaches GitHub, Slack or Azure DevOps.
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
from requirement_review import lines  # noqa: E402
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


def check_draft(file: Path, text: str, what: str = "This is not a draft in the format of the test repository") -> None:
    if problems := check_format(f"{file.parent.name}/{file.name}", text)[0]:
        raise Refused(f"{what}:\n" + "\n".join(f"- {problem}" for problem in problems))


def read_draft(file: Path) -> str:
    text = read_text(file)
    check_draft(file, text)
    return text


def hold_secret(*texts: str) -> bool:
    return sources.mask(list(texts)) != list(texts)


def is_own(passage: Passage, number: str) -> bool:
    return passage.path.startswith(f"{sources.TESTS}/specs/{number}-")


def requirements(knowledge: Path, number: str, left_out=is_own) -> list[Passage]:
    """All approved ones, without the approved version of the same spec, because the draft replaces it."""
    return [passage for passage in search.all_passages(knowledge) if passage.kind == "requirement" and not left_out(passage, number)]


def choose(knowledge: Path, number: str, draft: str, most: int, kinds: tuple = KINDS, left_out=is_own) -> list[Passage]:
    """Every approved requirement, then what word search finds for each criterion and for the requirement text. Also used by test_cases."""
    chosen = requirements(knowledge, number, left_out)
    section = re.search(r"^## Requirement\n(.*?)(?=^## |\Z)", draft, re.MULTILINE | re.DOTALL)
    questions = [*([section[1]] if section else []), *re.findall(r"^- \*\*AC-\d+:\*\* .+", draft, re.MULTILINE)]
    found = [[passage for passage in search.search(knowledge, question, 10 * most) if passage.kind in kinds and not left_out(passage, number)] for question in questions]
    # The best of each criterion first, so that one criterion cannot take all places.
    for rank in range(max(map(len, found), default=0)):
        for passages in found:
            if len(chosen) < most and rank < len(passages) and passages[rank] not in chosen:
                chosen.append(passages[rank])
    return chosen


def reviews(file: Path, pattern: str = f"{REVIEWS}/*/review.json") -> list[Path]:
    """The reviews of this draft, the oldest first."""
    found = []
    for path in (start.ROOT / "agent-runs").glob(pattern):
        saved = json.loads(path.read_text(encoding="utf-8"))
        if saved["file"] == str(file):
            found.append((datetime.fromisoformat(saved["started"]), path))
    return [path for _, path in sorted(found)]


def not_problems(file: Path) -> list[dict]:
    found = []
    for path in reviews(file):
        for point in json.loads(path.read_text(encoding="utf-8"))["points"]:
            # A contradiction between answers belongs to its own review.
            if point["state"] == "not a problem" and "settles" not in point:
                others = sorted({quote["path"] for quote in point["quotes"] if quote["path"] != "draft"})
                found += [{"kind": point["kind"], "quote": quote["quote"], "others": others} for quote in point["quotes"] if quote["path"] == "draft"]
    return found


def spec_number(file: Path) -> str:
    return re.match(r"SPEC-\d+", file.parent.name)[0]


def check_knowledge() -> None:
    if not KNOWLEDGE.is_file():
        raise Refused("There is no knowledge base yet. Run update first: agents/knowledge/ask.py")


def run(request: dict, module: str, agent: str = AGENT, inside: str = REVIEWS, add=lambda evidence: None) -> tuple[Path, dict]:
    """One paid step in the container. Its folder keeps the record. Also used by test_cases."""
    folder = start.new_folder(inside)
    evidence, output = folder / "evidence", folder / "output"
    evidence.mkdir()
    output.mkdir()
    try:
        write_whole(evidence / "request.json", request)
        start.take_config(evidence, agent)
        add(evidence)
        reason = run_agent(evidence, output, [], module=module, agent=agent)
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
    return folder, json.loads(text)


def begin(file: Path, draft: str) -> Path | None:
    """Finds the points. Costs money. Everything that can be refused is refused before."""
    check_draft(file, draft)
    check_knowledge()
    if hold_secret(draft):
        raise Refused("The draft holds a real secret. It was not stored or sent")
    config = start.load_config(agent=AGENT)
    passages = choose(KNOWLEDGE, spec_number(file), draft, config.passages)
    if sum(passage.kind == "requirement" for passage in passages) > config.passages / 2:
        print("Approved requirements fill more than half of the passages. It is time to search them too, see docs/features/007-requirement-review/plan.md")
    built = datetime.fromtimestamp(KNOWLEDGE.stat().st_mtime).date().isoformat()
    print(f"Reviewing {file.parent.name} with {settings.counted(len(passages), 'passage')}. This draws additional cost, at most ${config.usd_per_step:.2f}")

    started = datetime.now().astimezone().isoformat()
    folder, found = run({"draft": draft, "passages": [asdict(passage) for passage in passages], "notProblems": not_problems(file)}, "requirement_review.points")
    if found["result"] == "cancelled":
        print(f"No review: {found['reason']}. Record: {folder / 'output'}")
        return None
    review = folder / "review.json"
    write_whole(review, {
        "file": str(file), "started": started, "built": built, "draft": draft, "points": [{**point, "state": "open"} for point in found["points"][:SHOWN]],
        "further": len(found["points"][SHOWN:]), "leftOut": found["leftOut"], "stopped": found["stopped"], "costUsd": found["ai"]["costUsd"],
    })  # fmt: skip
    return review


def outdated(point: dict, points: list[dict], draft: str) -> str:
    """Why this point no longer counts, or nothing."""
    if any(points[int(number) - 1].get("answer") != answer for number, answer in point.get("behind", {}).items()):
        return "an answer behind it changed"
    own = draft.splitlines()
    gone = any(quote["path"] == "draft" and not any(quote["quote"] in line for line in own) for quote in point["quotes"])
    return "its text is no longer in the draft" if gone else ""


def show(number: int, point: dict, gone: str) -> None:
    note = f" (outdated, {gone})" if gone else ""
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
            point.pop("answered", None)
            point["state"] = CHOICES[typed.lower()]
            return True
        if typed.startswith("/"):
            print(f"   {HELP}")
        elif hold_secret(typed):
            print("   This holds a real secret. It was not stored")
        else:
            point.update(state="answered", answer=typed, answered=datetime.now().date().isoformat())
            return True
    return False


def answers(path: Path, draft: str) -> bool:
    """Shows the points and takes answers. Each one is saved at once. True if the owner finished and may get new wording."""
    review = json.loads(path.read_text(encoding="utf-8"))
    points = review["points"]
    accepted = review.get("accepted")
    if accepted:
        # The draft holds the new wording now, so compare with the text that was reviewed.
        draft = review["draft"]
    print(f"\n{Path(review['file']).parent.name}, reviewed on {review['started'][:10]}\n")
    if draft != review["draft"]:
        print("The draft changed since this review. Start again with --new to review the present text; this draws additional cost\n")
    for number, point in enumerate(points, 1):
        show(number, point, outdated(point, points, draft))
    if not points:
        print("No points found. This does not prove that the draft is complete\n")
    if review["further"]:
        print(f"{settings.counted(review['further'], 'more point')} {'was' if review['further'] == 1 else 'were'} found and {'is' if review['further'] == 1 else 'are'} not shown. Correct the draft first, then use --new")
    if left := review["leftOut"]:
        print(f"{settings.counted(left, 'point')} {'was' if left == 1 else 'were'} left out, because {'its quote' if left == 1 else 'their quotes'} could not be proven")
    if review["stopped"]:
        print(f"The review ended early, so points may be missing: {review['stopped']}")
    print(f"Knowledge base of {review['built']}. Cost: ${review['costUsd']:.2f}\n")
    if accepted:
        print(f"You accepted the new wording on {accepted}. Use --new to review the present text; this draws additional cost")
    if accepted or not points:
        return False

    finished = False
    print(HELP)
    try:
        for number, point in enumerate(points, 1):
            if point["state"] == "open" and not outdated(point, points, draft):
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
        finished = True
    except (KeyboardInterrupt, EOFError):
        print()
    left = sum(point["state"] == "open" and not outdated(point, points, draft) for point in points)
    print(f"Saved. {settings.counted(left, 'point')} {'is' if left == 1 else 'are'} open. The draft was not changed")
    return finished and not left and draft == review["draft"]


def agrees(question: str) -> bool:
    while (typed := input(f"{question} y or n: ").strip().lower()) not in ("y", "n"):
        print("Type y or n")
    return typed == "y"


def line_ending(file: Path) -> str:
    content = file.read_bytes()
    windows = content.count(b"\r\n")
    if content.count(b"\r") != windows or windows not in (0, content.count(b"\n")):
        raise Refused(f"{file} has mixed line endings. Save it with one kind, then start again")
    return "\r\n" if windows else "\n"


def suggest(path: Path, file: Path, review: dict, request: dict) -> str:
    """New wording from the model. Costs money. Returns what came: lines, points, declined or cancelled."""
    check_knowledge()
    config = start.load_config(agent=AGENT)
    if not agrees(f"\nGet new wording from your answers? This draws additional cost, at most ${config.usd_per_step:.2f}."):
        return "declined"
    passages = [asdict(passage) for passage in requirements(KNOWLEDGE, spec_number(file))]
    folder, found = run({"draft": review["draft"], "passages": passages, **request}, "requirement_review.wording")
    if found["result"] == "cancelled":
        print(f"No new wording: {found['reason']}. Your answers are kept. Record: {folder / 'output'}")
        return "cancelled"
    review["suggestion"] = {"for": request, "state": "open", "costUsd": found["ai"]["costUsd"], **{name: found[name] for name in ("changes", "decisions", "leftOut", "unused", "stopped")}}
    for point in found["contradictions"]:
        behind = {str(number): review["points"][number - 1]["answer"] for number in point["settles"]["answers"]}
        review["points"].append({**point, "state": "open", "behind": behind})
    write_whole(path, review)
    return "points" if found["contradictions"] else "lines"


def show_suggestion(review: dict, suggestion: dict, rows: list[str], questions: list[str]) -> None:
    own = review["draft"].splitlines()
    print("\nSuggested wording. - is the old line, + the new one\n")
    for change in sorted(suggestion["changes"], key=lambda one: one["first"]):
        first, last, added = change["first"], change["last"], change["action"] == "add"
        for index, number in enumerate(change["answers"]):
            where = f"{'After line' if added else 'Line'} {first}{f' to {last}' if last > first and not added else ''}, from" if not index else "  and"
            print(f"{where} your answer {number}: {review['points'][number - 1]['answer']}")
        print(*([] if added else [f"  - {line}" for line in own[first - 1 : last]]), *(f"  + {line}" for line in change["text"].strip("\n").splitlines()), "", sep="\n")
    for name, new in ((lines.SOURCES, rows), (lines.QUESTIONS, [f"- {question}" for question in questions])):
        if new:
            print(f"Added to {name}:", *(f"  + {line}" for line in new), "", sep="\n")
    for number in suggestion["unused"]:
        decided = any(decision["answer"] == number for decision in suggestion["decisions"])
        print(f"Your answer {number} changes no line{', but goes into Sources' if decided else ''}")
    if left := suggestion["leftOut"]:
        print(f"{settings.counted(left, 'part')} of the suggestion {'was' if left == 1 else 'were'} left out, because {'it' if left == 1 else 'they'} did not pass the check")
    if suggestion["stopped"]:
        print(f"The wording ended early, so lines may be missing: {suggestion['stopped']}")
    print(f"Cost: ${suggestion['costUsd']:.2f}\n")


def word(path: Path, file: Path) -> int | None:
    """Offers new wording and writes it after the owner's yes. Returns the exit code, or None if new points came instead."""
    review = json.loads(path.read_text(encoding="utf-8"))
    points = review["points"]
    now = [(number, point) for number, point in enumerate(points, 1) if not outdated(point, points, review["draft"])]
    questions = [point["question"] for _, point in now if point["state"] == "left open"]
    # An open contradiction leaves its answers undecided.
    undecided = {number for _, point in now if point["state"] == "left open" and "settles" in point for number in point["settles"]["answers"]}
    given = [{"number": number, **{name: point[name] for name in ("question", "answer", "quotes")}} for number, point in now if point["state"] == "answered" and number not in undecided]
    if not given and not questions:
        return 0
    ending = line_ending(file)
    request = {"answers": given, "settled": [point["settles"] for _, point in now if "settles" in point and point["state"] != "left open"]}
    suggestion = {"changes": [], "decisions": [], "unused": [], "leftOut": 0, "stopped": "", "costUsd": 0}
    if given:
        # The same answers get the wording that was paid for already.
        if review.get("suggestion", {}).get("for") != request and (came := suggest(path, file, review, request)) != "lines":
            return {"points": None, "declined": 0, "cancelled": 1}[came]
        suggestion = review["suggestion"]
    for number in sorted(undecided):
        print(f"Your answer {number} is not used, because the contradiction it is part of is left open")

    dates = {number: point.get("answered", review["started"][:10]) for number, point in now}
    rows = list(dict.fromkeys(lines.row(dates[decision["answer"]], decision) for decision in suggestion["decisions"]))
    text = lines.add_questions(lines.add_sources(lines.apply(review["draft"], suggestion["changes"]), rows), questions)
    show_suggestion(review, suggestion, rows, questions)
    check_draft(file, text, "This wording would break the format of the draft, so it is not offered")
    if text == review["draft"]:
        print("There is nothing to write. The draft was not changed")
        return 0
    agreed = agrees("Write this to the draft?")
    if agreed:
        if read_text(file) != review["draft"]:
            raise Refused("The draft changed in the meantime. Nothing was written. Use --new to review the present text")
        file.write_bytes(text.replace("\n", ending).encode())
        review["accepted"] = datetime.now().date().isoformat()
    if given:
        review["suggestion"]["state"] = "accepted" if agreed else "refused"
    write_whole(path, review)
    print(f"Written to {file}. Nothing was committed. Read it once more, then approve it as usual" if agreed else "The draft was not changed. Answers and wording are kept")
    return 0


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Lists gaps, conflicts and untestable points of a draft, and suggests new wording from your answers. The first start, --new and new wording draw additional cost; continuing is free.")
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
        while answers(path, draft):
            try:
                if (code := word(path, file)) is not None:
                    return code
            except (KeyboardInterrupt, EOFError):
                print("\nThe draft was not changed. Answers and wording are kept")
                return 0
    except (Refused, NoEvidence, settings.Wrong) as reason:
        print(f"Refused: {reason}")
        return 2
    return 0


if __name__ == "__main__":
    # The Windows console may not know every character of a source.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
