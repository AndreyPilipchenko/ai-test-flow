# Isolated agent container

A container where an AI agent can work without the person's credentials. M0 trial code.

```sh
node aut/chatwoot/start.ts v4.20.3                                  # start the app first
docker compose -f agent/compose.yaml up -d --build
docker compose -f agent/compose.yaml exec agent check-isolation     # must report no FAIL
docker compose -f agent/compose.yaml exec agent claude              # the person signs in here
```

After the sign-in, start the agent with the model and thinking level of [agents/config.toml](../agents/config.toml):

```sh
python agents/write_tests.py
```

For another Chatwoot version, set `CHATWOOT_NETWORK`, `CHATWOOT_CONTAINER` and `MAILPIT_CONTAINER`, for example `chatwoot-v4-20-0_published`, `chatwoot-v4-20-0-rails-1` and `chatwoot-v4-20-0-mailpit-1`.

A person opens a pull request as the bot, from the agent's clone in `/work/repo`:

```sh
node --env-file=.env agent/as-bot.ts open-pr bot/<name> "<title>" <body file> <changed files...>
```

A finding draft needs no pull request. This pushes only `findings/F-002/` to `bot/finding-f-002`, where Publish bug finds it. The branch is public, so never push a possible new vulnerability:

```sh
node --env-file=.env agent/as-bot.ts open-pr --draft F-002
```

For the test repository, cloned in `/work/tests`, put `--tests` before `open-pr`.

| Boundary | How |
|---|---|
| Network | The only way out is a proxy that allows the sites in `squid.conf`, plus Chatwoot and its captured email |
| Browser | `browser-guard.mjs` limits the AI's browser tools, steps and sites, and catches redirects |
| Files | Own clone on its own volume. Local notes are mounted read-only |
| Not inside | Home folder, Git sign-in, `.env`, Docker socket |
| Privileges | Not root, no Linux capabilities |

**Known limits**
- The proxy filters by site name, not by content. An agent could still send data to an allowed site such as GitHub.
- System packages in the image are not pinned.
- Browsers are part of the image, because their download site is not allowed. A new Playwright version needs a rebuild.
