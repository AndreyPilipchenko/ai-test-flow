"""Starts the root cause agent on the evidence of one failed test. See agents/README.md.

Runs on the owner's computer with any Python from 3.12 on, without extra packages.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "agents"))
import settings  # noqa: E402
from root_cause import readable  # noqa: E402
from root_cause.evidence import RUN_FILES, SPEC_FILES, Evidence, Refused  # noqa: E402

AGENT = "root-cause"
# Claude Code and its sign-in.
CLAUDE_SITES = ("api.anthropic.com", "claude.ai", "platform.claude.com")
# On top of the agent's own limit, which normally ends the run first.
EXTRA_SECONDS = 2 * 60


def copy_run(source: Path, target: Path) -> None:
    """Takes only the files that are evidence, not the HTML report next to them."""
    if not (source / "run.json").is_file():
        raise Refused(f"{source} has no run.json, so it is not the evidence of a run")
    (target / "logs").mkdir(parents=True)
    for name in RUN_FILES:
        if (source / name).is_file():
            shutil.copyfile(source / name, target / name)
    for log in sorted((source / "logs").glob("*.log")):
        shutil.copyfile(log, target / "logs" / log.name)


def add_spec(evidence: Path, case: str, target: Path | None = None) -> None:
    """The approved spec and case as they were when the test ran."""
    target = target or evidence
    commit = str(json.loads((evidence / "run.json").read_text(encoding="utf-8")).get("testsCommit"))
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise Refused("run.json does not name the commit of the tests")

    def git(*arguments: str) -> str:
        done = subprocess.run(["git", "-C", str(ROOT / "ai-test-flow-tests"), *arguments], capture_output=True, encoding="utf-8")
        if done.returncode:
            raise Refused(f"The tests of commit {commit[:7]} cannot be read. Fetch ai-test-flow-tests first")
        return done.stdout

    for table in git("ls-tree", "-r", "--name-only", commit, "--", "specs").splitlines():
        if table.endswith("/test-cases.md"):
            text = git("show", f"{commit}:{table}")
            if re.search(rf"^\|\s*{case}\s*\|", text, re.MULTILINE):
                spec = git("show", f"{commit}:{table.removesuffix('test-cases.md')}spec.md")
                for name, content in zip(SPEC_FILES, (spec, text), strict=True):
                    (target / name).write_text(content, encoding="utf-8", newline="\n")
                return
    raise Refused(f"{case} has no approved test case at commit {commit[:7]}")


def read_key(name: str) -> str:
    """Only this value, so that no other key from .env gets near the agent."""
    file = ROOT / ".env"
    found = re.search(rf"^{name}=[\"']?([^\s\"']+)", file.read_text(encoding="utf-8") if file.is_file() else "", re.MULTILINE)
    return found[1] if found else ""


def load_config(file: Path | None = None, agent: str = AGENT) -> settings.Config:
    config = settings.load(agent, file)
    if config.connection and not read_key(config.connection.env):
        raise settings.Wrong(f"Set {config.connection.env} in .env, because the configuration file names {config.provider}")
    return config


def take_config(evidence: Path, agent: str = AGENT) -> settings.Config:
    """Puts a copy of the configuration file next to the evidence and checks it. The agent reads only this copy."""
    target = evidence / settings.COPY
    try:
        if settings.FILE.is_file():
            shutil.copyfile(settings.FILE, target)
        return load_config(target, agent)
    except settings.Wrong as error:
        raise Refused(str(error)) from error


def check_secrets(evidence: Path) -> None:
    command = ["node", f"--env-file={ROOT / '.env'}", str(ROOT / "scripts" / "check-evidence.ts"), str(evidence)]
    if subprocess.run(command).returncode:
        raise Refused("The check for secrets failed. Nothing was sent to the model")


def new_folder(inside: str = "") -> Path:
    runs = ROOT / "agent-runs" / inside
    runs.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=f"{datetime.now(UTC):%Y%m%d-%H%M%S}-", dir=runs))


def run_container(evidence: Path, output: Path, arguments: list[str], module: str = "root_cause.graph", analyses: int = 1, agent: str = AGENT) -> None:
    config = settings.load(agent, evidence / settings.COPY)
    seconds = analyses * (config.minutes * 60 + EXTRA_SECONDS)
    # A project of its own, so that runs at the same time do not stop each other.
    files = [ROOT / "agents" / name for name in ("compose.yaml", "compose.key.yaml" if config.connection else "compose.claude-code.yaml")]
    compose = ["docker", "compose", "-p", f"{agent}-{output.parent.name.lower()}", *(text for file in files for text in ("-f", str(file)))]
    # The proxy lets the agent reach only these.
    sites = output.parent / "sites.txt"
    sites.write_text("\n".join([config.connection.site] if config.connection else CLAUDE_SITES) + "\n", encoding="utf-8", newline="\n")
    environment = {name: value for name, value in os.environ.items() if not name.endswith("_API_KEY")}
    environment |= {"EVIDENCE": evidence.as_posix(), "OUTPUT": output.as_posix(), "SITES": sites.as_posix()}
    if config.connection:
        environment["MODEL_API_KEY"] = read_key(config.connection.env)
    try:
        subprocess.run([*compose, "build", "--quiet", "agent"], env=environment, check=True)
        command = [*compose, "run", "--rm", "-T", "agent", "python", "-m", module, *arguments]
        subprocess.run(command, env=environment, timeout=seconds)
    finally:
        subprocess.run([*compose, "down", "--timeout", "2"], env=environment, capture_output=True)


def check_finding(folder: Path) -> bool:
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check_finding.py"), str(folder)]).returncode == 0


def start(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Explains why one test did not pass, and writes a draft finding.")
    parser.add_argument("--case", required=True, help="for example TC-001")
    parser.add_argument("--finding", required=True, help="new finding, for example F-001")
    parser.add_argument("--run", required=True, type=Path, help="folder with the evidence of the failed run")
    parser.add_argument("--second", type=Path, help="folder with the evidence of a second run")
    parser.add_argument("--plain", action="store_true", help="one plain request for comparison; writes no draft")
    options = parser.parse_args(arguments)

    findings = ROOT / "findings" / options.finding
    if not re.fullmatch(r"TC-\d+", options.case) or not re.fullmatch(r"F-\d+", options.finding):
        raise Refused("Use names like TC-001 and F-001")
    if findings.exists() and not options.plain:
        raise Refused(f"{options.finding} exists already")

    folder = new_folder()
    evidence, output = folder / "evidence", folder / "output"
    try:
        copy_run(options.run, evidence)
        if options.second:
            copy_run(options.second, evidence / "second")
        Evidence(evidence, options.case)
        add_spec(evidence, options.case)
        take_config(evidence)
        check_secrets(evidence)
    except BaseException:
        # Refused evidence may hold a secret, so no copy of it stays here.
        shutil.rmtree(folder)
        raise

    output.mkdir()
    reason = "The container gave no result"
    try:
        run_container(evidence, output, ["--case", options.case, "--finding", options.finding, *(["--plain"] if options.plain else [])])
    except KeyboardInterrupt:
        reason = "Stopped by the owner"
    except subprocess.TimeoutExpired:
        reason = "The time limit is reached"
    except (subprocess.CalledProcessError, OSError) as error:
        reason = f"The container did not start: {error}"
    if not (output / "result.json").is_file():
        with (output / "run.jsonl").open("a", encoding="utf-8") as record:
            record.write(json.dumps({"step": "end", "result": "cancelled", "reason": reason}) + "\n")
        print(f"Cancelled: {reason}. Record: {output}")
        return 1

    result = json.loads((output / "result.json").read_text(encoding="utf-8"))
    ai = result["ai"]
    print(f"Result: {result['result']}, {ai['calls']} calls, {ai['durationSeconds']} s, ${ai['costUsd']:.2f}. Record: {output}")
    if result["result"] in ("cancelled", "refused"):
        print(f"Reason: {result['reason']}")
        return 1 if result["result"] == "cancelled" else 2
    for cause in result["causes"]:
        print(f"- {cause['route']} ({cause.get('confidence', 'not checked')}): {cause['summary']}")
    if options.plain:
        return 0

    draft = output / "draft"
    shutil.copytree(evidence, draft / "evidence", ignore=shutil.ignore_patterns(settings.COPY))
    readable.write(draft)
    if not check_finding(draft):
        print(f"The draft did not pass the finding check, so it was not added to findings. It is in {draft}")
        return 1
    shutil.copytree(draft, findings)
    print(f"Draft: {findings / 'finding.md'}. Review it; nothing was committed.")
    if any(cause["route"] == "product-defect" for cause in result["causes"]):
        print("If this could be a new, non-public vulnerability: do not commit it. Review and report it privately.")
    return 0


def main(arguments: list[str]) -> int:
    try:
        return start(arguments)
    except Refused as reason:
        print(f"Refused: {reason}")
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
