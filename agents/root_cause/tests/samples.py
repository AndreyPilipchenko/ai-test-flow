"""Small, made-up evidence in the form that scripts/collect_evidence.py writes."""

import json
import re
from pathlib import Path

import settings

CONFIG_FILE = Path(settings.__file__).with_name("tests") / "config.toml"
CONFIG = CONFIG_FILE.read_text(encoding="utf-8")

CASE = "TC-001"
COMMIT = "a" * 40
HEALTHY = {"checkedAt": "2026-01-01T10:00:20.000Z", "healthy": True, "status": 200, "body": "ok"}
DOWN = {**HEALTHY, "healthy": False, "status": 500}
ERROR = 'Error: wrong sender\n\nExpected: "support@example.test"\nReceived: "agent.private@example.test"'
LOG = """2026-01-01T09:00:00.000000000Z ERROR long before the run
2026-01-01T10:00:01.000000000Z GET /health 200
2026-01-01T10:00:12.000000000Z Email sent to customer@example.test
2026-01-01T10:00:13.000000000Z ERROR -- : PG::ConnectionBad could not connect
2026-01-01T10:30:00.000000000Z ERROR long after the run
"""
CASES_TABLE = """# Test cases for SPEC-001

| **1. CASE DETAILS** |  |  |  |  |
|---|---|---|---|---|
| **ID** | **Title** | **Coverage reference** | **Test type** | **Scenario type** |
| TC-001 | The sender is the support address | AC-1, AC-2 | Functional | Negative |
| **2. SETUP** |  |  |  |  |
| **Prerequisites** | An inbox exists |  |  |  |
| **Test data** | A unique text |  |  |  |
| **3. STEPS** | **Step action** | **Step expected result** |  |  |
| **1** | Send the transcript | One email arrives |  |  |
| **2** | Read the email | It contains the reply |  |  |
| **+** |  | The sender is the support address |  |  |

| **1. CASE DETAILS** |  |  |  |  |
|---|---|---|---|---|
| **ID** | **Title** | **Coverage reference** | **Test type** | **Scenario type** |
| TC-002 | Another case | AC-1 | Functional | Negative |
| **3. STEPS** | **Step action** | **Step expected result** |  |  |
| **1** | Do something else | Something else happens |  |  |
"""


def write_run(
    folder: Path, outcome="failed", diagnostics=HEALTHY, version="v1", commit=COMMIT, fingerprint="12345678",
    case=CASE, health="passed", errors=(), outcomes=True, log=LOG,
) -> Path:  # fmt: skip
    def result(id, title, outcome, diagnostics):
        failed = outcome != "passed"
        return {"id": id, "title": title, "outcome": outcome, "startedAt": "2026-01-01T10:00:10.000Z", "durationMs": 9000,
                "errors": [ERROR] if failed else [], "diagnostics": diagnostics if failed else None, "attachments": []}  # fmt: skip

    (folder / "logs").mkdir(parents=True)
    (folder / "logs" / "app.log").write_text(log, newline="\n")
    write_config(folder)
    write_json(folder / "run.json", {"testsCommit": commit, "collectedAt": "2026-01-01T10:01:00.000Z"})
    if outcomes:
        tests = [result(None, "The app is healthy", health, DOWN), result(case, f"{case}: sender", outcome, diagnostics)]
        write_json(folder / "outcomes.json", {"version": version, "startedAt": "2026-01-01T10:00:00.000Z", "errors": list(errors), "tests": tests})
        write_json(folder / "cases.json", [{"id": case, "status": "automated", "fingerprint": fingerprint}])
    return folder


def write_config(folder: Path, **changes) -> None:
    """The copy of the configuration file, with other values of the root cause agent."""
    text = CONFIG
    for name, value in changes.items():
        text, found = re.subn(rf"^{name} = \S+", f"{name} = {json.dumps(value)}", text, count=1, flags=re.MULTILINE)
        assert found
    (folder / "config.toml").write_text(text, encoding="utf-8", newline="\n")


def write_spec(folder: Path) -> None:
    (folder / "spec.md").write_text("# SPEC-001: Privacy\n\n- **AC-1:** The sender is the support address.\n- **AC-2:** The reply is shown.\n", newline="\n")
    (folder / "test-cases.md").write_text(CASES_TABLE, newline="\n")


def write_json(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
