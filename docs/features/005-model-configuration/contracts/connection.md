# Contract: connection to a provider

Only `agents/connections.py` knows how a provider is called. This replaces the first lines of [model-call.md](../../002-root-cause-agent/contracts/model-call.md); what it says about evidence stays.

## Every connection

- **Gets:** instructions, request, the form of the answer as a schema, the seconds and US dollars that are left.
- **Returns:** a Reply, see [data-model.md](../data-model.md).
- **Raises** `Cancelled` with a reason that contains no key and no text of the provider's error.
- Offers no tools (since spec 008, `claude-code` can offer reading in one folder), tries nothing twice, and stops when its time is up.
- Accepts only the configured model, or a dated version of it, for example `<model>-2026-04-23`.

`Model.ask` does the rest for all of them: limits, record, and the check of the answer.

A new provider needs no code: its package in `agents/pyproject.toml`, its entry and a price in `agents/config.toml`, and its key in `.env`.

## Claude Code

As today, with `--model` from the file, and `--effort` only if the level is not `default`.

## Every other provider, through LangChain

```python
init_chat_model(
    model, model_provider=<name of the entry>, api_key=<key>, max_tokens=<size>, timeout=<seconds>, max_retries=0,
    reasoning_effort=<thinking, left out for default>, **options
).with_structured_output(<form>, method="json_schema", include_raw=True)
```

- **Before:** the size of the request in bytes counts as its tokens. More than `most_input` ends the run. `max_tokens` is what the rest of the limit can pay, at most `most_output`. Fewer than 16 ends the run.
- The form is asked for with `strict` where the package knows this word.
- **After:** the reason for the end must be one of the known words for a normal end: `completed`, `stop` or `end_turn`. A tool call, a refusal or any other reason ends the run.
- **Cost:** `input_tokens` × input price + `output_tokens` × output price. Tokens read from a cache count at the full price. If tokens were written to a cache, or no tokens are reported, the cost is not known.
- **Errors:** only their type and the HTTP status are kept. The full text can hold the key.
- **Nothing else of LangChain is used:** no agents, tools, memory or tracing. The steps of the agent stay in LangGraph.
