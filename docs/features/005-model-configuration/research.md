# Research: One model configuration for all agents

Read on 2026-12-27. Nothing here was tried with a real service besides Claude.

## Decisions

| Question | Decision | Why | Not chosen |
|---|---|---|---|
| Form of the file | TOML | Python 3.12 reads it without a package, and it allows comments, for example the date of a price | JSON has no comments. YAML needs a package |
| How to call several providers | LangChain, for all besides Claude Code | The aim is any supported provider without new code. LangGraph already brings its core package | One connection of ours for each provider: the first plan. It was built for OpenAI and replaced before it was merged |
| How to call Claude | Claude Code, as today | It works with the owner's Claude sign-in | LangChain: needs a key that is billed separately |
| Time limit | The request runs in its own thread, and the run ends when time is up | The limit of LangChain counts only the wait for the next byte | |
| Second attempts | None, as today | A repeated request could cost money twice | |
| Thinking level | The provider's own word, or `default` | The words differ between providers and models | A scale of our own would hide what is really used |

## LangChain

Tried on 2026-12-27 in a throwaway copy, against our stand-in for OpenAI. LangChain 1.7.1, langchain-openai 1.8.11.

| Topic | Seen |
|---|---|
| Providers | `init_chat_model` lists 30 |
| Packages | 46 in the lock file with OpenAI, 59 with OpenAI, Google and Claude's API, 40 before |
| Same names for OpenAI, Google and Claude's API | `model`, `api_key`, `max_tokens`, `timeout`, `max_retries`, `reasoning_effort`, and the required form with `method="json_schema"`. Read in their code |
| Good answer | Data in the required form, tokens, model name, no tools, one request |
| Wrong form | Reported as an error of reading, with the tokens |
| Answer cut off at its size | **Looks like a good answer.** Only its status says "incomplete", so we must check it |
| Error 500 with `max_retries=0` | One request |
| Attempts after an error 503 with `max_retries=0` | One each with OpenAI, Google and Claude's API, against a server that only fails |
| Error 401 | **Its text held the key.** We keep only the type |
| Redirect | Followed on the same site. The proxy refuses other sites |
| An answer that drips | A limit of 2 seconds ended after 6. We need a limit of our own |

**Claude subscription:** "OAuth authentication is intended exclusively for purchasers of Claude Free, Pro, Max, Ultra, Team, and Enterprise subscription plans and is designed to support ordinary use of Claude Code and other native Anthropic applications." ([Legal and compliance](https://code.claude.com/docs/en/legal-and-compliance), read on 2026-12-27)

## OpenAI

| Topic | Fact | Source |
|---|---|---|
| Request | `model`, `instructions`, `input`, `reasoning.effort`, `max_output_tokens`, `store`, `text.format` with `type: json_schema`, `name`, `schema`, `strict` | [Reference](https://developers.openai.com/api/reference/resources/responses/methods/create), [structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs) |
| Thinking levels | `none`, `minimal`, `low`, `medium`, `high`, `xhigh`, `max`. Not every model knows all of them | [Reasoning](https://developers.openai.com/api/docs/guides/reasoning) |
| `max_output_tokens` | Covers thinking and answer. At least 16 | Reference |
| Form of an answer | Every object needs `additionalProperties: false` and all its fields in `required`. Minimum and maximum lengths are allowed | Structured outputs |
| Response | `status`, `incomplete_details.reason`, `error`, `model`, `output` with items, `usage` with `input_tokens`, `output_tokens` and their details | [Types of the Python library](https://github.com/openai/openai-python/blob/main/src/openai/types/responses/response.py) |
| Refusal | A part of the output with `type: refusal`, not an error | Structured outputs |
| Cost | No price in the answer. Thinking is paid as output | [Reasoning](https://developers.openai.com/api/docs/guides/reasoning), [prices](https://developers.openai.com/api/docs/pricing) |
| Long requests | Above 272,000 input tokens, a higher price applies to the whole request | Prices |
| Caching | `prompt_cache_options.mode: explicit` without marks: no caching and no charge for writing. Documented for GPT-5.6 and later | [Prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching) |
| Data | Not used for training unless the customer agrees. Logs against abuse are kept for up to 30 days. `store: false` avoids storing the response; without it, it is stored for at least 30 days | [Your data](https://developers.openai.com/api/docs/guides/your-data) |
| Errors | 401 key, 429 too many requests or no credit, 500 and 503 service | [Error codes](https://developers.openai.com/api/docs/guides/error-codes) |

**Example for the file:** `gpt-6.2-sol`, 2.00 US dollars for 1 million input tokens and 10.00 for output, at most 128,000 output tokens. An example, not a recommendation: we have not compared it.

**Not clear from the documentation:** whether `store: false` also shortens the abuse logs, and whether the hidden text that OpenAI adds to a request is counted in `input_tokens`.

## Claude Code

- `--effort` takes `low`, `medium`, `high`, `xhigh` or `max`. Without it, the model's own default applies, as today.
- "If you set a level the active model does not support, Claude Code falls back to the highest supported level at or below the one you set." ([Model configuration](https://code.claude.com/docs/en/model-config)) With our output format, no message tells us. So our check accepts a level only for models that have all five: Fable, Opus from 4.7, Sonnet from 5, and Haiku 5.5.
- It reports the cost of every answer, so no price is needed. The first event names the model, before any answer.
