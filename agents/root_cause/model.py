"""The only file that knows how the AI model is called: text in, checked data out, no tools."""

import json
import subprocess
import tempfile
import threading
import time

from pydantic import BaseModel, ValidationError

MODEL = "claude-opus-5-6"


class Cancelled(Exception):
    """The run must end without a finding."""


class WrongAnswer(Exception):
    """The answer has the wrong form. It uses up a round."""


class Model:
    def __init__(self, budget_usd: float, seconds: float, command: list[str] | None = None):
        self.command = command or ["claude"]
        self.budget = budget_usd
        self.seconds = seconds
        self.deadline = time.monotonic() + seconds
        self.calls: list[dict] = []

    @property
    def spent(self) -> float:
        return sum(call["costUsd"] or 0 for call in self.calls)

    def arguments(self, instructions: str, answer: type[BaseModel]) -> list[str]:
        return [
            *self.command, "-p", "--model", MODEL,
            "--tools", "", "--strict-mcp-config", "--safe-mode", "--disable-slash-commands", "--no-session-persistence",
            "--system-prompt", instructions, "--json-schema", json.dumps(answer.model_json_schema()),
            "--max-budget-usd", f"{self.budget - self.spent:.4f}", "--output-format", "stream-json", "--verbose",
        ]  # fmt: skip

    def ask[T: BaseModel](self, instructions: str, request: str, answer: type[T]) -> T:
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise Cancelled("The time limit is reached")
        # The command checks its limit only after an answer, so a call that probably won't fit is not started.
        expected = max((call["costUsd"] or 0 for call in self.calls), default=0)
        if self.budget - self.spent < max(expected, 0.01):
            raise Cancelled("The cost limit is reached")
        # The cost stays None when a call is ended before it reports one.
        call = {"seconds": 0.0, "costUsd": None, "tokens": None}
        self.calls.append(call)
        started = time.monotonic()
        try:
            result = self._run(self.arguments(instructions, answer), request, left)
        finally:
            call["seconds"] = round(time.monotonic() - started, 1)
        call["costUsd"] = result.get("total_cost_usd")
        call["tokens"] = result.get("usage")

        if result.get("subtype") == "error_max_structured_output_retries":
            raise WrongAnswer("The answer did not have the required format")
        if result.get("is_error") or result.get("subtype") != "success":
            raise Cancelled(f"The model call failed: {result.get('subtype')} {str(result.get('result') or '')[:300]}")
        try:
            return answer.model_validate(result.get("structured_output"))
        except ValidationError as error:
            raise WrongAnswer(f"The answer did not have the required format: {error}") from error

    def _run(self, arguments: list[str], request: str, seconds: float) -> dict:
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

    @staticmethod
    def _read(lines) -> dict | None:
        offer_seen = False
        for line in lines:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get("type") == "system" and event.get("subtype") == "init":
                offered = (event.get("tools"), event.get("mcp_servers"), event.get("model"))
                if offered != (["StructuredOutput"], [], MODEL):
                    raise Cancelled(f"Expected {MODEL} with only the answer format, but got {offered}")
                offer_seen = True
            elif event.get("type") in ("assistant", "result") and not offer_seen:
                raise Cancelled("The model started without saying which tools it has")
            elif event.get("type") == "result":
                return event
        return None
