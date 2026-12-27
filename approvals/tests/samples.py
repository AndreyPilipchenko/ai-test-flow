"""Stand-ins for GitHub and Slack. The answers have the shape seen in the trial of 2026-12-26."""
import io
import json
import re
import zipfile

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

import github

OWNER = "octo-owner"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
PREVIEW = {
    "kind": "file-bug",
    "source": "F-001",
    "commit": "a" * 40,
    "title": "Transcript shows a private note",
    "text": "Steps:\n1. Send the transcript",
    "context": [{"title": "Cause 1: product defect, probable", "folded": False, "items": [
        {"text": "The note is not filtered", "quote": "", "name": "", "link": ""},
        {"text": "", "quote": "Error: note found", "name": "outcomes.json, line 23",
         "link": f"https://github.com/{OWNER}/ai-test-flow/blob/{'a' * 40}/findings/F-001/evidence/outcomes.json#L23"},
    ]}],
    "references": {"AC-1": f"https://github.com/{OWNER}/ai-test-flow/blob/main/findings/F-001/evidence/spec.md?plain=1#L11"},
    "links": {"Finding": f"https://github.com/{OWNER}/ai-test-flow/blob/main/findings/F-001/finding.md"},
    "investigate": [],
}
# A request to close a bug whose retest shows another failure.
CLOSE = {"kind": "close-bug", "investigate": ["TC-005"],
         "links": {**PREVIEW["links"], "Retest": f"https://github.com/{OWNER}/ai-test-flow-tests/actions/runs/200"}}

# A step of rerun.yml that waits after the failed run 200.
RERUN = {"repository": "ai-test-flow-tests", "environment": "spec-approval", "path": ".github/workflows/rerun.yml", "event": "workflow_run",
         "preview": {"kind": "rerun", "source": "200", "title": "Checks", "text": "Chatwoot v4.20.3\nTC-001\nTC-002", "context": [], "references": {}, "links": {}}}


def packed(content: bytes, name: str = "preview.json") -> bytes:
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, content)
    return file.getvalue()


class FakeServer:
    """Runs of both repositories. Replaces the network call of GitHub."""

    def __init__(self):
        self.runs = {}
        self.answers = []
        self.token_requests = []
        self.down = False
        self.answer_status = None

    def add(self, run=1, repository="ai-test-flow", environment="azure-devops", preview=None, raw=None, previews=1, **changes):
        self.runs[run] = {
            "repository": repository,
            "environments": [environment],
            "previews": previews,
            "file": packed(json.dumps({**PREVIEW, **(preview or {})}).encode() if raw is None else raw),
            "run": {
                "id": run, "path": ".github/workflows/publish.yml", "event": "workflow_dispatch", "status": "waiting", "conclusion": None,
                "head_branch": "main", "head_repository": {"full_name": f"{OWNER}/{repository}"},
                "actor": {"login": OWNER}, "triggering_actor": {"login": OWNER}, **changes,
            },
        }

    def finish(self, run, conclusion):
        self.runs[run]["run"].update(status="completed", conclusion=conclusion)

    def send(self, method, path, token, body=None):
        if self.down:
            raise github.Unavailable("GitHub did not answer")
        status, data = self.route(method, path, body)
        return status, data if isinstance(data, bytes) else json.dumps(data).encode()

    def route(self, method, path, body):
        if path == "/app/installations":
            return 200, [{"id": 5, "account": {"login": OWNER}}]
        if path == "/app/installations/5/access_tokens":
            self.token_requests.append(body)
            return 201, {"token": "installation-token", "expires_at": "2999-01-01T00:00:00Z"}
        repository, rest = re.fullmatch(rf"/repos/{OWNER}/([\w-]+)/actions/(.*)", path).groups()
        mine = {number: item for number, item in self.runs.items() if item["repository"] == repository}
        if rest.startswith("runs?status=waiting"):
            return 200, {"workflow_runs": [item["run"] for item in mine.values() if item["run"]["status"] == "waiting"]}
        if match := re.fullmatch(r"artifacts/(\d+)/zip", rest):
            return 200, mine[int(match[1])]["file"]
        number, what = re.fullmatch(r"runs/(\d+)/?(.*)", rest).groups()
        item = mine.get(int(number))
        if not item:
            return 404, {"message": "Not Found"}
        waiting = item["run"]["status"] == "waiting"
        if what == "":
            return 200, item["run"]
        if what == "pending_deployments":
            return 200, [{"environment": {"name": name}} for name in item["environments"]] if waiting else []
        if what.startswith("artifacts?name=preview"):
            artifact = {"id": int(number), "name": "preview", "size_in_bytes": len(item["file"]), "expired": False}
            return 200, {"artifacts": [artifact] * item["previews"]}
        if what == "deployment_protection_rule" and method == "POST":
            if self.answer_status:
                return self.answer_status, {"message": "no"}
            if not waiting:
                return 422, {"message": "Unprocessable"}
            self.answers.append((int(number), body))
            item["run"]["status"] = "in_progress"
            return 204, b""
        raise AssertionError(f"Unexpected call: {method} {path}")


def connect(server: FakeServer) -> github.GitHub:
    client = github.GitHub("7", KEY)
    client.send = server.send
    return client
