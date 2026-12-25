"""Rejects a pull request in the test repository that changes a spec or case together with anything else.

Expected results are approved before the tests that check them. Other files may only be deleted,
so that a case can be removed with its test. Lists the tests that name a changed case.
Usage, in the test repository: python3 check_case_changes.py <base> <head>
"""
import re
import subprocess
import sys


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, encoding="utf-8").stdout


def changed_files(base: str, head: str) -> list[tuple[str, str]]:
    # --no-renames shows a renamed file as deleted and added, so a changed test cannot pass as moved.
    fields = git("diff", "--name-status", "--no-renames", "-z", f"{base}...{head}").split("\0")
    return list(zip(fields[::2], fields[1::2]))


def tests_by_case(folders: set[str], base: str, head: str) -> dict[str, list[str]]:
    """Every case in the changed spec folders, before or after the change, with the tests that name it."""
    cases: set[str] = set()
    for commit in (base, head):
        for path in git("ls-tree", "-r", "-z", "--name-only", commit, "--", *folders).split("\0"):
            if path.endswith("/test-cases.md"):
                cases.update(re.findall(r"^\| *(TC-\d+) *\|", git("show", f"{commit}:{path}"), re.MULTILINE))
    found: dict[str, list[str]] = {case: [] for case in sorted(cases)}
    for path in git("ls-tree", "-r", "-z", "--name-only", head, "--", "tests").split("\0"):
        if path.endswith(".spec.ts"):
            for case in set(re.findall(r"@(TC-\d+)", git("show", f"{head}:{path}"))) & cases:
                found[case].append(path)
    return found


def main(base: str, head: str) -> int:
    changes = changed_files(base, head)
    cases = [path for _, path in changes if path.startswith("specs/SPEC-")]
    if not cases:
        print("No spec or case changed.")
        return 0
    # Only documents count as specs: code in that folder could be loaded by a test.
    others = [path for status, path in changes if status != "D" and not (path.startswith("specs/") and path.endswith(".md"))]
    print("Changed specs and cases:", *cases, sep="\n- ")
    print("\nTests to look at next:")
    for case, tests in tests_by_case({"/".join(path.split("/")[:2]) for path in cases}, base, head).items():
        print(f"- {case}: {', '.join(tests) or 'no test'}")
    if others:
        print("A spec or case changes only on its own. Move these files to another pull request:", *others, sep="\n- ", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: check_case_changes.py <base> <head>")
    sys.exit(main(*sys.argv[1:]))
