"""Builds the only folder that may leave a test run: redacted outcomes, case statuses, versions and container logs.

The known secrets come from .env in this folder and from the environment.
Usage: python3 scripts/collect_evidence.py <output folder> <container name prefix>
"""
import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from masking import Masking
from traceability import case_status


def write_evidence(folder: Path, files: dict[str, str], masking: Masking) -> None:
    if folder.exists():
        raise ValueError(f"{folder} already exists; use a new folder for each run")
    clean = masking.redact(files.values())
    # Check every file before writing any, so a leak leaves nothing behind.
    for name, leaks in zip(files, masking.contains_secret(clean), strict=True):
        if leaks:
            raise ValueError(f"{name} still contains a known secret; no evidence written")
    for name, text in zip(files, clean, strict=True):
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(text.encode())


def commits(root: Path) -> dict[str, str]:
    def git(folder: Path, what: str) -> str:
        return subprocess.run(["git", "-C", str(folder), "rev-parse", what], check=True, capture_output=True, encoding="utf-8").stdout.strip()

    tests = root / "ai-test-flow-tests"
    # In an empty folder Git answers for the main repository, which would name the wrong tests.
    if git(tests, "--show-prefix"):
        raise ValueError("The tests are missing; clone ai-test-flow-tests into this folder")
    return {"commit": git(root, "HEAD"), "testsCommit": git(tests, "HEAD")}


def case_list(root: Path, outcomes: dict[str, Any]) -> list[dict[str, str]]:
    """Closing a bug needs to know whether its test matched the approved case in this run."""
    return [{"id": case, "status": own.status, "fingerprint": own.fingerprint} for case, own in case_status(root, outcomes).items()]


def docker(*arguments: str) -> bytes:
    done = subprocess.run(["docker", *arguments], capture_output=True)
    if arguments[0] == "logs":
        # Programs write their logs to both outputs. The logs of a broken container may be missing.
        return done.stdout + done.stderr
    done.check_returncode()
    return done.stdout


def as_time(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def as_json(value: Any) -> str:
    return f"{json.dumps(value, indent=2, ensure_ascii=False)}\n"


def main(folder: str, prefix: str) -> int:
    files: dict[str, str] = {}
    # A crashed run may have no outcomes; the logs then matter most.
    source = Path("test-results/outcomes.json")
    part = ["--tail", "500"]
    if source.exists():
        files["outcomes.json"] = source.read_bytes().decode(errors="replace")
        outcomes = json.loads(files["outcomes.json"])
        files["cases.json"] = as_json(case_list(Path.cwd(), outcomes))
        # The whole run plus a minute, so that no failure falls outside the logs.
        part = ["--since", as_time(datetime.fromisoformat(outcomes["startedAt"]) - timedelta(minutes=1))]
    else:
        print(f"{source.as_posix()} is missing; collecting logs only", file=sys.stderr)

    listed = docker("ps", "--all", "--filter", f"name=^{prefix}", "--format", "{{.Names}}\t{{.Image}}\t{{.Status}}").decode()
    containers = [dict(zip(("name", "image", "status"), line.split("\t"), strict=True)) for line in listed.splitlines() if line]
    for container in containers:
        name = container["name"]
        files[f"logs/{name}.log"] = docker("logs", "--timestamps", *part, name).decode(errors="replace")
    run = {"githubRun": os.environ.get("GITHUB_RUN_ID"), "collectedAt": as_time(datetime.now(UTC)), "containers": containers}
    files["run.json"] = as_json({**commits(Path.cwd()), **run})
    write_evidence(Path(folder), files, Masking(os.environ, Path(".env")))
    print(f"Wrote {len(files)} redacted files to {folder}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: collect_evidence.py <output folder> <container name prefix>")
    sys.exit(main(*sys.argv[1:]))
