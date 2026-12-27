# Data model: One model configuration for all agents

# Configuration file

`agents/config.toml`. First version:

```toml
# Provider, model, thinking level and limits of all agents. Never put a key here; keys belong in .env.
[root-cause]
provider = "anthropic"
model = "claude-opus-5-6"
thinking = "default"            # the provider's own word, or "default"
rounds = 3
minutes = 15
usd_per_analysis = 2.0
usd_per_run = 6.0
failures_without_question = 3
new_versions = 3

# A person works with this agent, so it has no limits. It runs only with anthropic.
[test-writing]
provider = "anthropic"
model = "claude-opus-5-6"
thinking = "default"

# Only for providers that report no cost. US dollars for 1 million tokens, looked up on 2026-12-27.
[prices."gpt-6.2-sol"]
input = 2.0
output = 10.0
most_input = 272000             # above it, another price applies
most_output = 128000
```

## Config

Every agent has a section of its own with all its fields. `[root-cause]` has every field, `[test-writing]` only the first three.

| Field | Rule |
|---|---|
| `Config.provider` | `anthropic` or `openai` |
| `Config.model` | Text without spaces. The full name, not a short one like `opus` |
| `Config.thinking` | `default`, or a word that the provider knows. For `anthropic`, only with a model that has all five levels |
| `Config.rounds`, `Config.failures_without_question`, `Config.new_versions` | Whole number, at least 1 |
| `Config.minutes`, `Config.usd_per_analysis`, `Config.usd_per_run` | Number above 0 |

## Price

| Field | Rule |
|---|---|
| `Price.input`, `Price.output` | Number above 0 |
| `Price.most_input`, `Price.most_output` | Whole number, at least 1 |

## Rules for the whole file

- Every agent needs its section, and nothing is taken from another one. There are no shared values.
- A limit in `[test-writing]` is refused, because it would do nothing.
- Unknown sections, unknown fields and wrong types are refused. `true` is not a number.
- The values of **every** agent are checked, whichever one starts.
- `openai` needs a Price for its model.
- No field has "token" or "key" in its name, because the check for secrets would take its value for one.
- The message names the section and the field, and never the content of an unknown field, because it could be a key.

# Reply of a connection

| Field | Meaning |
|---|---|
| `Reply.data` | The answer as data, or nothing if its form is wrong |
| `Reply.cost` | US dollars, or nothing if it is not known |
| `Reply.tokens` | With the names of today's records: `input_tokens`, `cache_read_input_tokens`, `cache_creation_input_tokens`, `output_tokens` |

# Run record

New in `ai` of each record and finding: `provider`, `thinking`, and `costFrom` with `reported` or `calculated`. `limits` stays as it is. Older records have none of these, and `/stats` then shows "not recorded".

# How a request ends

| Case | Result |
|---|---|
| Correct answer, cost known | Goes on |
| Wrong form | One round used |
| Cost not known | `cancelled` |
| Time or cost limit reached, answer cut off at its size, model refused to answer, provider error, another model, a tool offered or used | `cancelled` |
