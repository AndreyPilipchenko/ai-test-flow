"""Writes another title and text for a bug or task, after a note of the owner. Runs inside the container; watch.py starts it.

What the finding says stays as it is: code compares every part with facts, and nothing but the text file is taken from here.
"""

import argparse
import json
import re
import sys
from pathlib import Path

import settings
from root_cause.draft import RunRecord
from root_cause.graph import ask_model, make_model, read_hint, recorded, request
from root_cause.model import Cancelled, Model, WrongAnswer
from root_cause.rules import Answer

# The parts that draft.py writes. The first group holds facts of the finding, the second one only explains.
FACTS = ("Version:", "What failed:", "The same test also passed", "Actual result:", "Cause (", "Evidence:", "Ruled out:", "Still possible:", "Missing:")
EXPLAINS = ("Setup:", "Steps:", "Expected result:", "Next check:")
PARTS = re.compile(rf"^(?={'|'.join(map(re.escape, (*FACTS, *EXPLAINS)))})", re.MULTILINE)
# Claims that only the finding may make: how sure a cause is, and where a quote stands.
CLAIMS = re.compile(r"\b(?:confirmed|probable|proven)\b|\S+, line \d+", re.IGNORECASE)
LONGEST_TITLE = 250


class NewText(Answer):
    title: str
    text: str


def problems(old: str, new: NewText) -> list[str]:
    """Why the new text says something else than the finding."""

    def split(text: str) -> tuple[list[str], str]:
        parts = [part.strip() for part in PARTS.split(text)]
        return [part for part in parts if part.startswith(FACTS)], "\n".join(part for part in parts if not part.startswith(FACTS))

    old_title, _, old_text = old.partition("\n")
    (facts, before), (new_facts, after) = split(old_text), split(new.text)
    found = []
    if not new.title.strip() or len(new.title.splitlines()) != 1 or len(new.title) > LONGEST_TITLE:
        found.append(f"The title must be one line of at most {LONGEST_TITLE} characters")
    if facts != new_facts:
        names = ", ".join(part.splitlines()[0] for part in facts if part not in new_facts) or "one of them was added or moved"
        found.append(f"These parts must stay exactly as they were, once and in their order: {names}")
    if added := {claim.lower() for claim in CLAIMS.findall(f"{new.title}\n{after}")} - {claim.lower() for claim in CLAIMS.findall(f"{old_title}\n{before}")}:
        found.append(f"Only the unchanged parts may say this: {', '.join(sorted(added))}")
    return found


def main(arguments: list[str], model: Model | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--finding", required=True)
    parser.add_argument("--evidence", type=Path, default=Path("/evidence"))
    parser.add_argument("--output", type=Path, default=Path("/output"))
    options = parser.parse_args(arguments)
    model = model or make_model(options.evidence)
    rounds = model.config.rounds

    def work(record: RunRecord) -> dict:
        file = next(path for name in ("bug.md", "task.md") if (path := options.evidence / name).is_file())
        old, sent_back = file.read_text(encoding="utf-8"), []
        for round in range(1, rounds + 1):
            earlier = "\n".join(f"- {text}" for text in sent_back)
            text = request(old, read_hint(options.evidence), earlier and f"Earlier answers were sent back:\n{earlier}")
            try:
                new = ask_model(model, record, ["rewrite"], round, text, NewText)
            except WrongAnswer as error:
                sent_back.append(str(error))
                continue
            wrong = problems(old, new)
            record.write("check", round, "sent back" if wrong else "accepted", problems=wrong, searches=0)
            if not wrong:
                (options.output / "draft").mkdir()
                (options.output / "draft" / file.name).write_text(f"# {new.title.strip()}\n\n{new.text.strip()}\n", encoding="utf-8", newline="\n")
                causes = json.loads((options.evidence / "finding.json").read_text(encoding="utf-8"))["causes"]
                return {"result": "finished", "causes": causes, "rounds": round}
            sent_back += wrong
        raise Cancelled(f"No new text kept causes, quotes and confidence within {settings.counted(rounds, "round")}")

    return 0 if recorded(options.output, model, work, rounds)["result"] == "finished" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
