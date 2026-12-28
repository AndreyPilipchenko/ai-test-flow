"""Reads the merged files of both repositories, cuts them into passages and builds the search file.

Standard library only. Rules: docs/features/006-knowledge-base/spec.md, FR-001 to FR-006
"""

import json
import re
import sqlite3
import subprocess
import tempfile
from dataclasses import astuple, dataclass, fields, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENV = ROOT / ".env"
TESTS = "ai-test-flow-tests"
MAIN = "refs/remotes/origin/main"
# In the order in which they count. Test cases, tests and results show what is tested, never what is right.
KINDS = ("requirement", "decision", "finding", "probable finding", "documentation", "help center", "test", "result")
# Characters. A single item or code block may be longer.
LONGEST = 1_500
# The first pattern that fits decides. None stays out: work lists crowd out the real answer, prompts are orders to an AI,
# and the manuals of the harness describe a tool, not our tests.
FILES = {
    ".": (
        (r"findings/F-\d+/(finding|bug|prevention)\.md", "finding"),
        (r"docs/features/[^/]+/(tasks\.md|checklists/.*)", None),
        (r"docs/(decisions|features)/.+/.+\.md|docs/decisions/\d+.*\.md", "decision"),
        (r"(findings/F-\d+|\.claude|\.specify|agents/.+/(prompts|examples))/.*", None),
        (r".*\.md", "documentation"),
    ),
    TESTS: (
        (r"specs/SPEC-[^/]+/spec\.md", "requirement"),
        (r"specs/SPEC-[^/]+/test-cases\.md|(tests|src)/.*\.ts", "test"),
        (r"(harness|\.claude)/.*", None),
        (r".*\.md", "documentation"),
    ),
}


class Refused(Exception):
    """A plain reason to stop. Safe to show."""


class HoldsSecret(Refused):
    """The question itself must not be kept or shown."""


@dataclass(frozen=True)
class Passage:
    kind: str
    # From this repository, so files of the tests start with ai-test-flow-tests/.
    path: str
    title: str
    text: str
    line: int
    link: str
    date: str
    version: str = ""


@dataclass(frozen=True)
class Part:
    title: str
    text: str
    line: int


def git(folder: Path, *arguments: str) -> str:
    done = subprocess.run(["git", "-C", str(folder), *arguments], capture_output=True, encoding="utf-8", timeout=120)
    if done.returncode:
        raise Refused(f"git {arguments[0]} failed in {folder.name}: {done.stderr.strip()}")
    return done.stdout


def units(lines: list[str], markdown: bool) -> list[list[str]]:
    """The smallest pieces that stay together: a paragraph, a list item, a table row or a code block."""
    found, fence, blank = [[]], False, False
    for line in lines:
        starts = blank or (markdown and re.match(r"([-*]|\d+\.) |\|", line))
        if starts and not fence and line.strip():
            found.append([])
        found[-1].append(line)
        if markdown and line.lstrip().startswith("```"):
            fence = not fence
        blank = not line.strip()
    return [unit for unit in found if unit]


def cut(path: str, content: str) -> list[Part]:
    """One part for each section, and several for a long one. Each part stands in the file exactly as it is here."""
    markdown = path.endswith(".md")
    sections, headings, fence = [([], 1, [])], [], False
    for number, line in enumerate(content.splitlines(), 1):
        heading = None if fence or not markdown else re.match(r"(#{1,6}) +(.+)", line)
        if markdown and line.lstrip().startswith("```"):
            fence = not fence
        if heading:
            headings = [*headings[: len(heading[1]) - 1], heading[2].strip()]
            sections.append((headings, number, []))
        sections[-1][2].append(line)

    parts = []
    for titles, first, lines in sections:
        if not any(line.strip() for line in lines[1 if titles else 0 :]):
            continue
        pieces = [[]]
        for unit in units(lines, markdown):
            if pieces[-1] and len("\n".join([*pieces[-1], *unit])) > LONGEST:
                pieces.append([])
            pieces[-1] += unit
        line = first
        for piece in pieces:
            text = "\n".join(piece)
            if text.strip():
                empty = len(text) - len(text.lstrip("\n"))
                parts.append(Part(" > ".join(titles), text.lstrip("\n").rstrip(), line + empty))
            line += len(piece)
    return parts


def dates(folder: Path, ref: str) -> dict[str, str]:
    """The day of the last change of each file."""
    found, day = {}, ""
    for line in git(folder, "-c", "core.quotePath=false", "log", "--format=@%cs", "--name-only", ref).splitlines():
        if line.startswith("@"):
            day = line[1:]
        elif line:
            found.setdefault(line, day)
    return found


def read(root: Path = ROOT, ref: str = MAIN) -> list[Passage]:
    passages = []
    for repository, rules in FILES.items():
        folder = root / repository
        commit = git(folder, "rev-parse", ref).strip()
        remote = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(\.git)?$", git(folder, "remote", "get-url", "origin").strip())
        if not remote:
            raise Refused(f"{folder.name} has no address on GitHub")
        changed = dates(folder, commit)
        for path in git(folder, "-c", "core.quotePath=false", "ls-tree", "-r", "--name-only", commit).splitlines():
            kind = next((kind for pattern, kind in rules if re.fullmatch(pattern, path)), None)
            if not kind:
                continue
            version = ""
            if kind == "finding":
                finding = json.loads(git(folder, "show", f"{commit}:{path.rsplit('/', 1)[0]}/finding.json"))
                version = finding.get("affectedVersion") or ""
                kind = "finding" if finding["causes"] and finding["causes"][0]["confidence"] == "confirmed" else "probable finding"
            for part in cut(path, git(folder, "show", f"{commit}:{path}")):
                last = part.line + part.text.count("\n")
                link = f"https://github.com/{remote[1]}/blob/{commit}/{path}{'?plain=1' if path.endswith('.md') else ''}#L{part.line}-L{last}"
                passages.append(Passage(kind, path if repository == "." else f"{repository}/{path}", part.title, part.text, part.line, link, changed[path], version))
    return passages


def results(runs) -> list[Passage]:
    """The newest result of each test case for each Chatwoot version. Older runs do not name their version, so they are left alone."""
    newest = {}
    for run in runs.finished():
        if named := re.fullmatch(r"Checks (v[\d.]+)", run["display_title"]):
            newest[named[1]] = run
    passages = []
    for version, run in sorted(newest.items()):
        with tempfile.TemporaryDirectory() as folder:
            tests = runs.download(run, Path(folder) / "evidence").tests
        day = run["updated_at"][:10]
        for test in tests:
            if test["id"]:
                error = f". {test['errors'][0].splitlines()[0]}" if test["errors"] and test["errors"][0] else ""
                text = f"{test['title']}: {test['outcome']} on Chatwoot {version} on {day}{error}"
                passages.append(Passage("result", f"results/{version}/{test['id']}", f"Latest result of {test['id']}", text, 1, run["html_url"], day, version))
    return passages


def mask(texts: list[str]) -> list[str | None]:
    """The texts with every real secret masked. None if one could not be masked. What counts as real: maskRealSecrets in src/core/redact.ts"""
    own = [f"--env-file={ENV}"] if ENV.is_file() else []
    done = subprocess.run(["node", *own, str(ROOT / "scripts" / "mask-secrets.ts")], input=json.dumps(texts), capture_output=True, encoding="utf-8", timeout=120)
    if done.returncode:
        raise Refused("The check for secrets could not run, so nothing was built. Is .env there?")
    return json.loads(done.stdout)


def build(file: Path, passages: list[Passage]) -> list[str]:
    """Replaces the search file. Returns the places where a real secret was."""
    masked = mask([text for passage in passages for text in (passage.title, passage.text)])
    kept, places = [], []
    for passage, title, text in zip(passages, masked[::2], masked[1::2], strict=True):
        if (title, text) != (passage.title, passage.text):
            places.append(f"{passage.path}, line {passage.line}")
        if title is not None and text is not None:
            kept.append(replace(passage, title=title, text=text))
    file.parent.mkdir(parents=True, exist_ok=True)
    unfinished = file.with_name(f"{file.name}.tmp")
    unfinished.unlink(missing_ok=True)
    names = [field.name for field in fields(Passage)]
    database = sqlite3.connect(unfinished)
    try:
        columns = ", ".join(name if name in ("path", "title", "text") else f"{name} UNINDEXED" for name in names)
        # Also finds other forms of a word, such as "approves" for "approve".
        database.execute(f"CREATE VIRTUAL TABLE passages USING fts5({columns}, tokenize = 'porter unicode61')")
        database.executemany(f"INSERT INTO passages VALUES ({', '.join('?' * len(names))})", [astuple(passage) for passage in kept])
        database.commit()
    finally:
        database.close()
    unfinished.replace(file)
    return places
