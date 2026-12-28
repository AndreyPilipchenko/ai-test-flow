import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from check_local_files import find_forbidden

SCRIPT = Path(__file__).with_name("check_local_files.py")
# Git hooks set GIT_DIR and similar; drop them so tests never touch the real repo.
ENVIRONMENT = {name: value for name, value in os.environ.items() if not name.upper().startswith("GIT_")}


class LocalFiles(unittest.TestCase):
    def test_finds_every_kind_of_local_only_path(self):
        paths = [".local/plan/plan.md", "CLAUDE.local.md", ".claude/settings.local.json", ".env", "aut/chatwoot/.env", ".env.production",
                 "test-results/run/trace.zip", "a/.ENV", "x/node_modules/a.js"]
        self.assertEqual(find_forbidden(paths), paths)

    def test_allows_normal_project_files(self):
        self.assertEqual(find_forbidden([".env.example", "CLAUDE.md", ".claude/skills/rca/SKILL.md", "docs/.localisation.md"]), [])

    def test_only_a_tracked_file_fails_also_from_a_subfolder(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = Path(folder)

            def git(*args: str) -> None:
                subprocess.run(["git", *args], cwd=repo, env=ENVIRONMENT, check=True, capture_output=True)

            def check(cwd: Path) -> subprocess.CompletedProcess[str]:
                return subprocess.run([sys.executable, SCRIPT], cwd=cwd, env=ENVIRONMENT, capture_output=True, encoding="utf-8")

            git("init", "--quiet")
            for path, text in ((".gitignore", "/.local/\n"), (".local/plan.md", "local"), ("docs/guide.md", "public")):
                (repo / path).parent.mkdir(exist_ok=True)
                (repo / path).write_text(text)
            git("add", ".gitignore", "docs/guide.md")
            done = check(repo)
            self.assertEqual(done.returncode, 0, done.stderr)
            git("add", "--force", ".local/plan.md")
            for cwd in (repo, repo / "docs"):
                with self.subTest(cwd=cwd.name):
                    done = check(cwd)
                    self.assertEqual(done.returncode, 1)
                    self.assertIn(".local/plan.md", done.stderr)


if __name__ == "__main__":
    unittest.main()
