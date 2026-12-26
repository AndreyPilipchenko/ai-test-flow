# Approval bot

Shows waiting GitHub workflows in Slack and passes on the owner's answer. It uses no AI and decides nothing itself. [Spec and plan](../docs/features/004-slack-approvals/spec.md)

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
| **The bot stops** | Nothing is approved. After a restart, it shows again what still waits. Old messages keep working, but only for the text they show |

GitHub keeps every decision. The bot opens no port and stores nothing.

## Tests

Free, without keys:

```text
uv run --locked --project approvals python -m unittest discover -s approvals
```
