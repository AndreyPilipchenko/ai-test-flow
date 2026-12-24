import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, before, test } from 'node:test';
import { fileURLToPath } from 'node:url';

const cli = fileURLToPath(import.meta.resolve('@playwright/test/cli'));
const config = fileURLToPath(new URL('./fixtures/playwright.config.ts', import.meta.url));
const planted = 'Planted-Secret-12345';
const folder = mkdtempSync(join(tmpdir(), 'outcomes-'));
after(() => rmSync(folder, { recursive: true, force: true }));

function run(name: string, env: Record<string, string>, ...args: string[]) {
  const file = join(folder, `${name}.json`);
  const { NODE_TEST_CONTEXT, ...rest } = process.env;
  const result = spawnSync(process.execPath, [cli, 'test', '--config', config, ...args], {
    encoding: 'utf8',
    env: { ...rest, PLANTED_SECRET: planted, AUT_VERSION: 'v1.2.3', OUTCOMES_FILE: file, OUTPUT_DIR: join(folder, name), ...env },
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

test('records the tested version and text attachments', () => {
  assert.equal(healthy.report.version, 'v1.2.3');
  const attached = healthy.report.tests.find((t: any) => t.id === 'TC-909');
  assert.deepEqual(attached.attachments, [{ name: 'transcript', text: 'text [REDACTED]' }]);
});
