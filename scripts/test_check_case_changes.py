import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("check_case_changes.py")
SPEC = "specs/SPEC-001-privacy/spec.md"
CASES = "specs/SPEC-001-privacy/test-cases.md"
START = {
    SPEC: "# SPEC-001: Privacy\n",
    CASES: "| TC-001 | Private | AC-1 | x |\n| TC-002 | Public | AC-2 | x |\n",
    "specs/README.md": "# Specs\n",
    "tests/a.spec.ts": "tag: '@TC-001'\nold line\n",
    "tests/b.spec.ts": "tag: '@TC-0010'\n",
    "src/page.ts": "page\n",
    "harness/run.mjs": "run\n",
}


class CaseChanges(unittest.TestCase):
    def check(self, changes: dict[str, str | None]) -> subprocess.CompletedProcess[str]:
        """Commits the start and the changes (None deletes a file), then runs the script as CI does."""
        with tempfile.TemporaryDirectory() as folder:
            def git(*args: str) -> None:
                identity = ("-c", "user.name=t", "-c", "user.email=t@example.test", "-c", "core.autocrlf=false")
                subprocess.run(["git", *identity, *args], cwd=folder, check=True, capture_output=True)

            def commit(files: dict[str, str | None]) -> None:
                for name, text in files.items():
                    path = Path(folder, name)
                    if text is None:
                        path.unlink()
                    else:
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_text(text, encoding="utf-8", newline="")
                    git("add", "--", name)
                git("commit", "-qm", "x")

            git("init", "-q", "-b", "main")
            commit(START)
            git("switch", "-qc", "change")
            commit(changes)
            return subprocess.run([sys.executable, str(SCRIPT), "main", "change"], cwd=folder, capture_output=True, text=True,
                                  encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"})

    def accepted(self, changes: dict[str, str | None]) -> str:
        result = self.check(changes)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def rejected(self, changes: dict[str, str | None], *names: str) -> None:
        result = self.check(changes)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        for name in names:
            self.assertIn(name, result.stderr)

    def test_a_case_with_a_changed_or_new_test_is_rejected(self) -> None:
        self.rejected({CASES: "| TC-001 | Weaker | AC-1 | x |\n", "tests/a.spec.ts": "weaker\n"}, "tests/a.spec.ts")
        self.rejected({SPEC: "# SPEC-001: Other\n", "tests/new.spec.ts": "x\n"}, "tests/new.spec.ts")

    def test_a_case_with_any_other_file_is_rejected_and_every_file_is_named(self) -> None:
        self.rejected({CASES: "x\n", "src/page.ts": "y\n", "harness/run.mjs": "y\n", ".github/workflows/checks.yml": "y\n"},
                      "src/page.ts", "harness/run.mjs", ".github/workflows/checks.yml")

    def test_a_renamed_test_counts_as_a_new_one(self) -> None:
        self.rejected({CASES: "x\n", "tests/a.spec.ts": None, "tests/moved.spec.ts": START["tests/a.spec.ts"]}, "tests/moved.spec.ts")

    def test_code_hidden_in_the_specs_folder_is_rejected(self) -> None:
        self.rejected({CASES: "x\n", "specs/SPEC-001-privacy/expected.ts": "x\n"}, "expected.ts")

    def test_a_deleted_case_with_a_changed_test_is_rejected(self) -> None:
        self.rejected({SPEC: None, CASES: None, "tests/a.spec.ts": "y\n"}, "tests/a.spec.ts")

    def test_only_a_case_is_accepted_and_its_tests_are_listed(self) -> None:
        output = self.accepted({CASES: "| TC-001 | Stricter | AC-1 | x |\n", "specs/README.md": "# New\n"})
        self.assertIn(CASES, output)
        self.assertIn("TC-001: tests/a.spec.ts", output)
        self.assertIn("TC-002: no test", output)
        self.assertNotIn("tests/b.spec.ts", output)

    def test_a_changed_spec_lists_the_tests_of_its_cases(self) -> None:
        self.assertIn("TC-001: tests/a.spec.ts", self.accepted({SPEC: "# SPEC-001: Other\n"}))

    def test_a_case_removed_with_its_test_is_accepted(self) -> None:
        self.accepted({SPEC: None, CASES: None, "tests/a.spec.ts": None})

    def test_a_change_without_cases_is_accepted(self) -> None:
        self.assertIn("No spec or case", self.accepted({"tests/a.spec.ts": "y\n", "harness/run.mjs": "y\n"}))

    def test_an_unknown_commit_is_an_error(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run(["git", "init", "-q"], cwd=folder, check=True)
            result = subprocess.run([sys.executable, str(SCRIPT), "main", "change"], cwd=folder, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
