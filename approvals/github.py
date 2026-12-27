"""Reads waiting steps and their previews from GitHub, and passes on the owner's answer.

Contract: docs/features/004-slack-approvals/contracts/approval.md
"""
import hashlib
import io
import json
import re
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass

import texts

API = "https://api.github.com"
AGENT_BOT = "ai-test-flow-bot-ap[bot]"
REPOSITORIES = ["ai-test-flow", "ai-test-flow-tests"]
# Repository, workflow file and environment, with the kinds of request that may wait there.
KNOWN = {
    ("ai-test-flow", ".github/workflows/publish.yml", "azure-devops"): {"file-bug", "close-bug", "create-task"},
    ("ai-test-flow-tests", ".github/workflows/approve-spec.yml", "spec-approval"): {"merge-spec"},
    ("ai-test-flow-tests", ".github/workflows/rerun.yml", "spec-approval"): {"rerun"},
}
AGENT_MAY_ASK = {"file-bug", "create-task"}
FIELDS = {"kind", "source", "commit", "title", "text", "context", "references", "links", "investigate"}
ITEM_FIELDS = {"text", "quote", "name", "link"}
MAX_BYTES = 1_000_000


class Refused(Exception):
    """A plain reason why this step gets no approval. Safe to show."""


class Unavailable(Exception):
    """No clear answer from GitHub, so the result is unknown."""


@dataclass(frozen=True)
class Request:
    repository: str
    run: int
    environment: str
    owner: str
    starter: str
    preview: dict
    fingerprint: str


def run_link(owner: str, repository: str, run: int) -> str:
    return f"https://github.com/{owner}/{repository}/actions/runs/{run}"


def retest_run(preview: dict) -> int:
    """The test run that a request to close a bug relies on, or 0."""
    found = re.fullmatch(rf"https://github\.com/[\w-]+/{REPOSITORIES[1]}/actions/runs/(\d{{1,20}})", preview["links"].get("Retest", ""), re.ASCII)
    return int(found[1]) if found else 0


def unpack(file: bytes) -> bytes:
    try:
        with zipfile.ZipFile(io.BytesIO(file)) as archive:
            if archive.namelist() != ["preview.json"]:
                raise Refused(texts.ONE_FILE)
            with archive.open("preview.json") as content:
                data = content.read(MAX_BYTES + 1)
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError) as error:
        raise Refused(texts.NOT_READABLE) from error
    if len(data) > MAX_BYTES:
        raise Refused(texts.TOO_LARGE)
    return data


def parse(data: bytes, owner: str) -> dict:
    """Every field is shown, so an unknown one is refused instead of hidden."""
    try:
        preview = json.loads(data)
    except (ValueError, RecursionError) as error:
        raise Refused(texts.NOT_JSON) from error
    if not isinstance(preview, dict) or preview.keys() != FIELDS:
        raise Refused(texts.WRONG_FIELDS)
    links = preview["links"]
    address = re.compile(rf"https://github\.com/{re.escape(owner)}/[\w./#?=-]+", re.ASCII)

    def good_link(name: object, link: object) -> bool:
        return isinstance(name, str) and isinstance(link, str) and bool(re.fullmatch(r"[\w ,./-]{1,150}", name, re.ASCII) and address.fullmatch(link))

    def good_item(item: object) -> bool:
        return (isinstance(item, dict) and item.keys() == ITEM_FIELDS and all(isinstance(value, str) for value in item.values())
                and any(value.strip() for value in item.values())
                and (item["name"] == item["link"] == "" or good_link(item["name"], item["link"])))

    def good_section(section: object) -> bool:
        return (isinstance(section, dict) and section.keys() == {"title", "folded", "items"} and isinstance(section["folded"], bool)
                and isinstance(section["title"], str) and 0 < len(section["title"].strip()) and len(section["title"]) <= 100
                and isinstance(section["items"], list) and all(map(good_item, section["items"])))

    valid = (
        all(isinstance(preview[name], str) for name in FIELDS - {"links", "references", "context", "investigate"})
        and preview["title"].strip() and preview["text"].strip()
        and re.fullmatch(r"F-\d+|\d+", preview["source"], re.ASCII)
        and re.fullmatch(r"[0-9a-f]{40}", preview["commit"])
        and isinstance(links, dict) and all(good_link(name, link) for name, link in links.items())
        and isinstance(preview["references"], dict)
        and all(re.fullmatch(r"(AC|TC|SPEC|F)-\d+", name, re.ASCII) and good_link(name, link) for name, link in preview["references"].items())
        and isinstance(preview["context"], list) and all(map(good_section, preview["context"]))
        and isinstance(preview["investigate"], list) and all(isinstance(case, str) and re.fullmatch(r"TC-\d+", case, re.ASCII) for case in preview["investigate"])
        # The bot adds the link to the failed run itself, and shows no more than the text.
        and (preview["kind"] != "rerun" or (preview["source"].isdigit() and not preview["context"] and not links))
        and (not preview["investigate"] or (preview["kind"] == "close-bug" and retest_run(preview)))
    )
    if not valid:
        raise Refused(texts.WRONG_VALUE)
    return preview


class GitHub:
    # What the token may do. The watcher of failed runs asks for less.
    rights = {"repositories": REPOSITORIES, "permissions": {"actions": "read", "deployments": "write"}}

    def __init__(self, app_id: str, key: str):
        self.app_id = app_id
        self.key = key
        self.owner = ""
        self.token = ""
        self.token_until = 0.0

    def send(self, method: str, path: str, token: str, body: dict | None = None) -> tuple[int, bytes]:
        request = urllib.request.Request(API + path, method=method, data=None if body is None else json.dumps(body).encode())
        request.add_header("Accept", "application/vnd.github+json")
        request.add_header("X-GitHub-Api-Version", "2022-11-28")
        # Files are stored elsewhere, and the token must not follow the redirect.
        request.add_unredirected_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            return error.code, b""
        except OSError as error:
            raise Unavailable(texts.NO_ANSWER) from error

    def request(self, method: str, path: str, body: dict | None = None, token: str = "") -> bytes:
        status, data = self.send(method, path, token or self.installation_token(), body)
        if status >= 500 or status in (408, 429):
            raise Unavailable(texts.HTTP_ERROR.format(status=status))
        if status >= 300:
            raise Refused(texts.HTTP_REFUSED.format(status=status))
        return data

    def installation_token(self) -> str:
        if time.time() > self.token_until:
            # Here, because the tests of the agents read this file without the package.
            import jwt

            now = int(time.time())
            app = jwt.encode({"iat": now - 60, "exp": now + 300, "iss": self.app_id}, self.key, algorithm="RS256")
            installations = json.loads(self.request("GET", "/app/installations", token=app))
            if len(installations) != 1:
                raise Refused(texts.INSTALLATIONS.format(number=len(installations)))
            answer = self.request("POST", f"/app/installations/{installations[0]['id']}/access_tokens", self.rights, app)
            # The app belongs to the owner and is installed only there.
            self.owner = installations[0]["account"]["login"]
            self.token = json.loads(answer)["token"]
            # GitHub's tokens work for one hour.
            self.token_until = now + 3000
        return self.token

    def actions(self, repository: str, path: str, method: str = "GET", body: dict | None = None) -> bytes:
        self.installation_token()
        return self.request(method, f"/repos/{self.owner}/{repository}/actions/{path}", body)

    def waiting(self) -> list[tuple[str, int]]:
        # shortcut: the newest 100 waiting runs per repository, read further pages when more can wait
        return [(repository, run["id"]) for repository in REPOSITORIES
                for run in json.loads(self.actions(repository, "runs?status=waiting&per_page=100"))["workflow_runs"]]

    def load(self, repository: str, run_id: int) -> Request:
        """Returns a request that may be approved now, or says why not."""
        if repository not in REPOSITORIES:
            raise Refused(texts.UNKNOWN_REPOSITORY)
        run = json.loads(self.actions(repository, f"runs/{run_id}"))
        environments = [item["environment"]["name"] for item in json.loads(self.actions(repository, f"runs/{run_id}/pending_deployments"))]
        if run["status"] != "waiting" or not environments:
            raise Refused(texts.NO_LONGER_WAITS)
        if len(environments) != 1:
            raise Refused(texts.ONE_ENVIRONMENT)
        kinds = KNOWN.get((repository, run["path"], environments[0]))
        if not kinds:
            raise Refused(texts.UNKNOWN_WORKFLOW.format(path=run['path'], environment=environments[0]))
        if run["head_branch"] != "main" or (run["head_repository"] or {}).get("full_name") != f"{self.owner}/{repository}":
            raise Refused(texts.NOT_FROM_MAIN)

        artifacts = json.loads(self.actions(repository, f"runs/{run_id}/artifacts?name=preview"))["artifacts"]
        if len(artifacts) != 1 or artifacts[0]["expired"]:
            raise Refused(texts.ONE_PREVIEW)
        if artifacts[0]["size_in_bytes"] > MAX_BYTES:
            raise Refused(texts.TOO_LARGE)
        data = unpack(self.actions(repository, f"artifacts/{artifacts[0]['id']}/zip"))
        preview = parse(data, self.owner)
        if preview["kind"] not in kinds:
            raise Refused(texts.WRONG_KIND)
        # The second name differs when someone else started the run again.
        starters = {run["actor"]["login"], run["triggering_actor"]["login"]}
        # GitHub starts a rerun in the name of the person who started the failed run.
        by_owner = starters == {self.owner} and run["event"] == ("workflow_run" if preview["kind"] == "rerun" else "workflow_dispatch")
        by_agent = starters == {AGENT_BOT} and run["event"] == "repository_dispatch" and preview["kind"] in AGENT_MAY_ASK
        if not by_owner and not by_agent:
            raise Refused(texts.WRONG_STARTER.format(starters=' and '.join(sorted(starters)), event=run['event']))
        return Request(repository, run_id, environments[0], self.owner, run["actor"]["login"], preview, hashlib.sha256(data).hexdigest())

    def answer(self, request: Request, state: str) -> None:
        """Returns only if GitHub confirmed the answer. Never sent twice."""
        self.actions(request.repository, f"runs/{request.run}/deployment_protection_rule", "POST", {
            "environment_name": request.environment,
            "state": state,
            "comment": f"{state.capitalize()} in Slack by {request.owner}. Fingerprint: {request.fingerprint}",
        })

    def result(self, repository: str, run_id: int) -> str | None:
        """How the run ended, or None while it still works."""
        run = json.loads(self.actions(repository, f"runs/{run_id}"))
        return run["conclusion"] if run["status"] == "completed" else None
