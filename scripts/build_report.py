"""Builds the readable report of a run from masked data only. It never decides pass or fail.

The raw data is always deleted; any problem means no report. The known secrets come from .env in this folder and from the environment.
Usage: python3 scripts/build_report.py <raw results> <outcomes.json> <report folder>
"""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from masking import Masking

MARK = "[REDACTED]"
ALLURE = Path(__file__).parents[1] / "ai-test-flow-tests" / "node_modules" / "allure" / "cli.js"
SETTINGS = Path(__file__).with_name("allure.json")
ALLOWED = {"passed": ["passed"], "blocked": ["skipped", "failed", "broken"]}
ANALYTICS = re.compile(
    r'<script async src="https://www\.googletagmanager\.com/[^"]*"></script>\s*<script>(?:(?!</script>).)*gtag\((?:(?!</script>).)*</script>', re.DOTALL)


def hide_typed(text: str) -> str:
    # A step like 'Fill "text"' does not say which field it was, so every typed value goes.
    return re.sub(r'\A(Fill|Type) ".*"', rf'\1 "{MARK}"', text, flags=re.DOTALL)


def texts_in(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from texts_in(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from texts_in(item)


def masked_value(value: Any, clean: dict[str, str], secret: dict[str, bool]) -> Any:
    if isinstance(value, str):
        return hide_typed(clean[value])
    if isinstance(value, list):
        return [masked_value(item, clean, secret) for item in value]
    if not isinstance(value, dict):
        return value
    # Allure keeps { name, value } pairs, which masking by field name does not see.
    pair = isinstance(value.get("name"), str) and secret[value["name"]]
    return {clean[key]: MARK if secret[key] or (pair and key == "value") else masked_value(item, clean, secret) for key, item in value.items()}


def no_number(name: str) -> None:
    raise ValueError(f"{name} is not valid JSON")


def read_raw(name: str, content: bytes) -> tuple[bool, Any]:
    """Whether the file is JSON, and its value or text."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = "\0"
    if "\0" in text:
        # Not the error of the decoder, because it shows a part of the content.
        raise ValueError(f"{name} is not text and cannot be masked")
    try:
        return True, json.loads(text, parse_constant=no_number)
    except ValueError:
        if name.endswith(("-result.json", "-container.json")):
            raise ValueError(f"{name} is not valid JSON") from None
        return False, text


def mask_files(files: dict[str, bytes], masking: Masking) -> dict[str, str]:
    values = {name: read_raw(name, content) for name, content in files.items()}
    # One question for all texts, because each one starts a program.
    texts = list(dict.fromkeys(text for _, value in values.values() for text in texts_in(value)))
    clean = dict(zip(texts, masking.redact(texts), strict=True))
    secret = dict(zip(texts, masking.secret_names(texts), strict=True))
    masked = {}
    for name, (is_json, value) in values.items():
        safe = masked_value(value, clean, secret)
        masked[name] = json.dumps(safe, indent=2, ensure_ascii=False) if is_json else safe
    for name, leaks in zip(masked, masking.contains_secret(masked.values()), strict=True):
        if leaks:
            raise ValueError(f"{name} still contains a known secret")
    return masked


def same_results(results: list[dict[str, Any]], tests: list[dict[str, Any]], masking: Masking) -> bool:
    """Each recorded test needs exactly one result, so a test that was retried is refused too."""
    left = list(results)
    for test, title in zip(tests, masking.redact(test["title"] for test in tests), strict=True):
        for result in left:
            tags = [str(label.get("value")) for label in result.get("labels") or [] if label.get("name") == "tag"]
            case = next((tag for tag in tags if re.fullmatch(r"TC-[0-9]+", tag)), None)
            allowed = ALLOWED.get(test["outcome"], ["failed", "broken"])
            if case == test["id"] and result.get("name") == hide_typed(title) and result.get("status") in allowed:
                left.remove(result)
                break
        else:
            return False
    return not left


def generate(results: Path, output: Path, name: str) -> str:
    # No environment values with secrets are passed on, and the output is not printed.
    env = {key: os.environ[key] for key in ("PATH", "SYSTEMROOT", "HOME", "USERPROFILE", "TEMP", "TMP") if key in os.environ}
    command = ["node", ALLURE, "generate", results.resolve(), "--config", SETTINGS, "--output", output.resolve(), "--report-name", name]
    status = subprocess.run(command, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
    file = output / "index.html"
    if status or not file.exists():
        raise ValueError(f"Allure could not build the report (exit {status})")
    return file.read_bytes().decode()


def remove_analytics(html: str) -> str:
    """Allure adds Google Analytics to every report, without a setting to switch it off."""
    clean, count = ANALYTICS.subn("", html)
    if count != 1 or "googletagmanager" in clean:
        raise ValueError("Allure's analytics block was not found exactly once")
    return clean


def decode(block: str) -> str:
    """Reads a block even if its end is missing."""
    block = block.rstrip("=")
    whole = block[: len(block) - (len(block) % 4 == 1)]
    return base64.b64decode(whole + "=" * (-len(whole) % 4)).decode(errors="replace")


def find_secret(html: str, masking: Masking) -> bool:
    """Searches the text and every encoded block in it; a plain search finds nothing in such a report."""
    return any(masking.contains_secret([html, *(decode(block) for block in re.findall(r"[A-Za-z0-9+/]{16,}={0,2}", html))]))


def build_report(raw: Path, outcomes_file: Path, report: Path, masking: Masking) -> None:
    try:
        with tempfile.TemporaryDirectory(prefix="masked-") as folder:
            work = Path(folder)
            paths = sorted(raw.iterdir()) if raw.exists() else []
            if not any(path.name.endswith("-result.json") for path in paths):
                raise ValueError("No raw results")
            if report.exists():
                raise ValueError(f"{report} already exists")
            outcomes = json.loads(outcomes_file.read_bytes())
            masked = mask_files({path.name: path.read_bytes() for path in paths}, masking)
            results = [json.loads(text) for name, text in masked.items() if name.endswith("-result.json")]
            if not same_results(results, outcomes["tests"], masking):
                raise ValueError("The results differ from the recorded outcomes")

            (work / "results").mkdir()
            for name, text in masked.items():
                (work / "results" / name).write_bytes(text.encode())
            html = remove_analytics(generate(work / "results", work / "report", f"Chatwoot {outcomes.get('version') or 'unknown version'}"))
            if find_secret(html, masking):
                raise ValueError("The finished report still contains a known secret")
            report.mkdir(parents=True)
            (report / "index.html").write_bytes(html.encode())
    finally:
        if raw.exists():
            shutil.rmtree(raw)


def main(raw: str, outcomes: str, report: str) -> int:
    try:
        build_report(Path(raw), Path(outcomes), Path(report), Masking(os.environ, Path(".env")))
    except Exception as error:
        print(f"No report: {error}", file=sys.stderr)
        return 1
    print(f"Wrote the masked report to {report}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("Usage: build_report.py <raw results> <outcomes.json> <report folder>")
    sys.exit(main(*sys.argv[1:]))
