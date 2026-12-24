# Chatwoot setup

Runs pinned Chatwoot Community Edition images in local Docker with synthetic data. M0 trial code.

```sh
node aut/chatwoot/init-env.ts               # once: creates .env with random local secrets
node aut/chatwoot/start.ts v4.20.0          # start from empty data, seed and measure
node aut/chatwoot/start.ts v4.20.0 --down   # stop and delete that version's data
```

Run one version at a time, because they share ports. `start.ts` always deletes that version's previous data first.

| Address | What |
|---|---|
| http://localhost:3000 | Chatwoot |
| http://localhost:8025 | Captured email; nothing is delivered |
