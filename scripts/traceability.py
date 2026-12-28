"""Checks every link: criterion -> case -> test -> result, and finding -> case -> bug receipts.

Specs, cases and tests are read from the test repository in ai-test-flow-tests/. A case is automated if a test
names it, and outdated if the test records the fingerprint of an earlier text. With a base folder, no case may lose its only test.
Usage: python3 traceability.py [outcomes.json] [--base <folder with the main branch>]
"""
import argparse
import hashlib
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

CASE_ROW = re.compile(r"^\| *(TC-[0-9]+) *\|[^|]*\|([^|]*)\|", re.MULTILINE)
CRITERION = re.compile(r"AC-[0-9]+")
SPEC = re.compile(r"SPEC-[0-9]+")


@dataclass
class CaseStatus:
    status: str  # planned, automated, outdated or error
    fingerprint: str
    outdated_tests: list[str]


@dataclass
class TaggedTest:
    ids: list[str]
    recorded: list[tuple[str, str]]

    def lacks_fingerprint(self, case: str) -> bool:
        """Every tag needs its own recorded fingerprint, so that no test in a file stays unreviewed."""
        return sum(name == case for name, _ in self.recorded) < self.ids.count(case)


def find(root: Path, pattern: str) -> list[str]:
    return sorted(path.relative_to(root).as_posix() for path in root.glob(pattern))


def read(path: Path) -> str:
    return path.read_bytes().decode(errors="replace").replace("\r\n", "\n")


def tidy(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())


def case_fingerprint(cases_text: str, spec_text: str, case: str) -> str:
    """Changes with the text of the case or of a criterion it covers, but not with spacing or other cases."""
    rows = [[tidy(cell) for cell in line.strip().split("|")] for line in cases_text.split("\n") if line.startswith("|")]
    start = next(index for index, row in enumerate(rows) if row[1] == case)
    # The next case may share the table or bring its own table heading.
    another = re.compile(r"TC-[0-9]+|\*\*1\. CASE DETAILS\*\*|\*\*ID\*\*")
    end = next((index for index in range(start + 1, len(rows)) if another.fullmatch(rows[index][1])), len(rows))
    covered = CRITERION.findall(rows[start][3])
    named = ((re.match(r"- \*\*(AC-[0-9]+):", line), line) for line in spec_text.split("\n"))
    criteria = [tidy(line) for match, line in named if match and match[1] in covered]
    return hashlib.sha256("\n".join(["|".join(row) for row in rows[start:end]] + criteria).encode()).hexdigest()[:8]


def tagged_tests(root: Path) -> dict[str, TaggedTest]:
    """The case numbers and recorded case fingerprints in each test file."""
    recorded = r"""type: *['"]case['"], *description: *['"](TC-[0-9]+) ([0-9a-f]{8})['"]"""
    texts = {path: read(root / path) for path in find(root, "ai-test-flow-tests/tests/**/*.spec.ts")}
    return {path: TaggedTest(re.findall(r"@(TC-[0-9]+)", text), re.findall(recorded, text)) for path, text in texts.items()}


def has_result(outcomes: dict[str, Any], case: str) -> bool:
    return any(test.get("id") == case for test in outcomes["tests"])


def case_status(root: Path, outcomes: dict[str, Any] | None = None) -> dict[str, CaseStatus]:
    tests = tagged_tests(root)
    result = {}
    for path in find(root, "ai-test-flow-tests/specs/SPEC-*/test-cases.md"):
        spec = (root / path).with_name("spec.md")
        cases_text, spec_text = read(root / path), read(spec) if spec.exists() else ""
        for case, _ in CASE_ROW.findall(cases_text):
            fingerprint = case_fingerprint(cases_text, spec_text, case)
            own = {file: test for file, test in tests.items() if case in test.ids}
            outdated = [file for file, test in own.items() if any(name == case and value != fingerprint for name, value in test.recorded)]
            broken = any(test.lacks_fingerprint(case) for test in own.values()) or (outcomes is not None and not has_result(outcomes, case))
            status = "planned" if not own else "error" if broken else "outdated" if outdated else "automated"
            result[case] = CaseStatus(status, fingerprint, outdated)
    return result


def check_repository(folder: Path, name: str) -> list[str]:
    # An empty folder must not look like a project whose cases are all still planned.
    if not (folder / "ai-test-flow-tests" / "package.json").exists():
        return [f"{name}ai-test-flow-tests is empty; clone the test repository into it"]
    return [] if find(folder, "ai-test-flow-tests/specs/SPEC-*/spec.md") else [f"{name}ai-test-flow-tests has no specs"]


def check_format(path: str, text: str) -> tuple[list[str], list[str]]:
    """The problems of one spec without its test cases, and its criteria. Also used for drafts by agents/requirement_review."""
    number = SPEC.match(Path(path).parent.name)
    if not number:
        problems = [f"{path}: its folder must be named like SPEC-001-short-name"]
    elif not text.startswith(f"# {number[0]}: "):
        problems = [f'{path}: heading must start with "# {number[0]}: "']
    else:
        problems = []
    criteria = re.findall(r"^- \*\*(AC-[0-9]+):\*\* \S", text, re.MULTILINE)
    if not criteria:
        problems.append(f"{path} has no acceptance criteria")
    problems += [f"{path}: {name} is defined twice" for name in dict.fromkeys(criteria) if criteria.count(name) > 1]
    return problems, criteria


def check_specs(root: Path, status: dict[str, CaseStatus], outcomes: dict[str, Any] | None) -> tuple[list[str], dict[str, tuple[str, list[str]]]]:
    """The problems, and the spec and criteria of each case."""
    problems: list[str] = []
    cases: dict[str, tuple[str, list[str]]] = {}
    for path in find(root, "ai-test-flow-tests/specs/SPEC-*/spec.md"):
        found, criteria = check_format(path, read(root / path))
        problems += found
        number = SPEC.match(Path(path).parent.name)
        spec = number[0] if number else ""

        cases_path = f"{Path(path).parent.as_posix()}/test-cases.md"
        if not (root / cases_path).exists():
            problems.append(f"{cases_path} is missing")
            continue
        covered: set[str] = set()
        for case, cell in CASE_ROW.findall(read(root / cases_path)):
            covers = CRITERION.findall(cell)
            if case in cases:
                problems.append(f"{cases_path}: {case} is defined twice")
            cases[case] = (spec, covers)
            covered.update(covers)
            if not covers:
                problems.append(f"{cases_path}: {case} covers no criterion")
            problems += [f"{cases_path}: {case} covers unknown {name}" for name in covers if name not in criteria]
            if outcomes is not None and status[case].status != "planned" and not has_result(outcomes, case):
                problems.append(f"{case} has no result in this run")
        problems += [f"{path}: {name} has no test case" for name in criteria if name not in covered]
    return problems, cases


def check_tests(tests: dict[str, TaggedTest], cases: dict[str, Any], status: dict[str, CaseStatus]) -> list[str]:
    # shortcut: one tag per file is enough; check each test once a file holds several.
    problems = []
    for path, test in tests.items():
        names = list(dict.fromkeys(test.ids))
        if not names:
            problems.append(f"{path} has no case tag")
        # A case and its test are deleted together, which needs a file that belongs to one case.
        if len(names) > 1:
            problems.append(f"{path} names more than one case")
        for case in names:
            if case not in cases:
                problems.append(f"{path} names unknown case {case}")
            elif test.lacks_fingerprint(case):
                problems.append(f"{path}: each test of {case} needs annotation: {{ type: 'case', description: '{case} {status[case].fingerprint}' }}")
    return problems


def read_json(root: Path, path: str, problems: list[str]) -> Any:
    try:
        return json.loads(read(root / path))
    except (OSError, ValueError):
        problems.append(f"{path} is missing or not valid JSON")
        return None


def check_findings(root: Path, cases: dict[str, tuple[str, list[str]]]) -> list[str]:
    problems: list[str] = []
    for folder in find(root, "findings/F-*"):
        path = f"{folder}/finding.json"
        finding = read_json(root, path, problems)
        if not finding:
            continue
        name, case, status, criteria = (finding.get(key) for key in ("id", "case", "status", "criteria"))
        if name != Path(folder).name:
            problems.append(f"{path}: id must match its folder")
        if case not in cases:
            problems.append(f"{path} names unknown case {case}")
        elif cases[case][0] != finding.get("spec"):
            problems.append(f"{path}: {case} does not belong to {finding.get('spec')}")
        problems += [f"{path} names unknown case {also.get('case')}" for also in finding.get("alsoCases") or [] if also.get("case") not in cases]
        if not criteria:
            problems.append(f"{path} names no criterion")
        problems += [f"{path}: {item} is not covered by {case}" for item in criteria or [] if case in cases and item not in cases[case][1]]
        if status not in ("open", "filed", "closed"):
            problems.append(f"{path}: status must be open, filed or closed")

        items = set()
        for action in {"closed": ["file", "close"], "filed": ["file"]}.get(status, []):
            receipt_path = f"{folder}/receipts/{action}.json"
            receipt = (read_json(root, receipt_path, problems) if (root / receipt_path).exists() else None) or {}
            if (receipt.get("finding"), receipt.get("action"), receipt.get("result")) == (name, action, "written") and receipt.get("workItem"):
                items.add(receipt["workItem"])
            else:
                problems.append(f"{path} is {status} but has no valid {action} receipt")
        if len(items) > 1:
            problems.append(f"{path}: receipts name different work items")
    return problems


def check_traceability(root: Path, outcomes: dict[str, Any] | None = None, base: Path | None = None) -> list[str]:
    status = case_status(root)
    problems = check_repository(root, "") + (check_repository(base, "base: ") if base else [])
    of_specs, cases = check_specs(root, status, outcomes)
    problems += of_specs
    for case, before in (case_status(base) if base else {}).items():
        if before.status != "planned" and case in status and status[case].status == "planned":
            problems.append(f"{case} has lost its only test")
    return problems + check_tests(tagged_tests(root), cases, status) + check_findings(root, cases)


def main() -> int:
    parser = argparse.ArgumentParser(description="Checks the links between criteria, cases, tests, results, findings and bugs.")
    parser.add_argument("outcomes", nargs="?", default="", help="outcomes.json of a run")
    parser.add_argument("--base", type=Path, help="folder with the main branch")
    arguments = parser.parse_args()
    outcomes = json.loads(read(Path(arguments.outcomes))) if arguments.outcomes else None
    root = Path.cwd()
    cases = case_status(root, outcomes)
    problems = check_traceability(root, outcomes, arguments.base)
    for case, own in cases.items():
        print(f"{case} {own.status}")
        for path in own.outdated_tests:
            print(f"- {path} was written for an earlier text of {case}. After reviewing it, record '{case} {own.fingerprint}'")
    for problem in problems:
        print(problem, file=sys.stderr)
    print(f"{len(problems)} traceability problems." if problems else "Every link is complete.")
    return 1 if problems else 0


if __name__ == "__main__":
    # Windows would otherwise use another encoding when a program reads this output.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
