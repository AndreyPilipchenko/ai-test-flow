"""Reads the evidence of one or two runs, selects and searches lines, and finds quotes. Standard library only."""

import json
import re
from datetime import datetime, timedelta
from pathlib import Path

FIRST_REQUEST = 60_000
SEARCH_LIMIT = 10_000
LONGEST_LINE = 10_000
SHORTEST_QUOTE = 10
SPEC_FILES = ("spec.md", "test-cases.md")
RUN_FILES = ("outcomes.json", "cases.json", "run.json")

WARNING = re.compile(r"\b(?:warn(?:ing)?|fatal|panic|failed|refused|could not|\w*error|\w*exception)\b", re.IGNORECASE)
HEALTH_CHECK = re.compile(r"\bGET\W{1,3}/(?:health|api)\b(?!/)")
NOTHING = "(nothing found)"


class Refused(Exception):
    """Wrong input. Nothing was sent to the model."""


class Run:
    def __init__(self, files: dict[str, str], prefix: str = ""):
        self.prefix = prefix
        if prefix + "run.json" not in files:
            raise Refused(f"{prefix}run.json is missing, so this is not the evidence of a run")

        def read(name, missing):
            try:
                return json.loads(files[prefix + name]) if prefix + name in files else missing
            except ValueError as error:
                raise Refused(f"{prefix}{name} is not valid JSON") from error

        self.info = read("run.json", {})
        self.outcomes = read("outcomes.json", None)
        self.cases = read("cases.json", [])

    @property
    def tests(self) -> list[dict]:
        return self.outcomes["tests"] if self.outcomes else []

    @property
    def version(self) -> str | None:
        return self.outcomes["version"] if self.outcomes else None

    @property
    def health_checks(self) -> list[dict]:
        return [test for test in self.tests if test["id"] is None]

    def result(self, case: str) -> dict | None:
        return next((test for test in self.tests if test["id"] == case), None)

    def fingerprint(self, case: str) -> str | None:
        return next((entry["fingerprint"] for entry in self.cases if entry["id"] == case), None)

    def application(self, case: str) -> dict | None:
        """The state after the test. When the health check failed, the case never ran, so its state counts."""
        states = [(self.result(case) or {}).get("diagnostics"), *(test["diagnostics"] for test in self.health_checks)]
        return next((state for state in states if state), None)


class Evidence:
    def __init__(self, folder: Path, case: str, spec_folder: Path | None = None):
        """The spec and case stand next to the results, or in a folder of their own when several cases share the results."""
        self.case = case
        self.files: dict[str, str] = {}
        for prefix in ("", "second/"):
            paths = {prefix + name: folder / prefix / name for name in RUN_FILES}
            if not prefix:
                paths |= {name: (spec_folder or folder) / name for name in SPEC_FILES}
            paths |= {f"{prefix}logs/{path.name}": path for path in sorted((folder / prefix / "logs").glob("*.log"))}
            for name, path in paths.items():
                if path.is_file():
                    self.files[name] = path.read_text(encoding="utf-8", errors="replace")
        self.lines = {name: text.split("\n") for name, text in self.files.items()}
        for lines in self.lines.values():
            if lines[-1] == "":
                lines.pop()
        self.shown: dict[str, set[int]] = {name: set() for name in self.files}

        self.first = Run(self.files)
        self.second = Run(self.files, "second/") if (folder / "second").is_dir() else None
        result = self.first.result(case)
        if result and result["outcome"] == "passed":
            raise Refused(f"{case} passed in this run")
        if not result and self.first.outcomes and not self.first.outcomes["errors"]:
            raise Refused(f"{case} is not part of this run")

    def select(self) -> str:
        """The first request: results, spec and versions, then warnings, then other log lines of the test."""
        logs = [name for name in self.files if name.startswith("logs/")]
        start, end = self._period()
        in_time = [(name, i) for name in logs for i, line in enumerate(self.lines[name])
                   if start <= line[:19] <= end and not HEALTH_CHECK.search(line)]  # fmt: skip
        # The lines nearest to the failure matter most.
        in_time.sort(key=lambda place: self.lines[place[0]][place[1]][:30], reverse=True)
        warnings = [place for place in in_time if WARNING.search(self.lines[place[0]][place[1]])]
        always = [(name, i) for name in self.files if "logs/" not in name for i in self._relevant(name)]
        return self._show([*always, *warnings, *in_time], FIRST_REQUEST)

    def search(self, texts: list[str]) -> str:
        """Lines that contain one of the texts, word for word but in any case, and were not shown before."""
        wanted = [text.strip().lower() for text in texts if text.strip()]
        found = [(name, i) for name, lines in self.lines.items() for i, line in enumerate(lines)
                 if i not in self.shown[name] and any(text in line.lower() for text in wanted)]  # fmt: skip
        return self._show(found, SEARCH_LIMIT) if found else NOTHING

    def find(self, file: str, quote: str) -> tuple[str, int] | str:
        """The quote as it is stored and its line number, or the reason why it does not count."""
        if file not in self.files:
            return f"There is no evidence file {file}"
        if len(quote.strip()) < SHORTEST_QUOTE:
            return f"The quote {quote!r} is shorter than {SHORTEST_QUOTE} characters"
        for form in (quote, json.dumps(quote, ensure_ascii=False)[1:-1]):
            position = self.files[file].find(form)
            if position >= 0:
                return form, self.files[file].count("\n", 0, position) + 1
        return f"This quote is not in {file}: {quote}"

    def find_in_failure(self, quote: str) -> tuple[str, int] | str:
        """Like find, but only in the errors of this case, because another case may have failed with the same text."""
        file = "outcomes.json"
        result = self.first.result(self.case)
        if len(quote.strip()) < SHORTEST_QUOTE:
            return f"The quote {quote!r} is shorter than {SHORTEST_QUOTE} characters"
        if not result or not any(quote in error for error in result["errors"]):
            return f"This quote is not in the errors of {self.case}: {quote}"
        text, form = self.files[file], json.dumps(quote, ensure_ascii=False)[1:-1]
        position = text.find(form, text.find('"errors"', text.find(f'"id": "{self.case}"')))
        if position < 0:
            return f"This quote is not in {file} as it is stored: {quote}"
        return form, text.count("\n", 0, position) + 1

    def result_quote(self, run: Run) -> dict:
        """Points to the result of the case. After a crash there is none, so it points to the run."""
        file, pattern = run.prefix + "outcomes.json", rf'"id": "{self.case}",[^{{}}]*?"outcome": "\w+"'
        if not run.result(self.case):
            file, pattern = run.prefix + "run.json", r'"collectedAt": "[^"]*"'
        match = re.search(pattern, self.files[file])
        if not match:
            raise Refused(f"{file} does not have the expected form")
        quote, line = self.find(file, match[0])
        return {"file": file, "quote": quote, "line": line, "supports": True}

    def not_read(self) -> dict[str, int]:
        counts = {name: len(lines) - len(self.shown[name]) for name, lines in self.lines.items()}
        return {name: count for name, count in counts.items() if count}

    def _period(self) -> tuple[str, str]:
        if not self.first.outcomes:
            return "", "~"
        result = self.first.result(self.case) or {}
        state = self.first.application(self.case)
        if state:
            end = datetime.fromisoformat(state["checkedAt"])
        elif result.get("startedAt"):
            end = datetime.fromisoformat(result["startedAt"]) + timedelta(milliseconds=result["durationMs"])
        else:
            return self.first.outcomes["startedAt"][:19], "~"
        return self.first.outcomes["startedAt"][:19], (end + timedelta(seconds=5)).isoformat()[:19]

    def _relevant(self, name: str) -> list[int]:
        """All lines, but from the results only the run, its health check and this case."""
        lines = self.lines[name]
        if not name.endswith("outcomes.json"):
            return list(range(len(lines)))
        keep, block = [], None
        for i, line in enumerate(lines):
            if line == "    {":
                block = [i]
            elif block is None:
                keep.append(i)
            else:
                block.append(i)
                if line in ("    }", "    },"):
                    if lines[block[1]].strip() in ('"id": null,', f'"id": "{self.case}",'):
                        keep += block
                    block = None
        return keep

    def _show(self, places: list[tuple[str, int]], limit: int) -> str:
        chosen: dict[str, dict[int, str]] = {}
        # Room for the file names.
        left = limit - sum(len(name) + 2 for name in self.files)
        for name, i in places:
            if i in chosen.get(name, {}):
                continue
            line = self.lines[name][i]
            text = f"{i + 1}| {line[:LONGEST_LINE]}{' (line cut)' if len(line) > LONGEST_LINE else ''}\n"
            if len(text) > left:
                continue
            left -= len(text)
            chosen.setdefault(name, {})[i] = text
            if len(line) <= LONGEST_LINE:
                self.shown[name].add(i)
        return "\n".join(f"{name}\n{''.join(lines[i] for i in sorted(lines))}" for name, lines in chosen.items())
