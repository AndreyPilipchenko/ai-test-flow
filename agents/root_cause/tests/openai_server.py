"""Stands in for OpenAI: refuses what its documentation forbids, and gives planned answers. Form: contracts/connection.md of spec 005."""

import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from root_cause.connections import LangChain

KEY = "sk-planted-4711-not-real"
USAGE = {"input_tokens": 1000, "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0}, "output_tokens": 200,
         "output_tokens_details": {"reasoning_tokens": 50}, "total_tokens": 1200}  # fmt: skip
FIELDS = {"model", "input", "reasoning", "max_output_tokens", "store", "prompt_cache_options", "stream", "text"}


def message(*content):
    return {"type": "message", "role": "assistant", "status": "completed", "content": list(content)}


def text(value):
    return {"type": "output_text", "text": value if isinstance(value, str) else json.dumps(value), "annotations": []}


def answered(value, **change):
    return {"object": "response", "status": "completed", "error": None, "incomplete_details": None, "model": "gpt-6.2-sol",
            "output": [{"type": "reasoning", "summary": []}, message(text(value))], "usage": USAGE, **change}  # fmt: skip


def schema_problems(schema, place="schema") -> list[str]:
    """OpenAI's rules for strict answers, in every part of the form."""
    if isinstance(schema, list):
        return [found for part in schema for found in schema_problems(part, place)]
    if not isinstance(schema, dict):
        return []
    found = []
    if schema.get("type") == "object" or "properties" in schema:
        if schema.get("additionalProperties") is not False:
            found.append(f"{place} allows other fields")
        if set(schema.get("required", [])) != set(schema.get("properties", {})):
            found.append(f"{place} has a field that is not required")
    if unknown := schema.keys() & {"allOf", "oneOf", "not", "if", "then", "else", "dependentRequired", "dependentSchemas", "patternProperties", "default"}:
        found.append(f"{place} uses {', '.join(sorted(unknown))}")
    for name, part in schema.items():
        # The names inside are fields of the answer, not words of the schema.
        inner = part.values() if name in ("properties", "$defs") and isinstance(part, dict) else [part]
        found += [problem for entry in inner for problem in schema_problems(entry, f"{place}.{name}")]
    return found


def problems(headers, body) -> list[str]:
    found = []
    if headers.get("Authorization") != f"Bearer {KEY}" or headers.get("Content-Type") != "application/json":
        found.append("wrong headers")
    if body.keys() - FIELDS:
        found.append("unknown fields")
    given = body.get("input")
    if not isinstance(given, list) or [(part.get("role"), bool(part.get("content"))) for part in given] != [("system", True), ("user", True)]:
        found.append("missing text")
    if not body.get("model") or body.get("stream"):
        found.append("no model, or a stream")
    if type(body.get("max_output_tokens")) is not int or not 16 <= body["max_output_tokens"] <= 128_000:
        found.append("wrong max_output_tokens")
    if body.get("store") is not False or body.get("prompt_cache_options") != {"mode": "explicit"}:
        found.append("stored or cached")
    if "reasoning" in body and body["reasoning"].get("effort") not in ("none", "minimal", "low", "medium", "high", "xhigh", "max"):
        found.append("wrong effort")
    form = body.get("text", {}).get("format", {})
    if (form.get("type"), form.get("name"), form.get("strict")) != ("json_schema", "answer", True) or form.get("schema", {}).get("type") != "object":
        found.append("wrong format")
    return found + schema_problems(form.get("schema"))


class OpenAIServer:
    """Each planned answer is a response, a status with a body and headers, or a function that writes by itself."""

    def __init__(self, *answers):
        self.answers, self.requests, self.problems = list(answers), [], []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.requests.append(body)
                outer.problems += problems(self.headers, body)
                answer = outer.answers.pop(0)
                if callable(answer):
                    return answer(self)
                status, content, headers = answer if isinstance(answer, tuple) else (200, answer, {})
                self.reply(status, content, headers)

            def reply(self, status, content, headers):
                data = content if isinstance(content, bytes) else json.dumps(content).encode()
                self.send_response(status)
                for name, value in {"Content-Length": str(len(data)), **headers}.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *arguments):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address = f"http://127.0.0.1:{self.server.server_port}/v1"
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    @contextmanager
    def used(self):
        """Runs inside get this server instead of the site of the provider."""
        with mock.patch.object(LangChain, "more", {"base_url": self.address}), mock.patch.dict("os.environ", MODEL_API_KEY=KEY):
            yield

    def close(self):
        self.server.shutdown()
        self.server.server_close()
