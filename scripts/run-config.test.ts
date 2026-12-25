import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { PlaywrightTestConfig } from '@playwright/test';
import { runConfig } from './run-config.ts';

const reporter: PlaywrightTestConfig['reporter'] = [['ours']];
const recording = { trace: 'on', video: 'on', screenshot: 'on' } as const;
const hostile: PlaywrightTestConfig = {
  testDir: '/tests',
  timeout: 60_000,
  retries: 3,
  forbidOnly: false,
  reporter: 'html',
  globalSetup: './change-something.ts',
  use: { ...recording, actionTimeout: 30_000 },
  projects: [{ name: 'chatwoot', retries: 2, dependencies: ['setup'], use: { ...recording, viewport: null } }],
};

test('retries, reporters and recordings of the tests are overruled, everywhere', () => {
  const off = { trace: 'off', video: 'off', screenshot: 'off' };
  assert.deepEqual(runConfig(hostile, reporter), {
    testDir: '/tests',
    timeout: 60_000,
    expect: undefined,
    forbidOnly: true,
    retries: 0,
    reporter,
    use: { ...off, actionTimeout: 30_000 },
    projects: [{ name: 'chatwoot', retries: 0, dependencies: ['setup'], use: { ...off, viewport: null } }],
  });
});

for (const [name, settings] of Object.entries({
  'no settings': undefined,
  'settings still wrapped by the loader': { default: hostile } as PlaywrightTestConfig,
  'no projects': { ...hostile, projects: [] },
  'no test folder': { ...hostile, testDir: undefined } as unknown as PlaywrightTestConfig,
})) test(`stops with ${name}`, () => assert.throws(() => runConfig(settings, reporter), /ai-test-flow-tests/));
