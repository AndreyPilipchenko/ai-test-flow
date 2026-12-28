"""Removes secrets from text with the rules in src/core/redact.ts, which Playwright's reporter uses too."""
import json
import os
import subprocess
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Masking:
    """The known secrets are the values in env, and in env_file if there is one."""

    env: Mapping[str, str]
    env_file: Path | None = None

    def redact(self, texts: Iterable[str]) -> list[str]:
        return self._ask("redact", texts)

    def contains_secret(self, texts: Iterable[str]) -> list[bool]:
        """Independent last check. It also finds a secret that is split over lines."""
        return self._ask("contains", texts)

    def secret_names(self, names: Iterable[str]) -> list[bool]:
        """Whether a value with this name is removed, for data that keeps names and values apart."""
        return self._ask("names", names)

    def _ask(self, job: str, texts: Iterable[str]) -> list[Any]:
        texts = list(texts)
        needed = {name: os.environ[name] for name in ("PATH", "SYSTEMROOT") if name in os.environ}
        file = [f"--env-file={self.env_file}"] if self.env_file else []
        command = ["node", *file, str(Path(__file__).with_name("masking.ts"))]
        done = subprocess.run(command, input=json.dumps({"job": job, "texts": texts}).encode(), capture_output=True, env={**needed, **self.env})
        # Without the answer nothing may be written. The error of Node is left out, because it may show a value.
        if done.returncode:
            raise RuntimeError("The masking of secrets could not run")
        answers = json.loads(done.stdout)
        if len(answers) != len(texts):
            raise RuntimeError("The masking of secrets gave an incomplete answer")
        return answers
