"""The API addresses of the tested Chatwoot version: read from its image, and compared with the text of a case."""

import re
import subprocess
from pathlib import Path

from knowledge.sources import Refused

# The latest one in aut/chatwoot/start.ts, because the owner counts its behavior as correct.
VERSION = "v4.21.0"
START = Path(__file__).resolve().parents[2] / "aut" / "chatwoot" / "start.ts"
METHODS = "GET|POST|PUT|PATCH|DELETE"
# A placeholder may have spaces: /api/v1/accounts/<account A>/contacts
IN_TEXT = re.compile(rf"(?:\b({METHODS})\b[\s`]*)?(?:https?://[^\s/`]+)?(/api/(?:<[^>]*>|\{{[^}}]*\}}|[^\s`\"'),;?<{{])+)")


def parse(routes: str) -> str:
    found = re.findall(rf"\b({METHODS})\s+(/[^\s(]*)\(\.:format\)", routes)
    return "".join(f"{method} {path}\n" for method, path in dict.fromkeys(found))


def load(folder: Path) -> str:
    """The list for the tested version. Asked once for each image, then kept in this folder."""
    image = re.search(rf"'{re.escape(VERSION)}': '([^']+)'", START.read_text(encoding="utf-8"))
    if not image:
        raise Refused(f"aut/chatwoot/start.ts does not name the image of {VERSION}")
    file = folder / f"api-addresses-{VERSION}-{image[1][-12:]}.txt"
    if file.is_file():
        return file.read_text(encoding="utf-8")
    # Rails wants these values to start, but nothing is reached: the container has no network.
    needed = {"SECRET_KEY_BASE": "unused", "RAILS_ENV": "production", "DATABASE_URL": "postgres://unused:unused@127.0.0.1/unused", "REDIS_URL": "redis://127.0.0.1"}
    command = ["docker", "run", "--rm", "--network", "none", *(part for name, value in needed.items() for part in ("-e", f"{name}={value}")),
               "--entrypoint", "bundle", f"chatwoot/chatwoot:{image[1]}", "exec", "rails", "routes"]  # fmt: skip
    print(f"Reading the API addresses of Chatwoot {VERSION}. This happens once")
    try:
        done = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace", timeout=600)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Refused(f"The API addresses of Chatwoot {VERSION} cannot be read: {error}") from error
    found = parse(done.stdout)
    if done.returncode or not found:
        raise Refused(f"The API addresses of Chatwoot {VERSION} cannot be read: {done.stderr.strip()[-300:] or 'the list is empty'}")
    folder.mkdir(parents=True, exist_ok=True)
    file.write_text(found, encoding="utf-8", newline="\n")
    return found


def fits(path: str, known: str) -> bool:
    own, wanted = path.split("/"), known.split("/")
    return len(own) == len(wanted) and all(part and (name.startswith(":") or part == name) for part, name in zip(own[1:], wanted[1:], strict=True))


def unknown(texts: list[str], known: str) -> list[str]:
    """What is wrong with the addresses in these texts."""
    routes = [line.split(" ", 1) for line in known.splitlines()]
    problems = []
    for method, found in dict.fromkeys(match for text in texts for match in IN_TEXT.findall(text)):
        path = found.rstrip("./:").removesuffix(".json")
        methods = [name for name, route in routes if fits(path, route)]
        if not methods:
            problems.append(f"{path} is no API address of Chatwoot {VERSION}. Look it up in api-addresses.txt")
        elif method and method not in methods:
            problems.append(f"{method} {path}: Chatwoot {VERSION} has this address only with {', '.join(dict.fromkeys(methods))}")
    return problems
