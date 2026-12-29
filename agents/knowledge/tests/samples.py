"""Two small made-up repositories, as the knowledge base expects them."""

import json
import os
import subprocess
from pathlib import Path

SECRET = "planted-Value-4711"
FILES = {
    ".": {
        "README.md": "# Project\n\nAn intro.\n\n## Rules\n\nOnly a person approves.\n\n```sh\n# no heading\nrun it\n```\n\nAfter the code.\n",
        "docs/decisions/0001-colour.md": "# 0001: Colour\n\nWe chose blue lanterns.\n",
        "docs/features/001-lamp/spec.md": "# Lamp\n\n## Requirements\n\n" + "".join(f"- **FR-{i:03}**: Rule number {i} says {'word ' * 60}end{i}.\n" for i in range(1, 11)),
        "docs/features/001-lamp/tasks.md": "# Tasks\n\nplanned zebra work\n",
        "docs/features/001-lamp/checklists/requirements.md": "# Checklist\n\nzebra list\n",
        "findings/F-001/finding.json": json.dumps({"affectedVersion": "v4.20.0", "causes": [{"confidence": "confirmed"}]}),
        "findings/F-001/finding.md": "# F-001: The letter shows the private address\n\nThe sender was wrong.\n",
        "findings/F-001/evidence/spec.md": "# Evidence\n\nzebra evidence\n",
        "findings/F-001/evidence/logs/app.log": "zebra log\n",
        "findings/F-002/finding.json": json.dumps({"causes": [{"confidence": "probable"}]}),
        "findings/F-002/finding.md": "# F-002: Slow start\n\nPerhaps the disk.\n",
        "agents/root_cause/prompts/propose.md": "zebra prompt\n",
        "agents/requirement_review/examples/SPEC-101-lamp/spec.md": "# SPEC-101: Lamp\n\nzebra example\n",
        "agents/test_cases/examples/SPEC-101-lamp/spec.md": "# SPEC-101: Lamp\n\nzebra example\n",
        "agents/run.py": "zebra = 1\n",
    },
    "ai-test-flow-tests": {
        "README.md": "# Tests\n\nHow to run them.\n",
        "specs/README.md": "# Format of specs\n\nNumbered criteria.\n",
        "specs/SPEC-001-letter/spec.md": "# SPEC-001: Letters\n\n## Acceptance criteria\n\n- **AC-1:** The letter hides the sign-in address.\n",
        "specs/SPEC-001-letter/test-cases.md": "# Test cases for SPEC-001\n\n| ID | Title |\n|---|---|\n| TC-001 | A letter hides the address |\n",
        "tests/Letter.spec.ts": "import { test } from 'x';\n\ntest('TC-001', async () => {\n  await letter();\n});\n",
        "src/apis/Mail.ts": "export class Mail {\n  read() {}\n}\n",
        "harness/docs/manual.md": "# Manual\n\nzebra manual\n",
    },
}


def git(folder: Path, *arguments: str) -> str:
    who = {f"GIT_{role}_{what}": value for role in ("AUTHOR", "COMMITTER") for what, value in (("NAME", "t"), ("EMAIL", "t@example.test"), ("DATE", "2026-12-20T10:00:00Z"))}
    return subprocess.run(["git", "-C", str(folder), "-c", "core.autocrlf=false", *arguments], check=True, capture_output=True, text=True, env={**os.environ, **who}).stdout.strip()


def commit(folder: Path, files: dict[str, str]) -> str:
    """As if it was merged and fetched."""
    for name, text in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        git(folder, "add", "-f", name)
    git(folder, "commit", "-q", "-m", "change")
    git(folder, "update-ref", "refs/remotes/origin/main", "HEAD")
    return git(folder, "rev-parse", "HEAD")


def repositories(root: Path) -> None:
    for name, files in FILES.items():
        folder = root / name
        folder.mkdir(parents=True, exist_ok=True)
        git(folder, "init", "-q")
        git(folder, "remote", "add", "origin", f"https://github.com/someone/{'ai-test-flow' if name == '.' else name}.git")
        commit(folder, files)
