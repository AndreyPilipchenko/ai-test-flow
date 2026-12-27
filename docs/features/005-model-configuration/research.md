# Research: One model configuration for all agents

Read on 2026-12-27. Nothing here was tried with the real OpenAI service.

## Decisions

| Question | Decision | Why | Not chosen |
|---|---|---|---|
| Form of the file | TOML | Python 3.12 reads it without a package, and it allows comments, for example the date of a price | JSON has no comments. YAML needs a package |
| How to call several providers | One small connection for each | Two connections are about 100 lines that we can read and test | LiteLLM and LangChain models: many more packages that would see the evidence and the key |
| How to call OpenAI | Responses API over HTTPS with `urllib` | One request and one answer. No package to pin and update | The `openai` package: we would use one function of it, and it repeats failed requests by itself |
| Time limit | The request runs in its own thread, and the run ends when time is up | `urllib` limits only the wait for the next byte, not the whole request | |
| Second attempts | None, as today | A repeated request could cost money twice | |
| Thinking level | The provider's own word, or `default` | The words differ between providers and models | A scale of our own would hide what is really used |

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
