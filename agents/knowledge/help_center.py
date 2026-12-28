"""Keeps a copy of the English articles of the Chatwoot help center on this computer (FR-007). Standard library only.

The text is never committed. Each article is read once, and again only after the site names a newer date for it.
"""

import html
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from knowledge.sources import Passage, Refused, cut

SITE = "https://www.chatwoot.com/hc/user-guide"
SECONDS_BETWEEN_REQUESTS = 1
MAX_BYTES = 5_000_000


def read(address: str) -> str:
    time.sleep(SECONDS_BETWEEN_REQUESTS)
    request = urllib.request.Request(address, headers={"User-Agent": "help-center-sync"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            if not response.geturl().startswith(f"{SITE}/"):
                raise Refused(f"The help center leads to another site: {address}")
            data = response.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise Refused(f"This page is too large: {address}")
        return data.decode("utf-8")
    except (urllib.error.URLError, OSError, ValueError) as error:
        raise Refused(f"The help center did not answer as expected ({type(error).__name__}), so the old copy stays: {address}") from error


def titles() -> dict[str, str]:
    """The English articles. Only the English start page names them; the sitemap mixes all languages."""
    found: dict[str, str] = {}
    for name, inside in re.findall(r'<a[^>]*href="[^"]*/articles/([\w-]+)"[^>]*>(.*?)</a>', read(f"{SITE}/en"), re.DOTALL | re.ASCII):
        title = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", inside)).split())
        # Some links hold the whole article, the one in the menu only its title.
        if title and len(title) < len(found.get(name, title + " ")):
            found[name] = title
    return found


def load(file: Path) -> dict[str, dict]:
    return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}


def sync(file: Path) -> None:
    """Replaces the copy only when the new one is complete."""
    old, names = load(file), titles()
    # shortcut: the site names only the day, so a second change on the day of a sync is missed. Delete the copy to read all again
    dates = dict(re.findall(r"<loc>[^<]*/articles/([\w-]+)</loc>\s*<lastmod>(\d{4}-\d\d-\d\d)", read(f"{SITE}/sitemap.xml"), re.ASCII))
    listed = {name: title for name, title in names.items() if name in dates}
    if not listed or len(listed) < len(old) / 2:
        raise Refused(f"The help center looks different: {len(listed)} English articles instead of {len(old) or 'some'}. The old copy stays")
    new, downloaded = {}, 0
    for name, title in listed.items():
        if name in old and old[name]["date"] == dates[name]:
            text = old[name]["text"]
        else:
            # Addresses of pictures are long and say nothing.
            text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", read(f"{SITE}/articles/{name}.md"))
            if text.lstrip()[:9].lower().startswith(("<!doctype", "<html")):
                raise Refused(f"The help center gives no plain text any more, so the old copy stays: {name}")
            downloaded += 1
        new[name] = {"title": title, "date": dates[name], "text": text}
    file.parent.mkdir(parents=True, exist_ok=True)
    unfinished = file.with_name(f"{file.name}.tmp")
    unfinished.write_text(json.dumps(new, ensure_ascii=False, indent=1), encoding="utf-8")
    unfinished.replace(file)
    print(f"Help center: {len(new)} English articles, {downloaded} downloaded, {len(old.keys() - new.keys())} gone")
    if without := names.keys() - listed.keys():
        print("Left out, because the site names no date:", ", ".join(sorted(without)))


def passages(file: Path) -> list[Passage]:
    return [
        Passage("help center", f"help-center/{name}", " > ".join(filter(None, (article["title"], part.title))), part.text, part.line, f"{SITE}/articles/{name}", article["date"])
        for name, article in load(file).items() for part in cut(f"{name}.md", article["text"])
    ]  # fmt: skip
