# Chatwoot tests

Playwright UI and API tests for Chatwoot. The first tests arrive in M1a.

```sh
node aut/chatwoot/start.ts v4.20.3
AUT_VERSION=v4.20.3 npx playwright test
```

`app.setup.ts` runs first. If the app is unhealthy or has another version, every test is `blocked`.
