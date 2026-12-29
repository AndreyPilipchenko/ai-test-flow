"""Reads agents/config.toml, the one place for provider, model, thinking level and limits of all agents.

Standard library only: it also runs on the owner's computer without extra packages. Rules: docs/features/005-model-configuration/data-model.md
"""

import math
import re
import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

FILE = Path(__file__).with_name("config.toml")
DEFAULT = "default"
# Uses the Claude sign-in. Every other provider is an entry in the file, called through LangChain with a key.
CLAUDE_CODE = "claude-code"
THINKING = ("low", "medium", "high", "xhigh", "max")
# Options that would change what the agent sets itself, or hide such a change inside.
OURS = re.compile(r"key|token|secret|url|base|endpoint|proxy|proxies|client|header|timeout|retr|callback|model|provider|think|reason|effort|tool|function|kwargs|extra", re.IGNORECASE)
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
class Provider:
    # The only site that a run can reach.
    site: str
    # The name of its key in .env.
    env: str
    # Handed to LangChain unchanged.
    options: dict


@dataclass(frozen=True)
class Config:
    provider: str
    model: str
    thinking: str
    # Both only for providers besides claude-code.
    price: Price | None
    connection: Provider | None

    @property
    def cost_from(self) -> str:
        return "calculated" if self.connection else "reported"


@dataclass(frozen=True)
class LimitedConfig(Config):
    """Of an agent that works without a person."""

    rounds: int
    minutes: float
    usd_per_analysis: float
    usd_per_run: float
    failures_without_question: int
    new_versions: int


@dataclass(frozen=True)
class KnowledgeConfig(Config):
    """Of the agent that answers questions."""

    rounds: int
    minutes: float
    usd_per_question: float
    usd_per_day: float
    # How many passages the model gets.
    passages: int


@dataclass(frozen=True)
class ReviewConfig(Config):
    """Of the agent that reviews the draft of a Chatwoot spec."""

    rounds: int
    minutes: float
    # A step finds the points, or suggests the wording.
    usd_per_step: float
    # How many passages the model gets.
    passages: int


@dataclass(frozen=True)
class CasesConfig(Config):
    """Of the agent that writes test cases."""

    rounds: int
    minutes: float
    # With the reviews.
    usd_per_draft: float
    # For one change that the owner asks for, with its review.
    minutes_per_change: float
    usd_per_change: float
    # How many passages the model gets.
    passages: int


# Each agent has its own section in the file, with every field of its form.
AGENTS = {"root-cause": LimitedConfig, "test-writing": Config, "knowledge": KnowledgeConfig, "requirement-review": ReviewConfig, "test-cases": CasesConfig}


def problem(value: object, kind: type) -> str | None:
    if kind is str:
        # It becomes an argument of a command, so it may not look like an option.
        return None if isinstance(value, str) and re.fullmatch(r"\w[\w.:/-]*", value, re.ASCII) else "must be a name without spaces"
    if kind is int:
        return None if type(value) is int and value >= 1 else "must be a whole number, at least 1"
    return None if type(value) in (int, float) and math.isfinite(value) and value > 0 else "must be a number above 0"


def check(place: str, values: object, form: type) -> dict:
    if not isinstance(values, dict):
        raise Wrong(f"{place} must be a section")
    kinds = {field.name: field.type for field in fields(form) if field.name not in ("price", "connection", "options")}
    if unknown := sorted(values.keys() - kinds.keys()):
        raise Wrong(f"{place} has an unknown field: {', '.join(unknown)}")
    for name, kind in kinds.items():
        if name not in values:
            raise Wrong(f"{place} has no {name}")
        if why := problem(values[name], kind):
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
    if unknown := sorted(content.keys() - {"prices", "providers", *AGENTS}):
        raise Wrong(f"Unknown section or field: {', '.join(unknown)}")

    prices, providers = content.get("prices", {}), content.get("providers", {})
    if not isinstance(prices, dict):
        raise Wrong("[prices] must hold one section for each model")
    if not isinstance(providers, dict):
        raise Wrong("[providers] must hold one section for each provider")
    providers = {name: provider(name, values) for name, values in providers.items()}
    prices = {model: Price(**check(f'[prices."{model}"]', price, Price)) for model, price in prices.items()}
    configs = {name: finish(f"[{name}]", form, check(f"[{name}]", content.get(name, {}), form), prices, providers) for name, form in AGENTS.items()}
    return configs[agent]


def provider(name: str, values: object) -> Provider:
    place = f"[providers.{name}]"
    if name == CLAUDE_CODE or not re.fullmatch(r"[a-z][a-z0-9_]*", name):
        raise Wrong(f"{place} must have the name that LangChain uses")
    options = values.get("options", {}) if isinstance(values, dict) else {}
    own = {key: value for key, value in values.items() if key != "options"} if isinstance(values, dict) else values
    check(place, own, Provider)
    if not re.fullmatch(r"(?:[a-z0-9]+(?:-+[a-z0-9]+)*\.)+[a-z]{2,}", own["site"]):
        raise Wrong(f"{place} site must be the name of one site, for example api.openai.com")
    if not re.fullmatch(r"[A-Z][A-Z0-9_]*_API_KEY", own["env"]):
        # Only such names are known to the check for secrets.
        raise Wrong(f"{place} env must be a name in capital letters that ends in _API_KEY")
    if not isinstance(options, dict) or any(OURS.search(option) for option in options):
        raise Wrong(f"{place} options must not hold a key, an address, a model, a size, a time, attempts, thinking or tools")
    return Provider(**own, options=options)


def finish(place: str, form: type, values: dict, prices: dict[str, Price], providers: dict[str, Provider]) -> Config:
    name, model, thinking = values["provider"], values["model"], values["thinking"]
    if name == CLAUDE_CODE:
        if thinking not in (DEFAULT, *THINKING):
            raise Wrong(f"{place} thinking must be one of: {', '.join((DEFAULT, *THINKING))}")
        if thinking != DEFAULT and not CLAUDE_WITH_LEVELS.match(model):
            raise Wrong(f'{place} thinking must be "{DEFAULT}", because {model} is not known to have every level')
        return form(**values, price=None, connection=None)
    if form is CasesConfig:
        raise Wrong(f"{place} provider must be {CLAUDE_CODE}, because this agent reads files")
    if name not in providers:
        raise Wrong(f"{place} provider must be one of: {', '.join((CLAUDE_CODE, *providers))}")
    if model not in prices:
        raise Wrong(f'{place} model {model} needs a section [prices."{model}"], because {name} reports no cost')
    return form(**values, price=prices[model], connection=providers[name])
