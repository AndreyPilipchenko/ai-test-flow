"""Prints the risk tier of a change: the highest tier that matches any changed file.

Usage: python3 risk_tier.py <policy.json> <base> <head>
"""
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

EVIDENCE = {
    "T0": "Checks pass",
    "T1": "Checks and AI review",
    "T2": "T1, plus proof that affected tests can fail",
    "T3": "T2, plus a written risk and rollback note",
}


def matches(path: str, pattern: str) -> bool:
    """* stays inside one folder, ** crosses folders. Neither matches a name that starts with a dot."""
    if re.search(r"[?\[\]{}!()\\]|[^/]\*\*|\*\*[^/]", pattern):
        raise ValueError(f"This pattern is not supported: {pattern}")
    # shortcut: Python 3.13 has glob.translate, use it when the project leaves 3.12.
    name = r"(?!\.)[^/]+"
    regex = ""
    for part in re.split(r"(?<=/)", pattern):
        if part == "**/":
            regex += f"({name}/)*"
        elif part == "**":
            regex += f"{name}(/{name})*"
        else:
            regex += (r"(?!\.)" if part.startswith("*") else "") + re.escape(part).replace(r"\*", "[^/]*")
    return re.fullmatch(regex, path) is not None


def risk_tier(policy: dict[str, Any], paths: list[str]) -> tuple[str, list[tuple[str, str]]]:
    if not paths:
        raise ValueError("No changed files found")
    files = []
    for path in paths:
        tiers = [rule["tier"] for rule in policy["rules"] if any(matches(path, pattern) for pattern in rule["paths"])]
        files.append((path, max(tiers, default=policy["default"])))
    return max(tier for _, tier in files), files


def main(policy: str, base: str, head: str) -> int:
    # --no-renames lists the old and the new path, so moving a guarded file still counts.
    command = ["git", "diff", "--name-only", "--no-renames", "-z", f"{base}...{head}"]
    changed = subprocess.run(command, check=True, capture_output=True, encoding="utf-8").stdout
    tier, files = risk_tier(json.loads(Path(policy).read_text(encoding="utf-8")), [path for path in changed.split("\0") if path])
    print(f"Risk tier: {tier}\nEvidence needed before a person merges: {EVIDENCE[tier]}\n")
    for path, own in files:
        print(f"- {own} {json.dumps(path)}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("Usage: risk_tier.py <policy.json> <base> <head>")
    sys.exit(main(*sys.argv[1:]))
