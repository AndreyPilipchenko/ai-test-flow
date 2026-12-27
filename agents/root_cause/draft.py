"""Writes the run record, finding.json, and bug.md or task.md. Everything in them was checked by code before."""

import hashlib
import json
import re
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from root_cause.evidence import Evidence
from root_cause.rules import is_intermittent


PROMPTS = Path(__file__).parent / "prompts"


class RunRecord:
    """One line per step, written at once, so that it also exists after a failure."""

    def __init__(self, folder: Path, prompts: Path = PROMPTS):
        self.folder = folder
        self.prompts = prompts
        self.started = time.monotonic()
        self.steps = 0

    def write(self, step: str, round: int, result: str, **more) -> None:
        line = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "step": step, "round": round, "result": result, **more}
        with (self.folder / "run.jsonl").open("a", encoding="utf-8") as file:
            file.write(json.dumps(line, ensure_ascii=False) + "\n")

    @contextmanager
    def step(self, step: str, round: int, model, request: str):
        """Records one model call. The request is stored first, and the answer when there is one."""
        self.steps += 1
        name = f"{self.steps}-{step}"
        (self.folder / f"{name}-request.txt").write_text(request, encoding="utf-8")
        calls = len(model.calls)
        entry, result = {}, "answered"
        try:
            yield entry
        except BaseException as error:
            result = f"{type(error).__name__}: {error}"
            raise
        finally:
            self.write(step, round, result, **(model.calls[-1] if len(model.calls) > calls else {}))
            if entry:
                (self.folder / f"{name}-answer.json").write_text(json.dumps(entry["answer"], indent=2, ensure_ascii=False), encoding="utf-8")

    def summary(self, model, outcome: dict) -> dict:
        return {
            "provider": model.config.provider,
            "model": model.config.model,
            "thinking": model.config.thinking,
            "instructions": instructions_checksum(self.prompts),
            "result": outcome["result"],
            "rounds": outcome.get("rounds"),
            "calls": len(model.calls),
            "durationSeconds": round(time.monotonic() - self.started, 1),
            "costUsd": round(model.spent, 4),
            "costFrom": model.config.cost_from,
        }

    def finish(self, outcome: dict, model, rounds: int | None = None) -> None:
        summary = self.summary(model, outcome)
        self.write("end", outcome.get("rounds") or 0, outcome["result"], reason=outcome.get("reason"), ai=summary,
                   limits={"rounds": rounds, "seconds": model.seconds, "costUsd": model.budget})  # fmt: skip
        (self.folder / "result.json").write_text(json.dumps({**outcome, "ai": summary}, indent=2, ensure_ascii=False), encoding="utf-8")


def instructions_checksum(prompts: Path = PROMPTS) -> str:
    checksum = hashlib.sha256()
    for path in sorted(prompts.glob("*.md")):
        checksum.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return checksum.hexdigest()[:12]


def write_draft(folder: Path, finding: str, evidence: Evidence, outcome: dict, ai: dict) -> None:
    folder.mkdir()
    causes = outcome["causes"]
    defect = next((cause for cause in causes if cause["route"] == "product-defect"), None)
    spec = re.match(r"# (SPEC-\d+)", evidence.files.get("spec.md", ""))
    content = {
        "id": finding,
        "status": "open",
        "case": evidence.case,
        "alsoCases": [],
        "spec": spec and spec[1],
        "criteria": broken_criteria(evidence, causes[0]),
        "causes": causes,
        "intermittent": is_intermittent(evidence),
    }
    if defect:
        content["affectedVersion"] = evidence.first.version
        if defect["confidence"] == "confirmed":
            content["fixedVersion"] = evidence.second.version
    # Without a known leading cause there is no bug yet, even if a defect is possible.
    if causes[0]["route"] == "unknown":
        (folder / "task.md").write_text(task_text(evidence, outcome), encoding="utf-8", newline="\n")
    elif defect:
        (folder / "bug.md").write_text(bug_text(evidence, defect), encoding="utf-8", newline="\n")
    content |= {
        "application": evidence.first.application(evidence.case),
        "doubts": outcome["doubts"],
        "notRead": evidence.not_read(),
        "ai": ai,
    }
    write_finding(folder, content)


def write_finding(folder: Path, content: dict) -> None:
    (folder / "finding.json").write_text(json.dumps(content, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def add_case(folder: Path, case: str, quote: dict) -> None:
    """Adds a test with the same cause to a draft of this run."""
    content = json.loads((folder / "finding.json").read_text(encoding="utf-8"))
    content["alsoCases"].append({"case": case, **{key: quote[key] for key in ("file", "quote", "line")}})
    write_finding(folder, content)


def broken_criteria(evidence: Evidence, leading: dict) -> list[str]:
    """The criteria named by the leading cause, or all that the case covers when it names none of them."""
    covered = case_rows(evidence.files.get("test-cases.md", ""), evidence.case)["criteria"]
    named = re.findall(r"AC-\d+", " ".join([leading["summary"], *(quote["quote"] for quote in leading["evidence"] if quote["supports"])]))
    return [criterion for criterion in covered if criterion in named] or covered


def case_rows(table: str, case: str) -> dict:
    """Title, preparation and steps of one case from test-cases.md."""
    found, rows = False, {"title": case, "criteria": [], "setup": [], "steps": [], "expected": []}
    for line in table.splitlines():
        cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", line)[1:-1]]
        if len(cells) < 3:
            continue
        name = cells[0].strip("*")
        if re.fullmatch(r"TC-\d+", name):
            found = name == case
            if found:
                rows["title"] = cells[1]
                rows["criteria"] = re.findall(r"AC-\d+", cells[2])
        elif found and name in ("Prerequisites", "Test data"):
            rows["setup"].append(f"{name}: {cells[1]}")
        elif found and (name.isdigit() or name == "+"):
            if cells[1]:
                rows["steps"].append(cells[1])
            if cells[2]:
                rows["expected"].append(cells[2])
    return rows


def task_text(evidence: Evidence, outcome: dict) -> str:
    """What a person needs to go on: what failed, what is ruled out, what is missing, and the next check."""
    leading, *others = outcome["causes"]
    result = evidence.first.result(evidence.case)
    title = case_rows(evidence.files.get("test-cases.md", ""), evidence.case)["title"]
    version = evidence.first.version or "of an unknown version"

    def bullets(heading: str, lines: list[str]) -> str:
        return "\n".join([heading, *(f"- {' '.join(line.split())}" for line in lines)])

    parts = [
        f"# Find out why this fails in Chatwoot {version}: {title}",
        f"Version: Chatwoot {version}\nTest case: {evidence.case}",
        "\n".join(["What failed:", *(result["errors"] if result else ["The run crashed, so there is no result."])]),
        *(["The same test also passed, although nothing changed."] if is_intermittent(evidence) else []),
        bullets("Ruled out:", outcome["ruledOut"] or ["Nothing yet"]),
        *([bullets("Still possible:", [f"{cause['route'].replace('-', ' ').capitalize()}: {cause['summary']}" for cause in others])] if others else []),
        bullets("Missing:", [leading["summary"]]),
        f"Next check:\n{leading['nextCheck']}",
    ]
    return "\n\n".join(parts) + "\n"


def bug_text(evidence: Evidence, cause: dict) -> str:
    rows = case_rows(evidence.files.get("test-cases.md", ""), evidence.case)
    errors = evidence.first.result(evidence.case)["errors"]
    word = cause["confidence"]
    quotes = [f"- {quote['file']}, line {quote['line']}: {quote['quote']}" for quote in cause["evidence"] if quote["supports"]]
    proof = [cause["proof"]["check"]] if "proof" in cause else [f"To prove it: {cause['nextCheck']}"]
    parts = [
        f"# Not true in Chatwoot {evidence.first.version}: {rows['title']}",
        f"Version: Chatwoot {evidence.first.version}\nTest case: {evidence.case}",
        "\n".join(["Setup:", *(f"- {text}" for text in rows["setup"])]),
        "\n".join(["Steps:", *(f"{number}. {text}" for number, text in enumerate(rows["steps"], 1))]),
        "\n".join(["Expected result:", *(f"- {text}" for text in rows["expected"])]),
        "\n".join(["Actual result:", *errors]),
        "\n".join([f"Cause ({word}): {cause['summary']}", *proof]),
        "\n".join(["Evidence:", *quotes]),
    ]
    return "\n\n".join(parts) + "\n"
