import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, test } from 'node:test';

const root = mkdtempSync(join(tmpdir(), 'open-pr-')).replaceAll('\\', '/');
after(() => rmSync(root, { recursive: true, force: true }));
for (const name of ['main', 'tests']) mkdirSync(join(root, name));
writeFileSync(join(root, 'tests', 'a.spec.ts'), '');

// On Windows, plain "bash" may start WSL instead of Git Bash.
const bash = process.platform === 'win32' ? 'C:/Program Files/Git/bin/bash.exe' : 'bash';
const openPr = (repo: string) =>
  spawnSync(bash, ['agent/open-pr.sh', 'bot/x', 'Title', 'body.md', 'a.spec.ts'], {
    encoding: 'utf8',
    // GIT_DIR points nowhere, so the script always stops before it reaches GitHub.
    env: { ...process.env, GH_TOKEN: 'not-a-real-token', GIT_DIR: `${root}/none`, MAIN_DIR: `${root}/main`, TESTS_DIR: `${root}/tests`, REPO: repo },
  });

test('works in the folder of the chosen repository', () => {
  assert.match(openPr('ai-test-flow').stderr, /a\.spec\.ts is not a file/);
  assert.doesNotMatch(openPr('ai-test-flow-tests').stderr, /is not a file|unknown repository/);
});

test('refuses any other repository', () => {
  const { status, stderr } = openPr('someone/else');
  assert.equal(status, 2);
  assert.match(stderr, /unknown repository/);
});
