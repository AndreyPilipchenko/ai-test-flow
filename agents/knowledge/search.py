"""Word search in the file that sources.py builds. Free, without AI."""

import re
import sqlite3
from contextlib import closing
from dataclasses import fields
from pathlib import Path

from knowledge.sources import Passage, Refused

# They stand in nearly every passage and say nothing about the subject.
FILLERS = frozenset("""a about an and any are as at be been but by can could did do does for from had has have how i if in into is it its may me might
must my no not of on or our shall should so than that the their them then there these they this those to us was we were what when where which who whom
whose why will with would you your""".split())
# Enough for a question together with a made-up answer.
MOST_WORDS = 200
# How much a word counts in the path, in the headings and in the text.
WEIGHTS = {"path": 1.0, "title": 3.0, "text": 1.0}


NAMES = [field.name for field in fields(Passage)]


def select(file: Path, end: str = "", values: tuple = ()) -> list[Passage]:
    if not file.is_file():
        raise Refused("There is no knowledge base yet. Run update first")
    with closing(sqlite3.connect(file)) as database:
        return [Passage(*row) for row in database.execute(f"SELECT {', '.join(NAMES)} FROM passages {end}", values)]


def all_passages(file: Path) -> list[Passage]:
    return select(file)


def search(file: Path, question: str, count: int) -> list[Passage]:
    """The best passages, best first."""
    words = [word for word in re.findall(r"\w[\w-]*", question.lower()) if word not in FILLERS][:MOST_WORDS]
    # In quotes, a word is only text and never part of a command. SPEC-001 is found as a whole.
    wanted = " OR ".join(f'"{word}"' for word in words)
    weights = ", ".join(str(WEIGHTS.get(name, 0.0)) for name in NAMES)
    return select(file, f"WHERE passages MATCH ? ORDER BY bm25(passages, {weights}) LIMIT ?", (wanted, count)) if words else []
