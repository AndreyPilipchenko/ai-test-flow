import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]
WINDOWS = sys.platform == "win32"
# On Windows, plain "bash" may start WSL instead of Git Bash.
BASH = "C:/Program Files/Git/bin/bash.exe" if WINDOWS else "bash"
REPOSITORY = "https://github.com/AndreyPilipchenko/ai-test-flow.git"


def unix(path: Path) -> str:
    """The path as Git Bash writes it."""
    return re.sub(r"^(\w):", lambda drive: f"/{drive[1].lower()}", path.as_posix()) if WINDOWS else str(path)


class OpenPr(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="open-pr-", ignore_cleanup_errors=True)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()

    def open_pr(self, repository, *arguments):
        for name in ("main", "tests"):
            (self.root / name).mkdir(exist_ok=True)
        (self.root / "tests" / "a.spec.ts").touch()
        # GIT_DIR points nowhere, so the script always stops before it reaches GitHub.
        env = {**os.environ, "GH_TOKEN": "not-a-real-token", "GIT_DIR": f"{self.root.as_posix()}/none", "MAIN_DIR": f"{self.root.as_posix()}/main",
               "TESTS_DIR": f"{self.root.as_posix()}/tests", "REPO": repository}
        command = [BASH, "agent/open-pr.sh", *(arguments or ("bot/x", "Title", "body.md", "a.spec.ts"))]
        return subprocess.run(command, cwd=ROOT, env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8")

    def test_works_in_the_folder_of_the_chosen_repository(self):
        self.assertIn("a.spec.ts is not a file", self.open_pr("ai-test-flow").stderr)
        self.assertNotRegex(self.open_pr("ai-test-flow-tests").stderr, "is not a file|unknown repository")

    def test_refuses_any_other_repository(self):
        done = self.open_pr("someone/else")
        self.assertEqual(done.returncode, 2)
        self.assertIn("unknown repository", done.stderr)

    def test_a_draft_names_only_its_finding(self):
        for arguments in (["--draft"], ["--draft", "../F-001"], ["--draft", "F-002", "README.md"]):
            self.assertIn("usage: open-pr --draft", self.open_pr("ai-test-flow", *arguments).stderr)
        self.assertIn("findings/F-002/finding.json does not exist", self.open_pr("ai-test-flow", "--draft", "F-002").stderr)
        self.assertIn("belongs to ai-test-flow", self.open_pr("ai-test-flow-tests", "--draft", "F-002").stderr)

    def test_a_draft_is_pushed_to_its_branch_with_nothing_else_and_without_a_pull_request(self):
        def git(cwd, *arguments):
            identity = ["-c", "user.name=t", "-c", "user.email=t@example.test", "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false"]
            done = subprocess.run(["git", *identity, *arguments], cwd=cwd, capture_output=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stderr)
            return done.stdout.strip()

        origin, clone, programs = (self.root / name for name in ("origin.git", "clone", "bin"))
        git(self.root, "init", "-q", "--bare", "-b", "main", str(origin))
        git(self.root, "clone", "-q", str(origin), str(clone))
        (clone / "other.txt").write_text("main")
        git(clone, "add", ".")
        git(clone, "commit", "-qm", "main")
        git(clone, "push", "-q", "origin", "HEAD:main")
        draft = clone / "findings" / "F-002" / "finding.json"
        draft.parent.mkdir(parents=True)
        draft.write_text("{}")
        # As after a copy from Windows. Git on Windows itself ignores this.
        draft.chmod(0o755)
        (clone / "other.txt").write_text("not part of the draft")
        (clone / "ai-test-flow-tests" / ".git").mkdir(parents=True)
        # Stands in for GitHub, npm, Python and the clone of the test repository. A call of curl would be a pull request.
        programs.mkdir()
        real = "/mingw64/bin/git" if WINDOWS else "/usr/bin/git"
        for name, text in (
            ("npm", ""),
            # Reads its input like the real check; otherwise the pipe may break.
            ("python3", "cat > /dev/null"),
            ("curl", 'echo "curl was called" >&2; exit 9'),
            ("git", f'[ "$1" = -C ] && exit 0\nexec "{real}" -c "url.{origin.as_posix()}.insteadOf={REPOSITORY}" "$@"'),
        ):
            (programs / name).write_bytes(f"#!/bin/bash\n{text}\n".encode())
        env = {**{name: value for name, value in os.environ.items() if name != "GIT_DIR"}, "GH_TOKEN": "not-a-real-token", "MAIN_DIR": unix(clone), "REPO": "ai-test-flow"}
        command = f'chmod +x "{unix(programs)}"/*; PATH="{unix(programs)}:$PATH" bash agent/open-pr.sh --draft F-002'
        done = subprocess.run([BASH, "-c", command], cwd=ROOT, env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Pushed bot/finding-f-002", done.stdout)
        self.assertEqual(git(origin, "diff", "--name-only", "main", "bot/finding-f-002"), "findings/F-002/finding.json")
        self.assertRegex(git(origin, "ls-tree", "-r", "bot/finding-f-002", "findings"), "^100644 ")


if __name__ == "__main__":
    unittest.main()
