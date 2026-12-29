"""The only file that knows how a provider is called: text in, data out, no tools. Only the test case agent may read in one folder.

Contract: docs/features/005-model-configuration/contracts/connection.md
"""

import inspect
import json
import os
import queue
import re
import subprocess
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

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

    ANSWER = "StructuredOutput"
    READING = ("Read", "Glob", "Grep")

    def __init__(self, config: Config, command: list[str] | None = None, folder: Path | None = None):
        self.config = config
        self.command = command or ["claude"]
        # The only place where the model may read. Without it, the model has no tools.
        self.folder = folder

    def arguments(self, instructions: str, schema: dict, budget: float) -> list[str]:
        return [
            *self.command, "-p", "--model", self.config.model, *([] if self.config.thinking == DEFAULT else ["--effort", self.config.thinking]),
            # Never add --allowedTools: it would allow reading everywhere, also of the sign-in. See test_cases/check_reading.py.
            "--tools", ",".join(self.READING if self.folder else ()), "--permission-mode", "dontAsk", "--strict-mcp-config", "--safe-mode", "--disable-slash-commands", "--no-session-persistence",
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
                process = subprocess.Popen(arguments, stdin=stdin, stdout=subprocess.PIPE, stderr=stderr, cwd=self.folder)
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
                offered = (sorted(event.get("tools") or []), event.get("mcp_servers"))
                expected = sorted([self.ANSWER, *(self.READING if self.folder else ())])
                if offered != (expected, []) or not is_model(event.get("model"), self.config.model):
                    raise Cancelled(f"Expected {self.config.model} with only {', '.join(expected)}, but got {(*offered, event.get('model'))}")
                model = event["model"]
            elif event.get("type") in ("assistant", "result") and not model:
                raise Cancelled("The model started without saying which tools it has")
            elif event.get("type") == "result":
                return model, event
        return None


class LangChain:
    """Every other provider, with a key. Tested only against a stand-in, see research.md of spec 005."""

    # What different providers call a normal end.
    ENDS = {"completed", "stop", "end_turn"}
    PARTS = {"text", "reasoning", "thinking", "redacted_thinking"}
    # What LangChain adds around the text: names of fields and instructions for the form.
    EXTRA_BYTES = 2_000
    # Only tests use it, for the address of the stand-in.
    more: dict = {}

    def __init__(self, config: Config, key: str | None = None):
        self.config = config
        self.key = key or os.environ.get("MODEL_API_KEY", "")

    def send(self, instructions: str, request: str, schema: dict, seconds: float, budget: float) -> Reply:
        price = self.config.price
        # A token has at least one byte, so the request cannot have more tokens than this.
        most = len(json.dumps([instructions, request, schema], ensure_ascii=False).encode()) + self.EXTRA_BYTES
        if most > price.most_input:
            raise Cancelled("The request is too long for the price in the configuration file")
        size = min(price.most_output, int((budget - most * price.input / 1e6) / price.output * 1e6))
        # Providers refuse a smaller size.
        if size < 16:
            raise Cancelled("The cost limit is reached")
        # The time limit of the libraries counts only the wait for the next byte.
        done = queue.Queue()
        threading.Thread(target=lambda: done.put(self.ask(instructions, request, schema, seconds, size)), daemon=True).start()
        try:
            answer = done.get(timeout=seconds)
        except queue.Empty:
            raise Cancelled("The time limit is reached") from None
        if isinstance(answer, str):
            raise Cancelled(answer)
        return self.read(answer)

    def ask(self, instructions: str, request: str, schema: dict, seconds: float, size: int) -> dict | str:
        """The answer, or as text why there is none. Never the text of an error, because it can hold the key."""
        config = self.config
        try:
            # Not at the top: the sign-in of Claude does not need it, and it loads slowly.
            from langchain import chat_models

            thinking = {} if config.thinking == DEFAULT else {"reasoning_effort": config.thinking}
            model = chat_models.init_chat_model(config.model, model_provider=config.provider, api_key=self.key, max_tokens=size, timeout=seconds + 5,
                                                max_retries=0, **thinking, **config.connection.options, **self.more)  # fmt: skip
            # Where a provider can promise the exact form, ask for it.
            strict = {"strict": True} if "strict" in inspect.signature(model.with_structured_output).parameters else {}
            form = model.with_structured_output({**schema, "title": "answer"}, method="json_schema", include_raw=True, **strict)
            return form.invoke([("system", instructions), ("human", request)])
        except ImportError:
            return f"The LangChain package for {config.provider} is not installed"
        except Exception as error:
            status = getattr(error, "status_code", None)
            return f"{config.provider} gave no answer: {type(error).__name__}{f', status {status}' if type(status) is int else ''}"

    def read(self, answer: dict) -> Reply:
        raw = answer["raw"]
        if self.key and self.key in repr(raw):
            raise Cancelled("The answer holds the key, so it was not kept")
        about = raw.response_metadata
        name = about.get("model_name") or about.get("model")
        model = name if is_model(name, self.config.model) else None
        cost, tokens = self.cost(raw.usage_metadata)
        return Reply(answer["parsed"], model, cost, tokens, self.failed(raw) or (None if model else "another model answered"))

    def failed(self, raw) -> str | None:
        ends = [str(raw.response_metadata[name]).lower() for name in ("status", "finish_reason", "stop_reason") if raw.response_metadata.get(name)]
        if not ends or not self.ENDS.issuperset(ends):
            return f"it did not end normally, {', '.join(end if re.fullmatch(r'[a-z_]{1,60}', end) else 'unknown' for end in ends) or 'unknown'}"
        if raw.tool_calls or raw.invalid_tool_calls:
            return "the model tried to use a tool"
        parts = {str(part.get("type")) for part in raw.content if isinstance(part, dict)} if isinstance(raw.content, list) else set()
        if raw.additional_kwargs.get("refusal"):
            parts.add("refusal")
        if other := sorted(parts - self.PARTS):
            return f"the answer holds something else than text: {', '.join(part if re.fullmatch(r'[a-z_]{1,60}', part) else 'unknown' for part in other)}"
        return None

    def cost(self, usage: dict | None) -> tuple[float | None, dict | None]:
        """Calculated from the prices of the file, or None if a number is missing or has another price."""
        if not usage:
            return None, None
        sent, answered, total = usage["input_tokens"], usage["output_tokens"], usage["total_tokens"]
        details = {name: number for name, number in (usage.get("input_token_details") or {}).items() if number}
        cached = details.pop("cache_read", 0)
        price = self.config.price
        # What is left in the details, for example tokens written to a cache, can have another price.
        if details or min(sent, answered) < 0 or total > sent + answered or cached > sent or sent > price.most_input:
            return None, None
        # With the names that the records have used from the start.
        tokens = {"input_tokens": sent - cached, "cache_read_input_tokens": cached, "cache_creation_input_tokens": 0, "output_tokens": answered}
        return (sent * price.input + answered * price.output) / 1e6, tokens


def connect(config: Config):
    return LangChain(config) if config.connection else Claude(config)
