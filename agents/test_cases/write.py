"""Writes the test cases of a Chatwoot spec as a draft, changes single cases, and writes the file after the owner's yes.

Usage: uv run --locked --project approvals python agents/test_cases/write.py <path of spec.md> [--new]
Rules: docs/features/008-test-cases/spec.md. It changes only test-cases.md, only after the owner's yes,
and never reaches GitHub, Slack or Azure DevOps. It only fetches the main branch of the tests.
"""

import argparse
import difflib
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]
sys.path.append(str(Path(__file__).resolve().parents[2] / "scripts"))
import settings  # noqa: E402
from knowledge import sources  # noqa: E402
from knowledge.ask import place  # noqa: E402
from knowledge.sources import Passage, Refused  # noqa: E402
from requirement_review import review  # noqa: E402
from root_cause import start  # noqa: E402
from root_cause.evidence import Refused as NoEvidence  # noqa: E402
from root_cause.watch import write_whole  # noqa: E402
from test_cases import addresses  # noqa: E402
from traceability import CASE_ROW, CRITERION  # noqa: E402

AGENT = "test-cases"
# In agent-runs/. One folder for each draft.
DRAFTS = "test-cases"
CASES = "test-cases.md"
# Cases and tests are read in the checkout.
KINDS = ("requirement", "finding", "probable finding", "result", "help center", "decision", "documentation")


def names_it(passage: Passage, number: str) -> bool:
    """Could tell the approved cases of this spec."""
    return review.is_own(passage, number) or number in f"{passage.path} {passage.title} {passage.text}"


def covered(cases: str) -> dict[str, list[str]]:
    """The criteria that have cases, with these cases."""
    found = {}
    for id, criteria in CASE_ROW.findall(cases):
        for name in CRITERION.findall(criteria):
            found.setdefault(name, []).append(id)
    return found


def numbers(text: str) -> set[int]:
    return {int(id[3:]) for id, _ in CASE_ROW.findall(text)}


def criteria(spec: str) -> dict[str, str]:
    return dict(re.findall(r"^- \*\*(AC-\d+):\*\* (.+)", spec, re.MULTILINE))


def read_cases(file: Path) -> str:
    return review.read_text(file.with_name(CASES)) if file.with_name(CASES).is_file() else ""


class Checkout:
    """The main branch of the test repository, without its history, and with the owner's spec."""

    def __init__(self, file: Path, spec: str, cases: str, measure: bool):
        self.tests = start.ROOT / sources.TESTS
        self.own = f"specs/{file.parent.name}"
        self.spec, self.cases, self.measure = spec, cases, measure
        try:
            sources.git(self.tests, "fetch", "--quiet", "origin")
        except (Refused, subprocess.TimeoutExpired):
            print("The main branch of the tests could not be fetched, so the last known one is used")
        self.commit = sources.git(self.tests, "rev-parse", sources.MAIN).strip()
        self.used = set() if measure else numbers(cases)
        for path in sources.git(self.tests, "ls-tree", "-r", "--name-only", self.commit, "--", "specs").splitlines():
            if not path.endswith(f"/{CASES}"):
                continue
            there = numbers(sources.git(self.tests, "show", f"{self.commit}:{path}"))
            if not path.startswith(f"{self.own}/"):
                self.used |= there
            elif not measure and (lost := there - self.used):
                raise Refused(f"{', '.join(f'TC-{number:03}' for number in sorted(lost))} of this spec is on main, but not in your {CASES}. Update your copy of the tests first")

    @property
    def first(self) -> str:
        return f"TC-{max(self.used, default=0) + 1:03}"

    def put(self, target: Path, known: str) -> None:
        packed = subprocess.run(["git", "-C", str(self.tests), "archive", "--format=tar", self.commit], capture_output=True, timeout=120, check=True).stdout
        with tarfile.open(fileobj=io.BytesIO(packed)) as archive:
            # No links, so that nothing in it leads outside.
            archive.extractall(target, [entry for entry in archive if entry.isfile() or entry.isdir()], filter="data")
        own = target / self.own
        shutil.rmtree(own, ignore_errors=True)
        own.mkdir(parents=True)
        for name, text in (("spec.md", self.spec), (CASES, "" if self.measure else self.cases)):
            if text:
                (own / name).write_text(text, encoding="utf-8", newline="\n")
        (target / "api-addresses.txt").write_text(known, encoding="utf-8", newline="\n")


def begin(file: Path, spec: str, measure: bool) -> Path | None:
    """Writes the draft. Costs money. Everything that can be refused is refused before."""
    review.check_draft(file, spec, "This is not a spec in the format of the test repository")
    cases = read_cases(file)
    review.check_knowledge()
    if review.hold_secret(spec, cases):
        raise Refused(f"The spec or {CASES} holds a real secret. It was not stored or sent")
    config = start.load_config(agent=AGENT)
    done = {} if measure else covered(cases)
    wanted = [name for name in criteria(spec) if name not in done]
    if not wanted:
        raise Refused("Every criterion has a case already. Existing cases are changed by hand")
    checkout = Checkout(file, spec, cases, measure)
    known = addresses.load(start.ROOT / "agent-runs")
    passages = review.choose(review.KNOWLEDGE, review.spec_number(file), spec, config.passages, KINDS, names_it if measure else review.is_own)
    built = datetime.fromtimestamp(review.KNOWLEDGE.stat().st_mtime).date().isoformat()
    print(f"Writing cases for {', '.join(wanted)} of {file.parent.name} with {settings.counted(len(passages), 'passage')}. This draws additional cost, at most ${config.usd_per_draft:.2f}, and takes up to {config.minutes} minutes", flush=True)

    started = datetime.now().astimezone().isoformat()
    request = {"spec": f"{checkout.own}/spec.md", "criteria": wanted, "first": checkout.first, "commit": checkout.commit, "passages": [asdict(passage) for passage in passages]}
    folder, found = review.run(request, "test_cases.draft", AGENT, DRAFTS, lambda evidence: checkout.put(evidence / "checkout", known))
    if found["result"] == "cancelled":
        print(f"No draft: {found['reason']}. Record: {folder / 'output'}")
        return None
    path = folder / "draft.json"
    kept = {name: found[name] for name in ("cases", "proofs", "questions", "used", "text", "reviewed", "objections", "stopped")}
    save(path, {
        "file": str(file), "started": started, "built": built, "commit": checkout.commit, "measured": measure, "spec": spec, "before": cases, **kept,
        "unreviewed": [], "changes": [], "accepted": "", "passages": request["passages"], "costUsd": found["ai"]["costUsd"],
    })  # fmt: skip
    return path


def save(path: Path, draft: dict) -> None:
    write_whole(path, draft)
    path.with_name("draft.md").write_text(draft["text"], encoding="utf-8", newline="\n")


def difference(before: str, after: str) -> str:
    lines = list(difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm="", n=0))[2:]
    return "\n".join(f"  {line[0]} {line[1:]}" for line in lines if not line.startswith("@@"))


def current(file: Path, draft: dict) -> Checkout:
    """The main branch as it is now. Refused if somebody else took a number of this draft."""
    checkout = Checkout(file, draft["spec"], draft["before"], False)
    if checkout.first != draft["cases"][0]["id"]:
        raise Refused(f"{draft['cases'][0]['id']} is taken on main now. The next free number is {checkout.first}. Nothing was changed. Use --new for a new draft; this draws additional cost")
    return checkout


def change(path: Path, file: Path, id: str) -> None:
    """One change in the owner's words. Costs money, after a yes."""
    draft = json.loads(path.read_text(encoding="utf-8"))
    wish = input(f"What should change in {id}? Any language, or Enter to go back: ").strip()
    if not wish:
        return
    if review.hold_secret(wish):
        print("This holds a real secret. It was not stored or sent")
        return
    config = start.load_config(agent=AGENT)
    if not review.agrees(f"This draws additional cost, at most ${config.usd_per_change:.2f}, and takes up to {config.minutes_per_change} minutes. Change {id}?"):
        return
    checkout = current(file, draft)
    known = addresses.load(start.ROOT / "agent-runs")
    done = covered(draft["before"])
    request = {
        "spec": f"{checkout.own}/spec.md", "criteria": [name for name in criteria(draft["spec"]) if name not in done], "commit": checkout.commit, "passages": draft["passages"],
        "draft": {name: draft[name] for name in ("cases", "proofs", "questions")}, "case": id, "wish": wish, "objections": draft["objections"],
    }  # fmt: skip
    folder, found = review.run(request, "test_cases.change", AGENT, DRAFTS, lambda evidence: checkout.put(evidence / "checkout", known))
    cost = found.get("ai", {}).get("costUsd") or 0
    draft["costUsd"] += cost
    draft["changes"].append({"case": id, "wish": wish, "result": found["result"], "record": folder.name, "costUsd": cost})
    if found["result"] != "changed":
        save(path, draft)
        print(f"\n{id} stays as it is. " + (f"The spec has to change first: {found['reason']}" if found["result"] == "spec first" else f"{found['reason']}. Record: {folder / 'output'}"))
        return

    # The new review replaces what was said about this case alone.
    others = [one for one in draft["objections"] if set(re.findall(r"TC-\d+", one["case"])) != {id}]
    changed = {
        **draft, **{name: found[name] for name in ("cases", "proofs", "questions", "text")}, "used": draft["used"] + [source for source in found["used"] if source not in draft["used"]],
        "objections": others + found["objections"], "unreviewed": [one for one in draft["unreviewed"] if one != id] + ([] if found["reviewed"] else [id]),
    }  # fmt: skip
    # Saved before the question, so that a stop here loses nothing that was paid for.
    save(path, changed)
    print(f"\n{id}, - is the old line, + the new one:\n{difference(draft['text'], changed['text']) or '  No text changed'}\n")
    show_objections(found["objections"], [] if found["reviewed"] else [id], found["stopped"])
    if review.agrees(f"Keep this change? Cost: ${cost:.2f}."):
        print("Kept in the draft")
    else:
        save(path, {**draft, "changes": [*draft["changes"][:-1], {**draft["changes"][-1], "result": "taken back"}]})
        print(f"{id} is as it was before")


def accept(path: Path, file: Path) -> bool:
    """Writes the cases after the owner's yes to the difference."""
    draft = json.loads(path.read_text(encoding="utf-8"))
    target = file.with_name(CASES)
    current(file, draft)
    if not draft["text"].startswith(draft["before"].rstrip("\n")):
        raise Refused(f"The draft would change existing text of {CASES}. Nothing was written")
    ending = review.line_ending(target if target.is_file() else file)
    print(f"\nThis is added to {target}. Nothing else changes\n\n{difference(draft['before'], draft['text'])}\n")
    for name in criteria(draft["spec"]):
        if name not in covered(draft["text"]):
            print(f"{name} has no case, only a question. The checks refuse a pull request until the spec is clearer and {name} has a case, or {name} is gone")
    if not review.agrees("Write this?"):
        print("Nothing was written. The draft is kept")
        return False
    if review.read_text(file) != draft["spec"] or read_cases(file) != draft["before"]:
        raise Refused(f"The spec or {CASES} changed in the meantime. Nothing was written. Use --new for a new draft; this draws additional cost")
    target.write_bytes(draft["text"].replace("\n", ending).encode())
    save(path, {**draft, "accepted": datetime.now().date().isoformat()})
    print(f"Written to {target}. Nothing was committed. Read it once more, then approve it as usual")
    return True


def decide(path: Path, file: Path) -> None:
    ids = [case["id"] for case in json.loads(path.read_text(encoding="utf-8"))["cases"]]
    try:
        while typed := input(f"\nNumber of a case to change it, y to write the cases to {CASES}, or Enter to decide later: ").strip():
            if typed.upper() in ids:
                change(path, file, typed.upper())
            elif typed.lower() != "y":
                print(f"Type one of {', '.join(ids)}, or y")
            elif accept(path, file):
                return
    except (KeyboardInterrupt, EOFError):
        print()
    print("The draft is kept. Looking at it again is free")


def show_objections(objections: list[dict], unreviewed: list[str], stopped: str) -> None:
    for one in objections:
        print(f"Open objection of the reviewer, {one['case']}, {one['criterion']}: {one['fault']}\n   {one['why']}\n")
    for id in unreviewed:
        print(f"{id} was not reviewed again after its last change. An objection to it may be solved already\n")
    if stopped:
        print(f"The run ended early: {stopped}\n")


def show(path: Path, spec: str, cases: str) -> bool:
    """True if the owner can go on with this draft."""
    draft = json.loads(path.read_text(encoding="utf-8"))
    print(f"\n{Path(draft['file']).parent.name}, written on {draft['started'][:10]}: {settings.counted(len(draft['cases']), 'new case')}\n")
    if draft["measured"]:
        print("This draft is only for measuring. The approved cases of this spec were hidden from the AI\n")
    accepted = draft.get("accepted")
    if accepted:
        print(f"You accepted this draft on {accepted}. --new writes cases for criteria that have none; this draws additional cost\n")
    if spec != draft["spec"]:
        print("This draft is outdated. The spec changed since it was written. Start again with --new; this draws additional cost\n")
    if cases != draft["text" if accepted else "before"]:
        print(f"This draft is outdated. {CASES} changed since it was written. Start again with --new; this draws additional cost\n")
    for question in draft["questions"]:
        print(f"Question about {question['criterion']}: {question['question']}\n")
    if not draft["reviewed"]:
        print("The last version of the whole draft was not reviewed by the AI reviewer\n")
    show_objections(draft["objections"], draft.get("unreviewed", []), draft["stopped"])

    steps = {case["id"]: case["steps"] for case in draft["cases"]}
    before = {} if draft["measured"] else covered(draft["before"])
    for name, text in criteria(draft["spec"]).items():
        print(f"{name}: {text}")
        if name in before:
            print(f"   Already covered by {', '.join(before[name])}")
        for proof in draft["proofs"]:
            if proof["criterion"] == name:
                print(f"   {proof['case']}, step {proof['step']}: {'; '.join(steps[proof['case']][proof['step'] - 1]['expected'])}\n      Would notice: {proof['notices']}")
        if any(question["criterion"] == name for question in draft["questions"]):
            print("   See the question above")
        print()
    print("Used from the knowledge base:" if draft["used"] else "No passage of the knowledge base was used")
    for source in draft["used"]:
        print(place(source))
    print(f"\nKnowledge base of {draft['built']}. Cost: ${draft['costUsd']:.2f}")
    print(f"All cases as a table: {path.with_name('draft.md')}")
    if not accepted:
        print("Nothing was written to the test repository")
    return bool(draft["cases"]) and not (draft["measured"] or accepted or spec != draft["spec"] or cases != draft["before"])


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Writes test cases for the criteria of a spec that have none. The first start, --new and each change draw additional cost; looking at a draft again and accepting it are free.")
    parser.add_argument("spec", type=Path, help="the spec.md, for example ai-test-flow-tests/specs/SPEC-003-name/spec.md")
    parser.add_argument("--new", action="store_true", help="write a new draft")
    parser.add_argument("--measure", action="store_true", help="hide the approved cases of this spec from the AI, to compare both")
    options = parser.parse_args(arguments)
    file = options.spec.resolve()
    try:
        spec = review.read_text(file)
        earlier = [path for path in review.reviews(file, f"{DRAFTS}/*/draft.json") if json.loads(path.read_text(encoding="utf-8"))["measured"] == options.measure]
        path = begin(file, spec, options.measure) if options.new or not earlier else earlier[-1]
        if not path:
            return 1
        if show(path, spec, read_cases(file)):
            decide(path, file)
    except (Refused, NoEvidence, settings.Wrong) as reason:
        print(f"Refused: {reason}")
        return 2
    return 0


if __name__ == "__main__":
    # The Windows console may not know every character of a source.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
