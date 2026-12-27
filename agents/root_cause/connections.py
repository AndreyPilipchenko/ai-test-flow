"""The only file that knows how a provider is called: text in, data out, no tools.

Contract: docs/features/005-model-configuration/contracts/connection.md
"""

import json
import re
import subprocess
import tempfile
import threading
from dataclasses import dataclass

from settings import DEFAULT, Config


class Cancelled(Exception):
    """The run must end without a finding."""


@dataclass
class Reply:
    # None if the form is wrong.
    data: object
    model: str | None
    # None if it is not known.
    cost: float | None
    tokens: dict | None
    # Why the run must end, although the request may have cost money.
    failed: str | None = None


def is_model(name: object, wanted: str) -> bool:
    """Also a dated version, for example claude-opus-5-6-20261201."""
    return isinstance(name, str) and re.fullmatch(rf"{re.escape(wanted)}(-\d{{8}}|-\d{{4}}-\d{{2}}-\d{{2}})?", name) is not None


class Claude:
    """Claude Code, with the sign-in of the owner."""

    def __init__(self, config: Config, command: list[str] | None = None):
        self.config = config
        self.command = command or ["claude"]

    def arguments(self, instructions: str, schema: dict, budget: float) -> list[str]:
        return [
            *self.command, "-p", "--model", self.config.model, *([] if self.config.thinking == DEFAULT else ["--effort", self.config.thinking]),
            "--tools", "", "--strict-mcp-config", "--safe-mode", "--disable-slash-commands", "--no-session-persistence",
            "--system-prompt", instructions, "--json-schema", json.dumps(schema),
            "--max-budget-usd", f"{budget:.4f}", "--output-format", "stream-json", "--verbose",
        ]  # fmt: skip

    def send(self, instructions: str, request: str, schema: dict, seconds: float, budget: float) -> Reply:
        model, result = self._run(self.arguments(instructions, schema, budget), request, seconds)
        wrong_form = result.get("subtype") == "error_max_structured_output_retries"
        failed = None
        if not wrong_form and (result.get("is_error") or result.get("subtype") != "success"):
            failed = f"{result.get('subtype')} {str(result.get('result') or '')[:300]}"
        return Reply(None if wrong_form else result.get("structured_output"), model, result.get("total_cost_usd"), result.get("usage"), failed)

    def _run(self, arguments: list[str], request: str, seconds: float) -> tuple[str, dict]:
        # Files instead of pipes for input and errors, so that neither side can block the other.
        with tempfile.TemporaryFile() as stdin, tempfile.TemporaryFile() as stderr:
            stdin.write(request.encode())
            stdin.seek(0)
            try:
                process = subprocess.Popen(arguments, stdin=stdin, stdout=subprocess.PIPE, stderr=stderr)
            except OSError as error:
                raise Cancelled(f"The model command could not start: {error}") from error
            timed_out = threading.Event()
            timer = threading.Timer(seconds, lambda: (timed_out.set(), process.kill()))
            timer.start()
            try:
                result = self._read(process.stdout)
            finally:
                timer.cancel()
                process.kill()
                process.wait()
                process.stdout.close()
            if result is None and timed_out.is_set():
                raise Cancelled("The time limit is reached")
            if result is None:
                stderr.seek(0)
                raise Cancelled(f"The model gave no result: {stderr.read().decode(errors='replace')[-300:]}")
            return result

    def _read(self, lines) -> tuple[str, dict] | None:
        model = None
        for line in lines:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get("type") == "system" and event.get("subtype") == "init":
                offered = (event.get("tools"), event.get("mcp_servers"))
                if offered != (["StructuredOutput"], []) or not is_model(event.get("model"), self.config.model):
                    raise Cancelled(f"Expected {self.config.model} with only the answer format, but got {(*offered, event.get('model'))}")
                model = event["model"]
            elif event.get("type") in ("assistant", "result") and not model:
                raise Cancelled("The model started without saying which tools it has")
            elif event.get("type") == "result":
                return model, event
        return None


CONNECTIONS = {"anthropic": Claude}


def connect(config: Config):
    if config.provider not in CONNECTIONS:
        raise Cancelled(f"There is no connection to {config.provider} yet")
    return CONNECTIONS[config.provider](config)
