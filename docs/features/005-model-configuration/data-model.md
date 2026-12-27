# Data model: One model configuration for all agents

# Configuration file

`agents/config.toml`. First version:

```toml
# Provider, model, thinking level and limits of all agents. Never put a key here; keys belong in .env.
[root-cause]
provider = "claude-code"         # the Claude sign-in, or the name of an entry [providers.<name>]
model = "claude-opus-5-6"
thinking = "default"            # the provider's own word, or "default"
rounds = 3
minutes = 15
usd_per_analysis = 2.0
usd_per_run = 6.0
failures_without_question = 3
new_versions = 3

# A person works with this agent, so it has no limits. It runs only with claude-code.
[test-writing]
provider = "claude-code"
model = "claude-opus-5-6"
thinking = "default"

# An example, not used: nobody has tried it with the real service.
[providers.openai]
site = "api.openai.com"          # the only site that a run can reach
env = "OPENAI_API_KEY"           # the name of the value in .env
# Stores no answers, and switches caching off, because writing to the cache has another price.
options = { use_responses_api = true, store = false, prompt_cache_options = { mode = "explicit" } }

# For every model besides those of claude-code. US dollars for 1 million tokens, looked up on 2026-12-27.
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
| `Config.provider` | `claude-code`, or the name of a Provider in the file |
| `Config.model` | Text without spaces. The full name, not a short one like `opus` |
| `Config.thinking` | `default`, or a word that the provider knows. Checked for `claude-code`, only with a model that has all five levels. Any other provider checks it itself |
| `Config.rounds`, `Config.failures_without_question`, `Config.new_versions` | Whole number, at least 1 |
| `Config.minutes`, `Config.usd_per_analysis`, `Config.usd_per_run` | Number above 0 |

## Provider

| Field | Rule |
|---|---|
| Name of the section | The name that LangChain uses, for example `openai`, `google_genai` or `anthropic`. Not `claude-code` |
| `Provider.site` | One name of a site, without a star or a leading dot |
| `Provider.env` | Capital letters, digits and `_`, ending in `_API_KEY`, so that the check for secrets knows it |
| `Provider.options` | May be left out. Handed to LangChain unchanged. Refused: everything that we set ourselves, such as key, address, size, time and attempts |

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
- Every provider besides `claude-code` needs a Price for its model.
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
