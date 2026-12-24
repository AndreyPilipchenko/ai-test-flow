import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, before, test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { findForbidden } from './check-local-files.mjs';

const script = fileURLToPath(new URL('./check-local-files.mjs', import.meta.url));

// Git hooks set GIT_DIR and similar; drop them so tests never touch the real repo.
const env = Object.fromEntries(
  Object.entries(process.env).filter(([name]) => !name.toUpperCase().startsWith('GIT_')),
);

let repo;
const git = (...args) => execFileSync('git', args, { cwd: repo, env, stdio: 'pipe' });
const runCheck = (cwd = repo) => spawnSync(process.execPath, [script], { cwd, env, encoding: 'utf8' });

before(() => {
  repo = mkdtempSync(join(tmpdir(), 'check-local-files-'));
  git('init', '--quiet');
  mkdirSync(join(repo, '.local'));
  mkdirSync(join(repo, 'docs'));
  writeFileSync(join(repo, '.gitignore'), '/.local/\n');
  writeFileSync(join(repo, '.local', 'plan.md'), 'local');
  writeFileSync(join(repo, 'docs', 'guide.md'), 'public');
  git('add', '.gitignore', 'docs/guide.md');
});

after(() => rmSync(repo, { recursive: true, force: true }));

test('finds every kind of local-only path', () => {
  const paths = [
    '.local/plan/plan.md',
    'CLAUDE.local.md',
    '.claude/settings.local.json',
    '.env',
    'aut/chatwoot/.env',
    '.env.production',
    'test-results/run/trace.zip',
  ];
  assert.deepEqual(findForbidden(paths), paths);
});

test('allows normal project files', () => {
  const paths = ['.env.example', 'CLAUDE.md', '.claude/skills/rca/SKILL.md', 'docs/.localisation.md'];
  assert.deepEqual(findForbidden(paths), []);
});

test('passes when the local file is only ignored', () => {
  assert.equal(runCheck().status, 0);
});

test('fails when a local file is force-added, also from a subfolder', () => {
  git('add', '--force', '.local/plan.md');
  for (const cwd of [repo, join(repo, 'docs')]) {
    const result = runCheck(cwd);
    assert.equal(result.status, 1);
    assert.match(result.stderr, /\.local\/plan\.md/);
  }
});
