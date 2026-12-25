import { createRequire } from 'node:module';
import { runConfig } from './scripts/run-config.ts';

const baseURL = (process.env['APP_URL'] ??= 'http://localhost:3000');
process.env['MAILPIT_URL'] ??= 'http://localhost:8025';
process.env['APP_LOGIN_USERNAME'] ??= 'agent.a.private@staff.example.test';
process.env['APP_LOGIN_PASSWORD'] ??= process.env['SEED_USER_PASSWORD'];

const linked = createRequire(new URL('./ai-test-flow-tests/package.json', import.meta.url));

export default runConfig(linked('./playwright.config.ts').default, [
  // After a failure it records the state of the app and its database and queue.
  ['./src/core/outcome-reporter.ts', {
    healthUrl: `${baseURL}/api`,
    healthyPattern: /"queue_services":"ok","data_services":"ok"/,
  }],
  // Raw and unmasked: only scripts/build-report.ts may read it, and it always deletes it.
  [linked.resolve('allure-playwright'), { resultsDir: 'test-results/allure-results' }],
]);
