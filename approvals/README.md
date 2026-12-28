# Approval bot

Shows waiting GitHub workflows and messages about failed test runs in Slack, and passes on the owner's answer. It uses no AI and decides nothing itself. [Spec and plan](../docs/features/004-slack-approvals/spec.md)

**Needs:** Docker, and the apps and `.env` entries of the [quickstart](../docs/features/004-slack-approvals/quickstart.md), part 1.

```text
docker compose --env-file .env -f approvals/compose.yaml up --build --detach
docker compose --env-file .env -f approvals/compose.yaml logs --follow
docker compose --env-file .env -f approvals/compose.yaml down
```

| When | What happens |
|---|---|
| **A known request waits** | The complete text arrives, with Approve and Reject under its last part. Approve asks once more |
| **Anything else waits** | One warning without buttons, with the reason |
| **The [watcher](../agents/README.md) wrote a message** | It arrives once, with the buttons of its kind. Investigate, Continue and Cancel are stored for the watcher and approve nothing |
| **Request changes under an analysis, or a request to file a bug or create a task** | A window asks what should change and for a note. A request on GitHub is rejected first. The watcher then makes a new version, which needs Continue and Approve again. At most `new_versions` of [agents/config.toml](../agents/config.toml) for each finding. Restart the bot after a change of this value |
| **Rerun under a message about a failed run** | GitHub runs the same tests once more, with the same version and commit. The result follows in the thread. It changes no finding and cannot close a bug. Needs the workflow `rerun.yml` of `ai-test-flow-tests`; without it, the button is left out |
| **Investigate in a request to close a bug** | The watcher must be running. Approve and Reject stay, and the request still waits |
| **You type `/stats` or `/stats F-003`** | The [statistics](../agents/README.md) of the last analysis or of one finding, visible only to you. The watcher must be running |
| **You type `/ask` and a question** | Draws additional cost. The answer of the [knowledge base](../agents/README.md#knowledge-base) follows in the channel, with a quote and a link for each statement. Everyone in the channel can read it. Helpful and Wrong only count in the metrics. The watcher must be running |
| **The bot stops** | Nothing is approved. After a restart, it shows again what still waits. Old messages keep working, but only for the text they show |

GitHub keeps every approval. The bot opens no port. It sees one folder of the computer, `agent-runs/inbox/`, and all its texts are in `texts.py`.

## Tests

Free, without keys:

```text
uv run --locked --project approvals python -m unittest discover -s approvals
```
