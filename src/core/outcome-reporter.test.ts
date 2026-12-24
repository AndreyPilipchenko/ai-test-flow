import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, before, test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { Worker } from 'node:worker_threads';

const cli = fileURLToPath(import.meta.resolve('@playwright/test/cli'));
const config = fileURLToPath(new URL('./fixtures/playwright.config.ts', import.meta.url));
const planted = 'Planted-Secret-12345';
const folder = mkdtempSync(join(tmpdir(), 'outcomes-'));
after(() => rmSync(folder, { recursive: true, force: true }));

// In a worker, because spawnSync blocks this thread. Like Chatwoot, it answers 200 even when its database is down.
const app = new Worker(
  `const { parentPort } = require('node:worker_threads');
   const server = require('node:http').createServer((request, response) => {
     if (request.url === '/503') response.statusCode = 503;
     response.end((request.url === '/down' ? 'database failing' : 'database ok') + ' ${planted}');
   });
   server.listen(0, '127.0.0.1', () => parentPort.postMessage(server.address().port));`,
  { eval: true },
);
const appUrl = `http://127.0.0.1:${await new Promise((resolve) => app.once('message', resolve))}`;
after(() => app.terminate());

function run(name: string, env: Record<string, string>, ...args: string[]) {
  const file = join(folder, `${name}.json`);
  const { NODE_TEST_CONTEXT, ...rest } = process.env;
  const result = spawnSync(process.execPath, [cli, 'test', '--config', config, ...args], {
    encoding: 'utf8',
    env: { ...rest, PLANTED_SECRET: planted, AUT_VERSION: 'v1.2.3', OUTCOMES_FILE: file, OUTPUT_DIR: join(folder, name), HEALTH_URL: `${appUrl}/ok`, ...env },
  });
  const text = readFileSync(file, 'utf8');
  const report = JSON.parse(text);
  const outcomes = Object.fromEntries(report.tests.map((t: any) => [t.id ?? t.title, t.outcome]));
  return { ...result, text, report, outcomes };
}

let healthy: ReturnType<typeof run>;
before(() => {
  healthy = run('healthy', { APP_STATE: 'healthy' });
});

test('only a failed assertion in the test body counts as failed', () => {
  assert.deepEqual(healthy.outcomes, {
    'app is healthy': 'passed',
    'TC-901': 'passed',
    'TC-902': 'failed',
    'TC-903': 'failed',
    'TC-904': 'error',
    'TC-905': 'timeout',
    'TC-906': 'blocked',
    'TC-907': 'error',
    'TC-908': 'error',
    'TC-909': 'passed',
  });
});

test('a failed setup check blocks every test', () => {
  const { outcomes, status } = run('unhealthy', { APP_STATE: 'down' });
  assert.deepEqual([...new Set(Object.values(outcomes))], ['blocked']);
  assert.equal(Object.keys(outcomes).length, 10);
  assert.equal(status, 1);
});

test('a skipped test cannot leave the run green', () => {
  const { status, outcomes } = run('skipped', { APP_STATE: 'healthy' }, '--grep', 'TC-906|healthy');
  assert.equal(outcomes['TC-906'], 'blocked');
  assert.equal(status, 1);
});

test('a run where everything passes is green', () => {
  assert.equal(run('green', { APP_STATE: 'healthy' }, '--grep', 'TC-901|healthy').status, 0);
});

test('secrets reach neither the file nor the console', () => {
  for (const output of [healthy.text, healthy.stdout, healthy.stderr]) {
    assert.ok(!output.includes(planted));
    assert.ok(!output.includes('field-secret-value'));
  }
  assert.match(healthy.stdout, /TC-907 error/);
});

const diagnosticsOf = (result: typeof healthy, id: string) => result.report.tests.find((t: any) => t.id === id).diagnostics;

test('records the state of the app for every test that ran and did not pass', () => {
  for (const id of ['TC-902', 'TC-904', 'TC-905', 'TC-908']) {
    const { checkedAt, ...state } = diagnosticsOf(healthy, id);
    assert.deepEqual(state, { healthy: true, status: 200, body: 'database ok [REDACTED]' });
    assert.ok(Date.parse(checkedAt) >= Date.parse(healthy.report.startedAt));
  }
  assert.equal(diagnosticsOf(healthy, 'TC-901'), null);
  assert.equal(healthy.status, 1);
});

for (const [name, url, status] of [
  ['unreachable', 'http://127.0.0.1:9/', null],
  ['answering 200 with a failing database', `${appUrl}/down`, 200],
  ['answering 503', `${appUrl}/503`, 503],
] as const) test(`an app that is ${name} is unhealthy, and the outcome stays failed`, () => {
  const result = run(`unhealthy-${status}`, { APP_STATE: 'healthy', HEALTH_URL: url }, '--grep', 'TC-902|healthy');
  assert.equal(result.outcomes['TC-902'], 'failed');
  const { healthy: isHealthy, status: seen } = diagnosticsOf(result, 'TC-902');
  assert.deepEqual({ isHealthy, seen }, { isHealthy: false, seen: status });
  assert.match(result.stdout, /app state: unhealthy/);
  assert.equal(result.status, 1);
});

test('records when each test started', () => {
  assert.ok(Date.parse(healthy.report.tests[1].startedAt) >= Date.parse(healthy.report.startedAt));
});

test('records the tested version and text attachments', () => {
  assert.equal(healthy.report.version, 'v1.2.3');
  const attached = healthy.report.tests.find((t: any) => t.id === 'TC-909');
  assert.deepEqual(attached.attachments, [{ name: 'transcript', text: 'text [REDACTED]' }]);
});
