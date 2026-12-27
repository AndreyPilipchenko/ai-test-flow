# Contract: calling the model

Since [spec 005](../../005-model-configuration/contracts/connection.md), only `agents/root_cause/connections.py` knows this, and `agents/config.toml` holds model, thinking level and limits. `model.py` keeps the limits for every provider. Below is the call of Claude Code with the first values of the file.

```text
claude -p --model claude-opus-5-6 --tools "" --strict-mcp-config --safe-mode --disable-slash-commands
       --no-session-persistence --system-prompt <instructions> --json-schema <format>
       --max-budget-usd <what is left> --output-format stream-json --verbose
```

- The request text goes in through standard input, never on the command line.
- **Stop at once** if the first message offers any tool besides `StructuredOutput`, or any MCP server.
- **Time:** the process is ended when the 15 minutes of the run are over.
- **Cost:** `total_cost_usd` of every call is added up, also of failed ones. Each call gets only what is left of the 2 dollars. The command checks this only after an answer, so no call starts when less is left than the dearest call so far.
- **Answer:** `structured_output`, checked again against the same format in Python.

| Case | Treated as |
|---|---|
| Wrong format, or no answer | Round used, reason sent back |
| Limit reached, sign-in expired, model not reachable | `cancelled`. No second attempt by our code |

## Evidence in the request

Evidence stands between two marks with a random number, created for each run, and is introduced as data. This makes planted instructions less likely to work. The real protection is that the model has no tools and that code checks its answer.

The review gets the claim, its quotes and the evidence. It does not get the first answer's other causes or earlier rounds.
