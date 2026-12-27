# Quickstart: One model configuration for all agents

## Without a model and without cost

```sh
uv run --locked --project agents python -m unittest discover -s agents
uv run --locked --project approvals python -m unittest discover -s approvals
```

| # | Try | Expect |
|---|---|---|
| **1** | Change each value of `agents/config.toml` in a test | The next run uses it, and its record names it |
| **2** | Ten wrong files: missing, not TOML, unknown section, unknown field, missing field, wrong type, zero, unknown provider, unknown thinking level, model without a price | Each stops before anything is sent and names the mistake |
| **3** | A full analysis through LangChain, against the stand-in for OpenAI, and one with a provider that only the test adds | Drafts that pass every check |
| **4** | The stand-in answers with a wrong form, an invented quote, a refusal, an error with a key in its text, no tokens, or not at all | Each ends as [data-model.md](./data-model.md) says, and the key is nowhere |
| **5** | Compare a calculated cost with a calculation by hand | Equal |

## With the container, without a key

| # | Try | Expect |
|---|---|---|
| **6** | With `openai` in the file and a made-up key, connect from the container to both providers, without sending a request | OpenAI's site can be reached, Anthropic's is refused. No Claude sign-in is there |
| **7** | The same with `claude-code` | The other way round, and no key is there |

## With the real Claude, after the owner agreed

| # | Try | Expect |
|---|---|---|
| **8** | Example case B of spec 002, with the first version of the file | "Environment", as before |
| **9** | Start the test writing agent | Claude Code shows the model of the file |

## First real use of another provider

Not part of this change; planned for M7. When it is wanted: read what the provider does with the data, create a key with a monthly cap, enter it in `.env`, set `provider`, `model` and a current price, and start with one example case. For a provider without an entry, first add its package and its entry.
