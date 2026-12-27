"""The owner's commands for the knowledge base.

Usage: uv run --locked --project approvals python agents/knowledge/ask.py update
       uv run --locked --project approvals python agents/knowledge/ask.py search <words>
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]
from knowledge import search, sources  # noqa: E402
from root_cause.evidence import Refused as NoEvidence  # noqa: E402
from root_cause.publish import NotAllowed, Unavailable  # noqa: E402
from root_cause.watch import TestRuns, Watcher, fetch, keys  # noqa: E402

FILE = sources.ROOT / "agent-runs" / "knowledge" / "search.db"
SHOWN = 5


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


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Finds places in the documentation, findings and tests of this project.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("update", help="read the merged files again")
    commands.add_parser("search", help="show the best places, without AI").add_argument("words", nargs="+")
    options = parser.parse_args(arguments)
    try:
        if options.command == "update":
            update()
        else:
            show(" ".join(options.words))
    except (sources.Refused, Unavailable) as reason:
        print(f"Refused: {reason}")
        return 2
    return 0


if __name__ == "__main__":
    # The Windows console may not know every character of a source.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
