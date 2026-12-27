"""Starts the test writing agent in its container, with provider, model and thinking level of config.toml. See agent/README.md."""

import subprocess
import sys
from pathlib import Path

import settings

COMPOSE = Path(__file__).resolve().parents[1] / "agent" / "compose.yaml"


def main() -> int:
    try:
        config = settings.load("test-writing")
        if config.provider != settings.CLAUDE_CODE:
            raise settings.Wrong(f"The test writing agent works only with {settings.CLAUDE_CODE}, not with {config.provider}")
    except settings.Wrong as reason:
        print(f"Refused: {reason}")
        return 2
    thinking = [] if config.thinking == settings.DEFAULT else ["--effort", config.thinking]
    return subprocess.run(["docker", "compose", "-f", str(COMPOSE), "exec", "agent", "claude", "--model", config.model, *thinking]).returncode


if __name__ == "__main__":
    sys.exit(main())
