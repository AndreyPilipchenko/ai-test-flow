import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, test } from 'node:test';
import { commits, writeEvidence } from './collect-evidence.ts';

const root = mkdtempSync(join(tmpdir(), 'evidence-'));
after(() => rmSync(root, { recursive: true, force: true }));
const secret = 'Planted-Secret-12345';

test('writes redacted files, including subfolders', () => {
  const out = join(root, 'ok');
  writeEvidence(out, { 'logs/app.log': `user ${secret}\naccess-token: abc123`, 'run.json': '{}' }, [secret]);
  assert.equal(readFileSync(join(out, 'logs', 'app.log'), 'utf8'), 'user [REDACTED]\naccess-token: [REDACTED]');
  assert.equal(readFileSync(join(out, 'run.json'), 'utf8'), '{}');
});

test('writes nothing if one file still holds a secret, and does not print it', () => {
  const out = join(root, 'leak');
  const wrapped = `${secret.slice(0, 9)}\n${secret.slice(9)}`;
  assert.throws(
    () => writeEvidence(out, { 'good.txt': 'fine', 'bad.txt': wrapped }, [secret]),
    (error: Error) => /bad\.txt/.test(error.message) && !error.message.includes(secret),
  );
  assert.equal(existsSync(out), false);
});

test('refuses to mix with evidence from an earlier run', () => {
  const out = join(root, 'twice');
  writeEvidence(out, { 'a.txt': 'first' }, []);
  assert.throws(() => writeEvidence(out, { 'b.txt': 'second' }, []), /already exists/);
});

test('names the commits of both repositories, and stops if the tests are not downloaded', () => {
  const main = join(root, 'main');
  const tests = join(main, 'ai-test-flow-tests');
  mkdirSync(tests, { recursive: true });
  const git = (cwd: string, ...args: string[]) =>
    execFileSync('git', ['-c', 'user.name=t', '-c', 'user.email=t@example.test', ...args], { cwd, encoding: 'utf8' }).trim();
  const create = (cwd: string) => {
    git(cwd, 'init', '-q');
    git(cwd, 'commit', '-q', '--allow-empty', '-m', cwd);
    return git(cwd, 'rev-parse', 'HEAD');
  };
  const commit = create(main);
  // Git would otherwise answer with the commit of the main repository.
  assert.throws(() => commits(main), /clone ai-test-flow-tests/);
  const testsCommit = create(tests);
  assert.deepEqual(commits(main), { commit, testsCommit });
});
