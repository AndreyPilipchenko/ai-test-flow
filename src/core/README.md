# Core

Code that works for any application under test. It must not import application-specific code.

- `outcome-reporter.ts`: Playwright reporter that maps each test to `passed`, `failed`, `blocked`, `timeout`, `cancelled` or `error`. Only `failed` suggests a product defect.
- `redact.ts`: removes secrets by field name and by known value.
- `fixtures/`: small Playwright tests used only to test the reporter.
