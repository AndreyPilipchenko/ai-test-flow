"""Writes the test cases of a Chatwoot spec as a draft, and shows which step proves each criterion.

Usage: uv run --locked --project approvals python agents/test_cases/write.py <path of spec.md> [--new]
Rules: docs/features/008-test-cases/spec.md. It changes no file in the test repository,
and never reaches GitHub, Slack or Azure DevOps. It only fetches the main branch of the tests.
"""

import argparse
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
    (folder / "draft.md").write_text(found["text"], encoding="utf-8", newline="\n")
    kept = {name: found[name] for name in ("cases", "proofs", "questions", "used", "text", "reviewed", "objections", "stopped")}
    write_whole(path, {"file": str(file), "started": started, "built": built, "commit": checkout.commit, "measured": measure, "spec": spec, "before": cases, **kept, "costUsd": found["ai"]["costUsd"]})
    return path


def show(path: Path, spec: str, cases: str) -> None:
    draft = json.loads(path.read_text(encoding="utf-8"))
    print(f"\n{Path(draft['file']).parent.name}, written on {draft['started'][:10]}: {settings.counted(len(draft['cases']), 'new case')}\n")
    if draft["measured"]:
        print("This draft is only for measuring. The approved cases of this spec were hidden from the AI\n")
    if spec != draft["spec"]:
        print("This draft is outdated. The spec changed since it was written. Start again with --new; this draws additional cost\n")
    if cases != draft["before"]:
        print(f"This draft is outdated. {CASES} changed since it was written. Start again with --new; this draws additional cost\n")
    for question in draft["questions"]:
        print(f"Question about {question['criterion']}: {question['question']}\n")
    for one in draft["objections"]:
        print(f"Open objection of the reviewer, {one['case']}, {one['criterion']}: {one['fault']}\n   {one['why']}\n")
    if not draft["reviewed"]:
        print("The last version of this draft was not reviewed by the AI reviewer\n")
    if draft["stopped"]:
        print(f"The run ended early: {draft['stopped']}\n")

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
    print(f"All cases as a table: {path.with_name('draft.md')}\nNothing was written to the test repository")


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Writes test cases for the criteria of a spec that have none. The first start and --new draw additional cost; looking at a draft again is free.")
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
        show(path, spec, read_cases(file))
    except (Refused, NoEvidence, settings.Wrong) as reason:
        print(f"Refused: {reason}")
        return 2
    return 0


if __name__ == "__main__":
    # The Windows console may not know every character of a source.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
