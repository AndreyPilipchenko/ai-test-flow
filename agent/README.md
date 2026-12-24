# Isolated agent container

A container where an AI agent can work without the person's credentials. M0 trial code.

```sh
node aut/chatwoot/start.ts v4.20.3                                  # start the app first
docker compose -f agent/compose.yaml up -d --build
docker compose -f agent/compose.yaml exec agent check-isolation     # must report no FAIL
docker compose -f agent/compose.yaml exec agent claude              # the person signs in here
```

For another Chatwoot version, set `CHATWOOT_NETWORK`, for example `chatwoot-v4-20-0_published`.

| Boundary | How |
|---|---|
| Network | The only way out is a proxy that allows the sites in `squid.conf`, plus Chatwoot and its captured email |
| Files | Own clone on its own volume. Local notes are mounted read-only |
| Not inside | Home folder, Git sign-in, `.env`, Docker socket |
| Privileges | Not root, no Linux capabilities |

**Known limits**
- The proxy filters by site name, not by content. An agent could still send data to an allowed site such as GitHub.
- System packages in the image are not pinned.
- Browsers are part of the image, because their download site is not allowed. A new Playwright version needs a rebuild.

_Test line from the M0 bot access trial. Do not merge._
