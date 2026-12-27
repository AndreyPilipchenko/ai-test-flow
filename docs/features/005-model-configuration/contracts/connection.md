# Contract: connection to a provider

Only `agents/root_cause/connections.py` knows how a provider is called. This replaces the first lines of [model-call.md](../../002-root-cause-agent/contracts/model-call.md); what it says about evidence stays.

## Every connection

- **Gets:** instructions, request, the form of the answer as a schema, the seconds and US dollars that are left.
- **Returns:** a Reply, see [data-model.md](../data-model.md).
- **Raises** `Cancelled` with a reason that contains no key and no text of the provider's error.
- Offers no tools, tries nothing twice, and stops when its time is up.
- Accepts only the configured model, or a dated version of it, for example `<model>-2026-04-23`.

`Model.ask` does the rest for all of them: limits, record, and the check of the answer.

A new provider needs: a connection here, its name and thinking words in `settings.py`, `compose.<provider>.yaml` and `sites.<provider>.txt`.

## Anthropic

As today, with `--model` from the file, and `--effort` only if the level is not `default`.

## OpenAI

`POST https://api.openai.com/v1/responses`. The address is fixed in the code; only tests use another one. Redirects are refused, because they would carry the key along.

```json
{
  "model": "<model>", "instructions": "<instructions>", "input": "<request>",
  "reasoning": { "effort": "<thinking, left out for default>" },
  "max_output_tokens": 0,
  "store": false,
  "prompt_cache_options": { "mode": "explicit" },
  "text": { "format": { "type": "json_schema", "name": "answer", "schema": {}, "strict": true } }
}
```

- **Before:** the size of the request in bytes counts as its tokens. More than `most_input` ends the run. `max_output_tokens` is what the rest of the limit can pay, at most `most_output`. Fewer than 16 ends the run.
- **After:** `status` must be `completed`, and `output` may hold only thinking and one message with text.
- **Cost:** `input_tokens` × input price + `output_tokens` × output price. Tokens read from a cache count at the full price. If tokens were written to a cache, or `usage` is missing, the cost is not known.
- **Errors:** only the HTTP status and the short error code are kept. The full text can repeat a part of the key.
