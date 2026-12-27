"""Reads agents/config.toml, the one place for provider, model, thinking level and limits of all agents.

Standard library only: it also runs on the owner's computer without extra packages. Rules: docs/features/005-model-configuration/data-model.md
"""

import math
import re
import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

FILE = Path(__file__).with_name("config.toml")
AGENTS = ("root-cause", "test-writing")
DEFAULT = "default"
THINKING = {
    "anthropic": ("low", "medium", "high", "xhigh", "max"),
    "openai": ("none", "minimal", "low", "medium", "high", "xhigh", "max"),
}
# These report no cost, so the file needs a price.
WITHOUT_COST = ("openai",)
# The copy that each analysis gets next to its evidence.
COPY = "config.toml"
# Claude Code silently uses a lower level when a model does not know the named one. These know all five.
CLAUDE_WITH_LEVELS = re.compile(r"claude-(fable-\d|opus-(4-[7-9]|[5-9])|sonnet-[5-9]|haiku-5-5)(?!\d)")


def counted(number: int, word: str) -> str:
    return f"{number} {word}{'' if number == 1 else 's'}"


class Wrong(Exception):
    """The file cannot be used. The text names the place, and no value that could be a key."""


@dataclass(frozen=True)
class Price:
    """US dollars for 1 million tokens."""

    input: float
    output: float
    most_input: int
    most_output: int


@dataclass(frozen=True)
class Config:
    provider: str
    model: str
    thinking: str
    rounds: int
    minutes: float
    usd_per_analysis: float
    usd_per_run: float
    failures_without_question: int
    new_versions: int
    price: Price | None = None

    @property
    def cost_from(self) -> str:
        return "calculated" if self.provider in WITHOUT_COST else "reported"


def problem(value: object, kind: type) -> str | None:
    if kind is str:
        # It becomes an argument of a command, so it may not look like an option.
        return None if isinstance(value, str) and re.fullmatch(r"\w[\w.:/-]*", value, re.ASCII) else "must be a name without spaces"
    if kind is int:
        return None if type(value) is int and value >= 1 else "must be a whole number, at least 1"
    return None if type(value) in (int, float) and math.isfinite(value) and value > 0 else "must be a number above 0"


def check(place: str, values: object, kinds: dict[str, type], complete: bool = True) -> dict:
    if not isinstance(values, dict):
        raise Wrong(f"{place} must be a section")
    if unknown := sorted(values.keys() - kinds.keys()):
        raise Wrong(f"{place} has an unknown field: {', '.join(unknown)}")
    for name, kind in kinds.items():
        if name not in values:
            if complete:
                raise Wrong(f"{place} has no {name}")
        elif why := problem(values[name], kind):
            raise Wrong(f"{place} {name} {why}")
    return values


def load(agent: str, file: Path | None = None) -> Config:
    """The values of one agent. The whole file is checked, whichever agent asks."""
    try:
        content = tomllib.loads((file or FILE).read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise Wrong("The configuration file is missing") from error
    except tomllib.TOMLDecodeError as error:
        # Its text names only the line, never what stands there.
        line = re.search(r"at line \d+", str(error))
        raise Wrong(f"The configuration file is not valid TOML{', ' + line[0] if line else ''}") from None
    except (OSError, UnicodeDecodeError) as error:
        raise Wrong("The configuration file cannot be read") from error
    if unknown := sorted(content.keys() - {"shared", "prices", *AGENTS}):
        raise Wrong(f"Unknown section or field: {', '.join(unknown)}")

    kinds = {field.name: field.type for field in fields(Config) if field.name != "price"}
    shared = check("[shared]", content.get("shared", {}), kinds)
    prices = content.get("prices", {})
    if not isinstance(prices, dict):
        raise Wrong("[prices] must hold one section for each model")
    prices = {model: Price(**check(f'[prices."{model}"]', price, {field.name: field.type for field in fields(Price)})) for model, price in prices.items()}
    # Shared values first, so that a mistake there is not blamed on an agent.
    configs = {name: finish(f"[{name}]", {**shared, **own}, prices) for name, own in
               [("shared", {}), *((name, check(f"[{name}]", content.get(name, {}), kinds, complete=False)) for name in AGENTS)]}  # fmt: skip
    return configs[agent]


def finish(place: str, values: dict, prices: dict[str, Price]) -> Config:
    provider, model, thinking = values["provider"], values["model"], values["thinking"]
    if provider not in THINKING:
        raise Wrong(f"{place} provider must be one of: {', '.join(THINKING)}")
    if thinking not in (DEFAULT, *THINKING[provider]):
        raise Wrong(f"{place} thinking must be one of: {', '.join((DEFAULT, *THINKING[provider]))}")
    if provider == "anthropic" and thinking != DEFAULT and not CLAUDE_WITH_LEVELS.match(model):
        raise Wrong(f'{place} thinking must be "{DEFAULT}", because {model} is not known to have every level')
    if provider in WITHOUT_COST and model not in prices:
        raise Wrong(f'{place} model {model} needs a section [prices."{model}"], because {provider} reports no cost')
    return Config(**values, price=prices[model] if provider in WITHOUT_COST else None)
