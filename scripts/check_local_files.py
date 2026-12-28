"""Fails if Git tracks a file that must stay local, even one that was force-added.

Usage: python3 check_local_files.py
"""
import re
import subprocess
import sys

FORBIDDEN = re.compile(
    r"""\.local(/.*)?
    | CLAUDE\.local\.md
    | \.claude/settings\.local\.json
    | (.*/)?\.env
    | (.*/)?\.env\.(?!example\Z)[^/]+
    | (.*/)?(node_modules|test-results|playwright-report|blob-report|\.auth)/.*""",
    re.IGNORECASE | re.VERBOSE | re.DOTALL,
)


def find_forbidden(paths: list[str]) -> list[str]:
    return [path for path in paths if FORBIDDEN.fullmatch(path)]


def tracked_files() -> list[str]:
    # --full-name and :/ cover the whole repository from any subfolder.
    done = subprocess.run(["git", "ls-files", "-z", "--full-name", ":/"], check=True, capture_output=True, encoding="utf-8")
    return [path for path in done.stdout.split("\0") if path]


def main() -> int:
    found = find_forbidden(tracked_files())
    if not found:
        print("No local-only files are tracked.")
        return 0
    print("These files must stay local but are tracked by Git:", *(f"  {path!a}" for path in found), "Untrack each one with: git rm --cached <file>", sep="\n", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
